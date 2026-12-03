"""ai-video-bot engine - generates videos on web AI video sites (Sora, Google Flow/Veo, Gemini,
Kling, Runway, Hailuo ...) from jobs.csv, in a real browser with the user's own account.

One generic flow, one ADAPTER per site (URLs + selectors + text patterns):
    open create page -> check credits -> set options (aspect, duration, model...) ->
    optional start image (image-to-video) -> type prompt -> submit -> wait long ->
    download the newest video -> QA with ffprobe -> output/<id>_<lang>_<NN>_<WxH>.mp4

Pick the site in config (video_site.site). Every adapter selector is "verify on first run":
learn them with skills/browser-bot/scripts/site_map.py and put fixes in config
(video_site.selectors) or in ADAPTERS below. See references/adapters.md.

jobs.csv columns (id + prompt required):
    prompt, image (start frame for image-to-video), aspect (9:16), duration (5 / 8 / 10),
    model, lang, variants
"""
from __future__ import annotations

import base64
import datetime as dt
import json
import re
import time
from pathlib import Path

from kenso_kit import GiveUp, HumanNeeded, SkipJob, media  # noqa: F401

NEEDS_BROWSER = True
NEEDS_FFMPEG = True
REQUIRES = ["playwright"]

GENERIC_LIMIT = (r"(out of|not enough|insufficient|no more) credits|credit balance|upgrade (your plan|to continue)|"
                 r"(daily|monthly|usage|generation) limit|limit (reached|resets)|try again (later|tomorrow)|"
                 r"too many requests|queue is full")
GENERIC_REFUSAL = r"(violat\w+|against) (our|the) (content |usage )?(polic|guideline)|can'?t generate|was blocked|flagged"

