# Safe zones

The app draws its own UI over the post. Text under it is unreadable and looks amateur.
`slides.py` keeps every text box inside the safe rectangle and `check_safe_zone()`
reports any element that leaks (name + how many pixels + which side).

Defaults (fractions of width/height the UI covers):

| preset | size | top | bottom | left | right | why |
|---|---|---|---|---|---|---|
| tiktok | 1080x1920 | 0.08 | 0.30 | 0.06 | 0.15 | tabs/search on top; caption, music, sounds, nav at bottom; like/comment/share column on the right |
| reels | 1080x1920 | 0.08 | 0.32 | 0.06 | 0.15 | caption + audio line sit a bit higher |
| shorts | 1080x1920 | 0.08 | 0.30 | 0.06 | 0.15 | title + channel bar bottom, buttons right |
| story | 1080x1920 | 0.12 | 0.18 | 0.06 | 0.06 | progress bar + profile top, reply bar bottom |
| ig | 1080x1350 | 0.05 | 0.07 | 0.06 | 0.06 | feed crop margin + carousel dots |
| ig_square | 1080x1080 | 0.05 | 0.07 | 0.06 | 0.06 | same |

TikTok rule of thumb: keep text in the **top ~70%** of the height and away from the
right ~15%. Photo-mode carousels on TikTok show the caption over the bottom too.

## Override per engine

```yaml
slides:
  safe_zone: {bottom: 0.35, right: 0.17}   # merged over the preset
```

## Measure your own (when the app UI changes)

1. Post (or open a draft of) any slide in the app, take a phone screenshot.
2. Note the pixel rows/columns where UI starts (top bar bottom edge, caption top edge,
   button column left edge) and divide by the screenshot height/width.
3. Put the values in `slides.safe_zone`, render with `--debug` (red = covered), compare
   with the screenshot. Record the date in AUTOMATION.md.

## In code

```python
path, problems, img = slides.render_slide(slide, "out.png", style="bold", size="tiktok")
problems  # [] or ["title outside safe zone: 42px into the bottom caption area"]
slides.check_safe_zone([("logo", (900, 1500, 1060, 1600))], "tiktok")
```
Also flags text below 34 px (at 1080 width) as too small to read on a phone.
