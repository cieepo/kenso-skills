"""__ENGINE_NAME__ - desktop app engine (from the desktop-bot skill template, Windows).

main.py does everything around this file: queue, state, retries, limits, pace, logs,
notifications, dry-run flag. This file knows the APP: how to open it, which controls
to use, what "done" looks like. It drives the app through Windows UI Automation
(pywinauto, backend "uia") - real controls by name / automation id, no screen reading.
Image matching (pyautogui + opencv) is only the fallback for controls UIA cannot see.

Example flow for one job (replace with the real one):
    1. start or connect to the app, bring its window to the front
    2. new document (Ctrl+N)
    3. put the job's text into the editor
    4. dry run? -> screenshot of the window, stop
    5. Save As -> output/<id>.txt through the standard file dialog, verify the file exists

Learn controls with:  python <desktop-bot>/scripts/ui_tree.py --title "<window title>" --depth 6
Every control below has 2-3 lookups (auto_id > name+type > class). Keep them in sync
with the Selectors table in AUTOMATION.md.
"""
from __future__ import annotations

import datetime as dt
import re
import subprocess
import sys
import time
from pathlib import Path

from kenso_kit import ConfigError, HumanNeeded, SkipJob  # noqa: F401
from kenso_kit.log import safe_name
from kenso_kit.pace import wait_until

NEEDS_BROWSER = False
NEEDS_FFMPEG = False
REQUIRES: list[str] = ["pywinauto", "pyperclip"]   # + "pyautogui", "cv2" when image fallback is used

# --- controls: each entry = list of child_window() lookups, tried in order -----------------
CTRL: dict[str, list[dict]] = {
    "editor":    [{"control_type": "Document"}, {"control_type": "Edit"},
                  {"class_name": "RichEditD2DPT"}],
    "save_name": [{"auto_id": "1001", "control_type": "Edit"},              # File name box (common dialog)
                  {"title_re": "(?i)^(file name|nazwa pliku).*", "control_type": "Edit"}],
    "save_ok":   [{"auto_id": "1", "control_type": "Button"},
                  {"title_re": "(?i)^(save|zapisz)$", "control_type": "Button"}],
}
# Image fallbacks: PNG crops of buttons saved in assets/ (see desktop-bot SKILL.md, "Image fallback")
IMAGES: dict[str, str] = {
    # "export": "assets/export_button.png",
}


# ------------------------------------------------------------------------------ hooks
def setup(ctx) -> None:
    if sys.platform != "win32":
        raise ConfigError("this engine drives a Windows app (pywinauto). On mac see desktop-bot SKILL.md, section macOS")
    app_cfg = ctx.cfg.get("app") or {}
    if not (app_cfg.get("title_re") or app_cfg.get("process")):
        raise ConfigError("set app.title_re (window title regex) or app.process in config.yaml")
    ctx.app = DesktopApp(app_cfg, ctx)
    ctx.app.start_or_connect()


def doctor(cfg):
    a = cfg.get("app") or {}
    yield sys.platform == "win32", f"Windows ({sys.platform})", "desktop engines need Windows"
    yield bool(a.get("title_re") or a.get("process")), f"app: {a.get('title_re') or a.get('process') or 'missing'}", \
        "set app.title_re in config.yaml"
    if a.get("path") and not re.search(r"[\\/]", str(a["path"])):
        import shutil
        yield bool(shutil.which(a["path"])), f"program {a['path']}", "set app.path to the full .exe path"
    elif a.get("path"):
        yield Path(a["path"]).exists(), f"program {a['path']}", "fix app.path (right-click the shortcut > Open file location)"


