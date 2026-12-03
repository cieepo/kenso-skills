"""tiktok-poster - posts videos and photo carousels from inbox/ through TikTok Studio
in a real browser (your own logged-in profile). Built with kenso-skills
(https://github.com/cieepo/kenso-skills).

One job = one file or folder in inbox/:
    inbox/lamp-review.mp4  (+ lamp-review.txt caption, + lamp-review.json options)
    inbox/lamp-carousel/   (images 01.jpg 02.jpg ..., caption.txt, meta.json)

Options a job's .json / meta.json may set (all optional):
    mode            "post" | "draft" | "schedule"        (default: tiktok.default_mode)
    schedule_at     "2026-12-05 18:30"                    (local time, mode=schedule)
    hashtags        ["tiktokmademebuyit", "lamp"]         (added to the caption)
    visibility      "everyone" | "friends" | "only_me"
    product_id      "1729384756"                          (TikTok Shop product id - most exact)
    product_query   "sunset lamp"                         (search text when there is no id)
    product_title   "Sunset lamp"                         (name shown on the video, max 30 chars)
    ai_generated    true | false                          (the "AI-generated content" label)
    cover           "cover.jpg"                           (image next to the media / in the folder)
    fetched_at      ISO time the product data was fetched (freshness rule)

main.py does the rest (queue, state, limits, pace, login, failures, notifications).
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
    """Read one config value at import time (main.py reads LOGIN_URL before setup())."""
    try:
        from kenso_kit.config import load_config
        return load_config(ROOT / "config.yaml").get_path(path, default) or default
    except Exception:
        return default


NEEDS_BROWSER = True
NEEDS_FFMPEG = False
REQUIRES: list[str] = []

UPLOAD_URL = _boot_cfg("tiktok.upload_url", "https://www.tiktok.com/tiktokstudio/upload?from=creator_center")
LOGIN_URL = UPLOAD_URL
# Visible only when logged in: the upload page's "Select video" area / the avatar.
# Studio sidebar / upload area exist only when logged in (labels are translated: EN + PL here)
LOGGED_IN = ['[data-e2e="select_video_button"]', '[data-e2e="profile-icon"]',
             'role=button[name=/^(upload|prześlij)$/i]', 'role=button[name=/select (video|file)|wybierz (film|plik)/i]']

VIDEO_EXT = {".mp4", ".mov", ".webm", ".m4v"}
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp"}
MAX_PHOTOS = 35

# Every selector: 2-3 fallbacks, best first. VERIFY ON FIRST RUN (see AUTOMATION.md /
# the skill's references/selectors.md). Re-learn with browser-bot's site_map.py.
SEL = {
    "file_input":   ['input[type="file"][accept*="video"]', 'input[type="file"][accept*="image"]', 'input[type="file"]'],
    "select_btn":   ['[data-e2e="select_video_button"]', 'role=button[name=/select (video|file)/i]',
                     'button:has-text("Select")'],
    # Studio is translated (PL "Przesłano", DE "Hochgeladen"...): one fallback per language
    "upload_done":  ['[data-e2e="upload_status_container"]:has-text("Uploaded")',
                     '[data-e2e="upload_status_container"]:has-text("Przesłano")',
                     '[data-e2e="upload_status_container"]:has-text("Hochgeladen")',
                     r'text=/^\s*(Uploaded|Przesłano|Hochgeladen|Subido|Caricato)\b/i'],
    "upload_error": ['[data-e2e="upload_status_container"]:has-text("failed")',
                     '[data-e2e="upload_status_container"]:has-text("Nie udało")',
                     'text=/upload failed|couldn.t upload|nie udało się przesłać/i'],
    "caption":      ['[data-e2e="caption_container"] [contenteditable="true"]',
                     'div.public-DraftEditor-content[contenteditable="true"]',
                     'div[contenteditable="true"][role="combobox"]'],
    "suggest_list": ['[data-e2e="hashtag-suggestion-list"]', 'div[class*="mention-list" i]:visible', '[role="listbox"]:visible'],
    "suggest_item": ['[data-e2e="suggestion-item"]', '[role="option"]:visible', 'div[class*="mention-item" i]'],
    # info / "turn on content checks?" popups: close WITHOUT changing the user's settings
    "popup_ok":     ['[role="dialog"] >> role=button[name=/^(got it|not now|ok|dismiss|cancel|rozumiem|nie teraz|zamknij|anuluj)$/i]',
                     '[role="dialog"] button:has-text("Got it")', '[role="dialog"] button:has-text("Rozumiem")',
                     '[role="dialog"] button:has-text("Anuluj")',
                     # feature tooltips ("New editing features", not a dialog)
                     'button:has-text("Got it")', 'button:has-text("Rozumiem")'],
    "show_more":    ['[data-e2e="advanced_settings_container"] >> text=/show more|pokaż więcej/i',
                     'role=button[name=/^(show more|pokaż więcej)$/i]', '[data-e2e="advanced_settings_container"]'],
    "visibility":   ['[data-e2e="video_visibility_container"] [role="combobox"]',
                     'role=combobox[name=/who can (watch|view)/i]', '[data-e2e="video_visibility_container"] button'],
    "ai_switch":    ['[data-e2e="aigc_container"] [role="switch"]', 'role=switch[name=/ai.generated/i]',
                     'label:has-text("AI-generated") input[type="checkbox"]'],
    "ai_confirm":   ['[role="dialog"] >> role=button[name=/^(turn on|włącz)$/i]', '[role="dialog"] button:has-text("Turn on")'],
    "cover_edit":   ['[data-e2e="edit_cover_button"]', 'role=button[name=/edit cover/i]', 'text=/^\\s*Edit cover\\s*$/i'],
    "cover_tab":    ['role=tab[name=/upload cover/i]', '[role="dialog"] >> text=/^upload cover$/i'],
    "cover_input":  ['[role="dialog"] input[type="file"][accept*="image"]', '[role="dialog"] input[type="file"]'],
    "cover_ok":     ['[role="dialog"] >> role=button[name=/^(confirm|save|done)$/i]', '[role="dialog"] button:has-text("Confirm")'],
    "add_link":     ['[data-e2e="anchor_container"] >> role=button[name=/add/i]', 'role=button[name=/^\\+?\\s*add link$/i]',
                     'text=/^\\s*\\+?\\s*Add link\\s*$/i'],
    "link_products": ['role=option[name=/^products?$/i]', 'role=menuitem[name=/^products?$/i]', 'text=/^\\s*Products?\\s*$/'],
    "link_next":    ['[role="dialog"] >> role=button[name=/^next$/i]', '[role="dialog"] button:has-text("Next")'],
    "product_modal": ['[role="dialog"]:has-text("Add product links")', '[role="dialog"]:has-text("product")'],
    "product_tab_showcase":    ['role=tab[name=/showcase/i]', 'text=/^\\s*Showcase products\\s*$/i'],
    "product_tab_marketplace": ['role=tab[name=/marketplace/i]', 'text=/^\\s*Product marketplace\\s*$/i'],
    "product_search": ['[role="dialog"] input[type="search"]', '[role="dialog"] input[placeholder*="search" i]',
                       '[role="dialog"] input[type="text"]'],
    "product_row":  ['[role="dialog"] [data-e2e="product-item"]', '[role="dialog"] [role="row"]',
                     '[role="dialog"] tr:has(input[type="radio"])'],
    "row_pick":     ['input[type="radio"]', '[role="radio"]', 'input[type="checkbox"]'],
    "product_title": ['[role="dialog"] input[maxlength="30"]', '[role="dialog"] input[placeholder*="name" i]',
                      '[role="dialog"] input[type="text"]'],
    "product_add":  ['[role="dialog"] >> role=button[name=/^add$/i]', '[role="dialog"] button:has-text("Add")'],
    "product_chip": ['[data-e2e="anchor_container"] >> text=/product|shop/i', '[data-e2e="product-anchor"]',
                     'text=/1 product|product added/i'],
    "sched_radio":  ['[data-e2e="schedule_container"] input[type="radio"][value="schedule"]',
                     'input[type="radio"][value="schedule"]', 'role=radio[name=/^(schedule|zaplanuj)$/i]'],
    "sched_date":   ['[data-e2e="schedule_date"] input', 'input[placeholder*="date" i]', 'div[class*="date-picker" i] input'],
    "sched_time":   ['[data-e2e="schedule_time"] input', 'input[placeholder*="time" i]', 'div[class*="time-picker" i] input'],
    "calendar":     ['[data-e2e="calendar"]', 'div[class*="calendar" i]:visible', '[role="grid"]'],
    "cal_title":    ['[data-e2e="calendar"] [data-e2e="month-title"]', 'div[class*="calendar" i] [class*="title" i]',
                     '[role="grid"] [aria-live]'],
    "cal_next":     ['[data-e2e="calendar"] [data-e2e="next-month"]', 'div[class*="calendar" i] [class*="next" i]',
                     'role=button[name=/next month/i]'],
    "cal_prev":     ['[data-e2e="calendar"] [data-e2e="prev-month"]', 'div[class*="calendar" i] [class*="prev" i]',
                     'role=button[name=/previous month/i]'],
    "cal_day":      ['[data-e2e="calendar"] [data-e2e="day"]', 'div[class*="calendar" i] span[class*="day" i]', '[role="gridcell"]'],
    "time_col":     ['[data-e2e="time-picker"] [data-e2e="time-column"]', 'div[class*="time-picker" i] [class*="list" i]',
                     '[role="listbox"]'],
    "post":         ['[data-e2e="post_video_button"]', 'role=button[name=/^(post|schedule|opublikuj|zaplanuj)$/i]',
                     'button:has-text("Post")'],
    "post_now":     ['[role="dialog"] >> role=button[name=/^(post now|opublikuj teraz)$/i]',
                     '[role="dialog"] button:has-text("Post now")'],
    "draft":        ['[data-e2e="save_draft_button"]', 'role=button[name=/^(save )?draft|zapisz wersję roboczą$/i]',
                     'button:has-text("Draft")'],
    "success":      ['text=/your (video|post) (has been|is being) (uploaded|posted|published)/i',
                     'text=/manage your posts|video published|post scheduled|scheduled successfully/i',
                     'text=/(film|post|wideo) (został|zostanie) (opublikowan|przesłan|zaplanowan)|zarządzaj postami/i',
                     '[data-e2e="upload-success"]'],
    "draft_saved":  ['text=/saved (to|in) drafts|draft saved|zapisano (w )?wersj|wersja robocza zapisana/i',
                     '[data-e2e="draft-saved"]'],
    "post_error":   ['text=/couldn.t (post|upload)|failed to (post|publish)|something went wrong|coś poszło nie tak|nie udało się opublikować/i'],
    "post_links":   ['a[href*="/video/"]', 'a[href*="/photo/"]'],
    # post-publish check (check_posts.py)
    "live_video":   ['[data-e2e="browse-video"]', 'video', '[data-e2e="detail-photo"]'],
    "unavailable":  ['text=/video (is )?currently unavailable|this (video|post) (isn.t|is not) available|couldn.t find this/i'],
    "live_product": ['[data-e2e="product-anchor"]', 'a[href*="/view/product/"]', 'a[href*="shop"]'],
}


# ------------------------------------------------------------------ small helpers
def _c(ctx, path, default=None):
    value = ctx.cfg.get_path(path, default)
    return default if value is None else value


def _select_all_key() -> str:
    return "Meta+A" if sys.platform == "darwin" else "Control+A"


def _first_count(b, sels):
    """(selector, locator-all) of the first selector that matches something, else (None, None)."""
    for sel in sels:
        loc = b.page.locator(sel)
        try:
            if loc.count() > 0:
                return sel, loc
        except Exception:
            continue
    return None, None


def _dismiss_popups(b, wait_ms: int = 1_500) -> None:
    b.decline_cookies(wait_ms=500)
    for _ in range(3):
        if not b.exists(SEL["popup_ok"], timeout=wait_ms):
            return
        try:
            b.click(SEL["popup_ok"], timeout=2_000)
        except Exception:
            return


def _wait_enabled(b, sels, timeout_s: float):
    deadline = time.monotonic() + timeout_s
    while True:
        loc = b.find(sels, timeout=max(1_000, (deadline - time.monotonic()) * 1000))
        disabled = (loc.get_attribute("disabled") is not None or loc.get_attribute("aria-disabled") == "true"
                    or loc.get_attribute("data-disabled") == "true")
        if not disabled:
            return loc
        if time.monotonic() > deadline:
            raise TimeoutError(f"button stayed disabled for {timeout_s:.0f}s: {sels[0]}")
        time.sleep(1.0)


def _set_switch(b, sels, on: bool) -> None:
    loc = b.find(sels, timeout=8_000)
    try:
        current = loc.is_checked()
    except Exception:
        current = (loc.get_attribute("aria-checked") or "").lower() == "true"
    if current != on:
        loc.click()
        b._pause()
        if on and b.exists(SEL["ai_confirm"], timeout=2_000):
            b.click(SEL["ai_confirm"])


def _media(job) -> tuple[str, list[Path], Path | None]:
    """('video'|'photo', files, cover) for a file or folder job."""
    p = Path(job.get("path") or "")
    cover_name = job.get("cover")
    base = p if p.is_dir() else p.parent
    cover = (base / cover_name) if cover_name else None
    if cover is not None and not cover.exists():
        raise ValueError(f"cover image not found: {cover}")
    if p.is_dir():
        files = [Path(f) for f in (job.get("files") or [])]
        videos = [f for f in files if f.suffix.lower() in VIDEO_EXT]
        images = [f for f in files if f.suffix.lower() in IMAGE_EXT and (cover is None or f.name != cover.name)]
        if videos:
            return "video", videos[:1], cover
        if images:
            if len(images) > MAX_PHOTOS:
                raise ValueError(f"{len(images)} images - TikTok allows at most {MAX_PHOTOS}")
            return "photo", images, None
    elif p.suffix.lower() in VIDEO_EXT:
        return "video", [p], cover
    elif p.suffix.lower() in IMAGE_EXT:
        return "photo", [p], None
    raise SkipJob("no video or images for this job (put the media file next to its .txt/.json)")


def build_caption(job, ctx) -> str:
    text = str(job.get("caption") or "").strip()
    tags = job.get("hashtags") or []
    if isinstance(tags, str):
        tags = re.split(r"[\s,]+", tags)
    present = {t.lower() for t in re.findall(r"#(\w+)", text)}
    extra = [f"#{t.lstrip('#')}" for t in tags if t and t.lstrip("#").lower() not in present]
    append = str(_c(ctx, "tiktok.caption.append", "") or "").strip()
    parts = [text, " ".join(extra), append]
    caption = " ".join(p for p in parts if p).strip()
    limit = int(_c(ctx, "tiktok.caption.max_length", 4000))
    if len(caption) > limit:
        raise ValueError(f"caption is {len(caption)} characters, limit is {limit}")
    return caption


def _type_token(b, ctx, token: str) -> None:
    kb = b.page.keyboard
    for ch in token:
        if ord(ch) > 0xFFFF:
            kb.insert_text(ch)
        else:
            kb.type(ch, delay=b.pace.keystroke_ms() if b.pace else 0)


def _handle_suggestions(b, ctx, token: str) -> None:
    """After typing #tag / @user: pick the exact suggestion or close the list."""
    is_mention = token.startswith("@")
    mode = _c(ctx, "tiktok.caption.mentions_mode" if is_mention else "tiktok.caption.hashtags_mode",
              "pick" if is_mention else "plain")
    if not b.exists(SEL["suggest_list"], timeout=int(float(_c(ctx, "tiktok.caption.popup_wait_s", 2.5)) * 1000)):
        return
    if mode == "pick":
        _, items = _first_count(b, SEL["suggest_item"])
        want = token[1:].lower()
        if items is not None:
            for i in range(min(items.count(), 10)):
                item = items.nth(i)
                try:
                    words = re.findall(r"[@#]?([\w.]+)", item.inner_text(timeout=1_000).lower())
                except Exception:
                    continue
                if want in words:
                    item.click()
                    b._pause()
                    return
        ctx.log.info(f"  no exact suggestion for {token} - kept as plain text")
    key = str(_c(ctx, "tiktok.caption.close_key", "Escape"))
    if key.lower() == "escape":
        b.page.keyboard.press("Escape")
    time.sleep(0.3)


