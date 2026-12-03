# TikTok Studio selectors - verify on first run

All selectors live in `engine.py` `SEL`, 2-3 fallbacks each, best first
(`data-e2e` > role + name > text > CSS). They were written from TikTok Studio's
known structure and tested against a local mock of the flow, **not** against the live
site on the day you build. TikTok ships UI changes often: verify once per new engine,
then whenever a run fails at a step.

| Step | Key | Primary | Notes |
|---|---|---|---|
| Logged in | `LOGGED_IN` | `[data-e2e="select_video_button"]` | upload page only shows it when logged in |
| File | `file_input` | `input[type="file"][accept*="video"]` | hidden input; `set_input_files` ignores `accept`, so images work too |
| Uploaded | `upload_done` | `[data-e2e="upload_status_container"]:has-text("Uploaded")` | photo posts may skip this text; engine then waits for an enabled Post button |
| Caption | `caption` | `[data-e2e="caption_container"] [contenteditable="true"]` | Draft.js editor, pre-filled with the file name |
| Suggestions | `suggest_list` / `suggest_item` | `[data-e2e="hashtag-suggestion-list"]` / `[role="option"]` | opens after `#` or `@` |
| Show more | `show_more` | text "Show more" in advanced settings | reveals AI label, comments, etc. |
| Visibility | `visibility` | `[data-e2e="video_visibility_container"] [role="combobox"]` | options "Everyone" / "Friends" / "Only you" |
| AI label | `ai_switch` | `[data-e2e="aigc_container"] [role="switch"]` | may ask to confirm "Turn on" |
| Cover | `cover_edit` / `cover_tab` / `cover_input` / `cover_ok` | "Edit cover" -> "Upload cover" | optional |
| Product link | `add_link` -> `link_products` -> `link_next` | "Add link" -> "Products" -> "Next" | opens "Add product links" |
| Product search | `product_search` / `product_row` / `row_pick` | search input in the dialog, rows with a radio | search by product id (exact) or name |
| Product title | `product_title` / `product_add` | 30-char input, "Add" | chip `product_chip` must appear afterwards |
| Schedule | `sched_radio` / `sched_date` / `sched_time` | radio "Schedule", date + time inputs | inputs are read-only pickers: calendar (`calendar`, `cal_title`, `cal_next`, `cal_day`) and two time columns (`time_col`) |
| Post | `post` | `[data-e2e="post_video_button"]` | label becomes "Schedule" in schedule mode |
| Post now | `post_now` | dialog "Post now" | appears while content checks still run |
| Draft | `draft` | `[data-e2e="save_draft_button"]` | |
| Success | `success` / `draft_saved` | "Your video has been uploaded" / "Manage your posts" | or the URL moves to `/tiktokstudio/content` |
| New post URL | `post_links` | `a[href*="/video/"]`, `a[href*="/photo/"]` on `tiktok.posts_url` | first link not already in `output/posted.csv` |
| Live check | `live_video` / `unavailable` / `live_product` | on the post page | used by `check_posts.py` |

## Verify / re-learn procedure (cheap: no HTML in context)

Use browser-bot's mapper with the engine's own profile (the user is already logged in):

```bash
cd <engine folder>
python "<skills>/browser-bot/scripts/site_map.py" "https://www.tiktok.com/tiktokstudio/upload" \
    --profile state/browser-profile --wait-for '[data-e2e="select_video_button"]' --text
```
The editor only exists after a file is chosen. Use `--pause`: the window opens with
the engine's profile, ask the user to pick a short test video by hand (and, for the
product step, to open "Add link -> Products"), then press Enter to map:
```bash
python "<skills>/browser-bot/scripts/site_map.py" "https://www.tiktok.com/tiktokstudio/upload" \
    --profile state/browser-profile --pause --text
python "<skills>/browser-bot/scripts/site_map.py" "https://www.tiktok.com/tiktokstudio/upload" \
    --profile state/browser-profile --pause --scope '[role="dialog"]'      # product dialog open
```
Close the engine's browser windows first: one profile cannot be open twice. Never
post during mapping - the user closes the tab or saves nothing.

Then:
1. For each key in the table, find the matching line; copy its `=>` selectors.
2. Keep the working old selector as a fallback, put the new best one first.
3. Run `python main.py run --dry-run --once` and look at the screenshot.
4. Update the AUTOMATION.md selector table with today's date and add a Changelog line.

When a step fails in a real run, `logs/fail_<job>_<time>.png/.html/.txt` show where;
`fix-bot` uses exactly those files plus AUTOMATION.md.

## Known behaviours
- The caption box keeps the file name until cleared (engine selects all + deletes).
- Pressing Escape closes the suggestion list without leaving the page. If a future UI
  ties Escape to closing the editor, set `caption.close_key: Space`.
- Product search can take several seconds; the engine waits for rows, then 1.5 s.
- A "leave site?" dialog after a dry run is accepted automatically.
- Scheduling: minimum ~15 min ahead, maximum 10 days (some accounts get 30): adjust
  `schedule.max_days_ahead` to what the date picker allows.
- Text fallbacks assume the Studio language is English. Keep the account/browser in
  English, or translate the text fallbacks (Post, Schedule, Show more, Add link...).

## Live check 2026-12-03 (real account, Polish UI, Opera GX, dry run)
Full flow verified up to the Post button: upload, caption, visibility, stop before posting.
- Stable `data-e2e` hooks exist and match: `upload_status_container`, `caption_container`,
  `schedule_container`, `video_visibility_container`, `advanced_settings_container`,
  `post_video_button`, `save_draft_button`, `discard_post_button`.
- Texts are translated ("Przesłano", "Opublikuj", "Tylko Ty"): every text selector has an
  EN + PL fallback; visibility is chosen by option position (same order in every language).
- After an upload TikTok can show "Turn on automatic content checks?" -> the engine clicks
  Cancel (keeps the user's settings), a cookie banner (declined automatically) and a
  "new editing features" tooltip ("Got it" / "Rozumiem").
