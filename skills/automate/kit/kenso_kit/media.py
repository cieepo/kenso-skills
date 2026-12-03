"""ffmpeg + Pillow helpers for images and video.

    from kenso_kit import media
    media.require_ffmpeg()
    info = media.probe("clip.mp4")             # {'width':1080,'height':1920,'duration':12.3,...}
    problems = media.check_image("a.png", size=(1080, 1920))
    media.fit_cover("in.jpg", "out.png", 1080, 1920)
"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path


class MediaError(RuntimeError):
    pass


def have_ffmpeg() -> bool:
    return bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


def require_ffmpeg() -> None:
    if not have_ffmpeg():
        raise MediaError("ffmpeg is not installed. Windows: winget install Gyan.FFmpeg  |  "
                         "Mac: brew install ffmpeg  |  Linux: sudo apt install ffmpeg  (then reopen the window)")


def ffmpeg(*args: str, quiet: bool = True, cwd: str | Path | None = None) -> None:
    require_ffmpeg()
    cmd = ["ffmpeg", "-y", *(["-hide_banner", "-loglevel", "error"] if quiet else []), *map(str, args)]
    res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                         cwd=str(cwd) if cwd else None)
    if res.returncode != 0:
        raise MediaError(f"ffmpeg failed: {res.stderr.strip()[-800:]}")


def probe(path: str | Path) -> dict:
    require_ffmpeg()
    res = subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams",
                          str(path)], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if res.returncode != 0:
        raise MediaError(f"ffprobe failed for {path}: {res.stderr.strip()[:300]}")
    data = json.loads(res.stdout)
    video = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), {})
    audio = next((s for s in data.get("streams", []) if s.get("codec_type") == "audio"), None)
    return {
        "width": int(video.get("width", 0) or 0),
        "height": int(video.get("height", 0) or 0),
        "duration": float(data.get("format", {}).get("duration", 0) or 0),
        "has_audio": audio is not None,
        "size_mb": round(int(data.get("format", {}).get("size", 0) or 0) / 1_048_576, 2),
        "codec": video.get("codec_name"),
        "fps": _fps(video.get("avg_frame_rate") or video.get("r_frame_rate")),
    }


def _fps(rate: str | None) -> float:
    try:
        num, den = (rate or "0/1").split("/")
        return round(float(num) / float(den), 3) if float(den) else 0.0
    except (ValueError, ZeroDivisionError):
        return 0.0


def image_size(path: str | Path) -> tuple[int, int]:
    from PIL import Image
    with Image.open(path) as im:
        return im.size


def aspect_ok(w: int, h: int, ratio: tuple[int, int] = (9, 16), tol: float = 0.02) -> bool:
    return abs((w / h) - (ratio[0] / ratio[1])) <= tol * (ratio[0] / ratio[1])


def check_image(path: str | Path, *, size: tuple[int, int] | None = None, ratio: tuple[int, int] | None = None,
                min_size: tuple[int, int] | None = None, max_mb: float | None = None,
                not_blank: bool = False) -> list[str]:
    """Return a list of human-readable problems ([] = OK)."""
    p = Path(path)
    if not p.exists():
        return [f"missing file {p.name}"]
    problems = []
    try:
        w, h = image_size(p)
    except Exception as exc:
        return [f"not a readable image: {exc}"]
    if size and (w, h) != tuple(size):
        problems.append(f"size {w}x{h}, expected {size[0]}x{size[1]}")
    if ratio and not aspect_ok(w, h, ratio):
        problems.append(f"aspect {w}x{h} is not {ratio[0]}:{ratio[1]}")
    if min_size and (w < min_size[0] or h < min_size[1]):
        problems.append(f"too small {w}x{h}, need at least {min_size[0]}x{min_size[1]}")
    if max_mb and p.stat().st_size / 1_048_576 > max_mb:
        problems.append(f"file larger than {max_mb} MB")
    if not_blank and is_blank(p):
        problems.append("image is blank / a single flat color")
    return problems


def is_blank(path: str | Path, tolerance: float = 4.0) -> bool:
    """True when the image is (almost) one flat color - a failed render or empty download."""
    from PIL import Image, ImageStat
    with Image.open(path) as im:
        small = im.convert("RGB").resize((64, 64))
        return max(ImageStat.Stat(small).stddev) < tolerance


def fit_cover(src: str | Path, dst: str | Path, width: int, height: int, quality: int = 95) -> Path:
    """Resize + center-crop to exactly width x height (like CSS object-fit: cover)."""
    from PIL import Image, ImageOps
    dst = Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(src) as im:
        im = ImageOps.exif_transpose(im).convert("RGB")
        out = ImageOps.fit(im, (width, height), method=Image.LANCZOS, centering=(0.5, 0.5))
        out.save(dst, quality=quality)
    return dst


def fit_contain(src: str | Path, dst: str | Path, width: int, height: int, bg=(0, 0, 0)) -> Path:
    """Resize to fit inside width x height and pad (letterbox) with bg color."""
    from PIL import Image, ImageOps
    dst = Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(src) as im:
        im = ImageOps.exif_transpose(im).convert("RGB")
        im.thumbnail((width, height), Image.LANCZOS)
        canvas = Image.new("RGB", (width, height), bg)
        canvas.paste(im, ((width - im.width) // 2, (height - im.height) // 2))
        canvas.save(dst)
    return dst


def output_name(job_id: str, part: str | int | None = None, *, lang: str | None = None,
                size: tuple[int, int] | None = None, ext: str = "png") -> str:
    """P1042_en_slide_01_1080x1920.png style names."""
    bits = [str(job_id)]
    if lang:
        bits.append(lang)
    if part is not None:
        bits.append(f"{part:02d}" if isinstance(part, int) else str(part))
    if size:
        bits.append(f"{size[0]}x{size[1]}")
    return "_".join(bits) + f".{ext.lstrip('.')}"
