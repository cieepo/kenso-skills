#!/usr/bin/env python3
"""slide-maker - render carousel slides with CODE (Pillow), pixel-perfect text.

AI makes the picture (no text), this script puts the words on it at exact positions,
inside the platform's safe zone, with auto-fitted font sizes. Text never needs an AI
correction loop because code never misspells.

    python slides.py fonts                                  # download the free (OFL) fonts once
    python slides.py demo --out demo/                       # sample slides in every style
    python slides.py render spec.json --out output/         # JSON spec (see --help render)
    python slides.py render slides.csv --out output/ --id P1 --style bold --size tiktok
    python slides.py check spec.json                        # layout + safe-zone check, no files
    python slides.py styles                                 # list styles, sizes, safe zones

As a library (engines copy this file next to engine.py):

    import slides
    files, problems = slides.render_carousel(
        [{"title": "3 desk gadgets *under $20*", "bg": "a.png"},
         {"title": "Mood lamp", "body": "Touch control\\n- 16 colors", "badge": "$14.99", "badge_old": "$29.99"}],
        out_dir="output", job_id="P1042", lang="en", style="bold", size="tiktok")

Slide fields: title, body, kicker, badge, badge_old, cta, bg, bg_pos ("0.5,0.3"),
position (top|center|bottom), align (left|center), style overrides (any STYLES key).
Markup: *word* = accent colour. Body lines starting with "- " become bullets.
Backgrounds: image path, "#RRGGBB", "gradient:#top,#bottom", "transparent" (overlay PNG),
or none (style default).
Only dependency: Pillow.  Built with kenso-skills - https://github.com/cieepo/kenso-skills
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
import urllib.request
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

HERE = Path(__file__).resolve().parent

# --------------------------------------------------------------------------- sizes + safe zones
SIZES = {
    "tiktok": (1080, 1920),
    "reels": (1080, 1920),
    "shorts": (1080, 1920),
    "story": (1080, 1920),
    "ig": (1080, 1350),        # Instagram feed / carousel portrait 4:5
    "ig_square": (1080, 1080),
}

# Fractions of width/height that UI covers. Text boxes must stay inside the rest.
# TikTok: top tabs + search, right-side buttons (like/comment/share), bottom caption,
# music and nav bar. Keep text in the top ~70% of the height. Tune per account in
# config (slides.safe_zone) - see references/safe-zones.md.
SAFE_ZONES = {
    "tiktok": {"top": 0.08, "bottom": 0.30, "left": 0.06, "right": 0.15},
    "reels": {"top": 0.08, "bottom": 0.32, "left": 0.06, "right": 0.15},
    "shorts": {"top": 0.08, "bottom": 0.30, "left": 0.06, "right": 0.15},
    "story": {"top": 0.12, "bottom": 0.18, "left": 0.06, "right": 0.06},
    "ig": {"top": 0.05, "bottom": 0.07, "left": 0.06, "right": 0.06},
    "ig_square": {"top": 0.05, "bottom": 0.07, "left": 0.06, "right": 0.06},
}

# --------------------------------------------------------------------------- fonts
# Free fonts under the SIL Open Font License (OFL) from github.com/google/fonts.
# OFL allows commercial use and embedding in images/videos. Never commit font files
# you did not check; `python slides.py fonts` downloads these into fonts/.
GOOGLE_FONTS = {
    "Anton-Regular": "ofl/anton/Anton-Regular.ttf",
    "BebasNeue-Regular": "ofl/bebasneue/BebasNeue-Regular.ttf",
    "ArchivoBlack-Regular": "ofl/archivoblack/ArchivoBlack-Regular.ttf",
    "Poppins-SemiBold": "ofl/poppins/Poppins-SemiBold.ttf",
    "Poppins-Bold": "ofl/poppins/Poppins-Bold.ttf",
    "Poppins-ExtraBold": "ofl/poppins/Poppins-ExtraBold.ttf",
    "DMSerifDisplay-Regular": "ofl/dmserifdisplay/DMSerifDisplay-Regular.ttf",
}
GOOGLE_FONTS_BASE = "https://github.com/google/fonts/raw/main/"

# System fallbacks when a font file is missing (Windows, macOS, Linux).
SYSTEM_FALLBACKS = {
    "display": ["C:/Windows/Fonts/impact.ttf", "C:/Windows/Fonts/seguibl.ttf", "C:/Windows/Fonts/arialbd.ttf",
                "/System/Library/Fonts/Supplemental/Impact.ttf", "/System/Library/Fonts/Supplemental/Arial Black.ttf",
                "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"],
    "sans": ["C:/Windows/Fonts/seguisb.ttf", "C:/Windows/Fonts/arialbd.ttf",
             "/System/Library/Fonts/Supplemental/Arial Bold.ttf", "/Library/Fonts/Arial Bold.ttf",
             "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
             "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"],
    "serif": ["C:/Windows/Fonts/georgiab.ttf", "/System/Library/Fonts/Supplemental/Georgia Bold.ttf",
              "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf"],
}
EMOJI_FONTS = ["C:/Windows/Fonts/seguiemj.ttf", "/System/Library/Fonts/Apple Color Emoji.ttc",
               "/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf", "/usr/share/fonts/noto/NotoColorEmoji.ttf"]
SYMBOL_FALLBACKS = ["C:/Windows/Fonts/seguisym.ttf", "C:/Windows/Fonts/arialbd.ttf", "C:/Windows/Fonts/arial.ttf",
                    "/System/Library/Fonts/Supplemental/Arial Unicode.ttf", "/Library/Fonts/Arial Unicode.ttf",
                    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]
EMOJI_RE = re.compile("([\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\u2300-\u23FF"
                      "\U0001F1E6-\U0001F1FF][\uFE0F\u200D\U0001F3FB-\U0001F3FF\U0001F000-\U0001FAFF]*)")

# --------------------------------------------------------------------------- styles
# Sizes are px at 1080 width; everything scales with the canvas width.
STYLES: dict[str, dict] = {
    # TikTok classic: huge condensed caps, white with thick black outline + soft shadow.
    "bold": dict(title_font=("Anton-Regular", "display"), body_font=("Poppins-Bold", "sans"),
                 badge_font=("Poppins-ExtraBold", "sans"), title_size=132, body_size=58, kicker_size=40,
                 badge_size=66, cta_size=42, upper_title=True, title_spacing=1.02, body_spacing=1.22,
                 color="#FFFFFF", accent="#FFE600", muted="#E8E8E8", stroke=0.075, stroke_color="#000000",
                 shadow=(0, 8, 14, (0, 0, 0, 150)), box=None, scrim=None, align="center", position="center",
                 badge_bg="#FF2D55", badge_fg="#FFFFFF", bg_default="gradient:#1B1B3A,#0D0D1A", bg_dim=0.10),
    # TikTok "text with background": dark text on white rounded boxes per line.
    "box": dict(title_font=("Poppins-ExtraBold", "sans"), body_font=("Poppins-SemiBold", "sans"),
                badge_font=("Poppins-ExtraBold", "sans"), title_size=84, body_size=46, kicker_size=36,
                badge_size=60, cta_size=40, upper_title=False, title_spacing=1.30, body_spacing=1.42,
                color="#111111", accent="#FE2C55", muted="#111111", stroke=0, stroke_color="#000000",
                shadow=None, box=dict(fill="#FFFFFF", pad_x=0.30, pad_y=0.10, radius=0.22), scrim=None,
                align="center", position="center", badge_bg="#FE2C55", badge_fg="#FFFFFF",
                bg_default="gradient:#FFD6E0,#C9F1FF", bg_dim=0.0),
    # Editorial on photos: soft dark gradient behind left-aligned white text.
    "clean": dict(title_font=("Poppins-ExtraBold", "sans"), body_font=("Poppins-SemiBold", "sans"),
                  badge_font=("Poppins-ExtraBold", "sans"), title_size=96, body_size=48, kicker_size=36,
                  badge_size=60, cta_size=40, upper_title=False, title_spacing=1.08, body_spacing=1.30,
                  color="#FFFFFF", accent="#FFD84D", muted="#D9DEE5", stroke=0, stroke_color="#000000",
                  shadow=(0, 4, 18, (0, 0, 0, 120)), box=None, scrim=dict(alpha=0.78), align="left",
                  position="bottom", badge_bg="#FFD84D", badge_fg="#111111",
                  bg_default="gradient:#1E293B,#0F172A", bg_dim=0.0),
    # Text-first tip slides (no photo needed): cream paper, serif headline, accent colour.
    "editorial": dict(title_font=("DMSerifDisplay-Regular", "serif"), body_font=("Poppins-SemiBold", "sans"),
                      badge_font=("Poppins-ExtraBold", "sans"), title_size=124, body_size=52, kicker_size=38,
                      badge_size=60, cta_size=44, upper_title=False, title_spacing=1.08, body_spacing=1.40,
                      color="#1D1D1F", accent="#E4572E", muted="#55555A", stroke=0, stroke_color="#000000",
                      shadow=None, box=None, scrim=None, align="left", position="center",
                      badge_bg="#1D1D1F", badge_fg="#F4EDE4", bg_default="#F4EDE4", bg_dim=0.0),
}
MAX_TITLE_LINES = 5
MIN_READABLE_PX = 34  # at 1080 width; smaller text is hard to read on a phone


# --------------------------------------------------------------------------- helpers
def hex_rgba(value, alpha: int = 255) -> tuple[int, int, int, int]:
    if isinstance(value, (tuple, list)):
        return tuple(value) + ((alpha,) if len(value) == 3 else ())  # type: ignore[return-value]
    v = str(value).lstrip("#")
    if len(v) == 3:
        v = "".join(c * 2 for c in v)
    r, g, b = int(v[0:2], 16), int(v[2:4], 16), int(v[4:6], 16)
    a = int(v[6:8], 16) if len(v) == 8 else alpha
    return (r, g, b, a)


def font_dirs(extra: str | Path | None = None) -> list[Path]:
    dirs = []
    if extra:
        dirs.append(Path(extra))
    dirs += [Path.cwd() / "fonts", HERE / "fonts", HERE.parent / "fonts"]
    return dirs


def download_fonts(dest: str | Path, names: list[str] | None = None, quiet: bool = False) -> list[Path]:
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    got = []
    for name in names or list(GOOGLE_FONTS):
        target = dest / f"{name}.ttf"
        if target.exists() and target.stat().st_size > 10_000:
            got.append(target)
            continue
        url = GOOGLE_FONTS_BASE + GOOGLE_FONTS[name]
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "kenso-slide-maker"})
            with urllib.request.urlopen(req, timeout=30) as r:
                data = r.read()
            target.write_bytes(data)
            got.append(target)
            if not quiet:
                print(f"  downloaded {target.name} ({len(data) // 1024} KB)")
        except Exception as exc:  # offline: system fallbacks still work
            if not quiet:
                print(f"  could not download {name}: {exc}")
    lic = dest / "LICENSES.txt"
    if not lic.exists():
        lic.write_text("Fonts in this folder come from https://github.com/google/fonts and are licensed under\n"
                       "the SIL Open Font License 1.1 (https://openfontlicense.org): free for commercial use,\n"
                       "embedding in images and videos is allowed. Do not sell the font files themselves.\n"
                       "Add your own brand fonts here as .ttf/.otf and reference them by file name (no extension).\n",
                       encoding="utf-8")
    return got


_FONT_CACHE: dict[tuple, ImageFont.FreeTypeFont] = {}
_WARNED: set[str] = set()


def resolve_font(spec, fonts_dir=None, auto_download: bool = True) -> str:
    """spec = "Name" | ("Name", fallback_role) | path. Returns a font file path."""
    name, role = (spec, "sans") if isinstance(spec, str) else (spec[0], spec[1])
    p = Path(name)
    if p.suffix.lower() in (".ttf", ".otf", ".ttc") and p.exists():
        return str(p)
    for d in font_dirs(fonts_dir):
        for ext in (".ttf", ".otf", ".ttc"):
            if (d / f"{name}{ext}").exists():
                return str(d / f"{name}{ext}")
    if auto_download and name in GOOGLE_FONTS:
        target_dir = Path(fonts_dir) if fonts_dir else (Path.cwd() / "fonts")
        try:
            got = download_fonts(target_dir, [name], quiet=True)
            if got:
                return str(got[0])
        except OSError:
            pass
    for cand in SYSTEM_FALLBACKS.get(role, []) + SYSTEM_FALLBACKS["sans"]:
        if Path(cand).exists():
            if name not in _WARNED:
                _WARNED.add(name)
                print(f"  note: font {name} not found, using {Path(cand).name} (run: python slides.py fonts)",
                      file=sys.stderr)
            return cand
    raise FileNotFoundError(f"no font found for {name}; run: python slides.py fonts")


def load_font(path: str, size: int) -> ImageFont.FreeTypeFont:
    key = (path, size)
    if key not in _FONT_CACHE:
        _FONT_CACHE[key] = ImageFont.truetype(path, size)
    return _FONT_CACHE[key]


class EmojiFont:
    """Colour emoji next to normal text. Windows (Segoe UI Emoji) scales freely; bitmap emoji
    fonts (Apple / Noto) only exist at fixed sizes, so they are rendered big and scaled."""

    def __init__(self, size: int):
        self.size = size
        self.font = None
        self.scale = 1.0
        for cand in EMOJI_FONTS:
            if not Path(cand).exists():
                continue
            try:
                self.font = ImageFont.truetype(cand, size)
                break
            except OSError:
                for fixed in (109, 160, 137, 96, 64):
                    try:
                        self.font = ImageFont.truetype(cand, fixed)
                        self.scale = size / fixed
                        break
                    except OSError:
                        continue
                if self.font:
                    break

    def length(self, text: str) -> float:
        if not self.font:
            return 0.0
        return self.font.getlength(text) * self.scale

    def draw(self, layer: Image.Image, x: float, baseline: float, text: str) -> None:
        if not self.font:
            return
        if self.scale == 1.0:
            ImageDraw.Draw(layer).text((x, baseline), text, font=self.font, anchor="ls", embedded_color=True)
            return
        w = int(self.font.getlength(text)) + 4
        fs = self.font.size
        tmp = Image.new("RGBA", (w, int(fs * 1.3)), (0, 0, 0, 0))
        ImageDraw.Draw(tmp).text((0, int(fs * 1.05)), text, font=self.font, anchor="ls", embedded_color=True)
        tmp = tmp.resize((max(1, int(w * self.scale)), max(1, int(tmp.height * self.scale))), Image.LANCZOS)
        layer.alpha_composite(tmp, (int(x), int(baseline - fs * 1.05 * self.scale)))


# --------------------------------------------------------------------------- text model
def parse_runs(text: str) -> list[list[tuple[str, bool]]]:
    """'Best *desk lamp* ever' -> words, each a list of (chunk, highlighted)."""
    words: list[list[tuple[str, bool]]] = []
    hl = False
    for raw in text.split():
        word: list[tuple[str, bool]] = []
        buf = ""
        for ch in raw:
            if ch == "*":
                if buf:
                    word.append((buf, hl))
                    buf = ""
                hl = not hl
            else:
                buf += ch
        if buf:
            word.append((buf, hl))
        if word:
            words.append(word)
    return words


_GLYPHS: dict[tuple[str, str], bool] = {}


def has_glyph(font: ImageFont.FreeTypeFont, ch: str) -> bool:
    """False when the font would draw its 'missing glyph' box for ch."""
    key = (font.path, ch)
    if key not in _GLYPHS:
        if ch.isspace() or ord(ch) < 128:
            _GLYPHS[key] = True
        else:
            try:
                miss = font.getmask("􏿽")
                m = font.getmask(ch)
                _GLYPHS[key] = not (m.size == miss.size and bytes(m) == bytes(miss))
            except Exception:
                _GLYPHS[key] = True
    return _GLYPHS[key]


def split_emoji(chunk: str) -> list[tuple[str, bool]]:
    parts = []
    for piece in EMOJI_RE.split(chunk):
        if piece:
            parts.append((piece, bool(EMOJI_RE.fullmatch(piece))))
    return parts


class TextStyle:
    def __init__(self, font_path: str, size: int, color, accent, stroke: int = 0, stroke_color="#000",
                 spacing: float = 1.15, upper: bool = False):
        self.font = load_font(font_path, size)
        self.size = size
        self.color = hex_rgba(color)
        self.accent = hex_rgba(accent)
        self.stroke = stroke
        self.stroke_color = hex_rgba(stroke_color)
        self.spacing = spacing
        self.upper = upper
        self.emoji = EmojiFont(int(size * 0.92))
        self.fallback = None
        for cand in SYMBOL_FALLBACKS:
            if Path(cand).exists():
                self.fallback = load_font(cand, size)
                break
        bbox = self.font.getbbox("H", anchor="ls")
        self.cap = -bbox[1]
        self.space = self.font.getlength(" ")

    def pieces(self, chunk: str) -> list[tuple[str, str]]:
        """Split into ('text'|'fb'|'emoji', piece): fb = char missing in the font, drawn with a system font."""
        out: list[tuple[str, str]] = []
        for piece, is_emoji in split_emoji(chunk):
            if is_emoji:
                out.append(("emoji", piece))
                continue
            for ch in piece:
                kind = "text" if (self.fallback is None or has_glyph(self.font, ch)) else "fb"
                if out and out[-1][0] == kind:
                    out[-1] = (kind, out[-1][1] + ch)
                else:
                    out.append((kind, ch))
        return out

    def piece_len(self, kind: str, piece: str) -> float:
        if kind == "emoji":
            return self.emoji.length(piece)
        return (self.fallback if kind == "fb" else self.font).getlength(piece)

    def chunk_len(self, chunk: str) -> float:
        return sum(self.piece_len(k, p) for k, p in self.pieces(chunk))

    def word_len(self, word) -> float:
        return sum(self.chunk_len(c) for c, _ in word)

    def wrap(self, words, width: float) -> list[list] | None:
        lines, cur, cur_w = [], [], 0.0
        for w in words:
            wl = self.word_len(w)
            if wl > width:
                return None  # a single word does not fit: font must shrink
            add = wl if not cur else cur_w + self.space + wl
            if cur and add > width:
                lines.append(cur)
                cur, cur_w = [w], wl
            else:
                cur.append(w)
                cur_w = add
        if cur:
            lines.append(cur)
        return lines

    def balanced_wrap(self, words, width: float) -> list[list] | None:
        lines = self.wrap(words, width)
        if not lines or len(lines) < 2:
            return lines
        lo, hi, best = width * 0.45, width, lines
        for _ in range(12):  # narrowest width that keeps the same line count -> even lines
            mid = (lo + hi) / 2
            trial = self.wrap(words, mid)
            if trial is not None and len(trial) == len(lines):
                best, hi = trial, mid
            else:
                lo = mid
        return best

    def smart_wrap(self, words, width: float) -> list[list] | None:
        """Greedy wrap for paragraphs; re-balance only when the last line is an orphan."""
        lines = self.wrap(words, width)
        if lines and len(lines) >= 2 and self.line_len(lines[-1]) < 0.4 * width:
            return self.balanced_wrap(words, width)
        return lines

    def line_len(self, line) -> float:
        return sum(self.word_len(w) for w in line) + self.space * (len(line) - 1)

    @property
    def line_h(self) -> float:
        return self.size * self.spacing


def prep_text(text: str, upper: bool) -> str:
    text = str(text or "").strip()
    return text.upper() if upper else text


# --------------------------------------------------------------------------- backgrounds
def make_background(bg, size: tuple[int, int], bg_pos=None, dim: float = 0.0, blur: float = 0) -> Image.Image:
    w, h = size
    bg = (str(bg).strip() if bg is not None else "") or "#202020"
    if bg == "transparent":  # text-only overlay (e.g. a video hook)
        return Image.new("RGBA", (w, h), (0, 0, 0, 0))
    if bg.startswith("gradient:"):
        cols = [hex_rgba(c.strip()) for c in bg[len("gradient:"):].split(",") if c.strip()]
        top, bot = cols[0], cols[-1]
        grad = Image.new("RGBA", (1, 256))
        for y in range(256):
            t = y / 255
            grad.putpixel((0, y), tuple(int(top[i] + (bot[i] - top[i]) * t) for i in range(3)) + (255,))
        img = grad.resize((w, h), Image.BICUBIC)
    elif bg.startswith("#"):
        img = Image.new("RGBA", (w, h), hex_rgba(bg))
    else:
        p = Path(bg)
        if not p.exists():
            raise FileNotFoundError(f"background image not found: {bg}")
        with Image.open(p) as src:
            src = ImageOps.exif_transpose(src).convert("RGB")
            centering = (0.5, 0.5)
            if bg_pos:
                cx, cy = (float(v) for v in str(bg_pos).split(","))
                centering = (cx, cy)
            img = ImageOps.fit(src, (w, h), method=Image.LANCZOS, centering=centering).convert("RGBA")
    if blur:
        img = img.filter(ImageFilter.GaussianBlur(blur))
    if dim:
        img = Image.alpha_composite(img, Image.new("RGBA", (w, h), (0, 0, 0, int(255 * float(dim)))))
    return img


# --------------------------------------------------------------------------- layout
def safe_rect(size: tuple[int, int], zone: dict) -> tuple[int, int, int, int]:
    w, h = size
    return (int(w * zone["left"]), int(h * zone["top"]), int(w * (1 - zone["right"])), int(h * (1 - zone["bottom"])))


def _merge_style(style: str | dict, overrides: dict) -> dict:
    base = dict(STYLES[style]) if isinstance(style, str) else dict(style)
    for k, v in overrides.items():
        if k in base and v not in (None, ""):
            base[k] = v
    return base


def layout_slide(slide: dict, size: tuple[int, int], st: dict, zone: dict, fonts_dir=None) -> dict:
    """Compute fonts, wrapped lines and positions. Pure maths - no drawing."""
    w, h = size
    k = w / 1080
    sx0, sy0, sx1, sy1 = safe_rect(size, zone)
    pad = int(0.012 * w)
    box = st.get("box")
    box_pad_x = int((box or {}).get("pad_x", 0) * st["title_size"] * k) if box else 0
    inner_w = (sx1 - sx0) - 2 * pad - 2 * box_pad_x
    inner_h = (sy1 - sy0) - 2 * pad
    tf, bf, gf = (resolve_font(st[x], fonts_dir) for x in ("title_font", "body_font", "badge_font"))
    align = slide.get("align") or st["align"]
    position = slide.get("position") or st["position"]

    title_txt = prep_text(slide.get("title"), st["upper_title"])
    body_txt = str(slide.get("body") or "").strip()
    kicker_txt = prep_text(slide.get("kicker"), True)
    cta_txt = str(slide.get("cta") or "").strip()
    badge_txt = str(slide.get("badge") or "").strip()
    badge_old = str(slide.get("badge_old") or "").strip()

    for scale in [s / 100 for s in range(100, 34, -4)]:
        def ts(base, font, color, spacing=1.15, upper=False, stroke=True):
            px = max(12, int(st[base] * k * scale))
            return TextStyle(font, px, color, st["accent"], int(px * st["stroke"]) if stroke else 0,
                             st["stroke_color"], spacing, upper)

        els = []
        if kicker_txt:
            s = ts("kicker_size", bf, st["accent"], 1.2)
            lines = s.wrap(parse_runs(kicker_txt), inner_w)
            if lines is None:
                continue
            els.append(("kicker", s, lines))
        if title_txt:
            s = ts("title_size", tf, st["color"], st["title_spacing"])
            lines = s.balanced_wrap(parse_runs(title_txt), inner_w)
            if lines is None or len(lines) > MAX_TITLE_LINES:
                continue
            els.append(("title", s, lines))
        if body_txt:
            s = ts("body_size", bf, st["color"], st["body_spacing"])
            all_lines: list = []
            ok = True
            for para in body_txt.replace("\\n", "\n").split("\n"):
                para = para.strip()
                if not para:
                    continue
                if para.startswith(("- ", "* ", "• ")):
                    para = "•\u00a0" + para[2:].strip()
                lines = s.smart_wrap(parse_runs(para), inner_w)
                if lines is None:
                    ok = False
                    break
                all_lines += lines
            if not ok:
                continue
            els.append(("body", s, all_lines))
        if badge_txt:
            s = ts("badge_size", gf, st["badge_fg"], 1.0, stroke=False)
            els.append(("badge", s, [[[(badge_txt, False)]]]))
        if cta_txt:
            s = ts("cta_size", bf, st["accent"], 1.2)
            lines = s.wrap(parse_runs(cta_txt), inner_w)
            if lines is None:
                continue
            els.append(("cta", s, lines))

        # heights
        heights = []
        for kind, s, lines in els:
            if kind == "badge":
                heights.append(int(s.size * 1.55))
            else:
                extra = 2 * int((box or {}).get("pad_y", 0) * s.size) if box else 0
                heights.append(int(s.cap + (len(lines) - 1) * s.line_h + s.size * 0.25 + s.stroke + extra))
        gaps = [int(max(s.size for _, s, _ in els) * 0.32 * (1 if not box else 1.4))] if els else [0]
        total = sum(heights) + gaps[0] * max(0, len(els) - 1)
        if total <= inner_h:
            break
    else:
        raise ValueError("text does not fit on the slide even at the smallest size - shorten it")

    if position == "top":
        y = sy0 + pad
    elif position == "bottom":
        y = sy1 - pad - total
    else:
        y = sy0 + pad + (inner_h - total) // 2
    placed = []
    for (kind, s, lines), eh in zip(els, heights):
        placed.append(dict(kind=kind, style=s, lines=lines, top=int(y), height=eh))
        y += eh + gaps[0]
    return dict(elements=placed, align=align, safe=(sx0, sy0, sx1, sy1), pad=pad, box_pad_x=box_pad_x,
                badge_old=badge_old, k=k)


# --------------------------------------------------------------------------- drawing
def _draw_line(layer, draw, s: TextStyle, line, x: float, baseline: float, color, boxes: list) -> None:
    for wi, word in enumerate(line):
        if wi:
            x += s.space
        for chunk, hl in word:
            for kind, piece in s.pieces(chunk):
                if kind == "emoji":
                    s.emoji.draw(layer, x, baseline, piece)
                    ew = s.emoji.length(piece)
                    boxes.append((int(x), int(baseline - s.size * 0.85), int(x + ew), int(baseline + s.size * 0.15)))
                    x += ew
                    continue
                font = s.fallback if kind == "fb" else s.font
                fill = s.accent if hl else color
                draw.text((x, baseline), piece, font=font, fill=fill, anchor="ls",
                          stroke_width=s.stroke, stroke_fill=s.stroke_color)
                bb = draw.textbbox((x, baseline), piece, font=font, anchor="ls", stroke_width=s.stroke)
                boxes.append(bb)
                x += font.getlength(piece)


def _union(bbs):
    bbs = [b for b in bbs if b]
    if not bbs:
        return None
    return (min(b[0] for b in bbs), min(b[1] for b in bbs), max(b[2] for b in bbs), max(b[3] for b in bbs))


def draw_slide(base: Image.Image, lay: dict, st: dict, counter: str | None = None) -> list[tuple[str, tuple]]:
    """Draw text onto base (RGBA). Returns [(element, bbox)] of everything drawn."""
    w, h = base.size
    sx0, sy0, sx1, sy1 = lay["safe"]
    pad, align, k = lay["pad"], lay["align"], lay["k"]
    left, right = sx0 + pad + lay["box_pad_x"], sx1 - pad - lay["box_pad_x"]
    els = lay["elements"]
    if not els and not counter:
        return []

    # scrim: soft dark band behind the text block (clean style)
    if st.get("scrim") and els:
        top = els[0]["top"]
        bot = els[-1]["top"] + els[-1]["height"]
        span = bot - top
        y0, y1 = max(0, int(top - span * 0.6 - 120 * k)), min(h, int(bot + span * 0.45 + 120 * k))
        alpha = float(st["scrim"].get("alpha", 0.75))
        band = Image.new("L", (1, max(2, y1 - y0)))
        n = band.height
        for y in range(n):
            t = y / (n - 1)
            edge = min(t / 0.35, (1 - t) / 0.25, 1.0) if y1 < h else min(t / 0.35, 1.0)
            band.putpixel((0, y), int(255 * alpha * max(0.0, edge) ** 1.4))
        band = band.resize((w, n))
        black = Image.new("RGBA", (w, n), (0, 0, 0, 255))
        black.putalpha(band)
        base.alpha_composite(black, (0, y0))

    layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    drawn: list[tuple[str, tuple]] = []
    box = st.get("box")

    for el in els:
        s: TextStyle = el["style"]
        kind = el["kind"]
        if kind == "badge":
            text = el["lines"][0][0][0][0]
            tw = s.font.getlength(text)
            ph, pw = int(s.size * 1.45), int(tw + s.size * 0.9)
            old = lay.get("badge_old")
            old_font = load_font(s.font.path, int(s.size * 0.62)) if old else None
            old_w = old_font.getlength(old) + s.size * 0.35 if old else 0
            total_w = pw + old_w
            x0 = left if align == "left" else int((left + right - total_w) / 2)
            y0 = el["top"]
            draw.rounded_rectangle((x0, y0, x0 + pw, y0 + ph), radius=ph // 2, fill=hex_rgba(st["badge_bg"]))
            draw.text((x0 + pw / 2, y0 + ph / 2), text, font=s.font, fill=hex_rgba(st["badge_fg"]), anchor="mm")
            bb = [(x0, y0, x0 + pw, y0 + ph)]
            if old:
                ox = x0 + pw + s.size * 0.35
                oy = y0 + ph / 2
                mc = hex_rgba(st["muted"])
                sw = max(2, int(s.size * 0.05))
                draw.text((ox, oy), old, font=old_font, fill=mc, anchor="lm",
                          stroke_width=int(old_font.size * st["stroke"]), stroke_fill=hex_rgba(st["stroke_color"]))
                obb = draw.textbbox((ox, oy), old, font=old_font, anchor="lm")
                draw.line((obb[0] - 4, (obb[1] + obb[3]) / 2, obb[2] + 4, (obb[1] + obb[3]) / 2), fill=mc, width=sw)
                bb.append(obb)
            drawn.append(("badge", _union(bb)))
            continue

        color = s.color
        if kind == "kicker":
            color = hex_rgba(st["accent"])
        if kind == "cta":
            color = hex_rgba(st["accent"]) if not box else s.color
        pad_y = int(box.get("pad_y", 0) * s.size) if box else 0
        baseline = el["top"] + pad_y + s.cap
        el_boxes = []
        for line in el["lines"]:
            lw = s.line_len(line)
            x = left if align == "left" else (left + right - lw) / 2
            if box:
                bx = int(box["pad_x"] * s.size)
                rect = (x - bx, baseline - s.cap - pad_y - s.size * 0.12, x + lw + bx, baseline + s.size * 0.22 + pad_y)
                draw.rounded_rectangle(rect, radius=int(box["radius"] * s.size), fill=hex_rgba(box["fill"]))
                el_boxes.append(tuple(int(v) for v in rect))
            line_boxes: list = []
            _draw_line(layer, draw, s, line, x, baseline, color, line_boxes)
            el_boxes += line_boxes
            baseline += s.line_h
        drawn.append((kind, _union(el_boxes)))

    if counter:
        cf = load_font(els[0]["style"].font.path if els else resolve_font(st["body_font"]), int(30 * k))
        cx, cy = sx1 - pad - 18 * k, sy0 + pad + 10 * k
        tb = draw.textbbox((cx, cy), counter, font=cf, anchor="ra")
        r = (tb[0] - 18 * k, tb[1] - 10 * k, tb[2] + 18 * k, tb[3] + 10 * k)
        draw.rounded_rectangle(r, radius=int((r[3] - r[1]) / 2), fill=(0, 0, 0, 110))
        draw.text((cx, cy), counter, font=cf, fill=(255, 255, 255, 235), anchor="ra")
        drawn.append(("counter", tuple(int(v) for v in r)))

    shadow = st.get("shadow")
    if shadow:
        dx, dy, blur, col = shadow
        alpha = layer.getchannel("A")
        sh = Image.new("RGBA", base.size, hex_rgba(col) if not isinstance(col, tuple) else col)
        sh.putalpha(alpha.point(lambda a: a * (sh.getpixel((0, 0))[3] / 255)))
        sh = sh.filter(ImageFilter.GaussianBlur(blur * k))
        base.alpha_composite(sh, (int(dx * k), int(dy * k)))
    base.alpha_composite(layer)
    return [(n, b) for n, b in drawn if b]


# --------------------------------------------------------------------------- QA
def check_safe_zone(boxes: list[tuple[str, tuple]], size: tuple[int, int] | str,
                    zone: dict | None = None, min_px: int | None = None,
                    sizes: dict | None = None) -> list[str]:
    """Return problems ([] = OK): any text box outside the safe area, or text too small."""
    if isinstance(size, str):
        zone = zone or SAFE_ZONES[size]
        size = SIZES[size]
    zone = zone or SAFE_ZONES["tiktok"]
    sx0, sy0, sx1, sy1 = safe_rect(size, zone)
    problems = []
    for name, (x0, y0, x1, y1) in boxes:
        out = []
        if x0 < sx0:
            out.append(f"{sx0 - x0}px too far left")
        if x1 > sx1:
            out.append(f"{x1 - sx1}px into the right-side buttons area")
        if y0 < sy0:
            out.append(f"{sy0 - y0}px into the top bar")
        if y1 > sy1:
            out.append(f"{y1 - sy1}px into the bottom caption area")
        if out:
            problems.append(f"{name} outside safe zone: " + ", ".join(out))
    if min_px and sizes:
        for name, px in sizes.items():
            if px < min_px:
                problems.append(f"{name} font {px}px is below the readable minimum {min_px}px")
    return problems


def draw_safe_overlay(img: Image.Image, zone: dict) -> Image.Image:
    """Debug view: red = UI covers this area."""
    w, h = img.size
    sx0, sy0, sx1, sy1 = safe_rect((w, h), zone)
    ov = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    red = (255, 0, 60, 70)
    d.rectangle((0, 0, w, sy0), fill=red)
    d.rectangle((0, sy1, w, h), fill=red)
    d.rectangle((0, sy0, sx0, sy1), fill=red)
    d.rectangle((sx1, sy0, w, sy1), fill=red)
    d.rectangle((sx0, sy0, sx1, sy1), outline=(255, 0, 60, 220), width=3)
    return Image.alpha_composite(img.convert("RGBA"), ov)


# --------------------------------------------------------------------------- public API
def render_slide(slide: dict, out: str | Path | None, *, style: str | dict = "bold", size: str | tuple = "tiktok",
                 zone: dict | None = None, fonts_dir=None, counter: str | None = None, debug: bool = False,
                 fmt: str | None = None) -> tuple[Path | None, list[str], Image.Image]:
    """Render one slide. Returns (path, problems, image). out=None -> nothing written."""
    size_name = size if isinstance(size, str) else None
    wh = SIZES[size] if isinstance(size, str) else tuple(size)
    zone = dict(zone or SAFE_ZONES.get(size_name or "", SAFE_ZONES["tiktok"]))
    style_name = slide.get("style") or style
    st = _merge_style(style_name, {k: v for k, v in slide.items() if k not in ("style",)})
    img = make_background(slide.get("bg") or st["bg_default"], wh, slide.get("bg_pos"),
                          dim=float(slide.get("bg_dim", st["bg_dim"]) or 0), blur=float(slide.get("bg_blur", 0) or 0))
    lay = layout_slide(slide, wh, st, zone, fonts_dir)
    boxes = draw_slide(img, lay, st, counter=counter)
    px = {e["kind"]: int(e["style"].size / lay["k"]) for e in lay["elements"]}
    problems = check_safe_zone(boxes, wh, zone, MIN_READABLE_PX, {k: v for k, v in px.items() if k != "badge"})
    if debug:
        img = draw_safe_overlay(img, zone)
    path = None
    if out:
        path = Path(out)
        path.parent.mkdir(parents=True, exist_ok=True)
        f = (fmt or path.suffix.lstrip(".") or "png").lower()
        if f in ("jpg", "jpeg"):
            img.convert("RGB").save(path, quality=93, subsampling=0)
        elif str(slide.get("bg")) == "transparent":
            img.save(path)  # keep alpha
        else:
            img.convert("RGB").save(path)
    return path, problems, img


def slide_name(job_id: str, lang: str | None, n: int, wh: tuple[int, int], ext: str = "png") -> str:
    bits = [str(job_id)] + ([lang] if lang else []) + [f"slide_{n:02d}", f"{wh[0]}x{wh[1]}"]
    return "_".join(bits) + f".{ext}"


def render_carousel(slides: list[dict], out_dir: str | Path, *, job_id: str, lang: str | None = "en",
                    style: str = "bold", size: str = "tiktok", zone: dict | None = None, fonts_dir=None,
                    counter: bool = False, ext: str = "png", debug: bool = False,
                    skip_existing: bool = False) -> tuple[list[Path], list[str]]:
    """Render every slide as <id>_<lang>_slide_NN_<WxH>.<ext>. Returns (files, problems)."""
    wh = SIZES[size] if isinstance(size, str) else tuple(size)
    files, problems = [], []
    for i, slide in enumerate(slides, 1):
        out = Path(out_dir) / slide_name(job_id, lang, i, wh, ext)
        if skip_existing and out.exists():
            files.append(out)
            continue
        path, probs, _ = render_slide(slide, out, style=style, size=size, zone=zone, fonts_dir=fonts_dir,
                                      counter=f"{i}/{len(slides)}" if counter else None, debug=debug)
        files.append(path)
        problems += [f"slide {i}: {p}" for p in probs]
    return files, problems


# --------------------------------------------------------------------------- specs
def parse_slides_cell(text: str) -> list[dict]:
    """CSV cell format:  Title | body || Title 2 | body 2 | $19.99   (|| = next slide)."""
    out = []
    for part in str(text or "").split("||"):
        bits = [b.strip() for b in part.split("|")]
        if not any(bits):
            continue
        d = {"title": bits[0]}
        if len(bits) > 1 and bits[1]:
            d["body"] = bits[1]
        if len(bits) > 2 and bits[2]:
            d["badge"] = bits[2]
        if len(bits) > 3 and bits[3]:
            d["cta"] = bits[3]
        out.append(d)
    return out


def load_spec(path: str | Path) -> dict:
    p = Path(path)
    if p.suffix.lower() == ".json":
        data = json.loads(p.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {"slides": data}
    if p.suffix.lower() == ".csv":
        with p.open(encoding="utf-8-sig", newline="") as fh:
            rows = [{k.strip(): (v or "").strip() for k, v in r.items() if k} for r in csv.DictReader(fh)]
        return {"slides": [{k: v for k, v in r.items() if v and k not in ("slide", "id")} for r in rows]}
    raise ValueError("spec must be .json or .csv")


def resolve_bg(value: str, base: Path) -> str:
    if not value or value.startswith(("#", "gradient:")):
        return value
    p = Path(value)
    if not p.is_absolute():
        p = base / p
    return str(p)


# --------------------------------------------------------------------------- demo
def _demo_photo(path: Path, seed: int, size=(1080, 1920)) -> Path:
    """Synthetic 'product photo' so the demo needs no AI and no internet."""
    import random
    rnd = random.Random(seed)
    w, h = size
    palettes = [((236, 214, 190), (120, 86, 60)), ((190, 214, 236), (40, 70, 110)),
                ((226, 236, 200), (70, 100, 50)), ((240, 200, 210), (120, 50, 80))]
    a, b = palettes[seed % len(palettes)]
    img = make_background(f"gradient:#{a[0]:02x}{a[1]:02x}{a[2]:02x},#{b[0]:02x}{b[1]:02x}{b[2]:02x}", size)
    d = ImageDraw.Draw(img)
    for _ in range(14):
        r = rnd.randint(60, 260)
        x, y = rnd.randint(0, w), rnd.randint(0, h)
        c = tuple(min(255, v + rnd.randint(-30, 40)) for v in a) + (90,)
        d.ellipse((x - r, y - r, x + r, y + r), fill=c)
    cx, cy = w // 2, int(h * 0.58)
    d.rounded_rectangle((cx - 230, cy - 300, cx + 230, cy + 300), radius=80, fill=(250, 250, 250, 255))
    d.ellipse((cx - 150, cy - 180, cx + 150, cy + 120), fill=tuple(b) + (255,))
    d.rectangle((cx - 240, cy + 300, cx + 240, cy + 330), fill=(0, 0, 0, 60))
    img = img.filter(ImageFilter.GaussianBlur(2)).convert("RGB")
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path)
    return path


def demo(out: Path, fonts_dir=None, debug: bool = False) -> list[Path]:
    out = Path(out)
    bgs = [_demo_photo(out / "_bg" / f"bg{i}.png", i) for i in range(4)]
    files = []
    sets = {
        "bold": ("tiktok", [
            {"title": "3 desk gadgets *under $20*", "body": "you didn't know you needed 👀", "bg": str(bgs[0])},
            {"title": "Sunset mood lamp", "body": "- 16 colours, touch control\n- USB-C, no batteries",
             "badge": "$14.99", "badge_old": "$29.99", "bg": str(bgs[1])},
            {"title": "Which one is your fave?", "cta": "Links in the shop tab", "bg": str(bgs[2])}]),
        "box": ("tiktok", [
            {"title": "POV: you finally fixed your *messy desk*", "bg": str(bgs[3])},
            {"title": "Cable box", "body": "Hides 6 chargers. Looks clean.", "badge": "$11.90", "bg": str(bgs[0])}]),
        "clean": ("ig", [
            {"kicker": "Tested for 30 days", "title": "The *only* lamp I kept", "body": "Warm light, no flicker, "
             "and it dims with one tap.", "badge": "$24.99", "bg": str(bgs[1])},
            {"title": "Worth it?", "body": "Yes - if you work late. Skip it if you need a bright task light.",
             "cta": "Save this for later", "bg": str(bgs[2])}]),
        "editorial": ("tiktok", [
            {"kicker": "Desk setup 101", "title": "5 rules for a desk you *love* working at",
             "body": "1. One cable path\n2. Light from the side\n3. Nothing on the floor"},
            {"title": "Rule 1: one cable path", "body": "Run every cable to one corner. A $10 tray under the "
             "desk does it.", "cta": "Follow for rule 2 →"}]),
    }
    for style, (size, slides) in sets.items():
        got, probs = render_carousel(slides, out, job_id=f"demo-{style}", lang="en", style=style, size=size,
                                     fonts_dir=fonts_dir, counter=True, debug=debug)
        files += got
        for p in probs:
            print(f"  {style}: {p}")
    return files


# --------------------------------------------------------------------------- CLI
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fonts", help="download the free OFL fonts into a folder")
    f.add_argument("--dest", default=str(Path.cwd() / "fonts"))
    d = sub.add_parser("demo", help="render sample slides in every style")
    d.add_argument("--out", default="slides-demo")
    d.add_argument("--fonts", default=None)
    d.add_argument("--debug", action="store_true", help="draw the safe zone in red")
    for name in ("render", "check"):
        r = sub.add_parser(name, help=("render a spec to images" if name == "render" else
                                       "layout + safe-zone check only, writes nothing"))
        r.add_argument("spec", help="spec.json ({style,size,slides:[...]}) or slides.csv (one row per slide)")
        r.add_argument("--out", default="output")
        r.add_argument("--id", default=None, help="job id used in file names (default: spec file name)")
        r.add_argument("--lang", default="en")
        r.add_argument("--style", default=None, choices=list(STYLES))
        r.add_argument("--size", default=None, choices=list(SIZES))
        r.add_argument("--fonts", default=None, help="folder with .ttf/.otf files")
        r.add_argument("--counter", action="store_true", help="show 1/5 page counter")
        r.add_argument("--debug", action="store_true", help="draw the safe zone in red")
        r.add_argument("--ext", default="png", choices=["png", "jpg"])
        r.add_argument("--strict", action="store_true", help="exit 1 when any slide has a problem")
    sub.add_parser("styles", help="list styles, sizes and safe zones")
    a = ap.parse_args(argv)

    if a.cmd == "fonts":
        got = download_fonts(a.dest)
        print(f"{len(got)} font(s) in {a.dest}")
        return 0 if got else 1
    if a.cmd == "styles":
        print("styles:", ", ".join(STYLES))
        for k, v in SIZES.items():
            print(f"  {k:10s} {v[0]}x{v[1]}  safe zone {SAFE_ZONES[k]}")
        return 0
    if a.cmd == "demo":
        files = demo(Path(a.out), a.fonts, a.debug)
        print(f"{len(files)} slide(s) in {a.out}")
        return 0
    spec_path = Path(a.spec)
    spec = load_spec(spec_path)
    style = a.style or spec.get("style", "bold")
    size = a.size or spec.get("size", "tiktok")
    slides = [dict(s, bg=resolve_bg(s.get("bg", ""), spec_path.parent)) for s in spec.get("slides", [])]
    job_id = a.id or spec.get("id") or spec_path.stem
    if a.cmd == "check":
        problems = []
        for i, s in enumerate(slides, 1):
            _, probs, _ = render_slide(s, None, style=style, size=size, fonts_dir=a.fonts)
            problems += [f"slide {i}: {p}" for p in probs]
        print("\n".join(problems) if problems else "OK - all text inside the safe zone")
        return 1 if problems else 0
    files, problems = render_carousel(slides, a.out, job_id=job_id, lang=a.lang, style=style, size=size,
                                      fonts_dir=a.fonts, counter=a.counter or spec.get("counter", False),
                                      ext=a.ext, debug=a.debug)
    for p in files:
        print(p)
    for p in problems:
        print(f"PROBLEM {p}", file=sys.stderr)
    return 1 if (problems and a.strict) else 0


if __name__ == "__main__":
    sys.exit(main())