# Selectors per site. ALL: verify on first run (these sites change monthly). Option
# entries: "open" = what to click to show the choices, "pick" = selector template where
# {value} is replaced by the job/config value.
ADAPTERS: dict[str, dict] = {
    "sora": dict(
        url="https://sora.chatgpt.com/", logged_in=['[data-testid="profile-button"]', 'button[aria-label*="profile" i]',
                                                     'a[href*="/library"]'],
        prompt=['textarea[placeholder*="Describe" i]', 'textarea', 'div[contenteditable="true"]'],
        image_btn=['button[aria-label*="Add media" i]', 'button[aria-label*="Upload" i]'],
        file_input=['input[type="file"][accept*="image"]', 'input[type="file"]'],
        submit=['button[aria-label*="Create" i]', 'button:has-text("Create")', 'button[type="submit"]'],
        busy=['[role="progressbar"]', 'text=/generating|queued|in progress/i'],
        result=['video'], download=['button[aria-label*="Download" i]', 'role=menuitem[name=/download/i]'],
        credits=['text=/\\d+\\s*(credits|videos left)/i'],
        options={"aspect": {"open": ['button[aria-label*="Aspect" i]', 'button:has-text("9:16")'],
                            "pick": 'role=option[name="{value}"]'},
                 "duration": {"open": ['button[aria-label*="Duration" i]'], "pick": 'role=option[name=/^{value}\\s*s/i]'}}),
    "flow": dict(  # Google Flow (Veo) - labs.google
        url="https://labs.google/fx/tools/flow", logged_in=['img[alt*="profile" i]', 'a[aria-label*="Google Account" i]'],
        prompt=['textarea[placeholder*="Generate a video" i]', 'textarea', 'div[contenteditable="true"]'],
        image_btn=['button[aria-label*="Add" i]', 'button:has-text("Frames to Video")'],
        file_input=['input[type="file"]'],
        submit=['button[aria-label*="Generate" i]', 'button[aria-label*="Send" i]', 'button:has-text("arrow_forward")'],
        busy=['[role="progressbar"]', 'text=/\\d+%/'], result=['video'],
        download=['button[aria-label*="Download" i]', 'role=menuitem[name=/original size|download/i]'],
        credits=['text=/\\d+\\s*credits/i'],
        options={"aspect": {"open": ['button[aria-label*="Settings" i]', 'button:has-text("tune")'],
                            "pick": 'role=option[name=/{value}|portrait/i]'},
                 "model": {"open": ['button[aria-label*="Model" i]'], "pick": 'role=option[name=/{value}/i]'}}),
    "gemini": dict(
        url="https://gemini.google.com/app", logged_in=['a[aria-label*="Google Account" i]'],
        prompt=['rich-textarea div[contenteditable="true"]', 'div.ql-editor[contenteditable="true"]'],
        image_btn=['button[aria-label*="Upload" i]', 'button[aria-label*="Add files" i]'],
        file_input=['input[type="file"]'], submit=['button[aria-label*="Send message" i]', 'button[aria-label*="Send" i]'],
        busy=['button[aria-label*="Stop response" i]', 'text=/generating your video/i'],
        result=['model-response video', 'video'], download=['button[aria-label*="Download" i]'],
        credits=[], options={}, prompt_prefix="Create a video: "),
    "kling": dict(
        url="https://app.klingai.com/global/text-to-video/new", logged_in=['[class*="avatar" i]', 'text=/credits/i'],
        prompt=['textarea[placeholder*="describe" i]', 'textarea', 'div[contenteditable="true"]'],
        image_btn=['text=/Image to Video/i'], file_input=['input[type="file"]'],
        submit=['button:has-text("Generate")', 'button[class*="generate" i]'],
        busy=['text=/generating|in queue|\\d+%/i'], result=['video'],
        download=['[class*="download" i]', 'button[aria-label*="Download" i]'], credits=['text=/\\d+(\\.\\d+)?\\s*credits/i'],
        options={"aspect": {"open": ['text=/Aspect Ratio/i'], "pick": 'text="{value}"'},
                 "duration": {"open": ['text=/Duration/i'], "pick": 'text=/^{value}\\s*s$/'}}),
    "runway": dict(
        url="https://app.runwayml.com/", logged_in=['[data-testid*="avatar" i]', 'button[aria-label*="account" i]'],
        prompt=['textarea[placeholder*="Describe" i]', 'div[contenteditable="true"]', 'textarea'],
        image_btn=['button:has-text("Upload")'], file_input=['input[type="file"]'],
        submit=['button:has-text("Generate")', 'button[aria-label*="Generate" i]'],
        busy=['text=/queued|generating|\\d+%/i'], result=['video'], download=['button[aria-label*="Download" i]'],
        credits=['text=/\\d+\\s*credits/i'],
        options={"aspect": {"open": ['button:has-text("16:9")', 'button[aria-label*="ratio" i]'],
                            "pick": 'role=option[name=/{value}/]'}}),
    "hailuo": dict(
        url="https://hailuoai.video/create", logged_in=['[class*="avatar" i]', 'img[alt*="avatar" i]'],
        prompt=['textarea[placeholder*="Describe" i]', 'textarea'], image_btn=['text=/Image to video/i'],
        file_input=['input[type="file"]'], submit=['button:has-text("Create")', 'button[class*="create" i]'],
        busy=['text=/queuing|generating|\\d+%/i'], result=['video'], download=['[class*="download" i]'],
        credits=['text=/\\d+\\s*credits/i'], options={}),
}


def _cfg_value(path: str, default):
    try:
        from kenso_kit.config import load_config
        return load_config().get_path(path, default)
    except Exception:
        return default


def adapter() -> dict:
    """Built-in adapter for video_site.site, with config overrides (video_site.selectors / custom site)."""
    site = _cfg_value("video_site.site", "sora")
    base = dict(ADAPTERS.get(site, {}))
    base.update(_cfg_value("video_site.selectors", {}) or {})
    if not base.get("url"):
        raise SystemExit(f"unknown video_site.site {site!r} - add it under video_site.selectors in config.yaml")
    return base


A = adapter()
LOGIN_URL = A["url"]
LOGGED_IN = A.get("logged_in", [])
LIMIT_RE = re.compile(A.get("limit_re", GENERIC_LIMIT), re.I)
REFUSAL_RE = re.compile(A.get("refusal_re", GENERIC_REFUSAL), re.I)


def _c(ctx) -> dict:
    return ctx.cfg.get("video_site") or {}


def _limit_file(ctx) -> Path:
    return ctx.root / "state" / "limit.json"


def setup(ctx) -> None:
    try:
        lim = json.loads(_limit_file(ctx).read_text(encoding="utf-8"))
        until = dt.datetime.fromisoformat(lim["until"])
        if until > dt.datetime.now():
            ctx.log.info(f"credits/limit pause until {until:%Y-%m-%d %H:%M} - stopping quietly")
            raise SystemExit(0)
        _limit_file(ctx).unlink(missing_ok=True)
    except (FileNotFoundError, KeyError, ValueError):
        pass


