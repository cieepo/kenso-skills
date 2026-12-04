"""youtube-poster - uploads Shorts and videos from inbox/ through YouTube Studio in a
real browser (your own logged-in profile). Built with kenso-skills
(https://github.com/cieepo/kenso-skills).

One job = one video file in inbox/ (or a folder with one video + extras):
    inbox/lamp-short.mp4   + lamp-short.txt  (line 1 = title, rest = description)
                           + lamp-short.json (options)

Options a job's .json / meta.json may set (all optional):
    title           overrides line 1 of the .txt (max 100 characters, no < >)
    description     overrides the rest of the .txt (max 5000 characters)
    tags            ["sunset lamp", "room decor"]
    visibility      "public" | "unlisted" | "private"
    schedule_at     "2026-12-05 18:30"  (local time -> published then, public)
    made_for_kids   true | false        (default: youtube.made_for_kids)
    altered_content true | false        (realistic AI/altered content disclosure)
    thumbnail       "thumb.jpg"         (next to the video; channel must be verified)
    shorts          true | false        (adds #Shorts to the description)
    fetched_at      ISO time the product data was fetched (freshness rule)
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import random
import re
import sys
import time
from pathlib import Path

from kenso_kit import HumanNeeded, SkipJob  # noqa: F401
from kenso_kit.notify import ask_approval

ROOT = Path(__file__).resolve().parent


def _boot_cfg(path: str, default):
    try:
        from kenso_kit.config import load_config
        return load_config(ROOT / "config.yaml").get_path(path, default) or default
    except Exception:
        return default


NEEDS_BROWSER = True
NEEDS_FFMPEG = False
REQUIRES: list[str] = []

STUDIO = str(_boot_cfg("youtube.studio_url", "https://studio.youtube.com")).rstrip("/")
CHANNEL = str(_boot_cfg("youtube.channel_id", "") or "")
UPLOAD_URL = (f"{STUDIO}/channel/{CHANNEL}/videos/upload?d=ud" if CHANNEL
              else STUDIO + str(_boot_cfg("youtube.upload_path", "/")))
LOGIN_URL = UPLOAD_URL
LOGGED_IN = ['#create-icon', 'ytcp-button#create-icon', '#avatar-btn']

VIDEO_EXT = {".mp4", ".mov", ".webm", ".m4v", ".avi", ".mkv"}

# VERIFY ON FIRST RUN - see the skill's references/selectors.md (re-learn with site_map.py).
SEL = {
    # Studio is translated; ids first, then EN/PL labels (verified live 2026-12-03)
    "create":       ['#create-icon', 'ytcp-header button[aria-label="Create"]', 'ytcp-header button[aria-label="Utwórz"]',
                     'role=button[name=/^(create|utwórz)$/i]'],
    "upload_item":  ['#text-item-0', 'tp-yt-paper-item:has-text("Upload videos")',
                     'tp-yt-paper-item:has-text("Prześlij filmy")', '#upload-button'],
    "file_input":   ['ytcp-uploads-file-picker input[type="file"]', 'input[type="file"][name="Filedata"]', 'input[type="file"]'],
    "select_btn":   ['#select-files-button', 'role=button[name=/select files|wybierz pliki/i]'],
    "title":        ['#title-textarea #textbox', 'ytcp-social-suggestions-textbox#title-textarea [contenteditable="true"]',
                     '[contenteditable="true"][aria-label*="add a title" i]'],
    "description":  ['#description-textarea #textbox',
                     'ytcp-social-suggestions-textbox#description-textarea [contenteditable="true"]',
                     '[contenteditable="true"][aria-label*="tell viewers" i]'],
    "thumb_input":  ['input#file-loader', 'ytcp-thumbnails-compact-editor-uploader input[type="file"]'],
    "kids_yes":     ['tp-yt-paper-radio-button[name="VIDEO_MADE_FOR_KIDS_MFK"]', 'role=radio[name=/yes, it.s made for kids/i]'],
    "kids_no":      ['tp-yt-paper-radio-button[name="VIDEO_MADE_FOR_KIDS_NOT_MFK"]', 'role=radio[name=/no, it.s not made for kids/i]'],
    "show_more":    ['#toggle-button', 'ytcp-button#toggle-button', 'role=button[name=/^show more$/i]'],
    "altered_yes":  ['tp-yt-paper-radio-button[name="VIDEO_HAS_ALTERED_CONTENT_YES"]',
                     '#altered-content-radio-group [role="radio"]:has-text("Yes")'],
    "altered_no":   ['tp-yt-paper-radio-button[name="VIDEO_HAS_ALTERED_CONTENT_NO"]',
                     '#altered-content-radio-group [role="radio"]:has-text("No")'],
    "tags":         ['input[aria-label="Tags"]', '#tags-container input', 'ytcp-free-text-chip-bar input'],
    "next":         ['#next-button', 'ytcp-button#next-button', 'role=button[name=/^next$/i]'],
    "vis_public":   ['tp-yt-paper-radio-button[name="PUBLIC"]', 'role=radio[name=/^public$/i]'],
    "vis_unlisted": ['tp-yt-paper-radio-button[name="UNLISTED"]', 'role=radio[name=/^unlisted$/i]'],
    "vis_private":  ['tp-yt-paper-radio-button[name="PRIVATE"]', 'role=radio[name=/^private$/i]'],
    "sched_expand": ['#second-container-expand-button', 'role=button[name=/schedule/i]'],
    "date_trigger": ['#datepicker-trigger', 'ytcp-text-dropdown-trigger#datepicker-trigger'],
    "date_input":   ['ytcp-date-picker tp-yt-paper-input input', '#date-picker input', 'input[aria-label*="date" i]'],
    "time_input":   ['#time-of-day-container input', 'ytcp-form-input-container#time-of-day-container input',
                     'input[aria-label*="time" i]'],
    "uploading":    ['text=/(uploading|przesyłanie) \\d+\\s*%/i', 'ytcp-video-upload-progress:has-text("Uploading")',
                     'ytcp-video-upload-progress:has-text("Przesyłanie")'],
    "upload_done":  ['text=/upload complete|checks complete|processing (will begin|up to)|SD processed|HD processed/i',
                     'text=/przesyłanie zakończone|(sprawdzanie|weryfikacja)( została)? zakończona|nie znaleziono problemów|przetwarzanie (rozpocznie|potrwa)|przetworzono (SD|HD)/i'],
    "video_link":   ['a.ytcp-video-info[href*="youtu"]', '.video-url-fadeable a', 'a[href*="youtu.be/"]'],
    "done":         ['#done-button', 'ytcp-button#done-button',
                     'role=button[name=/^(save|publish|schedule|zapisz|opublikuj|zaplanuj)$/i]'],
    "success":      ['ytcp-video-share-dialog', 'text=/video (published|scheduled|saved)|film (został )?(opublikowany|zaplanowany|zapisany)/i'],
    "close":        ['ytcp-video-share-dialog #close-button', '#close-button', 'role=button[name=/^close$/i]'],
    "limit":        ['text=/daily upload limit|reached (your|the) (daily )?upload limit|dzienny limit przesyłania/i'],
    "error":        ['text=/upload failed|processing abandoned|couldn.t (upload|save)|nie udało się (przesłać|zapisać)/i'],
    # post-publish check
    "live":         ['#movie_player video', 'ytd-player video', 'video'],
    "unavailable":  ['text=/video unavailable|this video (is private|has been removed|isn.t available)/i'],
}


def _c(ctx, path, default=None):
    v = ctx.cfg.get_path(path, default)
    return default if v is None else v


def _select_all_key() -> str:
    return "Meta+A" if sys.platform == "darwin" else "Control+A"


def _truthy(v, default=False) -> bool:
    if v in (None, ""):
        return default
    return str(v).lower() in ("1", "true", "yes", "y")


def _media(job) -> tuple[Path, Path | None]:
    p = Path(job.get("path") or "")
    base = p if p.is_dir() else p.parent
    thumb = base / job["thumbnail"] if job.get("thumbnail") else None
    if thumb is not None and not thumb.exists():
        raise ValueError(f"thumbnail not found: {thumb}")
    if p.is_dir():
        vids = [Path(f) for f in (job.get("files") or []) if Path(f).suffix.lower() in VIDEO_EXT]
        if vids:
            return vids[0], thumb
    elif p.suffix.lower() in VIDEO_EXT:
        return p, thumb
    raise SkipJob("no video for this job (put the video next to its .txt/.json)")


def _clean(text: str) -> str:
    return text.replace("<", "").replace(">", "")       # YouTube rejects angle brackets


def build_texts(job, ctx, video: Path) -> tuple[str, str, list[str]]:
    lines = str(job.get("caption") or "").strip().split("\n")
    title = _clean(str(job.get("title") or lines[0] or video.stem)).strip()
    desc = _clean(str(job.get("description") or "\n".join(lines[1:])).strip())
    if _truthy(job.get("shorts"), _c(ctx, "youtube.add_shorts_tag", False)) and "#shorts" not in desc.lower():
        desc = (desc + "\n\n#Shorts").strip()
    append = str(_c(ctx, "youtube.description_append", "") or "").strip()
    if append:
        desc = (desc + "\n\n" + _clean(append)).strip()
    tags = job.get("tags") or _c(ctx, "youtube.default_tags", []) or []
    if isinstance(tags, str):
        tags = [t.strip() for t in tags.split(",")]
    tags = [_clean(t) for t in tags if t]
    if len(title) > 100:
        raise ValueError(f"title is {len(title)} characters, YouTube allows 100")
    if len(desc) > 5000:
        raise ValueError(f"description is {len(desc)} characters, YouTube allows 5000")
    if sum(len(t) + 1 for t in tags) > 500:
        raise ValueError("tags are longer than 500 characters in total")
    return title, desc, tags


def _type_into(b, sels, text: str) -> None:
    box = b.find(sels, timeout=30_000)
    box.click()
    kb = b.page.keyboard
    kb.press(_select_all_key())
    kb.press("Backspace")
    for i, line in enumerate(text.split("\n")):
        if i:
            kb.press("Shift+Enter")
        for ch in line:
            if ord(ch) > 0xFFFF:
                kb.insert_text(ch)
            else:
                kb.type(ch, delay=b.pace.keystroke_ms() if b.pace else 0)
    b._pause()


def _radio(b, sels) -> None:
    loc = b.find(sels, timeout=10_000)
    if (loc.get_attribute("aria-checked") or "").lower() != "true":
        loc.click()
        b._pause()


def _parse_when(job, ctx) -> dt.datetime | None:
    raw = str(job.get("schedule_at") or "").strip()
    if not raw:
        return None
    when = dt.datetime.fromisoformat(raw.replace("T", " ")).replace(second=0, microsecond=0)
    now = dt.datetime.now()
    if when < now + dt.timedelta(minutes=int(_c(ctx, "youtube.schedule.min_minutes_ahead", 20))):
        raise SkipJob(f"schedule_at {when:%Y-%m-%d %H:%M} is too soon or in the past")
    return when


def set_schedule(b, ctx, when: dt.datetime) -> None:
    b.click(SEL["sched_expand"])
    b.click(SEL["date_trigger"])
    date_fmt = str(_c(ctx, "youtube.schedule.date_format", "%b %d, %Y"))
    time_fmt = str(_c(ctx, "youtube.schedule.time_format", "%I:%M %p"))
    date_txt = when.strftime(date_fmt).replace(" 0", " ")          # "Dec 5, 2026"
    time_txt = when.strftime(time_fmt).lstrip("0")                  # "6:30 PM"
    b.fill(SEL["date_input"], date_txt, human=False)
    b.press("Enter")
    b.fill(SEL["time_input"], time_txt, human=False)
    b.press("Enter")
    shown = b.find(SEL["time_input"]).input_value()
    if shown.strip().lower() != time_txt.lower():
        raise ValueError(f"schedule time shows {shown!r}, wanted {time_txt!r} (check youtube.schedule.time_format)")


def wait_upload(b, ctx) -> None:
    deadline = time.monotonic() + float(_c(ctx, "youtube.upload_timeout_minutes", 30)) * 60
    next_log = 0.0
    while time.monotonic() < deadline:
        if time.monotonic() >= next_log:   # progress line in the log (helps fix-bot after UI changes)
            try:
                status = b.page.locator("ytcp-video-upload-progress").first.inner_text(timeout=1_000)
                ctx.log.info(f"  upload status: {' '.join(status.split())[:120]}")
            except Exception:
                pass
            next_log = time.monotonic() + 20
        if b.exists(SEL["limit"], timeout=300):
            raise HumanNeeded("YouTube daily upload limit reached - the engine continues tomorrow")
        if b.exists(SEL["error"], timeout=300):
            raise RuntimeError("YouTube says the upload failed")
        if b.exists(SEL["upload_done"], timeout=800) or not b.exists(SEL["uploading"], timeout=800):
            return
        time.sleep(3)
    raise TimeoutError("upload not finished in time (youtube.upload_timeout_minutes)")


def _check_fresh(job, ctx) -> None:
    fetched = job.get("fetched_at")
    if not fetched:
        return
    max_h = float(_c(ctx, "youtube.max_data_age_hours", 48))
    age = dt.datetime.now() - dt.datetime.fromisoformat(str(fetched))
    if age > dt.timedelta(hours=max_h):
        raise SkipJob(f"data is {age.total_seconds() / 3600:.0f}h old (max {max_h:g}h) - refresh it first")


def _posted_csv(ctx) -> Path:
    return ctx.out / "posted.csv"


def _append_posted(ctx, row: dict) -> None:
    p = _posted_csv(ctx)
    fields = ["id", "account", "mode", "posted_at", "scheduled_for", "post_url", "video_id", "visibility", "title"]
    new = not p.exists()
    with p.open("a", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        if new:
            w.writeheader()
        w.writerow(row)


def _last_file(ctx) -> Path:
    return ctx.root / "state" / "last_post.json"


def _gap_left_s(ctx) -> float:
    f = _last_file(ctx)
    if not f.exists():
        return 0.0
    try:
        last = dt.datetime.fromisoformat(json.loads(f.read_text(encoding="utf-8"))["at"])
    except Exception:
        return 0.0
    gap = dt.timedelta(minutes=float(_c(ctx, "youtube.min_gap_minutes", 60)))
    return max(0.0, (last + gap - dt.datetime.now()).total_seconds())


def setup(ctx) -> None:
    b = ctx.browser
    b.page.on("dialog", lambda d: d.accept())
    if ctx.dry_run or getattr(ctx.args, "only", None):
        return
    left = _gap_left_s(ctx)
    if left > 0:
        ctx.cfg.setdefault("limits", {})["per_run"] = 0
        nxt = dt.datetime.now() + dt.timedelta(seconds=left)
        ctx.log.info(f"last upload was too recent (min_gap_minutes) - next one allowed after {nxt:%H:%M}")
        return
    jitter = _c(ctx, "youtube.start_jitter_minutes", [0, 0]) or [0, 0]
    if not sys.stdin.isatty() and float(jitter[1]) > 0:
        wait = random.uniform(float(jitter[0]), float(jitter[1])) * 60
        ctx.log.info(f"scheduled run: waiting {wait / 60:.1f} min first")
        time.sleep(wait)


def process(job, ctx) -> dict | None:
    b = ctx.browser
    video, thumb = _media(job)
    _check_fresh(job, ctx)
    title, desc, tags = build_texts(job, ctx, video)
    when = _parse_when(job, ctx)
    vis = str(job.get("visibility") or _c(ctx, "youtube.visibility", "public")).lower()
    if vis not in ("public", "unlisted", "private"):
        raise SkipJob(f"unknown visibility {vis!r} (public, unlisted, private)")
    ctx.log.info(f"  {video.name}: {title[:60]!r}, {'schedule ' + when.isoformat(timespec='minutes') if when else vis}")

    b.goto(UPLOAD_URL)
    if not b.exists(SEL["file_input"] + SEL["select_btn"], timeout=4_000):
        b.click(SEL["create"])
        b.click(SEL["upload_item"])
    b.upload(video, input_selectors=SEL["file_input"], click_selectors=SEL["select_btn"], timeout=30_000)
    b.wait_for(SEL["title"], timeout=120_000)
    if b.exists(SEL["limit"], timeout=1_000):
        raise HumanNeeded("YouTube daily upload limit reached - the engine continues tomorrow")
    _type_into(b, SEL["title"], title)
    if desc:
        _type_into(b, SEL["description"], desc)
    if thumb is not None:
        b.upload(thumb, input_selectors=SEL["thumb_input"])
    kids = _truthy(job.get("made_for_kids"), _c(ctx, "youtube.made_for_kids", False))
    _radio(b, SEL["kids_yes"] if kids else SEL["kids_no"])
    altered = job.get("altered_content")
    altered = _truthy(altered, _c(ctx, "youtube.altered_content", False))
    if (tags or not b.exists(SEL["altered_yes"], timeout=800)) and b.exists(SEL["show_more"], timeout=2_000):
        b.click(SEL["show_more"])                         # tags + "altered content" live under Show more
    if b.exists(SEL["altered_yes"], timeout=3_000):
        _radio(b, SEL["altered_yes"] if altered else SEL["altered_no"])
    if tags:
        b.fill(SEL["tags"], ",".join(tags) + ",", human=False)
    for _ in range(3):                                     # details -> elements -> checks -> visibility
        b.click(SEL["next"])
        time.sleep(1)
    if when is not None:
        set_schedule(b, ctx, when)
    else:
        _radio(b, SEL[f"vis_{vis}"])
    url = ""
    if b.exists(SEL["video_link"], timeout=5_000):
        url = b.find(SEL["video_link"]).get_attribute("href") or ""
    wait_upload(b, ctx)

    if ctx.dry_run:
        shot = b.screenshot(f"{job.id}_dryrun_ready", full_page=True)
        ctx.log.info(f"  dry run: everything filled, stopped before Save/Publish - see logs/{shot.name}")
        ctx.log.info("  (the upload itself stays as a private draft in Studio - delete it there if you like)")
        return {"dry_run": True, "video_url": url}
    if _c(ctx, "require_approval", False):
        shot = b.screenshot(f"{job.id}_approval", full_page=True)
        if not ask_approval(f"YouTube {('schedule ' + str(when)) if when else vis} {job.id}?\n{title}",
                            timeout_minutes=float(_c(ctx, "youtube.approval_timeout_minutes", 30)), image=shot):
            raise SkipJob("not approved - the video stays as a private draft in Studio")
    left = _gap_left_s(ctx)
    if left > 0:
        ctx.log.info(f"  waiting {left / 60:.1f} min (min_gap_minutes between uploads)")
        time.sleep(left)

    b.click(SEL["done"])
    b.wait_for(SEL["success"], timeout=120_000)
    proof = b.screenshot(f"{job.id}_saved")
    if not url and b.exists(SEL["video_link"], timeout=3_000):
        url = b.find(SEL["video_link"]).get_attribute("href") or ""
    if b.exists(SEL["close"], timeout=2_000):
        b.click(SEL["close"])
    now = dt.datetime.now().isoformat(timespec="seconds")
    _last_file(ctx).write_text(json.dumps({"at": now, "job": job.id}), encoding="utf-8")
    vid = re.split(r"[/=]", url.rstrip("/"))[-1] if url else ""
    row = {"id": job.id, "account": _c(ctx, "youtube.channel_name", "") or _c(ctx, "engine.name", ""),
           "mode": "schedule" if when else "post", "posted_at": now,
           "scheduled_for": when.isoformat(timespec="minutes") if when else "", "post_url": url, "video_id": vid,
           "visibility": "scheduled" if when else vis, "title": title}
    _append_posted(ctx, row)
    ctx.log.info(f"  saved{(' - ' + url) if url else ''} (proof: logs/{proof.name})")
    return row


def check_post(row: dict, ctx) -> tuple[bool, str]:
    b = ctx.browser
    vid = row.get("video_id")
    if not vid:
        return False, "no video id recorded"
    watch = str(_c(ctx, "youtube.watch_url", "https://www.youtube.com")).rstrip("/")
    b.goto(f"{watch}/watch?v={vid}")
    time.sleep(3)
    if b.exists(SEL["unavailable"], timeout=2_000):
        return False, "YouTube says the video is unavailable"
    if not b.exists(SEL["live"], timeout=15_000):
        return False, "watch page shows no player"
    return True, f"live ({row.get('visibility', '')})"


def doctor(cfg):
    per_day = cfg.get_path("limits.per_day", 0) or 0
    ch = cfg.get_path("youtube.channel_id", "")
    return [(True, f"channel: {ch}" if ch else "youtube.channel_id empty (uploads go to the default channel)", ""),
            (per_day <= 10, f"limits.per_day: {per_day}", "unverified channels get ~15 uploads/day; keep it at 10 or fewer")]
