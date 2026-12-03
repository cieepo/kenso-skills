---
name: ai-video-bot
description: Build an engine that generates AI videos on web video generators (OpenAI Sora, Google Flow / Veo, Gemini, Kling, Runway, Hailuo/MiniMax and similar) from a queue, in a real browser with the user's own account and credits - text-to-video and image-to-video, option setting (aspect, duration, model), long waits, download, QA and credit/limit awareness, no API keys. Use when the user wants many AI video clips, "generate videos in Sora/Veo/Kling automatically", faceless b-roll, product animations from photos, or is tired of prompting video tools by hand.
---

# ai-video-bot - one queue, any AI video website

The engine reads `jobs.csv` and drives the chosen site like a person: open the create
page, read credits, set aspect/duration/model, attach a start image (optional), paste the
prompt, submit, wait (1-15+ min), download the newest video, check it with ffprobe, save
`output/<id>_<lang>_<NN>_<WxH>.mp4`. One generic flow + one adapter (URL, selectors,
text patterns) per site in `templates/engine.py`. Zero Claude usage per video.

## Workflow

### 1. Understand
- Which site and plan (credits per video, daily caps, max duration, aspect options).
  Check the user's plan page together; set `limits.per_day` below the plan's cap.
- Text-to-video or image-to-video (start frames from `chatgpt-images` or product photos).
- How many clips per day; what happens next (video-factory adds voice/subs/music; posters).

### 2. Scaffold
```bash
python "<skills>/automate/scripts/new_engine.py" <name> --browser --ffmpeg --desc "Makes AI videos on <site>" \
    --skill ai-video-bot --set pace.job_delay=[60,180] --set limits.per_run=5
```
`--skill` copies `templates/engine.py`, `templates/jobs.csv` and appends
`templates/config.yaml`. Then set `video_site.site` in config.yaml and edit `jobs.csv`.

### 3. Learn the site once (mandatory - adapters are "verify on first run")
1. `python main.py login` - the USER logs in by hand.
2. Map the create page and, after one manual generation, the results area with
   browser-bot's `site_map.py` (commands in `references/adapters.md`).
3. Put corrected selectors in `video_site.selectors` in config.yaml (no code edit) or in
   `ADAPTERS[...]`; note `newest_first` if new videos appear at the top of the list.
4. Record the table + date in AUTOMATION.md.

### 4. Test
1. `python main.py doctor`
2. `python main.py run --dry-run --once` -> options set + prompt typed, NOT submitted;
   Read `logs/<id>_ready_*.png`.
3. `python main.py run --once` -> one real video (costs credits - tell the user first).
4. `python main.py run --limit 2`, hand over.

### 5. Hand over
README: one row per clip, where videos land, what credit pauses mean. AUTOMATION.md:
site, adapter selectors, plan limits, typical generation time. Offer `video-factory`
(stitch clips, voice, subtitles, music) and `autopilot` (it resumes after pauses).

## What the engine handles
- Resume: rows whose videos are on disk are skipped; raw downloads in `work/<id>/`.
- Credits: reads the visible credit count (`credits` selector); below `min_credits` ->
  pause. "Out of credits / limit reached" text that appears after submitting -> pause for
  `limit_pause_hours`, one ping, exit 2; later runs inside the pause stop quietly (exit 0).
  Permanent upgrade banners are ignored (only new text after submit is checked).
- Refusals (content policy) -> job failed with the site's message.
- Finished = result count grew + busy indicator gone + video has a source. Optional
  `reload_every_min` for sites that only show results after a refresh.
- Download: the video's own download button/menu, else the video source with the page's
  cookies (blob: sources are read inside the page).
- QA: playable, min length, portrait when 9:16 was asked.

## Rules
- Own account, own credits; never rotate accounts to dodge limits; human pace.
- Never solve CAPTCHAs, never store passwords (kit pauses and pings).
- Each site = its own engine folder + browser profile.
- Prompts: one shot per clip, camera move + subject + light + "no text"; see
  `references/adapters.md` "Video prompts". Follow each site's content rules (no real
  people's likeness without consent).

## References
- `references/adapters.md` - adding/fixing an adapter, site notes, async (queue-many) sites, video prompts
- `templates/` - engine.py (ADAPTERS + flow), config.yaml snippet, example jobs.csv
