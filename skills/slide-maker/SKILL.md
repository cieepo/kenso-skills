---
name: slide-maker
description: Render TikTok / Instagram carousel slides and text-on-image graphics with code (Pillow) so the text is pixel-perfect, inside the app's safe zone, in brand fonts, at any volume, with zero AI usage per slide. Use when the user wants carousels, photo-mode posts, slideshow slides, "text on my AI images", product slides with prices, tip lists, quote cards, or complains that ChatGPT/AI misspells text or puts it under the TikTok buttons. Pairs with chatgpt-images (backgrounds) and video-factory (turn slides into a video).
---

# slide-maker - text on slides by code, never by AI

The engine reads `jobs.csv` (one row = one carousel) and renders each slide with Pillow:
background (AI image, photo, colour or gradient) + title / body / price badge / CTA,
auto-fitted, wrapped, outlined, inside the platform safe zone. Text is code, so it is
always spelled right and never needs an AI correction loop. Runs at zero Claude usage.

Core file: `scripts/slides.py` (library + CLI, only needs Pillow). Engines copy it.

## Workflow

### 1. Understand (skip what you know)
- Platform -> size preset: `tiktok`/`reels`/`shorts`/`story` 1080x1920, `ig` 1080x1350, `ig_square`.
- Look: show the 4 styles (`python scripts/slides.py demo --out <tmp>` renders samples
  of each in seconds) and let the user pick: `bold`, `box`, `clean`, `editorial`.
  See `references/design.md` for when each works and how to write slide copy.
- Where backgrounds come from: chatgpt-images engine output, own photos, or plain colours.
- Brand fonts / colours? Put `.ttf/.otf` in the engine's `fonts/` and override style keys.

### 2. Scaffold
```bash
python "<skills>/automate/scripts/new_engine.py" <name> --desc "Renders carousel slides" --req "pillow>=10" \
    --skill slide-maker --add slide-maker/scripts/slides.py \
    --set pace.job_delay=[0,0] --set schedule.active_hours=always
```
This copies `engine.py`, `jobs.csv` (replace rows with the user's), `slides.py` and
appends the `slides:` config section (no website involved, so no pauses).
- fonts: `cd <engine> && .venv\Scripts\python slides.py fonts --dest fonts` (free OFL
  fonts; see `references/design.md` "Fonts and licenses").

### 3. Queue format (`jobs.csv`)
- `slides`: `Title | body | badge || Title 2 | body 2` (`||` next slide, `*word*` accent
  colour, `\n` new line, body lines starting `- ` become bullets, emoji render in colour).
- Or `spec`: path to a JSON file `{"style":..,"size":..,"slides":[{title, body, kicker,
  badge, badge_old, cta, bg, bg_pos, position, align, ...style overrides}]}` for full control.
- `bg`: image, `a.png|b.png` (one per slide), folder, glob with `{id}`/`{lang}`
  (chain another engine: `../chatgpt-images/output/{id}_{lang}_*.png`), `#hex`,
  `gradient:#top,#bottom`. Short lists are cycled.
- `price` / `old_price` -> price badge with strike-through on slide `price_slide`.
- Output: `output/<id>/<id>_<lang>_slide_NN_<WxH>.png` (conventions naming).

### 4. Test
1. `python main.py doctor` (checks Pillow + fonts).
2. `python main.py run --dry-run --once` -> slides land in `logs/dry_<id>/` with the
   UI-covered area drawn in red. Look at one (Read the png) and check text is clear of it.
3. `python main.py run --limit 3` -> show the user the slides; tune style, sizes, colours.
`strict: true` fails a job whose text would sit under the app buttons/caption; the log says
which element and by how many pixels. Fix by shortening the text, not by turning strict off.

### 5. Hand over
README: how to add a row, what each column does, where slides appear. AUTOMATION.md:
style chosen, overrides, safe-zone values. Offer `video-factory` (slides -> video with
voice and music) and the posters (`tiktok-poster`, `instagram-poster`).

## Rules
- Never ask AI to write text inside an image when the text matters (prices, product
  names, lists). AI makes the background text-free (see chatgpt-images
  `references/prompting.md`), this skill adds the words.
- Keep one style per carousel; vary only the background.
- Safe zone defaults (`references/safe-zones.md`): TikTok keeps text inside the top ~70%
  of the height, off the right-side buttons. Override per engine with `slides.safe_zone`.
- Check every new style/font with the `--debug` overlay before handing over.

## Standalone use (no engine)
```bash
python scripts/slides.py render spec.json --out out/ --id P1 --style clean --size ig --debug
python scripts/slides.py check spec.json        # exit 1 if any text leaves the safe zone
python scripts/slides.py styles
```
Library: `slides.render_carousel(slides, out_dir, job_id=, lang=, style=, size=)`,
`slides.render_slide(...)`, `slides.check_safe_zone(boxes, size)`.

## References
- `references/design.md` - styles, copywriting for slides, colours, fonts and licenses, emoji
- `references/safe-zones.md` - UI overlays per platform and how to measure your own
- `templates/` - engine.py, config.yaml snippet, example jobs.csv
