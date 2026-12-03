"""instagram-poster - posts Reels, photos and carousels from inbox/ through
instagram.com in a real browser (your own logged-in profile). Built with kenso-skills
(https://github.com/cieepo/kenso-skills).

One job = one file or folder in inbox/:
    inbox/lamp-reel.mp4    (+ lamp-reel.txt caption, + lamp-reel.json options)   -> Reel
    inbox/lamp-photo.jpg                                                          -> photo post
    inbox/lamp-carousel/   (01.jpg 02.mp4 ..., caption.txt, meta.json)            -> carousel (max 20)

Options a job's .json / meta.json may set (all optional):
    hashtags        ["roomdecor", "lamp"]        added to the caption
    aspect          "original" | "1:1" | "4:5" | "16:9"
    location        "Brooklyn, New York"         first matching place is chosen
    collaborators   ["friend_account"]           exact usernames (they must accept)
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

BASE_URL = str(_boot_cfg("instagram.base_url", "https://www.instagram.com")).rstrip("/")
LOGIN_URL = BASE_URL + str(_boot_cfg("instagram.home_path", "/"))
LOGGED_IN = ['a[href*="/direct/inbox"]', 'svg[aria-label="New post"]', 'svg[aria-label="Nowy post"]',
             'svg[aria-label="Home"]', 'svg[aria-label="Strona główna"]']

VIDEO_EXT = {".mp4", ".mov", ".m4v"}
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp"}
MAX_ITEMS = 20

# VERIFY ON FIRST RUN - see the skill's references/selectors.md (re-learn with site_map.py).
# List items use :visible because kenso_kit's find() only tests the FIRST match of a selector.
DLG = '[role="dialog"]'
SEL = {
    # Instagram is translated. EN first, PL second (verified live); add your UI language the same way.
    "create":       ['svg[aria-label="New post"]', 'svg[aria-label="Nowy post"]',
                     'role=link[name=/^(new post|create|nowy post|utwórz)$/i]'],
    "create_post":  ['role=link[name=/^post$/i]', 'svg[aria-label="Post"]', 'role=menuitem[name=/^post$/i]'],
    "file_input":   [f'{DLG} input[type="file"]', 'input[type="file"][accept*="image"]', 'input[type="file"]'],
    "select_btn":   [f'{DLG} >> role=button[name=/select from (computer|device)|wybierz z (komputera|urządzenia)/i]',
                     'button:has-text("Select from computer")', 'button:has-text("Wybierz z komputera")'],
    "ok_popup":     [f'{DLG} >> role=button[name=/^ok$/i]', f'{DLG} button:has-text("OK")'],
    "crop_btn":     ['svg[aria-label="Select crop"]', 'svg[aria-label="Wybierz kadrowanie"]',
                     'role=button[name=/select crop|wybierz kadrowanie/i]'],
    "next":         [f'{DLG} >> role=button[name=/^(next|dalej)$/i]', f'{DLG} div[role="button"]:has-text("Next")',
                     f'{DLG} div[role="button"]:has-text("Dalej")'],
    "caption":      [f'{DLG} div[contenteditable="true"][role="textbox"]',
                     f'{DLG} div[aria-label="Write a caption..."][contenteditable="true"]',
                     f'{DLG} div[aria-label*="podpis" i][contenteditable="true"]', f'{DLG} textarea'],
    "suggest_list": [f'{DLG} [role="listbox"]', f'{DLG} div[class*="suggest" i]'],
    "discard_cancel": ['[role="dialog"]:has-text("Discard post?") >> role=button[name=/^cancel$/i]',
                       '[role="dialog"]:has-text("Odrzucić") >> role=button[name=/^anuluj$/i]'],
    "location":     [f'{DLG} input[name="creation-location-input"]', f'{DLG} input[placeholder*="location" i]',
                     f'{DLG} input[placeholder*="lokalizacj" i]'],
    "location_item": [f'{DLG} [role="option"]:visible', f'{DLG} [role="listbox"] [role="button"]:visible',
                      f'{DLG} ul li [role="button"]:visible'],
    "collab_open":  [f'{DLG} >> role=button[name=/add collaborators|dodaj współpracowników/i]',
                     rf'{DLG} >> text=/^\s*(Add collaborators|Dodaj współpracowników)\s*$/i'],
    "collab_search": [f'{DLG} input[placeholder*="search" i]', f'{DLG} input[placeholder*="szukaj" i]',
                      f'{DLG} input[type="text"]'],
    "collab_item":  [f'{DLG} [role="option"]:visible', f'{DLG} [role="listbox"] [role="button"]:visible',
                     f'{DLG} [role="button"]:has(img):visible'],
    "collab_done":  [f'{DLG} >> role=button[name=/^(done|gotowe)$/i]', f'{DLG} div[role="button"]:has-text("Done")',
                     f'{DLG} div[role="button"]:has-text("Gotowe")'],
    "share":        [f'{DLG} >> role=button[name=/^(share|udostępnij)$/i]', f'{DLG} div[role="button"]:has-text("Share")',
                     f'{DLG} div[role="button"]:has-text("Udostępnij")'],
    "success":      ['text=/your (post|reel) has been shared|(post|rolka) (został|została) udostępnion/i',
                     r'text=/^\s*(post|reel|rolka) (shared|udostępnion\w*)\s*$/i', 'img[alt*="checkmark" i]'],
    "share_error":  ['text=/(post|reel) couldn.t be shared|something went wrong|try again|coś poszło nie tak|spróbuj ponownie/i'],
    "close":        ['svg[aria-label="Close"]', 'svg[aria-label="Zamknij"]', 'role=button[name=/^(close|zamknij)$/i]'],
    "post_links":   ['main a[href*="/p/"]', 'main a[href*="/reel/"]', 'a[href*="/p/"]'],
    "live":         ['article video', 'article img', 'main video'],
    "unavailable":  ["text=/sorry, this page isn.t available|post isn.t available|page not found|ta strona jest niedostępna/i"],
}


def _c(ctx, path, default=None):
    v = ctx.cfg.get_path(path, default)
    return default if v is None else v


def _select_all_key() -> str:
    return "Meta+A" if sys.platform == "darwin" else "Control+A"


def _first_count(b, sels):
    for sel in sels:
        loc = b.page.locator(sel)
        try:
            if loc.count() > 0:
                return sel, loc
        except Exception:
            continue
    return None, None


def _media(job) -> tuple[str, list[Path]]:
    p = Path(job.get("path") or "")
    if p.is_dir():
        files = [Path(f) for f in (job.get("files") or []) if Path(f).suffix.lower() in VIDEO_EXT | IMAGE_EXT]
        if not files:
            raise SkipJob("folder has no images or videos")
        if len(files) > MAX_ITEMS:
            raise ValueError(f"{len(files)} items - Instagram allows at most {MAX_ITEMS} per carousel")
        return ("carousel" if len(files) > 1 else ("reel" if files[0].suffix.lower() in VIDEO_EXT else "photo")), files
    if p.suffix.lower() in VIDEO_EXT:
        return "reel", [p]
    if p.suffix.lower() in IMAGE_EXT:
        return "photo", [p]
    raise SkipJob("no image or video for this job (put the media next to its .txt/.json)")


def build_caption(job, ctx) -> str:
    text = str(job.get("caption") or "").strip()
    tags = job.get("hashtags") or []
    if isinstance(tags, str):
        tags = re.split(r"[\s,]+", tags)
    present = {t.lower() for t in re.findall(r"#(\w+)", text)}
    extra = [f"#{t.lstrip('#')}" for t in tags if t and t.lstrip("#").lower() not in present]
    caption = " ".join(p for p in (text, " ".join(extra), str(_c(ctx, "instagram.caption.append", "") or "").strip()) if p)
    if len(caption) > 2200:
        raise ValueError(f"caption is {len(caption)} characters, Instagram allows 2200")
    if len(re.findall(r"#\w+", caption)) > 30:
        raise ValueError("more than 30 hashtags - Instagram rejects the post")
    return caption


def _keep_dialog(b) -> None:
    """If a key press triggered 'Discard post?', cancel it (keeps the draft)."""
    if b.exists(SEL["discard_cancel"], timeout=400):
        b.click(SEL["discard_cancel"])


def type_caption(b, ctx, caption: str) -> str:
    editor = b.find(SEL["caption"], timeout=30_000)
    editor.click()
    kb = b.page.keyboard
    kb.press(_select_all_key())
    kb.press("Backspace")
    close = str(_c(ctx, "instagram.caption.close_key", "Space")).lower()
    for li, line in enumerate(caption.split("\n")):
        if li:
            kb.press("Shift+Enter")
        for part in re.split(r"(\s+)", line):
            if not part:
                continue
            if part.isspace():
                kb.type(" " * len(part))
                continue
            for ch in part:
                if ord(ch) > 0xFFFF:
                    kb.insert_text(ch)
                else:
                    kb.type(ch, delay=b.pace.keystroke_ms() if b.pace else 0)
            if part[0] in "#@" and close == "escape" and b.exists(SEL["suggest_list"], timeout=1_500):
                kb.press("Escape")
                _keep_dialog(b)
    # Space mode: the following space closes the suggestion list by itself.
    time.sleep(0.8)
    if b.exists(SEL["suggest_list"], timeout=500):
        kb.type(" ")
    _keep_dialog(b)
    b._pause()
    try:
        return editor.inner_text(timeout=2_000)
    except Exception:
        return ""


ASPECTS = {"original": "Original", "1:1": "1:1", "4:5": "4:5", "16:9": "16:9"}


def set_aspect(b, ctx, aspect: str) -> None:
    label = ASPECTS[str(aspect).lower()]
    b.click(SEL["crop_btn"])
    b.click([f'{DLG} >> role=button[name="{label}"]', f'{DLG} >> text="{label}"'])


def set_location(b, ctx, place: str) -> None:
    b.fill(SEL["location"], place)
    b.wait_for(SEL["location_item"], timeout=15_000)
    time.sleep(1)
    _, items = _first_count(b, SEL["location_item"])
    want = place.split(",")[0].strip().lower()
    for i in range(min(items.count(), 8)):
        if want in items.nth(i).inner_text().lower():
            items.nth(i).click()
            b._pause()
            return
    items.first.click()
    b._pause()


def add_collaborators(b, ctx, names: list[str]) -> list[str]:
    added = []
    b.click(SEL["collab_open"])
    for name in names:
        name = name.lstrip("@").strip()
        b.fill(SEL["collab_search"], name)
        b.wait_for(SEL["collab_item"], timeout=15_000)
        time.sleep(1)
        _, items = _first_count(b, SEL["collab_item"])
        hit = None
        for i in range(min(items.count(), 8)):
            words = re.findall(r"[\w.]+", items.nth(i).inner_text().lower())
            if name.lower() in words:
                hit = items.nth(i)
                break
        if hit is None:
            ctx.log.warning(f"  collaborator @{name} not found - skipped")
            continue
        hit.click()
        added.append(name)
        b._pause()
    if b.exists(SEL["collab_done"], timeout=2_000):
        b.click(SEL["collab_done"])
    return added


def _check_fresh(job, ctx) -> None:
    fetched = job.get("fetched_at")
    if not fetched:
        return
    max_h = float(_c(ctx, "instagram.max_data_age_hours", 48))
    age = dt.datetime.now() - dt.datetime.fromisoformat(str(fetched))
    if age > dt.timedelta(hours=max_h):
        raise SkipJob(f"data is {age.total_seconds() / 3600:.0f}h old (max {max_h:g}h) - refresh it first")


def _posted_csv(ctx) -> Path:
    return ctx.out / "posted.csv"


def known_urls(ctx) -> set[str]:
    p = _posted_csv(ctx)
    if not p.exists():
        return set()
    with p.open(encoding="utf-8", newline="") as fh:
        return {r.get("post_url", "") for r in csv.DictReader(fh) if r.get("post_url")}


def _append_posted(ctx, row: dict) -> None:
    p = _posted_csv(ctx)
    fields = ["id", "account", "mode", "posted_at", "post_url", "kind", "media", "location", "collaborators"]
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
    gap = dt.timedelta(minutes=float(_c(ctx, "instagram.min_gap_minutes", 120)))
    return max(0.0, (last + gap - dt.datetime.now()).total_seconds())


def capture_link(b, ctx, before: set[str]) -> str:
    user = str(_c(ctx, "instagram.username", "") or "").lstrip("@")
    if not user:
        return ""
    deadline = time.monotonic() + float(_c(ctx, "instagram.capture_wait_s", 90))
    while True:
        b.goto(f"{BASE_URL}/{user}/")
        time.sleep(3)
        hrefs = b.page.evaluate("""() => [...document.querySelectorAll('a[href*="/p/"], a[href*="/reel/"]')]
            .filter(a => !a.querySelector('svg[aria-label*="Pinned" i]'))
            .map(a => a.getAttribute('href'))""")
        for href in hrefs[:15]:
            url = (BASE_URL + href if href.startswith("/") else href).split("?")[0]
            if url not in before:
                return url
        if time.monotonic() > deadline:
            return ""
        time.sleep(12)


def setup(ctx) -> None:
    b = ctx.browser
    b.page.on("dialog", lambda d: d.accept())
    if ctx.dry_run or getattr(ctx.args, "only", None):
        return
    left = _gap_left_s(ctx)
    if left > 0:
        ctx.cfg.setdefault("limits", {})["per_run"] = 0
        nxt = dt.datetime.now() + dt.timedelta(seconds=left)
        ctx.log.info(f"last post was too recent (min_gap_minutes) - next post allowed after {nxt:%H:%M}")
        return
    jitter = _c(ctx, "instagram.start_jitter_minutes", [0, 0]) or [0, 0]
    if not sys.stdin.isatty() and float(jitter[1]) > 0:
        wait = random.uniform(float(jitter[0]), float(jitter[1])) * 60
        ctx.log.info(f"scheduled run: waiting {wait / 60:.1f} min first")
        time.sleep(wait)


def process(job, ctx) -> dict | None:
    b = ctx.browser
    kind, files = _media(job)
    _check_fresh(job, ctx)
    caption = build_caption(job, ctx)
    aspect = job.get("aspect") or _c(ctx, "instagram.aspect", "")
    if aspect and str(aspect).lower() not in ASPECTS:
        raise SkipJob(f"unknown aspect {aspect!r} - use original, 1:1, 4:5 or 16:9 and run retry-failed")
    ctx.log.info(f"  {kind} x{len(files)}")

    b.goto(LOGIN_URL)
    b.click(SEL["create"])
    if b.exists(SEL["create_post"], timeout=2_500):
        b.click(SEL["create_post"])
    b.upload(files, input_selectors=SEL["file_input"], click_selectors=SEL["select_btn"], timeout=20_000)
    if b.exists(SEL["ok_popup"], timeout=4_000):        # "Video posts are now shared as reels"
        b.click(SEL["ok_popup"])
    b.wait_for(SEL["next"], timeout=60_000)
    if aspect:
        set_aspect(b, ctx, aspect)
    b.click(SEL["next"])                                # crop -> edit
    time.sleep(1)
    b.click(SEL["next"])                                # edit -> caption
    typed = type_caption(b, ctx, caption)
    place = job.get("location") or ""
    if place:
        set_location(b, ctx, str(place))
    collabs = job.get("collaborators") or []
    if isinstance(collabs, str):
        collabs = [c for c in re.split(r"[\s,]+", collabs) if c]
    added = add_collaborators(b, ctx, collabs) if collabs else []
    b.find(SEL["share"])

    if ctx.dry_run:
        shot = b.screenshot(f"{job.id}_dryrun_ready", full_page=True)
        ctx.log.info(f"  dry run: everything filled, stopped before Share - see logs/{shot.name}")
        return {"dry_run": True}
    if _c(ctx, "require_approval", False):
        shot = b.screenshot(f"{job.id}_approval", full_page=True)
        if not ask_approval(f"Instagram {kind} {job.id}?\n{caption[:300]}",
                            timeout_minutes=float(_c(ctx, "instagram.approval_timeout_minutes", 30)), image=shot):
            raise SkipJob("not approved (run retry-failed to queue it again)")
    left = _gap_left_s(ctx)
    if left > 0:
        ctx.log.info(f"  waiting {left / 60:.1f} min (min_gap_minutes between posts)")
        time.sleep(left)

    before = known_urls(ctx)
    b.click(SEL["share"])
    deadline = time.monotonic() + float(_c(ctx, "instagram.share_timeout_minutes", 10)) * 60
    while not b.exists(SEL["success"], timeout=2_000):
        if b.exists(SEL["share_error"], timeout=300):
            raise RuntimeError("Instagram showed an error while sharing")
        b.check_blockers()
        if time.monotonic() > deadline:
            raise TimeoutError("no 'shared' confirmation (check the profile by hand before retrying)")
    proof = b.screenshot(f"{job.id}_shared")
    now = dt.datetime.now().isoformat(timespec="seconds")
    _last_file(ctx).write_text(json.dumps({"at": now, "job": job.id}), encoding="utf-8")
    if b.exists(SEL["close"], timeout=1_500):
        b.click(SEL["close"])
    url = capture_link(b, ctx, before) if _c(ctx, "instagram.capture_link", True) else ""
    row = {"id": job.id, "account": _c(ctx, "instagram.username", "") or _c(ctx, "engine.name", ""), "mode": "post",
           "posted_at": now, "post_url": url, "kind": kind, "media": len(files), "location": place,
           "collaborators": " ".join(added)}
    _append_posted(ctx, row)
    ctx.log.info(f"  shared{(' - ' + url) if url else ''} (proof: logs/{proof.name})")
    return {**row, "caption_seen": typed[:200]}


def check_post(row: dict, ctx) -> tuple[bool, str]:
    b = ctx.browser
    url = row.get("post_url")
    if not url:
        return False, "no post_url recorded"
    b.goto(url)
    time.sleep(3)
    if b.exists(SEL["unavailable"], timeout=2_000):
        return False, "Instagram says the post is not available"
    if not b.exists(SEL["live"], timeout=15_000):
        return False, "post page shows no media"
    return True, "live"


def doctor(cfg):
    user = cfg.get_path("instagram.username", "")
    per_day = cfg.get_path("limits.per_day", 0) or 0
    return [(True, f"instagram account: @{user}" if user else "instagram.username empty (post links not captured)", ""),
            (per_day <= 10, f"limits.per_day: {per_day}", "keep Instagram posting at 10 or fewer per day per account")]