def type_caption(b, ctx, caption: str) -> str:
    editor = b.find(SEL["caption"], timeout=30_000)
    editor.click()
    b.page.keyboard.press(_select_all_key())
    b.page.keyboard.press("Backspace")          # TikTok pre-fills the file name
    for li, line in enumerate(caption.split("\n")):
        if li:
            b.page.keyboard.press("Shift+Enter")
        for part in re.split(r"(\s+)", line):
            if not part:
                continue
            if part.isspace():
                b.page.keyboard.type(" " * len(part))
            elif part[0] in "#@" and len(part) > 1:
                _type_token(b, ctx, part)
                _handle_suggestions(b, ctx, part)
            else:
                _type_token(b, ctx, part)
    b._pause()
    try:
        typed = editor.inner_text(timeout=2_000)
    except Exception:
        typed = ""
    probe = re.sub(r"\s+", " ", caption)[:25].strip()
    if probe and probe.lower() not in re.sub(r"\s+", " ", typed).lower():
        ctx.log.warning(f"  caption check: editor shows {typed[:60]!r}")
    return typed


# ------------------------------------------------------------------ steps
def wait_upload(b, ctx, kind: str) -> None:
    timeout = float(_c(ctx, "tiktok.upload_timeout_minutes", 15)) * 60
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if b.exists(SEL["upload_error"], timeout=300):
            raise RuntimeError("TikTok says the upload failed")
        if b.exists(SEL["upload_done"], timeout=700):
            return
        # language-independent: status card shows no "%" progress any more and Post is clickable
        try:
            card = b.page.locator('[data-e2e="upload_status_container"]').first
            post = b.page.locator('[data-e2e="post_video_button"]').first
            if card.count() and post.count() and "%" not in card.inner_text(timeout=500) \
                    and post.is_enabled() and post.get_attribute("aria-disabled") != "true":
                return
        except Exception:
            pass
        if kind == "photo" and b.exists(SEL["caption"], timeout=300):
            try:
                _wait_enabled(b, SEL["post"], 2)
                return
            except Exception:
                pass
        b.check_blockers()
        time.sleep(2)
    raise TimeoutError(f"upload not finished after {timeout / 60:.0f} min")


