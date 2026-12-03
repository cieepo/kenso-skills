# YouTube Studio upload-dialog selectors - verify on first run

Studio is built from Polymer web components with stable ids (`#title-textarea`,
`#next-button`) and radio `name` attributes (`VIDEO_MADE_FOR_KIDS_NOT_MFK`, `PUBLIC`).
Those are the primary selectors; role + text are fallbacks. Playwright CSS pierces open
shadow roots, so plain CSS works. Selectors live in `engine.py` `SEL`.

| Step | Key | Primary | Notes |
|---|---|---|---|
| Logged in | `LOGGED_IN` | `#create-icon` | Create button in the Studio header |
| Open dialog | URL `/channel/<id>/videos/upload?d=ud` | fallback `create` -> `upload_item` (`#text-item-0`) | |
| File | `file_input` | `ytcp-uploads-file-picker input[type="file"]` | upload starts at once |
| Title | `title` | `#title-textarea #textbox` | contenteditable, pre-filled with file name |
| Description | `description` | `#description-textarea #textbox` | |
| Thumbnail | `thumb_input` | `input#file-loader` | needs a verified channel |
| Audience | `kids_no` / `kids_yes` | `tp-yt-paper-radio-button[name="VIDEO_MADE_FOR_KIDS_NOT_MFK"]` | required |
| Show more | `show_more` | `#toggle-button` | reveals tags, altered content |
| Altered content | `altered_yes` / `altered_no` | `[name="VIDEO_HAS_ALTERED_CONTENT_YES"]` | may sit outside Show more on newer UIs - engine checks first |
| Tags | `tags` | `input[aria-label="Tags"]` | comma separated, ends with "," |
| Next | `next` | `#next-button` | clicked 3x |
| Visibility | `vis_public` / `vis_unlisted` / `vis_private` | `tp-yt-paper-radio-button[name="PUBLIC"]` | |
| Schedule | `sched_expand` / `date_trigger` / `date_input` / `time_input` | `#second-container-expand-button`, `#datepicker-trigger`, `#time-of-day-container input` | text in the account's date/time format |
| Progress | `uploading` / `upload_done` | "Uploading NN%" / "Upload complete", "Checks complete" | |
| Link | `video_link` | `a.ytcp-video-info[href*="youtu"]` | `youtu.be/<id>` |
| Save | `done` | `#done-button` | label Save / Publish / Schedule |
| Success | `success` | `ytcp-video-share-dialog` | close with `#close-button` |
| Daily limit | `limit` | "daily upload limit" text | run stops, retried next run |
| Live check | `live` / `unavailable` | `#movie_player video` / "Video unavailable" | `check_posts.py` |

## Verify / re-learn
```bash
cd <engine folder>
python "<skills>/browser-bot/scripts/site_map.py" "https://studio.youtube.com/channel/<id>/videos/upload?d=ud" \
    --profile state/browser-profile --pause --scope "ytcp-uploads-dialog" --text
```
With `--pause`: the user selects a short test video in the dialog, waits for the
Details page, then presses Enter. Map again after clicking Next to the Visibility page.
Afterwards the user deletes the test draft in Studio. Put new selectors first, keep old
working ones as fallbacks, `python main.py run --dry-run --once`, update AUTOMATION.md.

## Known behaviours
- Choosing the file already creates a private draft video: dry runs and declined
  approvals leave drafts behind (logged).
- "Processing will begin shortly" is fine: saving does not need processing to finish.
- Unverified channels: 15 min max length and ~15 uploads/day; thumbnails disabled.
- Studio's language changes every text fallback and the schedule format: keep English
  (US) or adjust `schedule.date_format` / `time_format` and the text fallbacks.

## Live check 2026-12-03 (real channel, Polish UI, Opera GX, no file selected)
Verified: login, Create, "Upload videos" item (`#text-item-0`), `#select-files-button`, file input.
- `#create-icon` is gone: Create is now a labelled header button ("Create" / "Utwórz").
- The upload dialog is not filled in this check on purpose: selecting a file in Studio
  immediately creates a private draft video. Verify the details page on the first real run.