def process(job, ctx) -> dict | None:
    app: DesktopApp = ctx.app
    log = ctx.log.info
    try:
        app.focus()
        # 2. new document ---------------------------------------------------------------
        log(f"  [{job.id}] new document")
        app.press("^n")
        # 3. text into the editor ----------------------------------------------------------
        text = str(job.get("text") or "")
        app.set_text(CTRL["editor"], text)
        if app.read_text(CTRL["editor"]).strip() != text.strip():
            raise RuntimeError("editor text does not match what was typed")
        # 4. dry run --------------------------------------------------------------------------
        if ctx.dry_run:
            shot = app.screenshot(f"{job.id}_ready")
            log(f"  dry run: NOT saved - check {shot.name}")
            return None
        # 5. save as through the file dialog -------------------------------------------------------
        out = (ctx.out / f"{safe_name(job.id)}.txt").resolve()
        app.press("^+s")
        app.save_dialog(out)
        if not wait_until(lambda: out.exists(), timeout=15, interval=0.5):
            raise RuntimeError(f"file was not written: {out}")
        return {"file": str(out), "saved_at": dt.datetime.now().isoformat(timespec="seconds")}
    except (SkipJob, HumanNeeded):
        raise
    except Exception:
        app.failure_shot(job.id)          # logs/fail_<job>_<time>_window.png next to main.py's .txt
        raise


def teardown(ctx) -> None:
    app = getattr(ctx, "app", None)
    if app and (ctx.cfg.get("app") or {}).get("close_after_run"):
        app.close()