def stop_for_limit(ctx, reason: str):
    hours = float(_c(ctx).get("limit_pause_hours", 6))
    until = dt.datetime.now() + dt.timedelta(hours=hours)
    _limit_file(ctx).parent.mkdir(parents=True, exist_ok=True)
    _limit_file(ctx).write_text(json.dumps({"until": until.isoformat(timespec="minutes"), "reason": reason[:300]}),
                                encoding="utf-8")
    raise HumanNeeded(f"{reason[:120]} - paused until {until:%Y-%m-%d %H:%M} (top up credits or wait; "
                      f"jobs stay in the queue)")


# --------------------------------------------------------------------------- steps
def read_credits(ctx) -> float | None:
    b = ctx.browser
    for sel in A.get("credits", []):
        try:
            loc = b.page.locator(sel).first
            if loc.count() and loc.is_visible():
                m = re.search(r"(\d+(?:[.,]\d+)?)", loc.inner_text(timeout=2_000))
                if m:
                    return float(m.group(1).replace(",", "."))
        except Exception:
            continue
    return None


def set_options(job, ctx) -> None:
    c = _c(ctx)
    for name, spec in (A.get("options") or {}).items():
        value = job.get(name, c.get(name))
        if value in (None, ""):
            continue
        try:
            ctx.browser.click(spec["open"], timeout=8_000)
            ctx.browser.click([spec["pick"].replace("{value}", re.escape(str(value)) if "/" in spec["pick"]
                                                    else str(value))], timeout=8_000)
            ctx.log.info(f"  {name} = {value}")
        except TimeoutError:
            msg = f"could not set {name}={value} (selector changed? see references/adapters.md)"
            if c.get("strict_options", True):
                raise RuntimeError(msg)
            ctx.log.warning("  " + msg)


def count_results(b) -> int:
    best = 0
    for sel in A["result"]:
        try:
            best = max(best, b.page.locator(sel).count())
        except Exception:
            continue
    return best


def newest_result(b):
    for sel in A["result"]:
        loc = b.page.locator(sel)
        try:
            n = loc.count()
        except Exception:
            continue
        if n:
            # "newest" = first or last in the list depending on the site
            return loc.nth(0) if A.get("newest_first", False) else loc.nth(n - 1)
    return None


def page_text(b, chars: int = 6000) -> str:
    try:
        return b.page.locator("body").inner_text(timeout=3_000)[-chars:]
    except Exception:
        return ""


def new_text(b, seen: set[str]) -> str:
    """Only lines that appeared after submitting (permanent 'upgrade' banners are ignored)."""
    return "\n".join(line for line in page_text(b).splitlines() if line.strip() and line not in seen)


def wait_for_video(ctx, before: int, seen: set[str]):
    b, c = ctx.browser, _c(ctx)
    timeout = float(c.get("generation_timeout_min", 20)) * 60
    reload_every = float(c.get("reload_every_min", 0)) * 60
    start = last_reload = time.monotonic()
    ctx.log.info(f"  waiting for the video (up to {timeout / 60:.0f} min)")
    while time.monotonic() - start < timeout:
        b.check_blockers()
        text = new_text(b, seen)
        if LIMIT_RE.search(text) and count_results(b) <= before:
            stop_for_limit(ctx, LIMIT_RE.search(text).group(0))
        if REFUSAL_RE.search(text) and count_results(b) <= before:
            raise GiveUp(f"site refused the prompt: {REFUSAL_RE.search(text).group(0)} - rewrite it")
        busy = any(b._visible(s) for s in A.get("busy", []))
        if count_results(b) > before and not busy:
            v = newest_result(b)
            ready = v.evaluate("e => e.tagName !== 'VIDEO' || (e.readyState >= 1 && (e.currentSrc || e.src))")
            if ready:
                return v
        if reload_every and time.monotonic() - last_reload > reload_every:
            b.page.reload(wait_until="domcontentloaded")
            last_reload = time.monotonic()
        time.sleep(float(c.get("poll_s", 5)))
    raise TimeoutError(f"no finished video after {timeout / 60:.0f} min")