def set_cover(b, ctx, cover: Path) -> None:
    b.click(SEL["cover_edit"])
    if b.exists(SEL["cover_tab"], timeout=4_000):
        b.click(SEL["cover_tab"])
    b.upload(cover, input_selectors=SEL["cover_input"])
    time.sleep(2)
    b.click(SEL["cover_ok"])


def set_visibility(b, ctx, value: str) -> None:
    # The option order is the same in every UI language: Everyone / Friends / Only you.
    order = {"everyone": 0, "friends": 1, "only_me": 2, "private": 2}
    idx = order.get(str(value).lower().replace(" ", "_"))
    if idx is None:
        raise ValueError(f"unknown visibility {value!r} (use everyone, friends or only_me)")
    b.click(SEL["visibility"])
    b.wait_for(['[role="option"]', '[role="listbox"] [role="option"]'], timeout=8_000)
    options = b.page.locator('[role="option"]:visible')
    if options.count() < 3:
        raise RuntimeError(f"visibility list shows {options.count()} options, expected 3 - check selectors")
    options.nth(idx).click()
    b.pause()


def add_product(b, ctx, job) -> str:
    pid = str(job.get("product_id") or "").strip()
    query = pid or str(job.get("product_query") or job.get("product") or "").strip()
    b.click(SEL["add_link"])
    if b.exists(SEL["link_products"], timeout=4_000):
        b.click(SEL["link_products"])
        if b.exists(SEL["link_next"], timeout=2_000) and not b.exists(SEL["product_search"], timeout=800):
            b.click(SEL["link_next"])
    b.wait_for(SEL["product_modal"], timeout=20_000)
    tab = str(_c(ctx, "tiktok.product.tab", "") or "").lower()
    if tab in ("showcase", "marketplace") and b.exists(SEL[f"product_tab_{tab}"], timeout=2_000):
        b.click(SEL[f"product_tab_{tab}"])
    b.fill(SEL["product_search"], query)
    b.press("Enter")
    b.wait_for(SEL["product_row"], timeout=25_000)
    time.sleep(1.5)                                  # let the result list settle
    _, rows = _first_count(b, SEL["product_row"])
    if rows is None or rows.count() == 0:
        raise ValueError(f"no product found for {query!r}")
    pick = rows.filter(has_text=pid).first if pid else rows.first
    if pid and rows.filter(has_text=pid).count() == 0:
        raise ValueError(f"search for {pid} returned products, but none with that id")
    name = pick.inner_text(timeout=3_000).strip().split("\n")[0][:80]
    picked = False
    for sel in SEL["row_pick"]:
        box = pick.locator(sel).first
        if box.count() > 0:
            box.click(force=True)
            picked = True
            break
    if not picked:
        pick.click()
    b._pause()
    b.click(SEL["link_next"])
    title = str(job.get("product_title") or "").strip()[: int(_c(ctx, "tiktok.product.title_max", 30))]
    if title and b.exists(SEL["product_title"], timeout=4_000):
        b.fill(SEL["product_title"], title)
    b.click(SEL["product_add"])
    b.wait_gone(SEL["product_modal"], timeout=20_000)
    if not b.exists(SEL["product_chip"], timeout=6_000):
        raise RuntimeError("product link does not show on the post after adding it")
    return name


