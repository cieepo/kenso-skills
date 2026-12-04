---
name: chatgpt-images
description: Build an engine that generates images in ChatGPT from a queue - through the ChatGPT desktop app (default, Windows, free) or chatgpt.com in a real browser, no OpenAI API key - using the user's own logged-in account, with reference image uploads, exact output sizes (9:16, 4:5, 1:1), automatic QA, narrow "same picture, change only this" fixes in the same chat, rate-limit pause/resume and crash-safe resume. Use when the user wants many AI images (product shots, carousel backgrounds, thumbnails, faceless content) made in ChatGPT or Gemini, says "generate 50 images in ChatGPT", "use my ChatGPT Plus for images", or is tired of prompting images one by one.
---

# chatgpt-images - a ChatGPT image queue that runs by itself

The engine reads `jobs.csv` (one row = one image or a few variants) and drives
chatgpt.com like a person: open a chat, attach reference photos, paste the prompt, wait
1-3+ minutes, download the full-resolution file, check it with code, fix narrowly in the
same chat if needed, cover-fit to the exact size, save as
`output/<id>_<lang>_<NN>_<WxH>.png`. It uses the user's ChatGPT plan, not an API key,
and zero Claude usage per image.

## Three modes - pick one in step 1

| `chatgpt.mode` | How | Cost | Notes |
|---|---|---|---|
| `app` (default, Windows) | The ChatGPT **desktop app** driven through Windows UI Automation (`templates/chatgpt_app.py`) | free (user's ChatGPT plan) | Verified live 2026-12-03: prompt -> image -> saved 1080x1920 in ~50 s, no "verify you are human" check. The user installs "ChatGPT" (OpenAI) from Microsoft Store and logs in once in the app. Labels are translated: EN + PL built in, other languages via `chatgpt.app_labels`. |
| `web` | chatgpt.com in the engine's own browser window | free | Live check 2026-12-03: chatgpt.com is behind Cloudflare, which can loop "verify you are human" for script-controlled windows. The engine pings the user and waits, never bypasses. Use on macOS/Linux or if the app is not an option. |
| `api` | Official OpenAI Images API (`OPENAI_API_KEY` in `.env`) | paid per image | No UI at all; same queue, names, QA and fixes. Only if the user wants it. |

## Workflow

### 1. Understand
- What images, how many, which sizes (TikTok 9:16, Instagram 4:5, square 1:1).
- Reference photos? (product images the AI must keep recognisable -> `refs` column).
- Text on the image? Default: NO text from AI - backgrounds with empty space, words added
  by `slide-maker`. AI-drawn text needs correction loops and still misspells.
- Consistent carousel? Rows with the same `group` share one chat so style carries over.
- Plan: Free plans allow few images per day; Plus/Pro more. The engine stops politely at the
  limit and continues later. Set `limits.per_day` conservatively (20-40).

### 2. Scaffold
```bash
# app mode (default, Windows):
python "<skills>/automate/scripts/new_engine.py" <name> --desc "Makes images in the ChatGPT app" \
    --req "pillow>=10,pywinauto>=0.6.8,pyperclip>=1.8" --skill chatgpt-images \
    --set pace.job_delay=[10,30] --set limits.per_run=15 --set limits.per_day=40
# web mode instead: add --browser and --set chatgpt.mode=web
```
This copies `engine.py`, `chatgpt_app.py` and `jobs.csv` and appends the `chatgpt:` config
section. App mode: the ChatGPT app must be installed and logged in; the engine starts it
if it is closed. Do not use the PC's mouse/keyboard while the app engine works (it types
and clicks in the app window) - schedule it for when the PC is idle.
Edit the `jobs.csv` rows and put reference photos in `<engine>/refs/`.

### 3. Write the prompts
Use `references/prompting.md`: photo-realistic product shots, a house style sentence in
`chatgpt.prefix`, consistent style across a carousel, explicit empty space for text.
Generate 1 test image per prompt type with the user before filling the queue.

### 4. Verify selectors on the first run (mandatory)
ChatGPT changes its UI often; every selector in `SEL` is marked "verify on first run".
1. `python main.py login` - the USER logs in by hand (Google/Apple/email; you never type
   passwords). The session stays in `state/browser-profile`.
2. Map the page once with browser-bot's discovery script (see `references/selectors.md`):
   `python <browser-bot>/scripts/site_map.py https://chatgpt.com --profile "<engine>/state/browser-profile" --scope "form"`
3. Compare with `SEL` in engine.py; fix the primaries, keep the old ones as fallbacks.
   Record the table + date in AUTOMATION.md.

### 5. Test (cheap order)
1. `python main.py doctor`
2. `python main.py run --dry-run --once` -> refs attached + prompt pasted, NOT sent;
   check `logs/<id>_ready_*.png` (Read it).
3. `python main.py run --once` -> one real image; open it with the user.
4. `python main.py run --limit 3`, then hand over.

### 6. Hand over
README: fill `jobs.csv`, double-click run, images in `output/`; to correct an image write
the change in the `fix` column and run `run.bat --only <id>` (same chat, narrow change).
AUTOMATION.md: selectors table, plan limits seen, prompt style. Offer `slide-maker`
(text on these images), `video-factory`, and `autopilot` (it resumes after limits).

## What the engine handles (do not re-implement)
- Resume: images already on disk are skipped; raw downloads kept in `work/<id>/`.
- Finished detection: stop button gone + new image loaded + src unchanged for `stable_s`.
- Download: the image's own download button, fallback to its source (same cookies).
- QA (code): readable, min size, orientation matches target, not blank -> up to
  `max_fixes` narrow fixes in the same chat:
  "Same picture, change only this: <fix>. Keep the scene, the product, the wording, the
  font and the 9:16 portrait size exactly the same." Then `media.fit_cover` to exact size.
  Optional visual judgement: `ai-in-scripts` `rate_image` (costs a vision call - only if
  the user wants it).
- Refusals ("violates our content policy") -> job failed with the message; rewrite prompt.
- Limit message -> `state/limit.json` with the reset time parsed from the message, one
  ping, exit 2; later runs before that time stop quietly (exit 0) until it passes.
- CAPTCHA / "verify you are human" -> kit pauses, pings, waits for the user.
- One chat per job (or per `group`) to avoid style bleed between unrelated images.

## Rules
- Own account only; one browser profile per account; human pace; conservative daily cap.
- Never solve CAPTCHAs, never store passwords, never bypass plan limits (no account rotation).
- Respect OpenAI usage policies: no real people's likeness without consent, no brands'
  logos as if official, no misleading product claims in images.

## References
- `references/prompting.md` - prompt recipes, consistency, text-free backgrounds, fixes
- `references/selectors.md` - selector table, re-learning with site_map.py, failure signs
- `references/gemini.md` - adapting the engine to Gemini web (gemini.google.com)
- `templates/` - engine.py, config.yaml snippet, example jobs.csv
