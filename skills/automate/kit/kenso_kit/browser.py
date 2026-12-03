"""Browser automation that behaves like a person at the keyboard.

- Its own persistent Chrome profile per engine (log in once by hand with
  `main.py login`; the session survives for weeks).
- Every action takes a LIST of selectors (fallbacks) so small UI changes do not
  break the engine. The first VISIBLE match wins.
- Elements inside iframes: "iframe#editor >>> button.save" (frame >>> element,
  chainable for nested frames).
- Human pace between actions, human-speed typing.
- Detects login walls / CAPTCHA / verification, pings you, waits for you to
  solve it by hand, then continues. It never solves or bypasses them.

    from kenso_kit.browser import Browser
    with Browser.from_config(cfg, logger=log, pace=pace) as b:
        b.goto("https://example.com")
        b.click(['role=button[name="Upload"]', '[data-e2e="upload-btn"]', 'text=Upload'])
        b.fill(['textarea[name="caption"]', 'div[contenteditable="true"]'], "hello")
"""
from __future__ import annotations

import re
import time
from pathlib import Path
from typing import Iterable, Sequence

from . import HumanNeeded
from .log import safe_name, save_failure

Selectors = str | Sequence[str]

# Signs that a human must step in. Engines can extend these per site.
BLOCKER_FRAME_HINTS = ("captcha", "challenge", "recaptcha", "hcaptcha", "turnstile", "arkoselabs", "funcaptcha")
BLOCKER_SELECTORS = (
    "iframe[src*='captcha']",
    "iframe[title*='captcha' i]",
    "#captcha-verify-image",
    "[id*='captcha' i]:visible",
    "[class*='captcha' i]:visible",
    "#challenge-form",
)
BLOCKER_TEXT = re.compile(
    r"verify (you are|you're) (a )?human|are you a robot|unusual (activity|traffic)|"
    r"confirm it'?s you|security check|drag the (slider|puzzle)|select all (images|squares)|"
    # Polish UI (viewers often run sites in Polish) - extend for other languages the same way
    r"zweryfikuj,? (że|czy) jesteś człowiekiem|nie jestem robotem|nietypow\w+ aktywnoś\w+|"
    r"potwierdź,? że to (ty|Ty)|przeciągnij suwak|kontrola bezpieczeństwa",
    re.I,
)


# browser.channel values -> how to start that browser. Any Chromium browser works.
PLAYWRIGHT_CHANNELS = {"chrome": "chrome", "google-chrome": "chrome", "edge": "msedge", "msedge": "msedge"}


def _newest_version_dir(base: Path) -> Path | None:
    """Opera installs a launcher opera.exe plus versioned folders; drive the versioned binary."""
    versions = [p for p in base.iterdir() if p.is_dir() and p.name[:1].isdigit() and (p / "opera.exe").exists()]
    if not versions:
        return None
    return sorted(versions, key=lambda p: [int(x) for x in p.name.split(".") if x.isdigit()])[-1]


def find_browser_executable(name: str) -> str | None:
    """Path to an installed Chromium-based browser: opera, opera-gx, brave, vivaldi, or a full path."""
    import os
    import shutil
    import sys

    raw = (name or "").strip().strip('"')
    if raw and (Path(raw).suffix.lower() == ".exe" or os.sep in raw or "/" in raw) and Path(raw).exists():
        return str(Path(raw))
    key = raw.lower().replace(" ", "-").replace("_", "-")
    local = Path(os.environ.get("LOCALAPPDATA", ""))
    progs = [Path(os.environ.get(v, "")) for v in ("PROGRAMFILES", "PROGRAMFILES(X86)")]
    if sys.platform == "win32":
        if key in ("opera-gx", "operagx", "gx"):
            base = local / "Programs" / "Opera GX"
            v = _newest_version_dir(base) if base.exists() else None
            return str(v / "opera.exe") if v else None
        if key == "opera":
            base = local / "Programs" / "Opera"
            v = _newest_version_dir(base) if base.exists() else None
            return str(v / "opera.exe") if v else None
        rel = {"brave": "BraveSoftware/Brave-Browser/Application/brave.exe",
               "vivaldi": "Vivaldi/Application/vivaldi.exe"}.get(key)
        if rel:
            for root in [local, *progs]:
                if (root / rel).exists():
                    return str(root / rel)
        return None
    if sys.platform == "darwin":
        app = {"opera-gx": "Opera GX.app/Contents/MacOS/Opera", "opera": "Opera.app/Contents/MacOS/Opera",
               "brave": "Brave Browser.app/Contents/MacOS/Brave Browser",
               "vivaldi": "Vivaldi.app/Contents/MacOS/Vivaldi"}.get(key)
        if app and Path("/Applications", app).exists():
            return str(Path("/Applications", app))
        return None
    for exe in {"opera-gx": ["opera-gx"], "opera": ["opera"], "brave": ["brave-browser", "brave"],
                "vivaldi": ["vivaldi"]}.get(key, []):
        if shutil.which(exe):
            return shutil.which(exe)
    return None