def _month_of(text: str) -> tuple[int, int] | None:
    text = text.strip()
    for fmt in ("%B %Y", "%b %Y", "%Y-%m", "%m/%Y", "%Y/%m", "%Y %B", "%Y %b"):
        try:
            d = dt.datetime.strptime(text, fmt)
            return d.year, d.month
        except ValueError:
            continue
    m = re.search(r"(\d{4})\D{1,3}(\d{1,2})", text)
    return (int(m.group(1)), int(m.group(2))) if m else None


def set_schedule(b, ctx, when: dt.datetime) -> None:
    b.click(SEL["sched_radio"])
    date_fmt = str(_c(ctx, "tiktok.schedule.date_format", "%Y-%m-%d"))
    # --- date
    inp = b.find(SEL["sched_date"])
    if inp.get_attribute("readonly") is None:
        inp.fill(when.strftime(date_fmt))
        b.press("Enter")
    else:
        inp.click()
        b.wait_for(SEL["calendar"], timeout=8_000)
        for _ in range(14):
            shown = _month_of(b.find(SEL["cal_title"]).inner_text())
            if shown is None:
                raise ValueError("cannot read the month in the date picker")
            if shown == (when.year, when.month):
                break
            b.click(SEL["cal_next"] if shown < (when.year, when.month) else SEL["cal_prev"])
        _, days = _first_count(b, SEL["cal_day"])
        clicked = False
        for i in range(days.count() if days is not None else 0):
            cell = days.nth(i)
            cls = (cell.get_attribute("class") or "") + " " + (cell.get_attribute("aria-disabled") or "")
            if cell.inner_text().strip() == str(when.day) and not re.search(r"disabled|outside|other|true", cls, re.I):
                cell.click()
                clicked = True
                break
        if not clicked:
            raise ValueError(f"day {when.day} is not selectable (TikTok allows {_c(ctx, 'tiktok.schedule.max_days_ahead', 10)} days ahead)")
        b._pause()
    # --- time (TikTok offers 5-minute steps)
    tin = b.find(SEL["sched_time"])
    hh, mm = when.hour, when.minute
    if tin.get_attribute("readonly") is None:
        tin.fill(f"{hh:02d}:{mm:02d}")
        b.press("Enter")
    else:
        tin.click()
        _, cols = _first_count(b, SEL["time_col"])
        if cols is None or cols.count() < 2:
            raise ValueError("time picker columns not found")
        cols.nth(0).get_by_text(f"{hh:02d}", exact=True).first.click()
        b._pause()
        cols.nth(1).get_by_text(f"{mm:02d}", exact=True).first.click()
        b._pause()
    shown_d, shown_t = b.find(SEL["sched_date"]).input_value(), b.find(SEL["sched_time"]).input_value()
    if f"{hh:02d}:{mm:02d}" not in shown_t or str(when.day) not in shown_d:
        raise ValueError(f"schedule shows {shown_d} {shown_t}, wanted {when:%Y-%m-%d %H:%M}")


