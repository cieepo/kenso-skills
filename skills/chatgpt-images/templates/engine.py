"""chatgpt-images engine - generates images in the ChatGPT web app from jobs.csv. No OpenAI API.

It works like a person: opens a chat (new, a ChatGPT Project, or a shared chat per
`group`), attaches reference images, pastes the prompt, waits for the picture, downloads
the full-resolution file, checks it with code, asks for a narrow fix in the SAME chat
when needed, and saves it cover-fitted to the exact size:
    output/<id>_<lang>_<NN>_<WxH>.png        (raw downloads stay in work/<id>/)

jobs.csv columns (id + prompt required):
    prompt     what to draw (see references/prompting.md)
    refs       reference images, separated by |  (product photos)
    size       1080x1920 | 9:16 | 4:5 | 1:1 | 16:9      (default from config)
    lang       used in file names only (default en)
    variants   how many images for this row (default 1)
    group      rows with the same group share one chat (consistent carousel style)
    chat       URL of an existing chat or a ChatGPT Project to use for this row
    fix        after a look: "make the lamp warmer" -> run --only <id> redoes the last image
Selectors are marked "verify on first run" - re-learn them with
skills/browser-bot/scripts/site_map.py (see references/selectors.md).
"""
from __future__ import annotations

import base64
import datetime as dt
import hashlib
import json
import re
import time
from pathlib import Path

from kenso_kit import GiveUp, HumanNeeded, SkipJob, media  # noqa: F401

def _cfg_value(path: str, default):
    try:  # main.py chdirs into the engine folder before importing this module
        from kenso_kit.config import load_config
        return load_config().get_path(path, default)
    except Exception:
        return default


# mode "app" = the ChatGPT DESKTOP app on Windows (free, your ChatGPT plan, no website check).
# mode "web" = the ChatGPT website in the engine's browser (free; chatgpt.com may show a
#              "verify you are human" loop to script-controlled windows).
# mode "api" = the official OpenAI Images API (OPENAI_API_KEY in .env, paid per image).
MODE = str(_cfg_value("chatgpt.mode", "app")).lower()
NEEDS_BROWSER = MODE == "web"
NEEDS_FFMPEG = False
REQUIRES = ["PIL"] + (["playwright"] if NEEDS_BROWSER else []) + (["pywinauto", "pyperclip"] if MODE == "app" else [])

LOGIN_URL = _cfg_value("chatgpt.url", "https://chatgpt.com/") if NEEDS_BROWSER else None
# Proof of being logged in (guests also see a prompt box, so use account UI). Verify on first run.
LOGGED_IN = ['[data-testid="accounts-profile-button"]', 'button[aria-label*="profile" i]',
             'nav a[href^="/c/"]', '[data-testid="profile-button"]']

# Every selector: 2-4 fallbacks, best first. VERIFY ON FIRST RUN (ChatGPT changes its UI often).
SEL = {
    # UI language independent selectors first (ChatGPT labels are translated: "Send" = "Wyślij"...)
    "prompt": ['#prompt-textarea', 'textarea[name="prompt"]', 'div.ProseMirror[contenteditable="true"]',
               'form textarea', 'form div[contenteditable="true"]'],
    "file_input": ['input[type="file"][accept*="image"]', 'input[type="file"][multiple]', 'input[type="file"]'],
    "attach_btn": ['[data-testid="composer-plus-btn"]', 'button[aria-label*="Add photos" i]',
                   'button[aria-label*="Attach" i]'],
    "upload_busy": ['[role="progressbar"]', '[data-testid*="upload-progress" i]', 'svg circle[class*="progress" i]'],
    "send": ['[data-testid="send-button"]', '#composer-submit-button', 'form button[type="submit"]',
             'button[aria-label*="Send" i]', 'button[aria-label*="Wyślij" i]'],
    "stop": ['[data-testid="stop-button"]', 'button[aria-label*="Stop" i]', 'button[aria-label*="Zatrzymaj" i]'],
    "image": ['[data-message-author-role="assistant"] img[alt*="Generated" i]', 'img[alt^="Generated image" i]',
              '[data-message-author-role="assistant"] img[src*="oaiusercontent" i]',
              'article img[alt*="Generated" i]'],
    "download": ['[data-testid="download-button"]', 'button[aria-label*="Download" i]',
                 'button[aria-label*="Pobierz" i]', 'role=button[name=/download|pobierz/i]'],
    "assistant_last": ['[data-message-author-role="assistant"] >> nth=-1', 'article >> nth=-1'],
}
LIMIT_RE = re.compile(r"(you'?ve|you have) (hit|reached) (the|your)[\w\s]{0,20} limit|image generation[\w\s]{0,12}limit|"
                      r"rate limit|reached (our|the) limit|too many (image )?requests|limit resets|"
                      r"osiągn\w* (limit|limitu)|limit (generowania|obrazów)|zbyt wiele (próśb|żądań)", re.I)
