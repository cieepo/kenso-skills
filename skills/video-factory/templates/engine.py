"""video-factory engine - turns images + a script into finished 9:16 videos with ffmpeg.

Per job: free edge-tts voice (or your own voice file) -> word-timed subtitles -> Ken Burns
slideshow with crossfades -> hook text on the first seconds -> music bed ducked under the
voice -> loudness -14 LUFS -> TikTok/Reels/Shorts export -> QA (size, audio, length).
Zero Claude usage at runtime.

Needs next to this file: vf.py (skills/video-factory/scripts), slides.py
(skills/slide-maker/scripts, for the hook text) and fonts/ (python slides.py fonts --dest fonts).

jobs.csv columns (id + images required):
    id        P1042                       -> output/P1042_en_video_1080x1920.mp4
    images    a.png|b.png | folder/ | ../slide-engine/output/{id}/*.png
    script    text the voice reads (empty = no voice, music only)
    voice     edge-tts voice (python vf.py voices --lang pl) or elevenlabs:<voice_id>
    voice_file  your own recording instead of script (subtitles via local Whisper)
    music, hook, lang, sub_style, preset, transition   (override config per row)
"""
from __future__ import annotations

import shutil
from pathlib import Path

from kenso_kit import SkipJob

import vf  # copied from skills/video-factory/scripts/vf.py

NEEDS_BROWSER = False
NEEDS_FFMPEG = True
REQUIRES = ["PIL", "edge_tts"]

ROW_KEYS = ("images", "script", "voice", "voice_file", "music", "hook", "lang", "sub_style", "preset",
            "transition", "music_volume", "hook_secs", "rate")


def _c(ctx) -> dict:
    return ctx.cfg.get("video") or {}


def doctor(cfg):
    root = Path(cfg.get("_root", "."))
    c = cfg.get("video") or {}
    yield (bool(shutil.which("ffmpeg")), "ffmpeg + ffprobe", "Windows: winget install Gyan.FFmpeg")
    fonts = root / c.get("fonts", "fonts")
    yield (fonts.exists() and any(fonts.glob("*.tt*")), "fonts folder", "python slides.py fonts --dest fonts")
    yield ((root / "slides.py").exists(), "slides.py (hook text)", "copy skills/slide-maker/scripts/slides.py here")
    music = c.get("music")
    if music:
        yield ((root / music).exists(), f"music {music}", "put a royalty-free track there or set video.music: ''")


def build_spec(job, ctx) -> dict:
    c = _c(ctx)
    spec = {k: v for k, v in c.items() if k not in ("out_name",)}
    for k in ROW_KEYS:
        if job.get(k) not in (None, ""):
            spec[k] = job.get(k)
    lang = spec.get("lang", "en")
    if not spec.get("images"):
        raise SkipJob("no images column")
    spec["images"] = str(spec["images"]).replace("{id}", job.id).replace("{lang}", lang)
    for k in ("music_volume", "hook_secs", "fade", "min_secs", "per_image", "tail", "loudness"):
        if k in spec and spec[k] not in (None, ""):
            spec[k] = float(spec[k])
    if not spec.get("music"):
        spec.pop("music", None)
    if not spec.get("hook"):
        spec.pop("hook", None)
    return spec


def process(job, ctx) -> dict | None:
    spec = build_spec(job, ctx)
    lang = spec.get("lang", "en")
    p = vf.PRESETS[spec.get("preset", "tiktok")]
    name = f"{job.id}_{lang}_video_{p['w']}x{p['h']}.mp4"
    out = (ctx.root / "logs" / f"dry_{name}") if ctx.dry_run else (ctx.out / name)
    if out.exists() and not ctx.dry_run:
        return {"file": str(out), "note": "already rendered"}   # idempotent: delete the file to redo
    work = ctx.root / "work" / job.id                            # resumable: voice is reused on retry
    info = vf.make(spec, out, base=ctx.root, work=work, log=ctx.log.info)
    if info["problems"]:
        raise ValueError("video QA: " + "; ".join(info["problems"]))
    ctx.log.info(f"  {out.name}  {info['duration']}s")
    if ctx.dry_run:
        return None
    if info.get("srt") and _c(ctx).get("write_srt", False):
        # off by default: an inbox/ engine reading this folder would treat .srt as its own job
        shutil.copyfile(info["srt"], out.with_suffix(".srt"))
    if not _c(ctx).get("keep_work", False):
        shutil.rmtree(work, ignore_errors=True)
    return {"file": str(out), "duration": info["duration"]}
