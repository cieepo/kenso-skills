# Slide design guide

## The 4 built-in styles

| style | look | best for | default position |
|---|---|---|---|
| `bold` | huge condensed caps (Anton), white + thick black outline, yellow accent | TikTok hooks over busy photos, "3 gadgets under $20" | center |
| `box` | dark text on white rounded boxes per line (TikTok native text look) | POV / storytime, feels native, readable on any image | center |
| `clean` | white Poppins, left aligned, soft dark gradient behind the text | Instagram, product reviews, premium products | bottom of safe zone |
| `editorial` | serif headline on cream paper, coral accent, no photo needed | tips, lists, "5 rules for...", saves-bait slides | center |

Any style key can be overridden per slide (JSON spec) or by editing `STYLES` in a copy
of `slides.py`: `color`, `accent`, `muted`, `title_size`, `body_size`, `stroke`
(fraction of font size), `shadow` `(dx, dy, blur, rgba)`, `box`, `scrim`, `align`,
`position`, `badge_bg`, `badge_fg`, `bg_default`, `bg_dim` (0-1 darkening of photos),
`title_font` / `body_font` (`("FileNameWithoutExt", "display|sans|serif")`).

Brand style: copy the closest style into a new key, change fonts and 2-3 colours, keep
the sizes. Render a demo with `--debug` before using it.

## Copy that works on slides

- Slide 1 = the hook. Max ~8 words. Promise or curiosity: "3 desk gadgets *under $20*",
  "Stop buying cheap lamps". Accent (`*...*`) on the 1-3 words that carry the value.
- Middle slides = one idea each: product name as title, 1-2 short benefit lines as body,
  price badge (`price`/`old_price`) on the product slide.
- Last slide = engagement or CTA: "Which one is your fave?", "Save this for later",
  "Links in the shop tab". Keep platform rules in mind (TikTok Shop: no off-platform links).
- 3-7 slides. Fewer words = bigger text = more reads.
- Same style, colours and position on every slide of a carousel; only the picture changes.

## Colour

- Text on photos: white + outline (`bold`), white on scrim (`clean`) or boxes (`box`).
  Never thin coloured text directly on a busy photo.
- One accent colour per carousel. Yellow (#FFE600) and TikTok red (#FE2C55) pop on dark;
  coral (#E4572E) and near-black on light paper.
- `bg_dim: 0.1-0.25` makes any photo readable under white text without looking dark.

## Backgrounds

- Best: AI images generated WITHOUT text, with empty space where the text goes
  ("empty upper half for a headline"). See chatgpt-images `references/prompting.md`.
- `bg_pos: "0.5,0.3"` moves the crop focus (x,y 0-1) when cover-fit cuts the product.
- Images of any size are cover-fitted (scaled + centre-cropped) to the exact canvas.

## Fonts and licenses

- `python slides.py fonts --dest fonts` downloads free fonts from github.com/google/fonts
  (Anton, Bebas Neue, Archivo Black, Poppins SemiBold/Bold/ExtraBold, DM Serif Display).
  All are SIL Open Font License: commercial use and embedding in images/videos is fine;
  do not resell the font files. A `LICENSES.txt` is written next to them.
- Brand fonts: drop `.ttf/.otf` into `fonts/` and reference them by file name without
  extension. Only use fonts the user has a license for (fonts bought for print/web
  usually allow images; check "desktop license").
- Missing font -> system fallback (Impact / Segoe UI / Arial / DejaVu) with a warning.
  Characters a font lacks (arrows, ✓, Polish/Czech letters in some display fonts) are
  drawn with a system symbol font automatically. Check accented languages with a demo
  render; Anton and Poppins cover Latin Extended (Polish, German, Spanish, French...).
- Non-Latin scripts (Arabic, Hindi, Thai) need a proper font for that script and
  Pillow built with raqm for shaping - test before promising.

## Emoji

Rendered in colour from the system emoji font: Windows Segoe UI Emoji (scales freely),
macOS Apple Color Emoji / Linux Noto Color Emoji (bitmap, rendered large then scaled).
On a server without an emoji font they are left out (no tofu boxes). Emoji get no
outline - place them at line ends, max 1-2 per slide.