REFUSAL_RE = re.compile(r"(violate|violates|against) our (content )?polic|I can'?t (help|create|generate|make) "
                        r"(that|this|images? of)|I'?m (unable|not able) to (create|generate)|"
                        r"narusza\w* (nasz\w* )?zasad|nie mogę (utworzyć|wygenerować|stworzyć|pomóc)", re.I)
RETRY_AT_RE = re.compile(r"(?:after|at)\s+(\d{1,2}:\d{2}\s*(?:AM|PM)?)", re.I)
RETRY_IN_RE = re.compile(r"in\s+(?:(\d+)\s*hours?)?\s*(?:and\s*)?(?:(\d+)\s*minutes?)?", re.I)

ASPECTS = {"9:16": (1080, 1920), "portrait": (1080, 1920), "4:5": (1080, 1350), "1:1": (1080, 1080),
           "square": (1080, 1080), "16:9": (1920, 1080), "landscape": (1920, 1080), "2:3": (1024, 1536)}
ASPECT_WORDS = {"portrait": "tall vertical 9:16 portrait format", "square": "square 1:1 format",
                "landscape": "wide horizontal 16:9 landscape format"}

FIX_TEMPLATE = ("Same picture, change only this: {fix}. Keep the scene, the product, the wording, the font "
                "and the {fmt} size exactly the same.")


# --------------------------------------------------------------------------- helpers
def _c(ctx) -> dict:
    return ctx.cfg.get("chatgpt") or {}


def target_size(job, c) -> tuple[int, int]:
    s = str(job.get("size", c.get("size", "9:16"))).lower().strip()
    if "x" in s:
        w, h = s.split("x")
        return int(w), int(h)
    if s not in ASPECTS:
        raise ValueError(f"unknown size {s!r} (use 1080x1920, 9:16, 4:5, 1:1, 16:9)")
    return ASPECTS[s]


def orientation(wh) -> str:
    w, h = wh
    return "portrait" if h > w * 1.05 else "landscape" if w > h * 1.05 else "square"


def build_prompt(job, ctx, wh) -> str:
    c = _c(ctx)
    parts = [c.get("prefix", "").strip(), job["prompt"].strip()]
    if c.get("add_format_hint", True):
        parts.append(f"Make it a {ASPECT_WORDS[orientation(wh)]} image.")
    if c.get("no_text", True) and not re.search(r"\btext\b|\bwords?\b|\bheadline\b|\blabel", job["prompt"], re.I):
        parts.append("No text, letters, logos or watermarks in the image.")
    return " ".join(p if p[-1] in ".!?" else p + "." for p in parts if p)


def image_problems(path: Path, wh, c) -> list[str]:
    """Deterministic QA on the raw download: readable, big enough, right orientation, not blank."""
    probs = media.check_image(path, min_size=tuple(c.get("min_raw", [900, 900])))
    if probs:
        return probs
    from PIL import Image, ImageStat
    with Image.open(path) as im:
        w, h = im.size
        detail = sum(ImageStat.Stat(im.convert("L").resize((64, 64))).stddev)
    want = orientation(wh)
    got = orientation((w, h))
    if want != got:
        probs.append(f"orientation:{got} instead of {want}")
    if detail < float(c.get("min_detail", 6)):
        probs.append("blank:image is almost empty")
    return probs