def _parse_when(job, ctx) -> dt.datetime:
    raw = str(job.get("schedule_at") or "").strip()
    if not raw:
        raise ValueError("mode is schedule but schedule_at is empty (use \"2026-12-05 18:30\")")
    when = dt.datetime.fromisoformat(raw.replace("T", " "))
    when = when.replace(second=0, microsecond=0)
    if when.minute % 5:                                   # round up to the next 5 minutes
        when += dt.timedelta(minutes=5 - when.minute % 5)
    now = dt.datetime.now()
    lo = now + dt.timedelta(minutes=int(_c(ctx, "tiktok.schedule.min_minutes_ahead", 20)))
    hi = now + dt.timedelta(days=int(_c(ctx, "tiktok.schedule.max_days_ahead", 10)))
    if not lo <= when <= hi:
        raise SkipJob(f"schedule_at {when:%Y-%m-%d %H:%M} must be between {lo:%Y-%m-%d %H:%M} and {hi:%Y-%m-%d %H:%M}")
    return when


def _check_fresh(job, ctx) -> None:
    fetched = job.get("fetched_at")
    if not fetched:
        return
    max_h = float(_c(ctx, "tiktok.max_data_age_hours", 48))
    age = dt.datetime.now() - dt.datetime.fromisoformat(str(fetched))
    if age > dt.timedelta(hours=max_h):
        raise SkipJob(f"product data is {age.total_seconds() / 3600:.0f}h old (max {max_h:g}h) - refresh it first")


