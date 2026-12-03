---
name: tiktok-poster
description: Build an engine that posts videos and photo carousels to TikTok from a folder, through TikTok Studio in the user's own logged-in browser - captions with hashtags and mentions, TikTok Shop affiliate product links, schedule, draft, visibility, AI-generated label, several accounts, approval before posting, and a check that posts are live. Use when the user wants to auto-post / schedule / bulk upload to TikTok, post TikTok Shop affiliate videos, run several TikTok accounts, "post my videos every day", or stop uploading to TikTok by hand.
---

# tiktok-poster - post to TikTok from a folder, zero usage after setup

The engine watches `inbox/`: every video file or image folder is one post. It opens
TikTok Studio (https://www.tiktok.com/tiktokstudio/upload) in its own Chrome profile
(the user logged in once by hand), uploads, types the caption, adds the product link,
sets options and posts like a person. Claude builds and tests it once; afterwards it
runs by double-click or schedule at zero Claude usage. No API key needed.

Read `<skills>/automate/references/conventions.md` first if not read this session.

## Workflow

### 1. Understand (skip what you know)
- Accounts: how many, the @name of each. Own accounts only.
- Content: videos, photo carousels, or both. Where the files come from (another engine's
  `output/`, e.g. `video-factory` / `slide-maker`, or the user drops them).
- Post now, save as draft, or schedule? TikTok Shop affiliate (product link per post)?
- AI-generated content (faceless / AI video) -> the AI label must be on.
- Approval before posting wanted (Telegram YES/NO with screenshot)?

### 2. Scaffold one engine per account
```bash
python "<skills>/automate/scripts/new_engine.py" tiktok-<account> --browser --queue inbox \
    --desc "Posts inbox/ to TikTok @<account>" --skill tiktok-poster \
    --set limits.per_run=1 --set limits.per_day=3 --set schedule.active_hours=09:00-22:00
```
This copies `engine.py` and `check_posts.py` (post-publish check) and appends the
`tiktok:` and `post_check:` sections. Give every account its own `active_hours` window.
Then set `tiktok.username` in config.yaml.
- `inbox-examples/README.txt` -> its text goes into the engine's README.md section
  "How to add a post". Never put a README or other loose `.txt` into `inbox/`: every
  file there is a job.
More accounts: see `references/multi-account.md` (separate folders, staggered windows).

### 3. Verify selectors on the real site (first run, once)
TikTok changes its UI often. All selectors in `engine.py` `SEL` are marked
"verify on first run". After the user has logged in (`login.bat`), map the upload page
and compare - procedure in `references/selectors.md`. Fix only what differs, record
the result with the date in AUTOMATION.md.

### 4. Test (cheap, in this order)
1. `setup.bat` -> `python main.py doctor`
2. `login.bat` - the USER logs in by hand (password never touches the engine).
3. One real job in `inbox/` with `"mode": "draft"` or `"visibility": "only_me"`.
4. `python main.py run --dry-run --once` -> open the `logs/*_dryrun_ready_*.png`
   screenshot: file uploaded, caption, product chip, label, schedule all filled.
5. `python main.py run --once` (draft or only_me) -> user confirms it in the app.
6. Then a real post; then `python check_posts.py` after `post_check.after_minutes`.

### 5. Hand over
- README.md: how to add a post (file + `.txt` caption + optional `.json`, see
  `templates/inbox-examples/README.txt`), double-click `run.bat`, where proof goes
  (`output/posted.csv`, `logs/*_done_*.png`), what a ping means.
- AUTOMATION.md: flow, the verified selector table, account, limits, known issues.
- Offer `autopilot`: run every 2-4 h inside active hours with `per_run: 1`, and
  `check_posts.py` an hour later. Update HQ.md via `hq`.

## What the engine does (engine.py)
1. Media from the job: video file, or folder of images (carousel, max 35, name order).
2. Upload via the hidden file input (fallback: file chooser), wait for "Uploaded".
3. Caption: clears TikTok's pre-filled file name, types word by word at human pace.
   After each `#tag` / `@user` the suggestion list opens: `hashtags_mode: plain` closes
   it (Escape) and keeps the text; `pick` clicks the exact suggestion (mentions default
   to `pick`, and fall back to plain text when the exact user is not listed).
4. Optional cover image, product link (Add link -> Products -> search id/name -> pick
   -> Next -> product title -> Add, then checks the chip is shown), visibility,
   AI-generated label, schedule date/time (calendar + time picker, 5-min steps).
5. `--dry-run`: full screenshot, stop before Post / Save draft.
   `require_approval: true`: screenshot + Telegram YES/NO, no answer = not posted.
6. Post / Schedule / Save draft, confirm "Post now" if TikTok asks, wait for success,
   screenshot proof, then read the new post URL from `tiktok.posts_url` and append a row
   to `output/posted.csv`.
7. Safety: `min_gap_minutes` between posts, daily cap, active hours, random start
   delay for scheduled runs, freshness check (`fetched_at`), CAPTCHA/verification ->
   pings the user and waits (never solves it).

## Rules
- Conservative limits: new accounts 1-2 posts/day, never more than ~10/day/account.
- Never reuse an id (file name) for a different post; done jobs are never re-posted.
- Faceless / AI-made content: keep `ai_generated_label: true` (TikTok policy).
- Affiliate: the product must be in the user's showcase or allowed for their account;
  the engine searches, it does not sign up for programs.
- Official TikTok Content Posting API is only an option: `references/official-api.md`.

## References
- `references/selectors.md` - every step's selectors, verify + re-learn procedure
- `references/multi-account.md` - several accounts, staggering, caps, warm-up
- `references/official-api.md` - when and how to use the Content Posting API instead
- `templates/engine.py`, `templates/check_posts.py`, `templates/config-snippet.yaml`,
  `templates/inbox-examples/`