def fix_text_for(problems: list[str], wh) -> str | None:
    for p in problems:
        if p.startswith("orientation:"):
            return f"make it a {ASPECT_WORDS[orientation(wh)]} image, recompose the scene to fit"
    return None  # blank / unreadable: regenerate instead of fixing


def _state_file(ctx, name: str) -> Path:
    return ctx.root / "state" / name


def _load_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def _save_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
    tmp.replace(path)


# --------------------------------------------------------------------------- rate limit
def _limit_until(text: str, cooldown_h: float) -> dt.datetime:
    now = dt.datetime.now()
    m = RETRY_AT_RE.search(text)
    if m:
        for fmt in ("%I:%M %p", "%I:%M%p", "%H:%M"):
            try:
                t = dt.datetime.strptime(m.group(1).strip().upper(), fmt).time()
                cand = dt.datetime.combine(now.date(), t)
                return cand if cand > now else cand + dt.timedelta(days=1)
            except ValueError:
                continue
    m = RETRY_IN_RE.search(text)
    if m and (m.group(1) or m.group(2)):
        return now + dt.timedelta(hours=int(m.group(1) or 0), minutes=int(m.group(2) or 0) + 2)
    return now + dt.timedelta(hours=cooldown_h)


def hit_limit(ctx, text: str):
    until = _limit_until(text, float(_c(ctx).get("limit_cooldown_hours", 3)))
    _save_json(_state_file(ctx, "limit.json"), {"until": until.isoformat(timespec="minutes"), "message": text[:300]})
    raise HumanNeeded(f"ChatGPT image limit reached - nothing is lost. Run again after "
                      f"{until:%Y-%m-%d %H:%M} (autopilot does it by itself).")


def setup(ctx) -> None:
    lim = _load_json(_state_file(ctx, "limit.json"), {})
    if lim.get("until"):
        until = dt.datetime.fromisoformat(lim["until"])
        if until > dt.datetime.now():
            ctx.log.info(f"ChatGPT limit active until {until:%H:%M} - stopping quietly, run again later")
            raise SystemExit(0)  # quiet stop: no ping, jobs stay pending
        _state_file(ctx, "limit.json").unlink(missing_ok=True)


# --------------------------------------------------------------------------- chat handling
def open_chat(job, ctx) -> None:
    """Group -> stored chat; chat/project column; config chat_url; else a fresh chat."""
    b, c = ctx.browser, _c(ctx)
    chats = _load_json(_state_file(ctx, "chats.json"), {})
    group = job.get("group")
    url = job.get("chat") or (chats.get(group) if group else None) or c.get("chat_url") or LOGIN_URL
    b.goto(url)
    b.wait_for(SEL["prompt"], timeout=30_000)


def remember_chat(job, ctx) -> str:
    url = ctx.browser.page.url
    if job.get("group"):
        chats = _load_json(_state_file(ctx, "chats.json"), {})
        if chats.get(job["group"]) != url:
            chats[job["group"]] = url
            _save_json(_state_file(ctx, "chats.json"), chats)
    return url


def count_images(b) -> int:
    for sel in SEL["image"]:
        try:
            n = b.page.locator(sel).count()
            if n:
                return n
        except Exception:
            continue
    return 0