# ------------------------------------------------------------------ posted log + gap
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
    fields = ["id", "account", "mode", "posted_at", "scheduled_for", "post_url", "product", "media", "kind"]
    new = not p.exists()
    with p.open("a", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        if new:
            w.writeheader()
        w.writerow(row)


def _last_post_file(ctx) -> Path:
    return ctx.root / "state" / "last_post.json"


def _gap_left_s(ctx) -> float:
    f = _last_post_file(ctx)
    if not f.exists():
        return 0.0
    try:
        last = dt.datetime.fromisoformat(json.loads(f.read_text(encoding="utf-8"))["at"])
    except Exception:
        return 0.0
    gap = dt.timedelta(minutes=float(_c(ctx, "tiktok.min_gap_minutes", 120)))
    return max(0.0, (last + gap - dt.datetime.now()).total_seconds())


def capture_link(b, ctx, before: set[str]) -> str:
    url = str(_c(ctx, "tiktok.posts_url", "https://www.tiktok.com/tiktokstudio/content"))
    user = str(_c(ctx, "tiktok.username", "") or "").lstrip("@")
    deadline = time.monotonic() + float(_c(ctx, "tiktok.capture_wait_s", 120))
    while True:
        b.goto(url)
        time.sleep(3)
        _, links = _first_count(b, SEL["post_links"])
        for i in range(min(links.count(), 15) if links is not None else 0):
            href = links.nth(i).get_attribute("href") or ""
            if href.startswith("/"):
                href = "https://www.tiktok.com" + href
            href = href.split("?")[0]
            if href and href not in before and (not user or f"@{user}".lower() in href.lower() or "tiktok.com" not in href):
                return href
        if time.monotonic() > deadline:
            return ""
        time.sleep(12)


# ------------------------------------------------------------------ engine hooks
def setup(ctx) -> None:
    b = ctx.browser
    b.page.on("dialog", lambda d: d.accept())          # "leave site?" after a dry run
    if ctx.dry_run or getattr(ctx.args, "only", None):
        return
    left = _gap_left_s(ctx)
    if left > 0:
        ctx.cfg.setdefault("limits", {})["per_run"] = 0  # stop cleanly: the gap is not over yet
        nxt = dt.datetime.now() + dt.timedelta(seconds=left)
        ctx.log.info(f"last post was too recent (min_gap_minutes) - next post allowed after {nxt:%H:%M}")
        return
    jitter = _c(ctx, "tiktok.start_jitter_minutes", [0, 0]) or [0, 0]
    if not sys.stdin.isatty() and float(jitter[1]) > 0:   # only for scheduled runs, not double-click
        wait = random.uniform(float(jitter[0]), float(jitter[1])) * 60
        ctx.log.info(f"scheduled run: waiting {wait / 60:.1f} min so accounts never post at the same minute")
        time.sleep(wait)


def process(job, ctx) -> dict | None:
    b = ctx.browser
    kind, files, cover = _media(job)
    mode = str(job.get("mode") or _c(ctx, "tiktok.default_mode", "post")).lower()
    if mode not in ("post", "draft", "schedule"):
        raise ValueError(f"unknown mode {mode!r} (post, draft or schedule)")
    _check_fresh(job, ctx)
    when = _parse_when(job, ctx) if mode == "schedule" else None
    caption = build_caption(job, ctx)
    wants_product = bool(job.get("product_id") or job.get("product_query") or job.get("product"))
    ctx.log.info(f"  {kind} x{len(files)}, mode {mode}, product: {'yes' if wants_product else 'no'}")

    b.goto(UPLOAD_URL)
    _dismiss_popups(b)
    b.upload(files, input_selectors=SEL["file_input"], click_selectors=SEL["select_btn"], timeout=30_000)
    wait_upload(b, ctx, kind)
    _dismiss_popups(b, wait_ms=3_000)   # e.g. "Turn on automatic content checks?" -> Cancel
    typed = type_caption(b, ctx, caption)

    if cover is not None and kind == "video":
        set_cover(b, ctx, cover)
    product = ""
    if wants_product:
        try:
            product = add_product(b, ctx, job)
            ctx.log.info(f"  product link added: {product[:50]}")
        except Exception as exc:
            if _c(ctx, "tiktok.product.required", True):
                raise
            ctx.log.warning(f"  product link skipped: {exc}")
    if b.exists(SEL["show_more"], timeout=1_500):
        b.click(SEL["show_more"])
    vis = job.get("visibility") or _c(ctx, "tiktok.visibility", "everyone")
    if str(vis).lower() != "everyone":
        set_visibility(b, ctx, vis)
    ai_label = job.get("ai_generated")
    ai_label = _c(ctx, "tiktok.ai_generated_label", False) if ai_label in (None, "") else str(ai_label).lower() in ("1", "true", "yes")
    if ai_label:
        _set_switch(b, SEL["ai_switch"], True)
    if when is not None:
        set_schedule(b, ctx, when)

    final = SEL["draft"] if mode == "draft" else SEL["post"]
    _wait_enabled(b, final, float(_c(ctx, "tiktok.upload_timeout_minutes", 15)) * 60)
    if ctx.dry_run:
        shot = b.screenshot(f"{job.id}_dryrun_ready", full_page=True)
        ctx.log.info(f"  dry run: everything filled, stopped before {mode.upper()} - see logs/{shot.name}")
        return {"dry_run": True, "mode": mode}
    if _c(ctx, "require_approval", False):
        shot = b.screenshot(f"{job.id}_approval", full_page=True)
        question = f"TikTok {mode} {job.id}?\n{caption[:300]}" + (f"\nProduct: {product}" if product else "")
        if not ask_approval(question, timeout_minutes=float(_c(ctx, "tiktok.approval_timeout_minutes", 30)), image=shot):
            raise SkipJob("not approved (run retry-failed to queue it again)")
    left = _gap_left_s(ctx)
    if left > 0:
        ctx.log.info(f"  waiting {left / 60:.1f} min (min_gap_minutes between posts)")
        time.sleep(left)

    before = known_urls(ctx)
    b.click(final)
    if mode != "draft" and b.exists(SEL["post_now"], timeout=4_000):
        b.click(SEL["post_now"])                          # "content check still running - post now?"
    deadline = time.monotonic() + 180
    ok = SEL["draft_saved"] if mode == "draft" else SEL["success"]
    while not b.exists(ok, timeout=1_500):
        if b.exists(SEL["post_error"], timeout=300):
            raise RuntimeError("TikTok showed an error after clicking " + mode)
        if mode != "draft" and "/tiktokstudio/content" in b.page.url:
            break
        if time.monotonic() > deadline:
            raise TimeoutError(f"no confirmation after {mode} (check the account by hand before retrying)")
    proof = b.screenshot(f"{job.id}_{mode}_done")
    now = dt.datetime.now().isoformat(timespec="seconds")
    _last_post_file(ctx).write_text(json.dumps({"at": now, "job": job.id}), encoding="utf-8")
    url = capture_link(b, ctx, before) if mode == "post" and _c(ctx, "tiktok.capture_link", True) else ""
    row = {"id": job.id, "account": _c(ctx, "tiktok.username", "") or _c(ctx, "engine.name", ""), "mode": mode,
           "posted_at": now, "scheduled_for": when.isoformat(timespec="minutes") if when else "", "post_url": url,
           "product": product, "media": len(files), "kind": kind}
    _append_posted(ctx, row)
    ctx.log.info(f"  {mode} OK{(' - ' + url) if url else ''} (proof: logs/{proof.name})")
    return {**row, "caption_seen": typed[:200]}


# ------------------------------------------------------------------ post-publish check
def check_post(row: dict, ctx) -> tuple[bool, str]:
    """Open a posted URL; (ok, note). Used by check_posts.py."""
    b = ctx.browser
    url = row.get("post_url")
    if not url:
        return False, "no post_url recorded"
    b.goto(url)
    time.sleep(3)
    if b.exists(SEL["unavailable"], timeout=2_000):
        return False, "TikTok says the post is unavailable"
    if not b.exists(SEL["live_video"], timeout=15_000):
        return False, "post page shows no video/photos"
    if row.get("product") and _c(ctx, "post_check.require_product", True):
        if not b.exists(SEL["live_product"], timeout=8_000):
            return False, "post is live but the product link is missing"
    return True, "live" + (" with product link" if row.get("product") else "")


def doctor(cfg):
    out = []
    user = cfg.get_path("tiktok.username", "")
    out.append((True, f"tiktok account: @{user}" if user else "tiktok.username empty (post links will not be captured reliably)", ""))
    mode = cfg.get_path("tiktok.default_mode", "post")
    out.append((mode in ("post", "draft", "schedule"), f"default_mode: {mode}", "use post, draft or schedule"))
    per_day = cfg.get_path("limits.per_day", 0) or 0
    out.append((per_day <= 10, f"limits.per_day: {per_day}", "keep TikTok posting at 10 or fewer per day per account"))
    return out