# =================================================================== desktop helpers
class DesktopApp:
    """Small wrapper around pywinauto (UIA) with fallbacks, waits and human pace.

    Lookups are dicts for pywinauto's child_window(): auto_id, title, title_re,
    control_type, class_name, found_index. Pass a LIST of them: first one that exists wins.
    """

    def __init__(self, cfg: dict, ctx):
        self.cfg = cfg
        self.ctx = ctx
        self.log = ctx.log
        self.pace = ctx.pace
        self.win = None

    # ------------------------------------------------------------ app + window
    def _desktop(self):
        from pywinauto import Desktop
        return Desktop(backend="uia")

    def _spec(self, wrapper):
        """Turn a found window (wrapper) into a WindowSpecification (has child_window, wait, ...)."""
        h = getattr(wrapper, "handle", None)
        return self._desktop().window(handle=h) if h else wrapper

    def _find_window(self):
        kw = {}
        if self.cfg.get("title_re"):
            kw["title_re"] = self.cfg["title_re"]
        if self.cfg.get("class_name"):
            kw["class_name"] = self.cfg["class_name"]
        wins = self._desktop().windows(visible_only=True, **kw)
        if self.cfg.get("process"):        # e.g. "CapCut.exe" (UWP apps: use title_re, their frame is ApplicationFrameHost.exe)
            want = str(self.cfg["process"]).lower()
            wins = [w for w in wins if _proc_name(w.process_id()).lower() == want]
        return self._spec(wins[0]) if wins else None

    def start_or_connect(self):
        """Connect to the running app; start it (app.path) if it is not running."""
        self.win = self._find_window()
        if self.win is None:
            path = self.cfg.get("path")
            if not path:
                raise HumanNeeded("open the app (app.path is not set, so the engine cannot start it)")
            self.log.info(f"  starting {path}")
            if Path(str(path)).exists():
                subprocess.Popen([str(path)])
            else:                               # a command on PATH or a URI, e.g. "notepad.exe", "start ms-calculator:"
                subprocess.Popen(str(path), shell=True)
            timeout = float(self.cfg.get("start_timeout_s", 30))
            if not wait_until(lambda: self._find_window() is not None, timeout=timeout, interval=1):
                raise RuntimeError(f"app window did not appear within {timeout:g}s ({self.cfg.get('title_re')})")
            self.win = self._find_window()
        self.win.wait("visible ready", timeout=20)
        if self.cfg.get("ready_check"):
            self.wait_for(self.cfg["ready_check"], timeout=float(self.cfg.get("start_timeout_s", 30)) * 1000)
        return self.win

    def focus(self) -> None:
        """Restore + bring to front. Typing goes to the focused window - always call first."""
        try:
            if not self.win.exists(timeout=1):
                self.start_or_connect()
        except Exception:
            self.start_or_connect()
        try:
            if self.win.get_show_state() == 2:      # minimized
                self.win.restore()
        except Exception:
            pass
        self.win.set_focus()
        self._pause()

    def close(self) -> None:
        try:
            self.win.close()
        except Exception:
            pass

    # ------------------------------------------------------------ finding
    def find(self, lookups, timeout: float = 15_000, parent=None):
        """First control (from the fallback list) that exists and is visible."""
        root = parent or self.win
        specs = [lookups] if isinstance(lookups, dict) else list(lookups)
        found = {}

        def probe():
            for spec in specs:
                try:
                    if hasattr(root, "child_window"):
                        c = root.child_window(**spec)
                        if c.exists(timeout=0) and c.is_visible():
                            found["c"] = c.wrapper_object()
                            return True
                    else:                        # a wrapper (e.g. dialog without handle)
                        crit = {k: v for k, v in spec.items() if k != "found_index"}
                        hits = [c for c in root.descendants(**crit) if c.is_visible()]
                        if len(hits) > spec.get("found_index", 0):
                            found["c"] = hits[spec.get("found_index", 0)]
                            return True
                except Exception:
                    continue
            return False

        if not wait_until(probe, timeout=timeout / 1000, interval=0.3):
            raise TimeoutError(f"control not found within {timeout / 1000:.0f}s: {specs}")
        return found["c"]

    def exists(self, lookups, timeout: float = 1_500) -> bool:
        try:
            self.find(lookups, timeout=timeout)
            return True
        except TimeoutError:
            return False

    def wait_for(self, lookups, timeout: float = 60_000):
        return self.find(lookups, timeout=timeout)

    def wait_gone(self, lookups, timeout: float = 120_000) -> None:
        if not wait_until(lambda: not self.exists(lookups, timeout=300), timeout=timeout / 1000, interval=0.5):
            raise TimeoutError(f"still visible after {timeout / 1000:.0f}s: {lookups}")

    def wait_enabled(self, lookups, timeout: float = 60_000):
        c = self.find(lookups, timeout=timeout)
        if not wait_until(lambda: c.is_enabled(), timeout=timeout / 1000, interval=0.5):
            raise TimeoutError(f"still disabled: {lookups}")
        return c

    # ------------------------------------------------------------ actions
    def _pause(self) -> None:
        if self.pace is not None:
            self.pace.action()

    def click(self, lookups, timeout: float = 15_000, invoke: bool = False) -> None:
        """invoke=True uses the UIA Invoke pattern (no mouse, works when covered);
        default is a real mouse click (most compatible)."""
        c = self.find(lookups, timeout=timeout)
        if invoke:
            try:
                c.invoke()
                self._pause()
                return
            except Exception:
                pass
        c.click_input()
        self._pause()

    def set_text(self, lookups, text: str, *, human: bool = False) -> None:
        """Fastest reliable way first: UIA Value pattern; then clipboard paste; then typing."""
        c = self.find(lookups)
        if not human:
            try:
                c.set_edit_text(text)
                self._pause()
                if self.read_text(lookups).strip() == text.strip():
                    return
            except Exception:
                pass
            try:
                c.click_input()
                self.press("^a")
                self.paste(text)
                return
            except Exception:
                pass
        c.click_input()
        self.press("^a")
        self.type_text(text)

    def type_text(self, text: str) -> None:
        """Type like a person into the focused control (special chars escaped)."""
        from pywinauto.keyboard import send_keys
        esc = re.sub(r"([+^%~(){}\[\]])", r"{\1}", text).replace("\n", "{ENTER}")
        lo, hi = (self.pace.typing_delay_ms if self.pace else (40, 120))
        send_keys(esc, with_spaces=True, with_newlines=True, pause=((lo + hi) / 2) / 1000)
        self._pause()

    def press(self, keys: str) -> None:
        """pywinauto key syntax: ^=Ctrl +=Shift %=Alt, {ENTER} {TAB} {ESC} {F5}. e.g. '^s', '%{F4}'."""
        from pywinauto.keyboard import send_keys
        send_keys(keys)
        self._pause()

    def paste(self, text: str) -> None:
        set_clipboard(text)
        self.press("^v")

    def read_text(self, lookups) -> str:
        c = self.find(lookups)
        for get in (lambda: c.get_value(), lambda: c.iface_value.CurrentValue,
                    lambda: c.window_text(), lambda: c.legacy_properties().get("Value", "")):
            try:
                v = get()
                if v:
                    return str(v)
            except Exception:
                continue
        try:   # Document controls (TextPattern)
            return c.iface_text.DocumentRange.GetText(-1)
        except Exception:
            return ""

    # ------------------------------------------------------------ dialogs
    def dialog(self, title_re: str = ".*", timeout: float = 15_000):
        """A modal dialog of this app (Save As, Open, confirm boxes)."""
        found = {}

        def probe():
            for d in self.win.children(control_type="Window"):
                if re.search(title_re, d.window_text() or "", re.I):
                    found["d"] = self._spec(d)
                    return True
            for d in self._desktop().windows(visible_only=True):
                try:
                    if d.process_id() == self.win.process_id() and d.handle != self.win.handle \
                            and re.search(title_re, d.window_text() or "", re.I):
                        found["d"] = self._spec(d)
                        return True
                except Exception:
                    continue
            return False

        if not wait_until(probe, timeout=timeout / 1000, interval=0.3):
            raise TimeoutError(f"dialog '{title_re}' did not appear")
        return found["d"]

    def save_dialog(self, path: Path, title_re: str = "(?i)save|zapisz|speichern|guardar|enregistrer") -> None:
        """Fill the standard Windows Save As dialog with a full path, confirm, accept overwrite."""
        dlg = self.dialog(title_re)
        box = self.find(CTRL["save_name"], parent=dlg)
        box.set_edit_text(str(path))
        self._pause()
        try:
            self.find(CTRL["save_ok"], parent=dlg, timeout=3_000).click_input()
        except TimeoutError:
            self.press("{ENTER}")
        # "already exists - replace?" confirmation
        try:
            confirm = self.dialog("(?i)confirm|replace|exists|potwierd|zast", timeout=2_000)
            self.find([{"title_re": "(?i)^(yes|tak|ja|s[ií]|oui)$", "control_type": "Button"},
                       {"auto_id": "CommandButton_6"}], parent=confirm, timeout=2_000).click_input()
        except TimeoutError:
            pass

    def open_dialog(self, path: Path, title_re: str = "(?i)open|otw|öffnen|abrir|ouvrir") -> None:
        dlg = self.dialog(title_re)
        box = self.find(CTRL["save_name"], parent=dlg)
        box.set_edit_text(str(Path(path).resolve()))
        self.press("{ENTER}")

    # ------------------------------------------------------------ image fallback
    def click_image(self, name: str, confidence: float = 0.85, timeout: float = 15) -> None:
        """Click a button found by its picture (assets/*.png) inside this window.
        Only for controls UIA cannot see (custom-drawn / game-engine / canvas UIs)."""
        import pyautogui
        png = self.ctx.root / IMAGES[name]
        r = self.win.rectangle()
        region = (r.left, r.top, r.width(), r.height())
        found = {}

        def probe():
            try:
                pt = pyautogui.locateCenterOnScreen(str(png), region=region, confidence=confidence, grayscale=True)
            except Exception:       # ImageNotFoundException in newer pyautogui
                pt = None
            if pt:
                found["pt"] = pt
            return bool(pt)

        self.focus()
        if not wait_until(probe, timeout=timeout, interval=0.5):
            raise TimeoutError(f"image {png.name} not found on screen (confidence {confidence})")
        pyautogui.click(found["pt"].x, found["pt"].y)
        self._pause()

    # ------------------------------------------------------------ evidence
    def screenshot(self, name: str) -> Path:
        logs = self.ctx.root / "logs"
        logs.mkdir(exist_ok=True)
        path = logs / f"{safe_name(name)}_{time.strftime('%Y%m%d_%H%M%S')}.png"
        self.win.capture_as_image().save(path)
        return path

    def failure_shot(self, job_id: str) -> None:
        try:
            p = self.screenshot(f"fail_{job_id}")
            self.log.info(f"  window screenshot: {p.name}")
        except Exception:
            pass


def _proc_name(pid: int) -> str:
    try:
        out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"], capture_output=True,
                             text=True, timeout=5).stdout.strip()
        return out.split(",")[0].strip('"') if "," in out else ""
    except Exception:
        return ""


def set_clipboard(text: str) -> None:
    try:
        import pyperclip
        pyperclip.copy(text)
        return
    except Exception:
        pass
    subprocess.run(["powershell", "-NoProfile", "-Command", "Set-Clipboard -Value $input"], input=text,
                   text=True, encoding="utf-8", check=True)


def get_clipboard() -> str:
    try:
        import pyperclip
        return pyperclip.paste()
    except Exception:
        return subprocess.run(["powershell", "-NoProfile", "-Command", "Get-Clipboard -Raw"], capture_output=True,
                              text=True, encoding="utf-8").stdout