def send_prompt(job, ctx, text: str, refs: list[str] | None = None) -> int:
    """Attach refs, put the text in, send. Returns how many images were on the page before."""
    b, c = ctx.browser, _c(ctx)
    before = count_images(b)
    if refs:
        b.upload(refs, input_selectors=SEL["file_input"], click_selectors=SEL["attach_btn"])
        time.sleep(1.5)
        try:
            b.wait_gone(SEL["upload_busy"], timeout=90_000)
        except TimeoutError:
            ctx.log.warning("  upload still busy after 90 s - sending anyway")
    b.fill(SEL["prompt"], text, human=c.get("typing", "paste") == "human")
    ctx.pace.action()
    try:
        b.click(SEL["send"], timeout=20_000)
    except TimeoutError:
        b.press("Enter")
    return before


def page_text_tail(b, chars: int = 1500) -> str:
    for sel in SEL["assistant_last"]:
        try:
            loc = b.page.locator(sel)
            if loc.count():
                return loc.inner_text(timeout=2_000)[-chars:]
        except Exception:
            continue
    return ""


def wait_for_image(job, ctx, before: int):
    """Wait until generation finished: stop button gone + a new image fully loaded and stable."""
    b, c = ctx.browser, _c(ctx)
    timeout = float(c.get("generation_timeout_s", 420))
    start = time.monotonic()
    last_src, stable_since = None, None
    while time.monotonic() - start < timeout:
        b.check_blockers()
        tail = page_text_tail(b)
        if LIMIT_RE.search(tail):
            hit_limit(ctx, tail)
        busy = any(b._visible(s) for s in SEL["stop"])
        if not busy and REFUSAL_RE.search(tail) and count_images(b) <= before:
            raise GiveUp(f"ChatGPT refused this prompt: {tail.strip()[:200]} - rewrite the prompt")
        n = count_images(b)
        if n > before and not busy:
            img = _last_image(b)
            src = img.get_attribute("src") if img else None
            done = img is not None and img.evaluate("e => e.complete && e.naturalWidth > 0")
            if done and src == last_src:
                if stable_since and time.monotonic() - stable_since >= float(c.get("stable_s", 3)):
                    return img
            else:
                last_src, stable_since = src, time.monotonic()
        time.sleep(1.5)
    raise TimeoutError(f"no finished image after {timeout:.0f}s")


def _last_image(b):
    for sel in SEL["image"]:
        loc = b.page.locator(sel)
        try:
            if loc.count():
                return loc.nth(loc.count() - 1)
        except Exception:
            continue
    return None


def download_image(ctx, img, dest: Path) -> Path:
    """Full-resolution file: the download button first, the image source as fallback."""
    b, c = ctx.browser, _c(ctx)
    dest.parent.mkdir(parents=True, exist_ok=True)
    if c.get("download", "button") == "button":
        try:
            img.hover(timeout=5_000)
            ctx.pace.action()
            # the download button that belongs to THIS image (nearest container with one)
            btn = img.evaluate_handle("""e => { let n = e;
                for (let i = 0; i < 8 && n; i++) { n = n.parentElement; if (!n) break;
                  const b = [...n.querySelectorAll('button, a')].find(x =>
                    /download/i.test((x.getAttribute('aria-label') || '') + ' ' + (x.textContent || '')));
                  if (b) return b; }
                return null; }""").as_element()
            if btn:
                with b.page.expect_download(timeout=60_000) as dl:
                    btn.click()
                dl.value.save_as(str(dest))
            else:
                b.download(SEL["download"], dest, timeout=60_000)
            if dest.exists() and dest.stat().st_size > 5_000:
                return dest
        except Exception as exc:
            ctx.log.info(f"  download button failed ({type(exc).__name__}) - saving image source")
    src = img.get_attribute("src") or ""
    if src.startswith("data:"):
        dest.write_bytes(base64.b64decode(src.split(",", 1)[1]))
    elif src.startswith("blob:"):
        data = img.evaluate("""async e => { const r = await fetch(e.src); const b = await r.blob();
            return await new Promise(res => { const f = new FileReader(); f.onload = () => res(f.result);
            f.readAsDataURL(b); }); }""")
        dest.write_bytes(base64.b64decode(data.split(",", 1)[1]))
    else:
        resp = b.page.request.get(src, timeout=60_000)  # same cookies as the logged-in page
        if not resp.ok:
            raise RuntimeError(f"image download HTTP {resp.status}")
        dest.write_bytes(resp.body())
    return dest