def installed_browser_path(channel: str | None) -> str | None:
    """Executable of the browser named in browser.channel (chrome / edge / opera-gx / ... / path)."""
    import os
    import sys

    name = (channel or "").strip().lower()
    if name in ("chrome", "google-chrome", ""):
        cands = []
        if sys.platform == "win32":
            for v in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
                if os.environ.get(v):
                    cands.append(Path(os.environ[v]) / "Google/Chrome/Application/chrome.exe")
        elif sys.platform == "darwin":
            cands.append(Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"))
        else:
            import shutil
            for exe in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser"):
                if shutil.which(exe):
                    return shutil.which(exe)
        return next((str(c) for c in cands if c.exists()), None)
    if name in ("edge", "msedge"):
        cands = []
        if sys.platform == "win32":
            for v in ("PROGRAMFILES(X86)", "PROGRAMFILES"):
                if os.environ.get(v):
                    cands.append(Path(os.environ[v]) / "Microsoft/Edge/Application/msedge.exe")
        elif sys.platform == "darwin":
            cands.append(Path("/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"))
        return next((str(c) for c in cands if c.exists()), None)
    return find_browser_executable(channel or "")


def open_plain_browser(channel: str | None, profile: str | Path, url: str, wait: bool = True) -> bool:
    """Open the user's normal browser (NOT driven by a script) on the engine's own profile.

    Used for logging in: sites like Google refuse sign-in inside script-controlled windows,
    and that check is right to exist. A plain window is just the user's browser, so the user
    logs in normally; the session cookies land in the engine's profile and the engine reuses
    them later. Returns False when no installed browser was found.
    """
    import subprocess

    exe = installed_browser_path(channel) or installed_browser_path("chrome") or installed_browser_path("edge")
    if not exe:
        return False
    profile = Path(profile).resolve()
    profile.mkdir(parents=True, exist_ok=True)
    proc = subprocess.Popen([exe, f"--user-data-dir={profile}", "--no-first-run",
                             "--no-default-browser-check", "--new-window", url])
    if wait:
        proc.wait()
        # some browsers hand the window to a child process; wait until the profile is free
        lock_names = ("SingletonLock", "lockfile")
        for _ in range(600):
            if not any((profile / n).exists() for n in lock_names) and not _profile_in_use(profile):
                break
            time.sleep(1)
    return True


def _profile_in_use(profile: Path) -> bool:
    """True while a browser process still has this profile open (Windows: lockfile is held)."""
    lock = profile / "lockfile"
    if not lock.exists():
        return False
    try:
        with open(lock, "a"):
            pass
        lock.unlink(missing_ok=True)
        return False
    except OSError:
        return True


# Cookie banners: always pick the privacy-friendly choice (decline optional cookies).
COOKIE_DECLINE = (
    'button:has-text("Decline optional cookies")', 'button:has-text("Reject optional cookies")',
    'button:has-text("Reject all")', 'button:has-text("Decline all")', 'button:has-text("Only necessary")',
    'button:has-text("Only essential")', 'button:has-text("Reject non-essential")',
    'button:has-text("Odrzuć opcjonalne pliki cookie")', 'button:has-text("Odrzuć niepotrzebne pliki cookie")',
    'button:has-text("Odrzuć wszystkie")', 'button:has-text("Tylko niezbędne")',
    'button:has-text("Alle ablehnen")', 'button:has-text("Optionale Cookies ablehnen")',
    'button:has-text("Rechazar todo")', 'button:has-text("Tout refuser")', 'button:has-text("Rifiuta tutto")',
)


def _as_list(selectors: Selectors) -> list[str]:
    return [selectors] if isinstance(selectors, str) else list(selectors)


class Browser:
    def __init__(self, profile: str | Path = "state/browser-profile", *, channel: str | None = "chrome",
                 headless: bool = False, cdp_url: str | None = None, downloads: str | Path = "output",
                 logs: str | Path = "logs", pace=None, logger=None, viewport: tuple[int, int] | None = (1400, 900),
                 locale: str | None = None, human_wait_minutes: float = 20,
                 login_check: Sequence[str] | None = None, extra_blockers: Sequence[str] = ()):
        self.profile = Path(profile)
        self.channel = channel or None
        self.headless = headless
        self.cdp_url = cdp_url
        self.downloads = Path(downloads)
        self.logs = Path(logs)
        self.pace = pace
        self.log = logger
        self.viewport = viewport
        self.locale = locale
        self.human_wait_minutes = human_wait_minutes
        self.login_check = list(login_check or [])
        self.extra_blockers = list(extra_blockers)
        self._pw = None
        self.context = None
        self._page = None

    @classmethod
    def from_config(cls, cfg, **kw) -> "Browser":
        b = (cfg.get("browser") or {}) if cfg else {}
        h = (cfg.get("human") or {}) if cfg else {}
        vp = b.get("viewport")
        args = dict(
            profile=b.get("profile", "state/browser-profile"),
            channel=b.get("channel", "chrome"),
            headless=bool(b.get("headless", False)),
            cdp_url=b.get("cdp_url") or None,
            locale=b.get("locale") or None,
            viewport=tuple(vp) if vp else (1400, 900),
            human_wait_minutes=float(h.get("wait_minutes", 20)),
            login_check=b.get("login_check") or None,
            extra_blockers=b.get("extra_blockers") or (),
        )
        args.update(kw)
        return cls(**args)

    # ------------------------------------------------------------ lifecycle
    def _info(self, msg: str) -> None:
        (self.log.info if self.log else print)(msg)

    def start(self) -> "Browser":
        from playwright.sync_api import sync_playwright

        self._pw = sync_playwright().start()
        if self.cdp_url:
            browser = self._pw.chromium.connect_over_cdp(self.cdp_url)
            self.context = browser.contexts[0] if browser.contexts else browser.new_context()
        else:
            self.profile.mkdir(parents=True, exist_ok=True)
            self.context = self._launch_persistent()
        self.context.set_default_timeout(20_000)
        pages = [p for p in self.context.pages if not p.url.startswith(("opera:", "chrome:", "edge:", "brave:"))]
        self._page = pages[0] if pages else self.context.new_page()
        return self

    def _launch_persistent(self):
        kwargs = dict(user_data_dir=str(self.profile), headless=self.headless, accept_downloads=True,
                      downloads_path=str(self.downloads),
                      args=["--no-first-run", "--no-default-browser-check"])
        if self.viewport:
            kwargs["viewport"] = {"width": self.viewport[0], "height": self.viewport[1]}
        else:
            kwargs["no_viewport"] = True
        if self.locale:
            kwargs["locale"] = self.locale

        # Which browser: chrome / edge (Playwright channels), opera / opera-gx / brave / vivaldi or a
        # path to any Chromium-based browser .exe, then fallbacks so the engine always starts.
        wanted = (self.channel or "").strip()
        attempts: list[tuple[str, dict]] = []
        if wanted:
            if wanted.lower() in PLAYWRIGHT_CHANNELS:
                attempts.append((wanted, {"channel": PLAYWRIGHT_CHANNELS[wanted.lower()]}))
            else:
                exe = find_browser_executable(wanted)
                if exe:
                    attempts.append((wanted, {"executable_path": exe}))
                else:
                    self._info(f"browser '{wanted}' not found on this computer - trying Chrome / Edge")
            attempts += [("chrome", {"channel": "chrome"}), ("edge", {"channel": "msedge"})]
        attempts.append(("built-in Chromium", {}))
        seen = []
        attempts = [a for a in attempts if not (a[1] in seen or seen.append(a[1]))]

        last_exc: Exception | None = None
        for label, extra in attempts:
            for attempt in range(4):
                try:
                    ctx = self._pw.chromium.launch_persistent_context(**extra, **kwargs)
                    if label != wanted and wanted:
                        self._info(f"using {label} (browser.channel '{wanted}' could not start)")
                    return ctx
                except Exception as exc:
                    last_exc = exc
                    text = str(exc).lower()
                    if any(k in text for k in ("already in use", "processsingleton", "singletonlock")):
                        self._info(f"browser profile is busy (attempt {attempt + 1}/4), retrying in 5s")
                        time.sleep(5)
                        continue
                    if any(k in text for k in ("is not found", "executable doesn't exist", "distribution",
                                               "no such file", "failed to launch")):
                        break  # this browser is not installed / cannot start -> next one
                    raise
            else:
                raise HumanNeeded(
                    f"browser profile {self.profile} is in use by another window. Close other windows of this "
                    f"engine and run again. ({last_exc})")
        raise RuntimeError(f"no browser could be started ({last_exc}). Run: python -m playwright install chromium")

    def close(self) -> None:
        try:
            if self.context and not self.cdp_url:
                self.context.close()
        finally:
            if self._pw:
                self._pw.stop()
            self._pw = self.context = self._page = None

    def __enter__(self) -> "Browser":
        return self.start()

    def __exit__(self, *exc) -> None:
        self.close()

    @property
    def page(self):
        if self._page is None or self._page.is_closed():
            self._page = self.context.pages[-1] if self.context.pages else self.context.new_page()
        return self._page

    def use_page(self, page) -> None:
        self._page = page

    # ------------------------------------------------------------ pacing
    def pause(self) -> None:
        """Human pause between actions (from config pace.action_delay)."""
        if self.pace is not None:
            self.pace.action()

    _pause = pause  # backwards compatible alias

    def _locator(self, sel: str):
        """CSS / role= / text= selector, or 'frame-selector >>> inner-selector' for iframes."""
        parts = [p.strip() for p in sel.split(">>>")]
        root = self.page
        for frame_sel in parts[:-1]:
            root = root.frame_locator(frame_sel)
        return root.locator(parts[-1])

    # ------------------------------------------------------------ navigation
    def goto(self, url: str, wait: str = "domcontentloaded", timeout: float = 45_000) -> None:
        try:
            self.page.goto(url, wait_until=wait, timeout=timeout)
        except Exception as exc:
            # Some browsers (Opera on its first start, redirects, service workers) abort the first
            # navigation - wait a moment and try once more in a fresh tab.
            if "ERR_ABORTED" not in str(exc) and "interrupted by another navigation" not in str(exc):
                raise
            time.sleep(2.5)
            self._page = self.context.new_page()
            self.page.goto(url, wait_until=wait, timeout=timeout)
        self.decline_cookies()
        self._pause()
        self.check_blockers()

    def decline_cookies(self, wait_ms: int = 1_200) -> bool:
        """Close a cookie banner with the privacy-friendly button (decline optional cookies)."""
        deadline = time.monotonic() + wait_ms / 1000
        while time.monotonic() < deadline:
            for sel in COOKIE_DECLINE:
                if self._visible(sel):
                    try:
                        self._locator(sel).first.click(timeout=3_000)
                        self._info("  cookie banner: declined optional cookies")
                        time.sleep(0.5)
                        return True
                    except Exception:
                        pass
            time.sleep(0.3)
        return False

    def wait_idle(self, timeout: float = 15_000) -> None:
        try:
            self.page.wait_for_load_state("networkidle", timeout=timeout)
        except Exception:
            pass

    # ------------------------------------------------------------ finding
    def find(self, selectors: Selectors, timeout: float = 15_000, state: str = "visible"):
        """Return the first locator (from the fallback list) that reaches `state`.

        All selectors are polled together until the total timeout, so a fallback
        that matches instantly is not delayed by a dead primary.
        """
        sels = _as_list(selectors)
        deadline = time.monotonic() + timeout / 1000
        while True:
            for sel in sels:
                try:
                    all_matches = self._locator(sel)
                    count = all_matches.count()
                    if state == "attached":
                        if count > 0:
                            return all_matches.first
                        continue
                    for i in range(min(count, 25)):  # first VISIBLE match, not just the first match
                        loc = all_matches.nth(i)
                        if loc.is_visible():
                            return loc
                except Exception:
                    continue
            if time.monotonic() >= deadline:
                break
            time.sleep(0.25)
        self.check_blockers()
        raise TimeoutError(f"none of the selectors appeared within {timeout / 1000:.0f}s: {sels}")

    def exists(self, selectors: Selectors, timeout: float = 1_500) -> bool:
        try:
            self.find(selectors, timeout=timeout)
            return True
        except (TimeoutError, HumanNeeded):
            return False

    def wait_for(self, selectors: Selectors, timeout: float = 60_000):
        return self.find(selectors, timeout=timeout)

    def wait_gone(self, selectors: Selectors, timeout: float = 120_000) -> None:
        sels = _as_list(selectors)
        deadline = time.monotonic() + timeout / 1000
        while time.monotonic() < deadline:
            if not any(self._visible(s) for s in sels):
                return
            time.sleep(0.5)
        raise TimeoutError(f"still visible after {timeout / 1000:.0f}s: {sels}")

    def _visible(self, sel: str) -> bool:
        try:
            matches = self._locator(sel)
            return any(matches.nth(i).is_visible() for i in range(min(matches.count(), 25)))
        except Exception:
            return False

    def wait_enabled(self, selectors: Selectors, timeout: float = 120_000):
        """Wait until a button is visible AND enabled (e.g. Post after an upload finishes)."""
        deadline = time.monotonic() + timeout / 1000
        while time.monotonic() < deadline:
            try:
                loc = self.find(selectors, timeout=2_000)
                if loc.is_enabled() and loc.get_attribute("aria-disabled") not in ("true",):
                    return loc
            except TimeoutError:
                pass
            time.sleep(0.5)
        raise TimeoutError(f"not enabled within {timeout / 1000:.0f}s: {_as_list(selectors)}")

    # ------------------------------------------------------------ actions
    def click(self, selectors: Selectors, timeout: float = 15_000, force: bool = False) -> None:
        loc = self.find(selectors, timeout=timeout)
        try:
            loc.scroll_into_view_if_needed(timeout=5_000)
        except Exception:
            pass
        if not force:
            try:
                loc.hover(timeout=3_000)
            except Exception:
                pass
        loc.click(timeout=timeout, force=force)
        self._pause()

    def fill(self, selectors: Selectors, text: str, *, human: bool = True, clear: bool = True,
             timeout: float = 15_000) -> None:
        """Type into inputs, textareas and contenteditable editors."""
        loc = self.find(selectors, timeout=timeout)
        loc.click()
        if clear:
            self.page.keyboard.press("Control+A" if not self._is_mac() else "Meta+A")
            self.page.keyboard.press("Backspace")
        if human and self.pace is not None:
            self.type_human(text)
        else:
            editable = loc.evaluate("e => e.isContentEditable")
            if editable:
                self.page.keyboard.insert_text(text)
            else:
                loc.fill(text)
        self._pause()

    def type_human(self, text: str) -> None:
        """Type at human speed. New lines become Shift+Enter (safe in chat boxes)."""
        kb = self.page.keyboard
        for i, line in enumerate(text.split("\n")):
            if i:
                kb.press("Shift+Enter")
            for ch in line:
                delay = self.pace.keystroke_ms() if self.pace else 0
                if ord(ch) > 0xFFFF or ch in "#@":  # emoji / mention pickers: insert raw
                    kb.insert_text(ch)
                else:
                    kb.type(ch, delay=delay)

    def press(self, key: str) -> None:
        self.page.keyboard.press(key)
        self._pause()

    def upload(self, files: str | Path | Iterable[str | Path], input_selectors: Selectors = "input[type=file]",
               click_selectors: Selectors | None = None, timeout: float = 30_000) -> None:
        """Attach files. Prefers the (often hidden) <input type=file>; falls back to a file chooser."""
        paths = [str(Path(f).resolve()) for f in ([files] if isinstance(files, (str, Path)) else files)]
        for p in paths:
            if not Path(p).exists():
                raise FileNotFoundError(p)
        try:
            loc = self.find(input_selectors, timeout=timeout if click_selectors is None else 3_000, state="attached")
            loc.set_input_files(paths)
        except TimeoutError:
            if click_selectors is None:
                raise
            with self.page.expect_file_chooser(timeout=timeout) as fc:
                self.click(click_selectors)
            fc.value.set_files(paths)
        self._pause()

    def download(self, click_selectors: Selectors, save_as: str | Path, timeout: float = 120_000) -> Path:
        save_as = Path(save_as)
        save_as.parent.mkdir(parents=True, exist_ok=True)
        with self.page.expect_download(timeout=timeout) as dl:
            self.click(click_selectors)
        dl.value.save_as(str(save_as))
        return save_as

    def screenshot(self, name: str, full_page: bool = False) -> Path:
        self.logs.mkdir(parents=True, exist_ok=True)
        path = self.logs / f"{safe_name(name)}_{time.strftime('%Y%m%d_%H%M%S')}.png"
        self.page.screenshot(path=str(path), full_page=full_page)
        return path

    def save_failure(self, job_id: str, error: BaseException | str) -> Path:
        return save_failure(job_id, error, self.logs, page=self._page)

    # ------------------------------------------------------------ human needed
    def blocker_reason(self) -> str | None:
        """Return why a human is needed right now, or None."""
        try:
            for frame in self.page.frames:
                url = (frame.url or "").lower()
                if frame is self.page.main_frame or not any(h in url for h in BLOCKER_FRAME_HINTS):
                    continue
                # Many sites keep an invisible Cloudflare / reCAPTCHA frame on every page.
                # Only a VISIBLE, real-sized challenge frame means a human is needed.
                try:
                    box = frame.frame_element().bounding_box()
                except Exception:
                    box = None
                if box and box["width"] >= 60 and box["height"] >= 40:
                    return "CAPTCHA / verification"
            for sel in (*BLOCKER_SELECTORS, *self.extra_blockers):
                if self._visible(sel):
                    return "CAPTCHA / verification"
            body = self.page.locator("body").inner_text(timeout=2_000)[:20_000]
            if BLOCKER_TEXT.search(body):
                return "verification / unusual activity check"
        except Exception:
            return None
        return None

    def check_blockers(self) -> None:
        reason = self.blocker_reason()
        if reason:
            self.wait_for_human(reason, until=lambda: self.blocker_reason() is None)

    def wait_for_human(self, reason: str, until, wait_minutes: float | None = None) -> None:
        """Notify, keep the window open, wait until until() is true, else raise HumanNeeded."""
        from .notify import notify
        from .pace import wait_until

        minutes = self.human_wait_minutes if wait_minutes is None else wait_minutes
        shot = None
        try:
            shot = self.screenshot("human_needed")
        except Exception:
            pass
        if self.headless:
            raise HumanNeeded(f"{reason} (browser is headless - set browser.headless: false and run again)")
        self._info(f"HUMAN NEEDED: {reason}. Solve it in the open browser window "
                   f"(waiting up to {minutes:g} min)...")
        notify(f"Needs you: {reason}. Open the browser window on your PC and handle it - "
               f"the engine continues by itself.", image=shot)
        try:
            self.page.bring_to_front()
        except Exception:
            pass
        if wait_until(until, timeout=minutes * 60, interval=3):
            self._info("human step done - continuing")
            self._pause()
            return
        raise HumanNeeded(f"{reason} - nobody handled it within {minutes:g} min")

    # ------------------------------------------------------------ login
    def is_logged_in(self, selectors: Selectors | None = None, timeout: float = 4_000) -> bool:
        sels = _as_list(selectors) if selectors else self.login_check
        if not sels:
            return True
        return self.exists(sels, timeout=timeout)

    def ensure_logged_in(self, url: str, logged_in_selectors: Selectors | None = None) -> None:
        """Go to url; if not logged in, ask the human to log in in this window."""
        sels = _as_list(logged_in_selectors) if logged_in_selectors else self.login_check
        self.goto(url)
        if self.is_logged_in(sels, timeout=8_000):
            return
        self.wait_for_human(f"log in at {url}", until=lambda: self.is_logged_in(sels, timeout=1_000))

    def login_session(self, url: str, logged_in_selectors: Selectors | None = None) -> bool:
        """Interactive `main.py login`: open url and let the user log in by hand."""
        self.goto(url)
        print("\n  A browser window is open. Log in there like you normally would.")
        print("  (Your password goes only into the website - this script never sees or stores it.)")
        sels = _as_list(logged_in_selectors) if logged_in_selectors else self.login_check
        if sels:
            print("  Waiting until you are logged in... (up to 15 minutes)")
            from .pace import wait_until
            ok = wait_until(lambda: self.is_logged_in(sels, timeout=1_000), timeout=900, interval=2)
            print("  Logged in - session saved. You can close this window." if ok else "  Gave up waiting.")
            return ok
        input("  Press Enter here when you are logged in... ")
        return True

    @staticmethod
    def _is_mac() -> bool:
        import sys
        return sys.platform == "darwin"
