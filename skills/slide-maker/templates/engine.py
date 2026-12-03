"""slide-maker engine - renders carousel slides from jobs.csv with code (Pillow).

Text is drawn by code at exact positions inside the platform safe zone, so it is always
spelled right and never needs an AI correction loop. Backgrounds come from AI images
(e.g. the chatgpt-images engine output), photos, colours or gradients.

Needs slides.py (copied from skills/slide-maker/scripts/) next to this file and the
fonts/ folder (python slides.py fonts --dest fonts).

jobs.csv columns (only id + slides or spec are required):
    id         P1042                                  -> output/P1042/P1042_en_slide_01_1080x1920.png
    slides     Title | body | badge || Title 2 | body  (|| = next slide, *word* = accent colour)
    spec       specs/P1042.json                        (instead of slides: full JSON spec)
    bg         image.png | a.png|b.png | folder/ | ../img-engine/output/{id}_{lang}_*.png | #hex | gradient:#a,#b
    lang, style, size, price, old_price, cta, counter  (override config per row)
"""
from __future__ import annotations

import glob
from pathlib import Path

from kenso_kit import SkipJob  # noqa: F401

import slides  # copied from skills/slide-maker/scripts/slides.py

NEEDS_BROWSER = False
NEEDS_FFMPEG = False
REQUIRES = ["PIL"]
IMAGE_EXT = (".png", ".jpg", ".jpeg", ".webp")


def _c(ctx) -> dict:
    return ctx.cfg.get("slides") or {}


def doctor(cfg):
    c = cfg.get("slides") or {}
    root = Path(cfg.get("_root", "."))
    fonts = root / c.get("fonts", "fonts")
    have = sorted(p.name for p in fonts.glob("*.tt*")) if fonts.exists() else []
    yield (bool(have), f"fonts folder: {len(have)} font(s)", "run: .venv\\Scripts\\python slides.py fonts --dest fonts")
    yield (c.get("style", "bold") in slides.STYLES, f"style {c.get('style', 'bold')}",
           f"use one of: {', '.join(slides.STYLES)}")


def expand_bgs(value: str, job_id: str, lang: str, n: int, root: Path) -> list[str]:
    """One background per slide. Lists, folders and globs are cycled if they are short."""
    value = (value or "").strip()
    if not value:
        return [""] * n
    if value.startswith(("#", "gradient:")):
        return [value] * n
    items: list[str] = []
    for part in value.split("|"):
        part = part.strip().replace("{id}", job_id).replace("{lang}", lang)
        if not part:
            continue
        p = Path(part) if Path(part).is_absolute() else root / part
        if p.is_dir():
            items += [str(f) for f in sorted(p.iterdir()) if f.suffix.lower() in IMAGE_EXT]
        elif any(ch in part for ch in "*?["):
            items += sorted(glob.glob(str(p)))
        else:
            items.append(str(p) if not part.startswith(("#", "gradient:")) else part)
    if not items:
        raise FileNotFoundError(f"no background images found for: {value}")
    missing = [i for i in items if not i.startswith(("#", "gradient:")) and not Path(i).exists()]
    if missing:
        raise FileNotFoundError(f"background not found: {missing[0]}")
    return [items[i % len(items)] for i in range(n)]


def build_slides(job, ctx) -> list[dict]:
    c = _c(ctx)
    if job.get("spec"):
        spec_path = Path(job["spec"]) if Path(job["spec"]).is_absolute() else ctx.root / job["spec"]
        spec = slides.load_spec(spec_path)
        items = [dict(s, bg=slides.resolve_bg(s.get("bg", ""), spec_path.parent)) for s in spec.get("slides", [])]
    else:
        items = slides.parse_slides_cell(job.get("slides", ""))
    if not items:
        raise SkipJob("no slides text in this row")
    lang = job.get("lang", c.get("lang", "en"))
    bgs = expand_bgs(job.get("bg", c.get("bg", "")), job.id, lang, len(items), ctx.root)
    for s, bg in zip(items, bgs):
        if bg and not s.get("bg"):
            s["bg"] = bg
    if job.get("price"):
        i = min(int(c.get("price_slide", 2)), len(items)) - 1
        items[i].setdefault("badge", job["price"])
        if job.get("old_price"):
            items[i].setdefault("badge_old", job["old_price"])
    if job.get("cta", c.get("cta")):
        items[-1].setdefault("cta", job.get("cta", c.get("cta")))
    return items


def process(job, ctx) -> dict | None:
    c = _c(ctx)
    lang = job.get("lang", c.get("lang", "en"))
    style = job.get("style", c.get("style", "bold"))
    size = job.get("size", c.get("size", "tiktok"))
    zone = dict(slides.SAFE_ZONES[size], **(c.get("safe_zone") or {}))
    items = build_slides(job, ctx)
    counter = str(job.get("counter", c.get("counter", False))).lower() in ("1", "true", "yes")
    out_dir = (ctx.root / "logs" / f"dry_{job.id}") if ctx.dry_run else (ctx.out / job.id)
    files, problems = slides.render_carousel(
        items, out_dir, job_id=job.id, lang=lang, style=style, size=size, zone=zone,
        fonts_dir=ctx.root / c.get("fonts", "fonts"), counter=counter, ext=c.get("format", "png"),
        debug=ctx.dry_run)  # dry run: safe zone drawn in red for checking
    for p in problems:
        ctx.log.warning(f"  {p}")
    if problems and c.get("strict", True):
        raise ValueError(f"{len(problems)} layout problem(s): {problems[0]} - shorten the text or change style")
    ctx.log.info(f"  {len(files)} slide(s) -> {out_dir}")
    if ctx.dry_run:
        return None
    return {"files": [str(f) for f in files], "slides": len(files), "style": style, "size": size}