def generate_one(job, ctx, prompt: str, raw: Path, wh, refs=None) -> Path:
    """Send, wait, download, QA, narrow fixes in the same chat (capped)."""
    c = _c(ctx)
    before = send_prompt(job, ctx, prompt, refs)
    img = wait_for_image(job, ctx, before)
    download_image(ctx, img, raw)
    probs = image_problems(raw, wh, c)
    tries = 0
    while probs and tries < int(c.get("max_fixes", 2)):
        tries += 1
        fix = fix_text_for(probs, wh)
        ctx.log.info(f"  QA: {'; '.join(probs)} -> {'fix' if fix else 'regenerate'} ({tries})")
        text = FIX_TEMPLATE.format(fix=fix, fmt=ASPECT_WORDS[orientation(wh)]) if fix else prompt
        before = send_prompt(job, ctx, text)
        img = wait_for_image(job, ctx, before)
        download_image(ctx, img, raw)
        probs = image_problems(raw, wh, c)
    if probs:
        raise ValueError(f"image failed QA after {tries} fix(es): {'; '.join(probs)}")
    return raw


# --------------------------------------------------------------------------- job

# ------------------------------------------------------------------ API mode
API_SIZES = {"portrait": "1024x1536", "landscape": "1536x1024", "square": "1024x1024"}


def api_generate(ctx, prompt: str, raw: Path, wh, refs=None, edit_from: Path | None = None) -> Path:
    """One image through the OpenAI Images API. refs / edit_from -> the edits endpoint."""
    import base64
    import os

    import requests

    key = os.environ.get("OPENAI_API_KEY")
    if not key:
        raise HumanNeeded("chatgpt.mode is 'api' but OPENAI_API_KEY is empty - put your key in .env")
    c = _c(ctx)
    model = c.get("api_model", "gpt-image-1")
    size = API_SIZES[orientation(wh)]
    quality = c.get("api_quality", "medium")
    headers = {"Authorization": f"Bearer {key}"}
    base = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1")
    images = [Path(r) for r in (refs or [])] + ([edit_from] if edit_from else [])
    if images:
        files = [("image[]", (img.name, img.read_bytes(), "image/png")) for img in images]
        r = requests.post(f"{base}/images/edits", headers=headers, files=files, timeout=300,
                          data={"model": model, "prompt": prompt, "size": size, "quality": quality, "n": 1})
    else:
        r = requests.post(f"{base}/images/generations", headers=headers, timeout=300,
                          json={"model": model, "prompt": prompt, "size": size, "quality": quality, "n": 1})
    if r.status_code == 429:
        from kenso_kit import StopRun
        raise StopRun("OpenAI rate limit / quota reached - the engine continues on the next run")
    if r.status_code == 400 and "safety" in r.text.lower():
        raise GiveUp(f"OpenAI refused this prompt (safety system) - rewrite it: {r.text[:200]}")
    if not r.ok:
        raise RuntimeError(f"OpenAI API error {r.status_code}: {r.text[:300]}")
    data = r.json()["data"][0]
    raw.parent.mkdir(parents=True, exist_ok=True)
    if data.get("b64_json"):
        raw.write_bytes(base64.b64decode(data["b64_json"]))
    else:
        raw.write_bytes(requests.get(data["url"], timeout=120).content)
    return raw