def download_video(ctx, video, dest: Path) -> Path:
    b = ctx.browser
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        video.hover(timeout=5_000)
        btn = video.evaluate_handle("""e => { let n = e;
            for (let i = 0; i < 10 && n; i++) { n = n.parentElement; if (!n) break;
              const b = [...n.querySelectorAll('button, a, [role=button], [role=menuitem]')].find(x =>
                /download/i.test((x.getAttribute('aria-label') || '') + ' ' + (x.textContent || '') + ' ' + (x.className || '')));
              if (b) return b; }
            return null; }""").as_element()
        with b.page.expect_download(timeout=180_000) as dl:
            if btn:
                btn.click()
            else:
                b.click(A["download"])
        dl.value.save_as(str(dest))
        if dest.stat().st_size > 10_000:
            return dest
    except Exception as exc:
        ctx.log.info(f"  download button failed ({type(exc).__name__}) - saving the video source")
    src = video.evaluate("e => e.currentSrc || e.src || (e.querySelector('source') || {}).src || ''")
    if not src:
        raise RuntimeError("video has no source to download")
    if src.startswith("blob:") or src.startswith("data:"):
        data = video.evaluate("""async e => { const r = await fetch(e.currentSrc || e.src); const b = await r.blob();
            return await new Promise(res => { const f = new FileReader(); f.onload = () => res(f.result);
            f.readAsDataURL(b); }); }""")
        dest.write_bytes(base64.b64decode(data.split(",", 1)[1]))
    else:
        resp = b.page.request.get(src, timeout=180_000)
        if not resp.ok:
            raise RuntimeError(f"video download HTTP {resp.status}")
        dest.write_bytes(resp.body())
    return dest


def qa(path: Path, c: dict) -> tuple[list[str], dict]:
    info = media.probe(path)
    probs = []
    if info["width"] == 0 or info["duration"] <= 0:
        probs.append("not a playable video")
    if info["duration"] < float(c.get("min_secs", 2)):
        probs.append(f"too short ({info['duration']:.1f}s)")
    want = str(c.get("aspect", "9:16"))
    if want in ("9:16", "portrait") and info["height"] <= info["width"]:
        probs.append(f"not portrait ({info['width']}x{info['height']})")
    return probs, info


# --------------------------------------------------------------------------- job
def process(job, ctx) -> dict | None:
    c = _c(ctx)
    b = ctx.browser
    if not job.get("prompt"):
        raise SkipJob("empty prompt")
    lang = job.get("lang", c.get("lang", "en"))
    variants = int(job.get("variants", c.get("variants", 1)))
    have = sorted(ctx.out.glob(f"{job.id}_{lang}_*.mp4"))
    if len(have) >= variants:
        return {**job.result, "files": [str(p) for p in have]}      # resume: already downloaded
    files = [str(p) for p in have]
    for n in range(len(have) + 1, variants + 1):
        b.goto(A["url"])
        b.wait_for(A["prompt"], timeout=45_000)
        credits = read_credits(ctx)
        if credits is not None:
            ctx.log.info(f"  credits: {credits:g}")
            if credits < float(c.get("min_credits", 0)):
                stop_for_limit(ctx, f"only {credits:g} credits left (min_credits {c.get('min_credits')})")
        set_options(job, ctx)
        if job.get("image"):
            img = Path(job["image"]) if Path(job["image"]).is_absolute() else ctx.root / job["image"]
            b.upload([img], input_selectors=A["file_input"], click_selectors=A.get("image_btn"))
            time.sleep(2)
        b.fill(A["prompt"], A.get("prompt_prefix", "") + job["prompt"], human=c.get("typing", "paste") == "human")
        if ctx.dry_run:
            ctx.log.info(f"  dry run: ready, NOT submitted - see logs/{b.screenshot(job.id + '_ready').name}")
            return None
        before = count_results(b)
        seen = set(page_text(b, 20_000).splitlines())
        b.click(A["submit"])
        video = wait_for_video(ctx, before, seen)
        raw = ctx.root / "work" / job.id / f"raw_{n:02d}.mp4"
        download_video(ctx, video, raw)
        probs, info = qa(raw, c)
        if probs:
            raise ValueError("video QA: " + "; ".join(probs))
        out = ctx.out / media.output_name(job.id, n, lang=lang, size=(info["width"], info["height"]), ext="mp4")
        out.parent.mkdir(parents=True, exist_ok=True)
        raw.replace(out)
        files.append(str(out))
        ctx.log.info(f"  saved {out.name} ({info['duration']:.1f}s)")
    return {"files": files, "site": _cfg_value("video_site.site", "sora")}
