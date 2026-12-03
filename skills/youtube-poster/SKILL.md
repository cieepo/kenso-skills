---
name: youtube-poster
description: Build an engine that uploads YouTube Shorts and videos from a folder through YouTube Studio in the user's own logged-in browser - title, description, tags, made-for-kids answer, altered/AI content disclosure, thumbnail, public/unlisted/private or scheduled, several channels, approval before publishing, and a check that videos are live. Use when the user wants to auto-upload / bulk upload / schedule YouTube Shorts or videos, run several YouTube channels, "post my shorts every day", or stop uploading to YouTube by hand.
---

# youtube-poster - upload to YouTube from a folder, zero usage after setup

The engine watches `inbox/`: every video (plus its `.txt` / `.json`) is one upload. It
opens YouTube Studio's upload dialog (studio.youtube.com) in its own Chrome profile
(the user logged in once by hand), fills Details -> Video elements -> Checks ->
Visibility like a person, saves, and records the video link. Claude builds and tests it
once; afterwards it runs at zero Claude usage. No API key needed.

Read `<skills>/automate/references/conventions.md` first if not read this session.

## Workflow

### 1. Understand (skip what you know)
- Channels: which, and are several channels under one Google account (brand accounts)?
  Get each channel id (`UC...`, in the Studio URL).
- Shorts (vertical, max 3 min) or long videos? Titles/descriptions ready or from
  `caption-writer`? Tags? Thumbnails (only verified channels can upload custom ones)?
- Publish now (public / unlisted / private) or `schedule_at`?
- Made for kids (almost always "no" for product content) and realistic AI content
  (-> `altered_content: true`).

### 2. Scaffold one engine per channel
```bash
python "<skills>/automate/scripts/new_engine.py" youtube-<channel> --browser --queue inbox \
    --desc "Uploads inbox/ to YouTube channel <channel>" --skill youtube-poster \
    --set limits.per_run=2 --set limits.per_day=5
```
This copies `engine.py` and `check_posts.py` and appends the `youtube:` / `post_check:`
sections. Set `youtube.channel_id` (the engine opens
`/channel/<id>/videos/upload?d=ud`, so it always uploads to the right channel even
when one Google account owns several). README.md "How to add a video" = text of
`templates/inbox-examples/README.txt`.
Several channels under ONE Google account may share one login, but still use one engine
folder per channel and never run two of them at the same moment with the same profile.
Different Google accounts: one profile each (`login.bat` per folder).

### 3. Verify selectors once
`references/selectors.md`: map the upload dialog with browser-bot's `site_map.py
--pause` after the user picks a test file. Studio language matters for the schedule
date/time text: set `youtube.schedule.date_format` / `time_format` to what the
dialog shows (or ask the user to use English (US) in Studio settings).

### 4. Test (cheap, in this order)
1. `setup.bat` -> `python main.py doctor`; `login.bat` (user logs in, picks the channel
   once if asked).
2. One job with `"visibility": "private"`: `python main.py run --dry-run --once`.
   Note: YouTube starts uploading as soon as the file is chosen, so a dry run leaves a
   **private draft** in Studio - tell the user, they can delete it.
3. `python main.py run --once` (private) -> user checks it in Studio.
4. Then public/scheduled; `python check_posts.py` after `post_check.after_minutes`.

### 5. Hand over
README.md (how to add a video, `run.bat`, proof in `output/posted.csv` +
`logs/*_saved_*.png`, what pings mean), AUTOMATION.md (verified selectors, channel id,
limits). Offer `autopilot` (e.g. twice a day) and `hq`.

## What the engine does (engine.py)
1. Title = `.json` title or line 1 of `.txt`; description = rest; removes `<` `>`;
   checks 100 / 5000 / 500-char limits before starting; optional `#Shorts`.
2. Opens the upload dialog (direct URL, fallback Create -> Upload videos), sets the file.
   Daily-limit message -> stops the run with "human needed" (exit 2, job stays pending).
3. Types title and description at human pace, optional thumbnail, made-for-kids
   radio, Show more -> altered-content radio + tags.
4. Next x3 -> visibility radio, or Schedule -> date + time typed in the account's format
   and verified.
5. Waits until "Uploading NN%" is gone. `--dry-run`: screenshot, stop before Save.
   `require_approval`: Telegram YES/NO (no = video stays a private draft).
6. Save / Publish / Schedule -> share dialog -> link (`youtu.be/<id>`) saved to
   `output/posted.csv`. `check_posts.py` later opens each watch page.
7. Safety: min gap between uploads, daily cap (unverified channels: YouTube caps
   ~15/day), active hours, random start delay, freshness check, CAPTCHA / "verify it's
   you" -> ping + wait.

## Rules
- Answer "made for kids" truthfully; product/affiliate content is not for kids.
- Realistic AI / altered video -> `altered_content: true` (YouTube policy).
- Affiliate links in descriptions need a disclosure line (`description_append`).
- YouTube Data API is only an option: `references/official-api.md`.

## References
- `references/selectors.md` - selectors per step, verify + re-learn
- `references/official-api.md` - YouTube Data API v3 alternative
- `templates/engine.py`, `templates/check_posts.py`, `templates/config-snippet.yaml`,
  `templates/inbox-examples/`
