# Adapters

An adapter is a dict in `ADAPTERS` (engine.py) or under `video_site.selectors` in
config.yaml (config wins, key by key). Keys:

| key | meaning |
|---|---|
| `url` | create page (also the login page) |
| `logged_in` | selectors that prove the user is logged in |
| `prompt` | prompt box (textarea or contenteditable) |
| `prompt_prefix` | text put before every prompt (e.g. Gemini: "Create a video: ") |
| `image_btn`, `file_input` | image-to-video: button that opens the file chooser, the `<input type=file>` |
| `submit` | generate / create button |
| `busy` | visible while generating (progress bar, "Generating", "Queued", "45%") |
| `result` | the result video elements (`video` is usually enough) |
| `newest_first` | true when new results appear at the top of the list |
| `download` | download button / menu item (used when none is found next to the video) |
| `credits` | element whose text holds the credit count |
| `options` | `{name: {open: [...], pick: 'selector with {value}'}}` for aspect, duration, model... |
| `limit_re`, `refusal_re` | override the generic text patterns |

Every built-in adapter is a starting point written from the public UI: **verify on the
first run**. Sites redesign often; record what you verified in AUTOMATION.md.

## Learn / repair an adapter (cheap)

```bash
# create page, logged in with the engine's own profile (engine must not be running)
python <skills>/browser-bot/scripts/site_map.py <create url> \
    --profile "<engine>/state/browser-profile" --wait-minutes 10
# open an option menu and map only it
python <skills>/browser-bot/scripts/site_map.py <create url> --profile "<engine>/state/browser-profile" \
    --do 'click:button[aria-label*="Aspect" i]' --do "wait:1" --scope '[role=listbox], [role=menu]'
# results area after one generation made by hand
python <skills>/browser-bot/scripts/site_map.py <library/project url> --profile "<engine>/state/browser-profile" \
    --scope "main" --shot logs/results.png
```
Copy the `=>` selectors into `video_site.selectors`, then `run --dry-run --once`.

## Site notes (as of 2026-12; verify)

| site | url | notes |
|---|---|---|
| sora | sora.chatgpt.com | ChatGPT login; results in library/feed; options menus for aspect + duration; downloads via the item's menu |
| flow | labs.google/fx/tools/flow | Google login; projects; "Frames to Video" for image-to-video; download menu offers original size; model picker (Veo variants) costs differ - set `model` |
| gemini | gemini.google.com/app | video inside the chat answer; daily video cap on Pro/Ultra; no credit counter (leave `credits: []`) |
| kling | app.klingai.com | credits shown in header; aspect + duration as tabs; generation can queue for long - use `generation_timeout_min: 30` |
| runway | app.runwayml.com | credits in account; model and ratio pickers; results in a session panel |
| hailuo | hailuoai.video | credits shown; image-to-video tab; results list newest first (`newest_first: true`) |

New site: copy the closest adapter into `video_site.selectors` with a new `site` name,
fill each key from site_map output, test with `--dry-run`.

## Sites that queue many jobs at once
Some sites let you submit several prompts and render them in parallel. The template is
sequential (submit -> wait -> download) because it is simple and robust. For parallel
sites keep it sequential first; only if the user needs volume, split into two engines:
a "submit" engine (process = submit, store the prompt + time) and a "collect" engine run
later by autopilot (open the library, match items by prompt text or time, download).

## Video prompts (one clip = one shot)
- Camera + subject + action + setting + light + style, 1-3 sentences:
  "Slow push-in on a sunset mood lamp on a wooden desk at dusk; the glow warms from orange
  to pink; cosy bedroom; realistic phone-camera look; no people, no text."
- Image-to-video: describe only the motion ("the lamp slowly rotates, light flickers
  softly"); the image already defines the look.
- Ask for 9:16 in the site option, not only in the text. Avoid on-screen text (models
  misspell; add text later with video-factory `hook`).
- 5-8 s clips cut together beat one long clip.