def process(job, ctx) -> dict | None:
    c = _c(ctx)
    if not job.get("prompt"):
        raise SkipJob("empty prompt")
    wh = target_size(job, c)
    lang = job.get("lang", c.get("lang", "en"))
    variants = int(job.get("variants", c.get("variants", 1)))
    outs = [ctx.out / media.output_name(job.id, n, lang=lang, size=wh) for n in range(1, variants + 1)]
    work = ctx.root / "work" / job.id
    fix = (job.get("fix") or "").strip()
    fix_key = hashlib.sha1(fix.encode()).hexdigest()[:10] if fix else ""
    fix_pending = bool(fix) and job.result.get("fix_done") != fix_key
    if all(o.exists() for o in outs) and not fix_pending:
        return {**job.result, "files": [str(o) for o in outs]}   # resume after a crash; keep chat_url/fix_done

    refs = [r.strip() for r in str(job.get("refs", "")).split("|") if r.strip()]
    refs = [str(Path(r) if Path(r).is_absolute() else ctx.root / r) for r in refs]
    for r in refs:
        if not Path(r).exists():
            raise FileNotFoundError(f"reference image not found: {r}")

    if MODE == "api":
        return process_api(job, ctx, c, wh, outs, work, refs, fix, fix_key, fix_pending, variants)
    if MODE == "app":
        return process_app(job, ctx, c, wh, outs, work, refs, fix, fix_key, fix_pending, variants)

    if fix_pending and job.result.get("chat_url"):
        ctx.browser.goto(job.result["chat_url"])     # same chat = same picture, narrow change
        ctx.browser.wait_for(SEL["prompt"], timeout=30_000)
        n = int(job.get("fix_part", variants))
        raw = work / f"raw_{n:02d}_fix.png"
        text = FIX_TEMPLATE.format(fix=fix, fmt=ASPECT_WORDS[orientation(wh)])
        if ctx.dry_run:
            ctx.browser.fill(SEL["prompt"], text, human=False)
            ctx.log.info(f"  dry run: fix typed, not sent - {ctx.browser.screenshot(job.id + '_fix').name}")
            return None
        generate_one(job, ctx, text, raw, wh)
        media.fit_cover(raw, outs[n - 1], *wh)
        return dict(job.result, fix_done=fix_key, files=[str(o) for o in outs])

    open_chat(job, ctx)
    prompt = build_prompt(job, ctx, wh)
    if ctx.dry_run:
        if refs:
            ctx.browser.upload(refs, input_selectors=SEL["file_input"], click_selectors=SEL["attach_btn"])
        ctx.browser.fill(SEL["prompt"], prompt, human=False)
        shot = ctx.browser.screenshot(f"{job.id}_ready")
        ctx.log.info(f"  dry run: prompt typed, NOT sent - see logs/{shot.name}")
        return None

    files = []
    redo = int(job.get("fix_part", variants)) if fix_pending else 0  # fix without a stored chat: regenerate
    for n, out in enumerate(outs, 1):
        if out.exists() and n != redo:
            files.append(str(out))
            continue
        raw = work / f"raw_{n:02d}.png"
        text = prompt if n == 1 else c.get("variant_prompt", "One more version of this image with a different "
                                                             "composition. Same style, same product, same format.")
        if n == redo:
            text = f"{prompt} {fix.rstrip('.')}."
        generate_one(job, ctx, text, raw, wh, refs if n == 1 else None)
        media.fit_cover(raw, out, *wh)
        probs = media.check_image(out, size=wh)
        if probs:
            raise ValueError("; ".join(probs))
        files.append(str(out))
        ctx.log.info(f"  saved {out.name}")
    url = remember_chat(job, ctx)
    return {"files": files, "chat_url": url, **({"fix_done": fix_key} if fix else {})}


