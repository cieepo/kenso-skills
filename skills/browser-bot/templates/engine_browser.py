"""__ENGINE_NAME__ - browser flow engine (from the browser-bot skill template).

main.py does everything around this file: queue, state, retries, limits, pace, login,
CAPTCHA/verification pauses, failure screenshots, notifications, dry-run flag.
This file only knows the SITE: where to go, what to click, what "done" looks like.

Flow for one job (one row of jobs.csv / one file in inbox/):
    1. open the start page (config: site.start_url)
    2. open the form if it is behind a button (optional step)
    3. fill text fields (input, textarea, rich editors)
    4. attach a file (hidden <input type=file>) and wait until the site has processed it
    5. dry run? -> screenshot of the filled form, stop
    6. approval? -> YES/NO on the phone before the final click
    7. click the final button, wait for the success signal, remember the result URL

Selectors: every step has 2-3 fallbacks (test id > role+name > text > stable css).
Keep this table and the Selectors table in AUTOMATION.md in sync (with verified date).
Learn them with:  python <browser-bot>/scripts/site_map.py <url> --profile state/browser-profile --scope form
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path

from kenso_kit import ConfigError, HumanNeeded, SkipJob  # noqa: F401
from kenso_kit.notify import ask_approval
from kenso_kit.pace import wait_until

NEEDS_BROWSER = True
NEEDS_FFMPEG = False
REQUIRES: list[str] = []

# --- login ---------------------------------------------------------------------------
# A page that needs the login, and 2-3 selectors that ONLY exist when logged in
# (avatar, profile menu, "New post" button). main.py checks them before every run and
# asks the user to log in by hand in the window when they are missing.
LOGIN_URL: str | None = None          # e.g. "https://studio.example.com/"
LOGGED_IN: list[str] = []             # e.g. ['[data-e2e="profile-icon"]', 'role=button[name="Account"]']

# --- selectors (primary first, then fallbacks) -------------------------------------------
SEL: dict[str, list[str]] = {
    # optional: button that opens the form (empty list = form is already on the page)
    "open_form":   [],
    "title":       ['input[name="title"]', 'role=textbox[name="Title"]', '#title'],
    "caption":     ['[data-testid="caption-editor"]', 'div[contenteditable="true"][role="textbox"]',
                    'textarea[name="caption"]'],
    "visibility":  ['select[name="visibility"]', 'role=combobox[name="Who can see this"]'],
    "file_input":  ['input[type="file"][accept*="video"]', 'input[type="file"]'],
    "file_button": ['[data-e2e="select-file"]', 'role=button[name="Select file"]', 'button:has-text("Select file")'],
    "upload_done": ['text=/upload complete|uploaded|100%/i', '[data-e2e="upload-success"]'],
    "busy":        ['text=/uploading|processing/i', 'role=progressbar'],
    "submit":      ['[data-e2e="post-button"]', 'role=button[name="Post"s]', 'button:has-text("Post")'],
    "success":     ['text=/your post is live|posted|published/i', '[data-e2e="post-success"]'],
    "result_link": ['#result-link', 'a:has-text("View post")'],
    # optional pop-ups that sometimes cover the page ("What's new", "Got it")
    "dismiss":     ['role=button[name="Got it"]', 'role=button[name="Close"]', '[aria-label="Close"]'],
}


# ------------------------------------------------------------------------------ hooks
def setup(ctx) -> None:
    site = ctx.cfg.get("site") or {}
    if not site.get("start_url"):
        raise ConfigError("set site.start_url in config.yaml (the page where one job starts)")
    ctx.site = site


def doctor(cfg):
    """Extra checks for `main.py doctor`: yields (ok, text, fix)."""
    url = (cfg.get("site") or {}).get("start_url")
    yield bool(url), f"site.start_url: {url or 'missing'}", "set site.start_url in config.yaml"


def process(job, ctx) -> dict | None:
    b = ctx.browser
    site = ctx.site
    log = ctx.log.info

    # 1. start page ---------------------------------------------------------------------
    log(f"  [{job.id}] open {site['start_url']}")
    b.goto(site["start_url"])
    dismiss_popups(b)

    # 2. open the form (optional) -----------------------------------------------------------
    if SEL["open_form"]:
        b.click(SEL["open_form"])
        b.wait_for(SEL["title"] + SEL["caption"], timeout=30_000)

    # 3. text fields ------------------------------------------------------------------------
    if job.get("title"):
        log("  fill title")
        b.fill(SEL["title"], str(job["title"]))
    caption = caption_for(job, ctx)
    if caption:
        log("  fill caption")
        b.fill(SEL["caption"], caption)          # works for textarea AND contenteditable editors
    if job.get("visibility"):
        set_select(b, SEL["visibility"], str(job["visibility"]))

    # 4. file upload + wait until the site has processed it ------------------------------------
    file = job_file(job, ctx)
    if file:
        log(f"  upload {file.name}")
        b.upload(file, input_selectors=SEL["file_input"], click_selectors=SEL["file_button"])
        b.wait_for(SEL["upload_done"], timeout=site.get("upload_timeout_s", 600) * 1000)
    wait_enabled(b, SEL["submit"], timeout=site.get("upload_timeout_s", 600) * 1000)

    # 5. dry run: stop before the final action ---------------------------------------------
    if ctx.dry_run:
        shot = b.screenshot(f"{job.id}_ready")
        log(f"  dry run: form filled, NOT submitted - check {shot.name}")
        return None

    # 6. optional approval on the phone (require_approval: true in config.yaml) ----------------
    if ctx.cfg.get("require_approval"):
        if not ask_approval(f"{ctx.cfg.get_path('engine.name')}: submit {job.id}?", image=b.screenshot(f"{job.id}_approve")):
            raise SkipJob("not approved")

    # 7. final click + verify -----------------------------------------------------------------
    log("  submit")
    b.click(SEL["submit"])
    b.wait_for(SEL["success"], timeout=site.get("success_timeout_s", 120) * 1000)
    result = {"submitted_at": dt.datetime.now().isoformat(timespec="seconds")}
    if b.exists(SEL["result_link"], timeout=3_000):
        href = b.find(SEL["result_link"]).get_attribute("href") or ""
        result["url"] = absolute(b.page.url, href)
    log(f"  done {result.get('url', '')}")
    return result


def teardown(ctx) -> None:
    pass


# ------------------------------------------------------------------------ job helpers
def caption_for(job, ctx) -> str:
    """Caption from the CSV column, or from an inbox sidecar <name>.txt, plus fixed tags."""
    text = job.get("caption") or ""
    if not text and job.get("path"):
        side = Path(job["path"]).with_suffix(".txt")
        if side.exists():
            text = side.read_text(encoding="utf-8").strip()
    tags = (ctx.site.get("always_add") or "").strip()
    return f"{text}\n\n{tags}".strip() if tags else text


def job_file(job, ctx) -> Path | None:
    """File for this job: inbox jobs have 'path'; CSV jobs may have a 'file' column."""
    raw = job.get("path") or job.get("file")
    if not raw:
        return None
    p = Path(raw)
    if not p.is_absolute():
        p = ctx.root / p
    if not p.exists():
        raise SkipJob(f"file not found: {p}")
    return p


# --------------------------------------------------------------------- browser helpers
def wait_enabled(b, selectors, timeout: float = 60_000) -> None:
    """Wait until a button is visible AND enabled (uploads/processing finished)."""
    loc = b.wait_for(selectors, timeout=timeout)
    if not wait_until(lambda: loc.is_enabled(), timeout=timeout / 1000, interval=1):
        raise TimeoutError(f"still disabled after {timeout / 1000:.0f}s: {selectors}")


def set_select(b, selectors, label: str) -> None:
    """Native <select> or a custom dropdown (combobox + options)."""
    loc = b.find(selectors)
    if loc.evaluate("e => e.tagName") == "SELECT":
        loc.select_option(label=label)
        b._pause()
        return
    loc.click()
    b.click([f'role=option[name="{label}"]', f'li:has-text("{label}")', f'text="{label}"'])


def dismiss_popups(b) -> None:
    """Close optional overlays (tours, 'what's new'). Never used for CAPTCHAs."""
    if SEL.get("dismiss") and b.exists(SEL["dismiss"], timeout=1_200):
        try:
            b.click(SEL["dismiss"], timeout=3_000)
        except Exception:
            pass


def in_frame(b, frame_selector: str, selectors, timeout: float = 15_000):
    """First visible element inside an iframe, with fallbacks. Usage:
    in_frame(b, 'iframe[title="Editor"]', ['role=button[name="Save"]', 'text=Save']).click()"""
    frame = b.page.frame_locator(frame_selector)
    sels = [selectors] if isinstance(selectors, str) else list(selectors)
    found = {}

    def any_visible():
        for s in sels:
            loc = frame.locator(s).first
            try:
                if loc.is_visible():
                    found["loc"] = loc
                    return True
            except Exception:
                continue
        return False

    if not wait_until(any_visible, timeout=timeout / 1000, interval=0.25):
        raise TimeoutError(f"none visible in {frame_selector}: {sels}")
    return found["loc"]


def click_new_tab(b, selectors):
    """Click something that opens a new tab; kit actions then target that tab.
    Switch back with: b.use_page(b.context.pages[0])"""
    with b.context.expect_page() as new:
        b.click(selectors)
    tab = new.value
    tab.wait_for_load_state("domcontentloaded")
    b.use_page(tab)
    return tab


def save_from_url(b, url: str, dest: Path) -> Path:
    """Download a file (e.g. a generated image src) with the browser's logged-in cookies."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    resp = b.page.request.get(absolute(b.page.url, url))
    if not resp.ok:
        raise RuntimeError(f"download failed {resp.status}: {url}")
    dest.write_bytes(resp.body())
    return dest


def absolute(base: str, href: str) -> str:
    from urllib.parse import urljoin
    return urljoin(base, href) if href else ""
