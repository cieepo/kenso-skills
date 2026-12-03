---
name: instagram-poster
description: Build an engine that posts Reels, photos and carousels to Instagram from a folder, through instagram.com in the user's own logged-in browser - caption with hashtags, crop/aspect, location, collaborators, several accounts, approval before sharing, and a check that posts are live. Use when the user wants to auto-post / bulk upload / schedule Instagram Reels or carousels, post to several Instagram accounts, "post this folder to Instagram every day", or stop uploading to Instagram by hand.
---

# instagram-poster - post to Instagram from a folder, zero usage after setup

The engine watches `inbox/`: every video, image or image folder is one post. It opens
instagram.com in its own Chrome profile (user logged in once by hand), runs the create
flow like a person (New post -> Select from computer -> crop -> Next -> Next ->
caption -> location / collaborators -> Share), confirms "shared", saves proof and the
post URL. Claude builds and tests it once; afterwards it runs at zero Claude usage.
No API key needed.

Read `<skills>/automate/references/conventions.md` first if not read this session.

## Workflow

### 1. Understand (skip what you know)
- Accounts (@names), own accounts only. Personal, creator or business - any works on web.
- Content: Reels (video), single photos, carousels (up to 20 images/videos).
- Where files come from (`video-factory`, `slide-maker`, `caption-writer` output, or by hand).
- Aspect wanted (4:5 portrait is best for photo feed; Reels stay 9:16 with `original`).
- Location / collaborator per post? Approval before sharing?
- Timing: instagram.com has no scheduler. Posts go out when the engine runs, so
  timing = `autopilot` schedule + `active_hours` + `min_gap_minutes`.

### 2. Scaffold one engine per account
```bash
python "<skills>/automate/scripts/new_engine.py" instagram-<account> --browser --queue inbox \
    --desc "Posts inbox/ to Instagram @<account>" --skill instagram-poster \
    --set limits.per_run=1 --set limits.per_day=3 --set schedule.active_hours=10:00-22:00
```
This copies `engine.py` and `check_posts.py` and appends the `instagram:` / `post_check:`
sections. Give every account its own `active_hours` window. Set `instagram.username`.
Put the text of `templates/inbox-examples/README.txt` into README.md ("How to add a
post"); never put loose `.txt` files into `inbox/` (each file there is a job).
More accounts: same pattern as `tiktok-poster` `references/multi-account.md` - one
folder and one profile per account, different time windows, never the same file on
two accounts.

### 3. Verify selectors once (first run)
All selectors in `engine.py` `SEL` are "verify on first run". After `login.bat`, follow
`references/selectors.md` (map with browser-bot's `site_map.py --pause` while the
create dialog is open). Record the verified table in AUTOMATION.md with the date.

### 4. Test (cheap, in this order)
1. `setup.bat` -> `python main.py doctor`; `login.bat` (the USER logs in by hand; handle
   "Save login info?" / notifications prompts there once).
2. One job in `inbox/`, `python main.py run --dry-run --once` -> check the
   `logs/*_dryrun_ready_*.png`: media, crop, caption, location, collaborators.
3. `python main.py run --once` on a test post the user is happy to keep (or delete
   after). Then `python check_posts.py`.

### 5. Hand over
README.md (how to add a post, double-click `run.bat`, proof in `output/posted.csv` and
`logs/*_shared_*.png`), AUTOMATION.md (flow, verified selectors, limits). Offer
`autopilot` (every 3-4 h inside active hours, `per_run: 1`; `check_posts.py` 1 h later)
and `hq`.

## What the engine does (engine.py)
1. Media: video -> Reel, image -> photo, folder -> carousel (name order, max 20).
2. New post (+ "Post" submenu when shown) -> file input -> OK on the "shared as reels" note.
3. Optional aspect (`original`, `1:1`, `4:5`, `16:9`) -> Next -> Next.
4. Caption typed at human pace; hashtag/mention suggestion lists are closed by the
   next space (`close_key: Space`). Escape is avoided: in the create dialog it can open
   "Discard post?" - if that ever appears, the engine clicks Cancel. Checks 2200 chars
   and max 30 hashtags before starting.
5. Optional location (first result containing the place name) and collaborators
   (exact username only).
6. `--dry-run`: screenshot and stop before Share. `require_approval`: Telegram YES/NO.
7. Share -> wait for "Your post/reel has been shared" (up to `share_timeout_minutes`),
   proof screenshot, then read the newest non-pinned post link from the profile and
   append to `output/posted.csv`. `check_posts.py` later confirms the post page is live.
8. Safety: min gap between posts, daily cap, active hours, random start delay on
   scheduled runs, freshness check (`fetched_at`), CAPTCHA / "confirm it's you" ->
   ping + wait for the human, never solved by the engine.

## Rules
- New accounts: 1 post/day for the first weeks; established: 2-3; never > ~10.
- No follow/like/comment automation in this engine - posting only.
- Never reuse a job id (file/folder name) for a different post.
- Meta Graph API (Instagram Content Publishing) is only an option:
  `references/official-api.md`.

## References
- `references/selectors.md` - selectors per step, verify + re-learn procedure
- `references/official-api.md` - Graph API / Meta Business Suite alternatives
- `templates/engine.py`, `templates/check_posts.py`, `templates/config-snippet.yaml`,
  `templates/inbox-examples/`