def process_api(job, ctx, c, wh, outs, work, refs, fix, fix_key, fix_pending, variants) -> dict | None:
    prompt = build_prompt(job, ctx, wh)
    if ctx.dry_run:
        ctx.log.info(f"  dry run (api): would request {variants} image(s): {prompt[:120]}")
        return None
    files = []
    redo = int(job.get("fix_part", variants)) if fix_pending else 0
    for n, out in enumerate(outs, 1):
        if out.exists() and n != redo:
            files.append(str(out))
            continue
        raw = work / f"raw_{n:02d}.png"
        if n == redo and raw.exists():   # narrow fix on the same picture via the edits endpoint
            text = FIX_TEMPLATE.format(fix=fix, fmt=ASPECT_WORDS[orientation(wh)])
            api_generate(ctx, text, raw, wh, edit_from=raw)
        else:
            api_generate(ctx, prompt, raw, wh, refs=refs if n == 1 else None)
        for attempt in range(int(c.get("max_fixes", 2)) + 1):
            probs = image_problems(raw, wh, c)
            fix_text = fix_text_for(probs, wh) if probs else None
            if not probs or not fix_text or attempt == int(c.get("max_fixes", 2)):
                break
            api_generate(ctx, FIX_TEMPLATE.format(fix=fix_text, fmt=ASPECT_WORDS[orientation(wh)]), raw, wh,
                         edit_from=raw)
        media.fit_cover(raw, out, *wh)
        probs = media.check_image(out, size=wh, not_blank=True)
        if probs:
            raise ValueError("; ".join(probs))
        files.append(str(out))
        ctx.log.info(f"  saved {out.name}")
    return {"files": files, "mode": "api", **({"fix_done": fix_key} if fix else {})}


# ------------------------------------------------------------------ desktop app mode
_APP = {}


def _app(ctx):
    if "app" not in _APP:
        from chatgpt_app import ChatGPTApp
        app = ChatGPTApp(labels=_c(ctx).get("app_labels") or None, log=ctx.log)
        app.connect()
        if not app.logged_in():
            raise HumanNeeded("open the ChatGPT app and log in, then run again")
        _APP["app"] = app
    return _APP["app"]


def process_app(job, ctx, c, wh, outs, work, refs, fix, fix_key, fix_pending, variants) -> dict | None:
    prompt = build_prompt(job, ctx, wh)
    if ctx.dry_run:
        ctx.log.info(f"  dry run (app): would ask the ChatGPT app for {variants} image(s): {prompt[:120]}")
        return None
    app = _app(ctx)
    timeout = float(c.get("generation_timeout_s", 420))
    files = []
    app.new_chat()                      # one chat per job: no style bleed between jobs
    for n, out in enumerate(outs, 1):
        if out.exists() and not (fix_pending and n == int(job.get("fix_part", variants))):
            files.append(str(out))
            continue
        raw = work / f"raw_{n:02d}.png"
        text = prompt if n == 1 else c.get("variant_prompt", "One more version of this image with a different "
                                                             "composition. Same style, same product, same format.")
        if fix_pending and n == int(job.get("fix_part", variants)):
            text = f"{prompt} {fix.rstrip('.')}."
        before = app.send(text, refs=refs if n == 1 else None)
        img = app.wait_image(before, timeout=timeout)
        if img is None:
            tail = app.page_text()
            if LIMIT_RE.search(tail):
                hit_limit(ctx, tail)
            if REFUSAL_RE.search(tail):
                raise GiveUp(f"ChatGPT refused this prompt: {tail[-200:]} - rewrite the prompt")
            raise RuntimeError(f"ChatGPT answered without an image: {tail[-200:]}")
        app.save_image(img, raw)
        for attempt in range(int(c.get("max_fixes", 2))):     # narrow fixes in the same chat
            probs = image_problems(raw, wh, c)
            fix_text = fix_text_for(probs, wh) if probs else None
            if not probs or not fix_text:
                break
            ctx.log.info(f"  QA: {'; '.join(probs)} -> asking for a narrow fix")
            before = app.send(FIX_TEMPLATE.format(fix=fix_text, fmt=ASPECT_WORDS[orientation(wh)]))
            img = app.wait_image(before, timeout=timeout)
            if img is None:
                break
            app.save_image(img, raw)
        media.fit_cover(raw, out, *wh)
        probs = media.check_image(out, size=wh, not_blank=True)
        if probs:
            raise ValueError("; ".join(probs))
        files.append(str(out))
        ctx.log.info(f"  saved {out.name}")
    return {"files": files, "mode": "app", **({"fix_done": fix_key} if fix else {})}
