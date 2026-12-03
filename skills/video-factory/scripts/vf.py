#!/usr/bin/env python3
"""video-factory (vf) - short-form video with ffmpeg, no editor, no AI usage at runtime.

    python vf.py make spec.json --out final.mp4      # images + script -> voiced, subtitled 9:16 video
    python vf.py slideshow a.png b.png c.png --out s.mp4 --secs 9 --kenburns
    python vf.py tts "Hello there" --voice en-US-AndrewNeural --out v.mp3 --words v.json
    python vf.py voices --lang pl                     # list free edge-tts voices
    python vf.py transcribe talk.mp4 --out talk.json --model small   # local Whisper -> word timings
    python vf.py subs talk.json --out talk.ass --style tiktok       # words/SRT -> styled ASS (or .srt)
    python vf.py burn video.mp4 talk.ass --out subbed.mp4 --fonts fonts
    python vf.py music video.mp4 bed.mp3 --out mixed.mp4 --volume 0.18 --duck
    python vf.py hook video.mp4 "3 gadgets under $20" --out hooked.mp4 --secs 2
    python vf.py cut long.mp4 --at "1:10-1:45, 2:00-2:31.5" --out-dir clips --vertical blur
    python vf.py loudnorm in.mp4 --out out.mp4 --target -14
    python vf.py export in.mp4 --preset tiktok --out final.mp4
    python vf.py probe file.mp4

Needs ffmpeg + ffprobe on PATH. Optional: edge-tts (free voices, many languages incl.
Polish), faster-whisper or openai-whisper (local subtitles), Pillow (hook text),
ELEVENLABS_API_KEY for ElevenLabs voices. slides.py (slide-maker) next to this file
or in ../../slide-maker/scripts is used for pixel-perfect hook text.
Built with kenso-skills - https://github.com/cieepo/kenso-skills
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
for _p in (HERE, HERE.parent.parent / "slide-maker" / "scripts"):
    if (_p / "slides.py").exists() and str(_p) not in sys.path:
        sys.path.append(str(_p))

PRESETS = {
    # width, height, fps, max seconds, video bitrate cap, audio bitrate
    "tiktok": dict(w=1080, h=1920, fps=30, max_secs=600, maxrate="12M", abr="192k"),
    "reels": dict(w=1080, h=1920, fps=30, max_secs=180, maxrate="10M", abr="192k"),
    "shorts": dict(w=1080, h=1920, fps=30, max_secs=180, maxrate="12M", abr="192k"),
    "square": dict(w=1080, h=1080, fps=30, max_secs=600, maxrate="10M", abr="192k"),
}
TRANSITIONS = ["fade", "smoothleft", "smoothup", "circleopen", "slideleft", "dissolve"]
DEFAULT_VOICES = {"en": "en-US-AndrewNeural", "pl": "pl-PL-MarekNeural", "de": "de-DE-ConradNeural",
                  "es": "es-ES-AlvaroNeural", "fr": "fr-FR-HenriNeural", "it": "it-IT-DiegoNeural",
                  "pt": "pt-BR-AntonioNeural", "nl": "nl-NL-MaartenNeural", "uk": "uk-UA-OstapNeural"}

# ASS subtitle styles. Colours are ASS &HAABBGGRR. Positions keep text above the
# TikTok caption area (MarginV = distance from bottom, as fraction of height).
SUB_STYLES = {
    "tiktok": dict(font="Poppins ExtraBold", size=0.058, color="&H00FFFFFF", accent="&H0000E6FF",
                   outline=0.0045, shadow=0.0, back="&H64000000", margin_v=0.36, upper=False, words=3, box=False),
    "bold": dict(font="Anton", size=0.07, color="&H00FFFFFF", accent="&H0000E6FF",
                 outline=0.0055, shadow=0.002, back="&H96000000", margin_v=0.36, upper=True, words=2, box=False),
    "box": dict(font="Poppins Bold", size=0.05, color="&H00111111", accent="&H00552CFE",
                outline=0.008, shadow=0.0, back="&H00FFFFFF", margin_v=0.36, upper=False, words=4, box=True),
    "clean": dict(font="Poppins SemiBold", size=0.046, color="&H00FFFFFF", accent="&H004DD8FF",
                  outline=0.0025, shadow=0.0015, back="&H80000000", margin_v=0.34, upper=False, words=5, box=False),
}


class VFError(RuntimeError):
    pass


# --------------------------------------------------------------------------- ffmpeg basics
def need_ffmpeg() -> None:
    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        raise VFError("ffmpeg is not installed. Windows: winget install Gyan.FFmpeg | Mac: brew install ffmpeg | "
                      "Linux: sudo apt install ffmpeg (then reopen the window)")


def ff(args: list, cwd: str | Path | None = None, quiet: bool = True) -> str:
    need_ffmpeg()
    cmd = ["ffmpeg", "-y", "-hide_banner"] + (["-loglevel", "error"] if quiet else []) + [str(a) for a in args]
    res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=cwd)
    if res.returncode != 0:
        raise VFError("ffmpeg failed: " + res.stderr.strip()[-1500:])
    return res.stderr


def probe(path: str | Path) -> dict:
    need_ffmpeg()
    res = subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams",
                          str(path)], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if res.returncode != 0:
        raise VFError(f"ffprobe failed for {path}: {res.stderr.strip()[:300]}")
    data = json.loads(res.stdout)
    v = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), {})
    a = next((s for s in data.get("streams", []) if s.get("codec_type") == "audio"), None)
    rate = v.get("avg_frame_rate", "0/1")
    try:
        num, den = rate.split("/")
        fps = round(float(num) / float(den), 2) if float(den) else 0
    except ValueError:
        fps = 0
    return dict(width=int(v.get("width", 0) or 0), height=int(v.get("height", 0) or 0), fps=fps,
                duration=float(data.get("format", {}).get("duration", 0) or 0), has_audio=a is not None,
                vcodec=v.get("codec_name"), acodec=(a or {}).get("codec_name"),
                size_mb=round(int(data.get("format", {}).get("size", 0) or 0) / 1_048_576, 2))


def duration(path) -> float:
    return probe(path)["duration"]


def filter_path(p: str | Path) -> str:
    """Escape a path for use inside an ffmpeg filter argument (Windows drive colon etc.)."""
    s = str(Path(p).resolve()).replace("\\", "/")
    return s.replace(":", "\\:").replace("'", "\\'").replace(",", "\\,")


def encode_args(preset: str = "tiktok", crf: int = 18) -> list[str]:
    p = PRESETS[preset]
    return ["-c:v", "libx264", "-preset", "medium", "-crf", str(crf), "-profile:v", "high", "-pix_fmt", "yuv420p",
            "-maxrate", p["maxrate"], "-bufsize", "20M", "-r", str(p["fps"]), "-g", str(p["fps"] * 2),
            "-c:a", "aac", "-b:a", p["abr"], "-ar", "48000", "-ac", "2", "-movflags", "+faststart"]


def parse_size(s: str | None, preset: str = "tiktok") -> tuple[int, int]:
    if s:
        w, h = s.lower().split("x")
        return int(w), int(h)
    return PRESETS[preset]["w"], PRESETS[preset]["h"]


def ts(value: str | float) -> float:
    """'1:10.5' / '00:01:10' / '70' -> seconds."""
    if isinstance(value, (int, float)):
        return float(value)
    parts = [float(x) for x in str(value).strip().split(":")]
    sec = 0.0
    for part in parts:
        sec = sec * 60 + part
    return sec


# --------------------------------------------------------------------------- slideshow
def _motion(i: int, frames: int, amount: float = 0.16) -> tuple[str, str, str]:
    """Ken Burns variants: zoom in, zoom out, pan left, pan right, cycling per image.

    amount = how far it zooms (0.16 = 16%, good for photos; 0.04 = gentle, safe for slides
    with text near the edges).
    """
    f = max(1, frames - 1)
    kind = i % 4
    a = max(0.0, float(amount))
    pan = 1 + a * 0.875
    cx, cy = "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
    if kind == 0:
        return f"1.0+{a}*on/{f}", cx, cy
    if kind == 1:
        return f"{1 + a}-{a}*on/{f}", cx, cy
    if kind == 2:
        return f"{pan}", f"(iw-iw/zoom)*(1-on/{f})", cy
    return f"{pan}", f"(iw-iw/zoom)*on/{f}", cy


def kenburns_amount(value) -> float:
    """Config value -> zoom amount. true = 0.16 (photos), "gentle" = 0.04 (text slides), false/0 = off,
    or a number like 0.08."""
    if value in (False, None, 0, "0", "false", "off", "no"):
        return 0.0
    if value in (True, "true", "on", "yes"):
        return 0.16
    if str(value).lower() == "gentle":
        return 0.04
    try:
        return max(0.0, min(0.3, float(value)))
    except (TypeError, ValueError):
        return 0.16


def slideshow(images: list, out: str | Path, *, secs: float | None = None, per_image: float = 3.0,
              fade: float = 0.5, transition: str = "fade", kenburns=True, size=(1080, 1920),
              fps: int = 30) -> Path:
    """Images -> silent 9:16 video with Ken Burns motion and crossfades."""
    images = [Path(i) for i in images]
    if not images:
        raise VFError("no images for the slideshow")
    for i in images:
        if not i.exists():
            raise VFError(f"image not found: {i}")
    n = len(images)
    fade = min(fade, per_image / 2) if n > 1 else 0.0
    d = (secs + (n - 1) * fade) / n if secs else per_image
    d = max(d, fade * 2 + 0.2)
    frames = int(round(d * fps))
    w, h = size
    args: list = []
    chains = []
    for i, img in enumerate(images):
        args += ["-i", str(img)]
        amount = kenburns_amount(kenburns)
        if amount > 0:
            z, x, y = _motion(i, frames, amount)
            chains.append(f"[{i}:v]scale={w * 2}:{h * 2}:force_original_aspect_ratio=increase,"
                          f"crop={w * 2}:{h * 2},zoompan=z='{z}':x='{x}':y='{y}':d={frames}:s={w}x{h}:fps={fps},"
                          f"setsar=1,format=yuv420p[v{i}]")
        else:
            chains.append(f"[{i}:v]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},setsar=1,"
                          f"loop=loop={frames - 1}:size=1:start=0,fps={fps},format=yuv420p[v{i}]")
    last = "v0"
    names = TRANSITIONS if transition == "mix" else [transition]
    for k in range(1, n):
        off = k * (d - fade)
        tr = names[(k - 1) % len(names)]
        chains.append(f"[{last}][v{k}]xfade=transition={tr}:duration={fade:.3f}:offset={off:.3f}[x{k}]")
        last = f"x{k}"
    total = n * d - (n - 1) * fade
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    ff(args + ["-filter_complex", ";".join(chains), "-map", f"[{last}]", "-t", f"{total:.3f}", "-r", str(fps),
               "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p", "-an", str(out)])
    return out


# --------------------------------------------------------------------------- voice
def list_voices(lang: str | None = None) -> list[dict]:
    import asyncio
    import edge_tts
    voices = asyncio.run(edge_tts.list_voices())
    if lang:
        voices = [v for v in voices if v["Locale"].lower().startswith(lang.lower())]
    return voices


def tts_edge(text: str, out: str | Path, voice: str = "en-US-AndrewNeural", rate: str = "+0%",
             pitch: str = "+0Hz") -> list[dict]:
    """Free Microsoft Edge voices (no key). Returns word timings [{word,start,end}] in seconds."""
    import asyncio
    try:
        import edge_tts
    except ImportError as exc:
        raise VFError("pip install edge-tts") from exc

    async def run() -> list[dict]:
        com = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch, boundary="WordBoundary")
        words = []
        with open(out, "wb") as fh:
            async for chunk in com.stream():
                if chunk["type"] == "audio":
                    fh.write(chunk["data"])
                elif chunk["type"] == "WordBoundary":
                    st = chunk["offset"] / 1e7
                    words.append({"word": chunk["text"], "start": round(st, 3),
                                  "end": round(st + chunk["duration"] / 1e7, 3)})
        return words

    Path(out).parent.mkdir(parents=True, exist_ok=True)
    import time
    last: Exception | None = None
    for attempt, v in enumerate([voice, voice, "en-US-EmmaMultilingualNeural" if voice.startswith("en") else voice]):
        try:
            voice = v
            words = asyncio.run(run())
            break
        except Exception as exc:  # service hiccup / rate limit: wait and retry
            last = exc
            time.sleep(3 + 4 * attempt)
    else:
        raise VFError(f"edge-tts failed 3 times ({last}). Try later, another voice, or another network.")
    if not Path(out).exists() or Path(out).stat().st_size < 1000:
        raise VFError("edge-tts returned no audio (offline? wrong voice name? see: python vf.py voices)")
    return _attach_punct(words, text)


def tts_elevenlabs(text: str, out: str | Path, voice_id: str, model: str = "eleven_multilingual_v2") -> list[dict]:
    """Optional paid voices. Needs ELEVENLABS_API_KEY in .env. Returns word timings."""
    import base64
    import requests
    key = os.environ.get("ELEVENLABS_API_KEY")
    if not key:
        raise VFError("ELEVENLABS_API_KEY missing in .env")
    r = requests.post(f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}/with-timestamps",
                      headers={"xi-api-key": key}, json={"text": text, "model_id": model}, timeout=180)
    r.raise_for_status()
    data = r.json()
    Path(out).write_bytes(base64.b64decode(data["audio_base64"]))
    al = data.get("alignment") or {}
    chars, starts, ends = al.get("characters", []), al.get("character_start_times_seconds", []), \
        al.get("character_end_times_seconds", [])
    words, cur, cs = [], "", None
    for ch, s, e in zip(chars, starts, ends):
        if ch.isspace():
            if cur:
                words.append({"word": cur, "start": cs, "end": e})
            cur, cs = "", None
        else:
            cs = s if cs is None else cs
            cur += ch
            last_end = e
    if cur:
        words.append({"word": cur, "start": cs, "end": last_end})
    return words


def _attach_punct(words: list[dict], text: str) -> list[dict]:
    """edge-tts word events drop punctuation; re-attach it from the script for nicer subtitles."""
    pos = 0
    for w in words:
        i = text.find(w["word"], pos)
        if i < 0:
            continue
        j = i + len(w["word"])
        while j < len(text) and text[j] in ",.!?;:…\"')»”":
            j += 1
        w["word"] = text[i:j]
        pos = j
    return words


# --------------------------------------------------------------------------- transcription
def load_audio_16k(media: str | Path):
    """Decode any audio/video to 16 kHz mono float32 with ffmpeg (avoids PyAV version clashes)."""
    import numpy as np
    need_ffmpeg()
    res = subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-i", str(media), "-vn",
                          "-ac", "1", "-ar", "16000", "-f", "s16le", "-"], capture_output=True)
    if res.returncode != 0:
        raise VFError(f"could not read audio from {media}: {res.stderr.decode(errors='replace')[-300:]}")
    return np.frombuffer(res.stdout, np.int16).astype(np.float32) / 32768.0


def transcribe(media: str | Path, model: str = "small", lang: str | None = None) -> list[dict]:
    """Local Whisper (free, offline after the first model download). Returns word timings."""
    try:
        from faster_whisper import WhisperModel
        # CPU by default: works everywhere. VF_WHISPER_DEVICE=cuda only with NVIDIA CUDA 12 + cuDNN installed.
        dev = os.environ.get("VF_WHISPER_DEVICE", "cpu")
        m = WhisperModel(model, device=dev, compute_type="int8" if dev == "cpu" else "float16")
        segs, _info = m.transcribe(load_audio_16k(media), language=lang, word_timestamps=True, vad_filter=True)
        return [{"word": w.word.strip(), "start": round(w.start, 3), "end": round(w.end, 3)}
                for s in segs for w in (s.words or []) if w.word.strip()]
    except ImportError:
        pass
    try:
        import whisper  # openai-whisper
    except ImportError as exc:
        raise VFError("install a local Whisper: pip install faster-whisper  (or openai-whisper)") from exc
    m = whisper.load_model(model)
    res = m.transcribe(str(media), language=lang, word_timestamps=True)
    return [{"word": w["word"].strip(), "start": round(w["start"], 3), "end": round(w["end"], 3)}
            for s in res["segments"] for w in s.get("words", []) if w["word"].strip()]


# --------------------------------------------------------------------------- subtitles
def chunk_words(words: list[dict], max_words: int = 3, max_chars: int = 20) -> list[list[dict]]:
    """Group words into short caption chunks; break on sentence punctuation and pauses."""
    chunks, cur = [], []
    for i, w in enumerate(words):
        cur.append(w)
        text = " ".join(x["word"] for x in cur)
        nxt = words[i + 1] if i + 1 < len(words) else None
        pause = nxt is not None and nxt["start"] - w["end"] > 0.35
        if (len(cur) >= max_words or len(text) >= max_chars or w["word"][-1:] in ".!?,;:" or pause
                or nxt is None):
            chunks.append(cur)
            cur = []
    return chunks


def _srt_time(t: float) -> str:
    h, rem = divmod(max(0.0, t), 3600)
    m, s = divmod(rem, 60)
    return f"{int(h):02d}:{int(m):02d}:{int(s):02d},{int(round((s - int(s)) * 1000)) % 1000:03d}"


def _ass_time(t: float) -> str:
    h, rem = divmod(max(0.0, t), 3600)
    m, s = divmod(rem, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def write_srt(words: list[dict], out: str | Path, max_words: int = 3) -> Path:
    lines = []
    for n, ch in enumerate(chunk_words(words, max_words), 1):
        lines += [str(n), f"{_srt_time(ch[0]['start'])} --> {_srt_time(ch[-1]['end'])}",
                  " ".join(w["word"] for w in ch), ""]
    Path(out).write_text("\n".join(lines), encoding="utf-8")
    return Path(out)


def read_srt(path: str | Path) -> list[dict]:
    """SRT -> pseudo word timings (words spread evenly inside each cue)."""
    words = []
    blocks = re.split(r"\n\s*\n", Path(path).read_text(encoding="utf-8-sig").strip())
    for b in blocks:
        lines = [x for x in b.strip().splitlines() if x.strip()]
        tl = next((x for x in lines if "-->" in x), None)
        if not tl:
            continue
        a, b2 = [ts(x.strip().replace(",", ".")) for x in tl.split("-->")]
        text = " ".join(lines[lines.index(tl) + 1:]).split()
        step = (b2 - a) / max(1, len(text))
        words += [{"word": t, "start": a + i * step, "end": a + (i + 1) * step} for i, t in enumerate(text)]
    return words


def write_ass(words: list[dict], out: str | Path, *, style: str = "tiktok", size=(1080, 1920),
              highlight: bool = True, font: str | None = None, margin_v: float | None = None) -> Path:
    """Styled ASS: big bold words, current word in the accent colour (karaoke look)."""
    st = dict(SUB_STYLES[style])
    w, h = size
    fs = int(st["size"] * h)
    mv = int((margin_v if margin_v is not None else st["margin_v"]) * h)
    border_style = 3 if st["box"] else 1
    outline = max(1, int(st["outline"] * h))
    shadow = int(st["shadow"] * h)
    head = (f"[Script Info]\nScriptType: v4.00+\nPlayResX: {w}\nPlayResY: {h}\nWrapStyle: 0\n"
            f"ScaledBorderAndShadow: yes\n\n[V4+ Styles]\n"
            "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, "
            "Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
            "Alignment, MarginL, MarginR, MarginV, Encoding\n"
            f"Style: Main,{font or st['font']},{fs},{st['color']},{st['accent']},"
            f"{st['back'] if st['box'] else '&H00000000'},{st['back']},-1,0,0,0,100,100,0,0,{border_style},"
            f"{outline},{shadow},2,{int(w * 0.08)},{int(w * 0.17)},{mv},1\n\n"
            "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")
    events = []
    chunks = chunk_words(words, st["words"])
    for ci, ch in enumerate(chunks):
        end_chunk = ch[-1]["end"]
        nxt = chunks[ci + 1][0]["start"] if ci + 1 < len(chunks) else end_chunk + 0.3
        end_chunk = min(max(end_chunk, ch[0]["start"] + 0.25), nxt)
        if nxt - end_chunk < 0.6:  # bridge short pauses so captions do not flicker off
            end_chunk = nxt
        toks = [(x["word"].upper() if st["upper"] else x["word"]).replace("{", "(").replace("}", ")") for x in ch]
        pop = r"{\fscx92\fscy92\t(0,90,\fscx100\fscy100)}"
        if not highlight or len(ch) == 1:
            events.append(f"Dialogue: 0,{_ass_time(ch[0]['start'])},{_ass_time(end_chunk)},Main,,0,0,0,,"
                          f"{pop}{' '.join(toks)}")
            continue
        for i, wd in enumerate(ch):
            s = wd["start"]
            e = ch[i + 1]["start"] if i + 1 < len(ch) else end_chunk
            parts = [(r"{\c" + st["accent"] + "}" + t + r"{\c" + st["color"] + "}") if j == i else t
                     for j, t in enumerate(toks)]
            events.append(f"Dialogue: 0,{_ass_time(s)},{_ass_time(max(e, s + 0.05))},Main,,0,0,0,,"
                          f"{pop if i == 0 else ''}{' '.join(parts)}")
    Path(out).write_text(head + "\n".join(events) + "\n", encoding="utf-8")
    return Path(out)


def burn(video: str | Path, subs: str | Path, out: str | Path, fonts: str | Path | None = None,
         preset: str = "tiktok") -> Path:
    sub = Path(subs).resolve()
    vf = f"subtitles='{filter_path(sub)}'" + (f":fontsdir='{filter_path(fonts)}'" if fonts else "")
    ff(["-i", str(video), "-vf", vf, *encode_args(preset), str(out)])
    return Path(out)


# --------------------------------------------------------------------------- hook text
def render_hook_png(text: str, out: str | Path, size=(1080, 1920), style: str = "bold", fonts=None,
                    position: str = "top") -> Path:
    try:
        import slides  # slide-maker: same fonts, safe zone and auto-fit as the carousels
        slides.render_slide({"title": text, "bg": "transparent", "position": position}, out, style=style,
                            size=size, fonts_dir=fonts)
        return Path(out)
    except ImportError:
        pass
    from PIL import Image, ImageDraw, ImageFont
    w, h = size
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    font = None
    for cand in ("C:/Windows/Fonts/impact.ttf", "/System/Library/Fonts/Supplemental/Impact.ttf",
                 "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"):
        if Path(cand).exists():
            font = ImageFont.truetype(cand, int(w * 0.1))
            break
    font = font or ImageFont.load_default()
    d.multiline_text((w / 2, h * 0.2), text.upper(), font=font, fill="white", anchor="ma", align="center",
                     stroke_width=int(w * 0.008), stroke_fill="black")
    img.save(out)
    return Path(out)


def overlay_hook(video, png, out, secs: float = 2.0, preset: str = "tiktok") -> Path:
    fc = (f"[1:v]format=rgba,fade=t=out:st={max(0.0, secs - 0.3):.2f}:d=0.3:alpha=1[h];"
          f"[0:v][h]overlay=0:0:enable='between(t,0,{secs:.2f})'[v]")
    ff(["-i", str(video), "-loop", "1", "-t", f"{secs:.2f}", "-i", str(png), "-filter_complex", fc,
        "-map", "[v]", "-map", "0:a?", *encode_args(preset), str(out)])
    return Path(out)


# --------------------------------------------------------------------------- audio
def music_filter(music_idx: int, voice_label: str | None, total: float, volume: float = 0.18,
                 duck: bool = True, fade_in: float = 0.8, fade_out: float = 1.5) -> tuple[str, str]:
    """Filter graph: looped music bed, faded, ducked under the voice. Returns (graph, out_label)."""
    m = (f"[{music_idx}:a]aresample=48000,volume={volume},atrim=0:{total:.3f},"
         f"afade=t=in:st=0:d={fade_in},afade=t=out:st={max(0.0, total - fade_out):.3f}:d={fade_out}[mus]")
    if not voice_label:
        return m, "mus"
    if duck:
        g = (f"{m};[{voice_label}]aresample=48000,asplit=2[vo][sc];"
             f"[mus][sc]sidechaincompress=threshold=0.03:ratio=10:attack=15:release=350[duck];"
             f"[vo][duck]amix=inputs=2:duration=longest:normalize=0[mix]")
    else:
        g = f"{m};[{voice_label}]aresample=48000[vo];[vo][mus]amix=inputs=2:duration=longest:normalize=0[mix]"
    return g, "mix"


def add_music(video, music, out, volume: float = 0.18, duck: bool = True, preset: str = "tiktok") -> Path:
    info = probe(video)
    total = info["duration"]
    g, lab = music_filter(1, "0:a" if info["has_audio"] else None, total, volume, duck)
    ff(["-i", str(video), "-stream_loop", "-1", "-i", str(music), "-filter_complex", g, "-map", "0:v",
        "-map", f"[{lab}]", "-t", f"{total:.3f}", *encode_args(preset), str(out)])
    return Path(out)


def loudnorm_args(src, target: float = -14.0, tp: float = -1.5, lra: float = 11.0) -> str:
    """Two-pass EBU R128 loudness normalisation; returns the second-pass filter string."""
    log = ff(["-i", str(src), "-af", f"loudnorm=I={target}:TP={tp}:LRA={lra}:print_format=json",
              "-f", "null", "-"], quiet=False)
    m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", log, re.S)
    if not m:
        return f"loudnorm=I={target}:TP={tp}:LRA={lra}"
    j = json.loads(m.group(0))
    return (f"loudnorm=I={target}:TP={tp}:LRA={lra}:measured_I={j['input_i']}:measured_TP={j['input_tp']}:"
            f"measured_LRA={j['input_lra']}:measured_thresh={j['input_thresh']}:offset={j['target_offset']}:"
            f"linear=true")


def loudnorm(src, out, target: float = -14.0, preset: str = "tiktok") -> Path:
    af = loudnorm_args(src, target)
    ff(["-i", str(src), "-af", af + ",aresample=48000", "-c:v", "copy", "-c:a", "aac",
        "-b:a", PRESETS[preset]["abr"], "-movflags", "+faststart", str(out)])
    return Path(out)


# --------------------------------------------------------------------------- cut / reframe / export
def reframe_filter(mode: str, w: int, h: int) -> str:
    if mode == "crop":
        return f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},setsar=1"
    if mode == "blur":
        return (f"split=2[bg][fg];[bg]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},"
                f"boxblur=24:2,eq=brightness=-0.08[bgb];[fg]scale={w}:{h}:force_original_aspect_ratio=decrease[fgs];"
                f"[bgb][fgs]overlay=(W-w)/2:(H-h)/2,setsar=1")
    return f"scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1"


def parse_ranges(spec: str) -> list[tuple[float, float]]:
    out = []
    for part in re.split(r"[,;\n]", spec):
        part = part.strip()
        if not part:
            continue
        a, b = part.split("-")
        out.append((ts(a), ts(b)))
    return out


def cut(src, ranges: list[tuple[float, float]], out_dir, *, vertical: str | None = "blur", preset: str = "tiktok",
        prefix: str | None = None, names: list[str] | None = None) -> list[Path]:
    """Cut clips (re-encoded, frame accurate). vertical: crop | blur | pad | None (keep shape)."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    p = PRESETS[preset]
    files = []
    for i, (a, b) in enumerate(ranges, 1):
        name = (names[i - 1] if names and i - 1 < len(names) and names[i - 1] else
                f"{prefix or Path(src).stem}_clip_{i:02d}_{p['w']}x{p['h']}")
        out = out_dir / f"{name}.mp4"
        args = ["-ss", f"{a:.3f}", "-i", str(src), "-t", f"{b - a:.3f}"]
        if vertical:
            args += ["-filter_complex", f"[0:v]{reframe_filter(vertical, p['w'], p['h'])}[v]", "-map", "[v]",
                     "-map", "0:a?"]
        ff(args + encode_args(preset) + [str(out)])
        files.append(out)
    return files


def export(src, out, preset: str = "tiktok", fit: str = "blur") -> Path:
    p = PRESETS[preset]
    info = probe(src)
    if info["duration"] > p["max_secs"]:
        print(f"warning: {info['duration']:.0f}s is longer than {preset} allows ({p['max_secs']}s)", file=sys.stderr)
    args = ["-i", str(src)]
    if not info["has_audio"]:
        args += ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-shortest"]
    fc = f"[0:v]{reframe_filter(fit, p['w'], p['h'])}[v]"
    ff(args + ["-filter_complex", fc, "-map", "[v]", "-map", "0:a" if info["has_audio"] else "1:a",
               *encode_args(preset), str(out)])
    return Path(out)


def check_video(path, preset: str = "tiktok") -> list[str]:
    """Deterministic QA: size, fps, audio, duration limits. [] = OK."""
    p = PRESETS[preset]
    i = probe(path)
    probs = []
    if (i["width"], i["height"]) != (p["w"], p["h"]):
        probs.append(f"size {i['width']}x{i['height']}, expected {p['w']}x{p['h']}")
    if not i["has_audio"]:
        probs.append("no audio track")
    if i["duration"] < 3:
        probs.append(f"too short ({i['duration']:.1f}s)")
    if i["duration"] > p["max_secs"]:
        probs.append(f"too long for {preset} ({i['duration']:.0f}s > {p['max_secs']}s)")
    if i["vcodec"] != "h264":
        probs.append(f"codec {i['vcodec']} (h264 is safest)")
    return probs


# --------------------------------------------------------------------------- make (the pipeline)
def expand_images(value, base: Path) -> list[Path]:
    import glob
    items = value if isinstance(value, list) else [v.strip() for v in str(value).split("|") if v.strip()]
    out: list[Path] = []
    for it in items:
        p = Path(it) if Path(it).is_absolute() else base / it
        if p.is_dir():
            out += sorted(f for f in p.iterdir() if f.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"))
        elif any(c in str(it) for c in "*?["):
            out += [Path(x) for x in sorted(glob.glob(str(p)))]
        else:
            out.append(p)
    return out


def make(spec: dict, out: str | Path, *, base: str | Path = ".", work: str | Path | None = None,
         log=print) -> dict:
    """Images (+ script -> voice -> subtitles) (+ music) (+ hook) -> final export. Returns info dict.

    spec keys: images (list | "a.png|b.png" | folder | glob), script, voice (edge-tts name or
    "elevenlabs:<voice_id>"), voice_file (use existing audio), rate, lang, music, music_volume,
    duck, hook, hook_secs, hook_style, subtitles (true/false), sub_style, highlight, transition
    (fade | mix | any xfade name), fade, kenburns, per_image, min_secs, preset, fonts, tail.
    """
    base = Path(base)
    out = Path(out)
    preset = spec.get("preset", "tiktok")
    p = PRESETS[preset]
    size = (p["w"], p["h"])
    work = Path(work) if work else Path(tempfile.mkdtemp(prefix="vf_"))
    work.mkdir(parents=True, exist_ok=True)
    fonts = spec.get("fonts")
    fonts = (Path(fonts) if Path(fonts).is_absolute() else base / fonts) if fonts else None
    images = expand_images(spec.get("images", []), base)
    if not images:
        raise VFError("no images found for this video")

    # 1. voice
    words: list[dict] = []
    voice = None
    if spec.get("voice_file"):
        voice = Path(spec["voice_file"]) if Path(spec["voice_file"]).is_absolute() else base / spec["voice_file"]
        if spec.get("subtitles", True):
            log("  transcribing voice for subtitles (local Whisper)")
            words = transcribe(voice, spec.get("whisper_model", "small"), spec.get("lang"))
    elif spec.get("script"):
        voice = work / "voice.mp3"
        vname = spec.get("voice") or DEFAULT_VOICES.get(str(spec.get("lang", "en"))[:2], DEFAULT_VOICES["en"])
        if voice.exists() and (work / "words.json").exists():
            words = json.loads((work / "words.json").read_text(encoding="utf-8"))
        elif vname.startswith("elevenlabs:"):
            words = tts_elevenlabs(spec["script"], voice, vname.split(":", 1)[1])
        else:
            log(f"  voice: {vname}")
            words = tts_edge(spec["script"], voice, vname, rate=spec.get("rate", "+0%"))
        (work / "words.json").write_text(json.dumps(words, ensure_ascii=False), encoding="utf-8")
    vdur = duration(voice) if voice else 0.0
    total = max(float(spec.get("min_secs", 6)), vdur + float(spec.get("tail", 0.6))) if voice else \
        len(images) * float(spec.get("per_image", 3.0))

    # 2. picture
    show = work / "slideshow.mp4"
    log(f"  slideshow: {len(images)} image(s), {total:.1f}s")
    slideshow(images, show, secs=total, fade=float(spec.get("fade", 0.5)), transition=spec.get("transition", "fade"),
              kenburns=spec.get("kenburns", True), size=size, fps=p["fps"])

    # 3. overlays: hook + subtitles in one filter graph
    inputs = ["-i", str(show)]
    vchain = "[0:v]null[v0]"
    vlab = "v0"
    idx = 1
    if spec.get("hook"):
        hs = float(spec.get("hook_secs", 2.0))
        png = render_hook_png(spec["hook"], work / "hook.png", size, spec.get("hook_style", "bold"), fonts)
        inputs += ["-loop", "1", "-t", f"{hs:.2f}", "-i", str(png)]
        vchain += (f";[{idx}:v]format=rgba,fade=t=out:st={max(0.0, hs - 0.3):.2f}:d=0.3:alpha=1[hk];"
                   f"[{vlab}][hk]overlay=0:0:enable='between(t,0,{hs:.2f})'[v1]")
        vlab = "v1"
        idx += 1
    if words and spec.get("subtitles", True):
        ass = write_ass(words, work / "subs.ass", style=spec.get("sub_style", "tiktok"), size=size,
                        highlight=bool(spec.get("highlight", True)))
        write_srt(words, work / "subs.srt")
        sub = f"subtitles='{filter_path(ass)}'" + (f":fontsdir='{filter_path(fonts)}'" if fonts else "")
        vchain += f";[{vlab}]{sub}[v2]"
        vlab = "v2"

    # 4. audio: voice + ducked music, loudness-normalised
    achain, alab = "", None
    voice_lab = None
    if voice:
        inputs += ["-i", str(voice)]
        voice_lab = f"{idx}:a"
        idx += 1
    if spec.get("music"):
        mpath = Path(spec["music"]) if Path(spec["music"]).is_absolute() else base / spec["music"]
        inputs += ["-stream_loop", "-1", "-i", str(mpath)]
        g, alab = music_filter(idx, voice_lab, total, float(spec.get("music_volume", 0.18)),
                               bool(spec.get("duck", True)))
        achain = g
        idx += 1
    elif voice_lab:
        achain, alab = f"[{voice_lab}]aresample=48000,apad[mix]", "mix"
    if not alab:
        inputs += ["-f", "lavfi", "-t", f"{total:.3f}", "-i", "anullsrc=r=48000:cl=stereo"]
        achain, alab = f"[{idx}:a]anull[mix]", "mix"
        idx += 1
    graph = vchain + ";" + achain
    pre = work / "pre_norm.mp4"
    ff(inputs + ["-filter_complex", graph, "-map", f"[{vlab}]", "-map", f"[{alab}]", "-t", f"{total:.3f}",
                 *encode_args(preset), str(pre)])

    # 5. loudness to platform level (-14 LUFS), audio only re-encoded
    out.parent.mkdir(parents=True, exist_ok=True)
    if spec.get("loudnorm", True) and (voice or spec.get("music")):
        loudnorm(pre, out, float(spec.get("loudness", -14)), preset)
    else:
        shutil.copyfile(pre, out)
    probs = check_video(out, preset)
    return {"file": str(out), "duration": round(duration(out), 2), "voice_secs": round(vdur, 2),
            "images": len(images), "problems": probs, "srt": str(work / "subs.srt") if words else None}


# --------------------------------------------------------------------------- CLI
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("make", help="full pipeline from a JSON spec")
    s.add_argument("spec")
    s.add_argument("--out", required=True)
    s.add_argument("--work", default=None, help="keep intermediate files here (resumable)")

    s = sub.add_parser("slideshow", help="images -> silent video with motion + crossfades")
    s.add_argument("images", nargs="+")
    s.add_argument("--out", required=True)
    s.add_argument("--secs", type=float, default=None, help="total length (default per-image x count)")
    s.add_argument("--per-image", type=float, default=3.0)
    s.add_argument("--fade", type=float, default=0.5)
    s.add_argument("--transition", default="fade", help="fade | mix | any ffmpeg xfade name")
    s.add_argument("--kenburns", action="store_true")
    s.add_argument("--size", default=None, help="WxH, default 1080x1920")

    s = sub.add_parser("tts", help="text -> voice (edge-tts free / elevenlabs:<voice_id>)")
    s.add_argument("text", nargs="?", default=None)
    s.add_argument("--file", default=None)
    s.add_argument("--voice", default="en-US-AndrewNeural")
    s.add_argument("--rate", default="+0%")
    s.add_argument("--out", required=True)
    s.add_argument("--words", default=None, help="save word timings json")
    s.add_argument("--srt", default=None)

    s = sub.add_parser("voices", help="list edge-tts voices")
    s.add_argument("--lang", default=None, help="e.g. en, pl, de-DE")

    s = sub.add_parser("transcribe", help="audio/video -> word timings json (+ .srt) with local Whisper")
    s.add_argument("media")
    s.add_argument("--out", required=True, help="words .json (an .srt is written next to it)")
    s.add_argument("--model", default="small", help="tiny | base | small | medium | large-v3")
    s.add_argument("--lang", default=None)

    s = sub.add_parser("subs", help="words.json or .srt -> styled .ass (or .srt)")
    s.add_argument("source")
    s.add_argument("--out", required=True)
    s.add_argument("--style", default="tiktok", choices=list(SUB_STYLES))
    s.add_argument("--no-highlight", action="store_true")
    s.add_argument("--size", default=None)

    s = sub.add_parser("burn", help="burn .ass/.srt subtitles into a video")
    s.add_argument("video")
    s.add_argument("subs")
    s.add_argument("--out", required=True)
    s.add_argument("--fonts", default=None)

    s = sub.add_parser("music", help="add a music bed (looped, faded, ducked under speech)")
    s.add_argument("video")
    s.add_argument("music")
    s.add_argument("--out", required=True)
    s.add_argument("--volume", type=float, default=0.18)
    s.add_argument("--no-duck", action="store_true")

    s = sub.add_parser("hook", help="big text over the first seconds")
    s.add_argument("video")
    s.add_argument("text")
    s.add_argument("--out", required=True)
    s.add_argument("--secs", type=float, default=2.0)
    s.add_argument("--style", default="bold")
    s.add_argument("--fonts", default=None)

    s = sub.add_parser("cut", help="cut clips by timestamps, optional 9:16 reframe")
    s.add_argument("video")
    s.add_argument("--at", default=None, help='"1:10-1:45, 2:00-2:31.5"')
    s.add_argument("--csv", default=None, help="csv with start,end[,name]")
    s.add_argument("--out-dir", required=True)
    s.add_argument("--vertical", default="blur", choices=["blur", "crop", "pad", "none"])

    s = sub.add_parser("loudnorm", help="normalise loudness (two-pass, default -14 LUFS)")
    s.add_argument("src")
    s.add_argument("--out", required=True)
    s.add_argument("--target", type=float, default=-14.0)

    s = sub.add_parser("export", help="re-encode to a platform preset")
    s.add_argument("src")
    s.add_argument("--out", required=True)
    s.add_argument("--preset", default="tiktok", choices=list(PRESETS))
    s.add_argument("--fit", default="blur", choices=["blur", "crop", "pad"])

    s = sub.add_parser("probe", help="print video info + QA problems")
    s.add_argument("src")
    s.add_argument("--preset", default="tiktok", choices=list(PRESETS))

    a = ap.parse_args(argv)
    try:
        if a.cmd == "make":
            spec_path = Path(a.spec)
            spec = json.loads(spec_path.read_text(encoding="utf-8"))
            info = make(spec, a.out, base=spec_path.parent, work=a.work)
            print(json.dumps(info, indent=2))
            return 1 if info["problems"] else 0
        if a.cmd == "slideshow":
            print(slideshow(a.images, a.out, secs=a.secs, per_image=a.per_image, fade=a.fade,
                            transition=a.transition, kenburns=a.kenburns, size=parse_size(a.size)))
        elif a.cmd == "tts":
            text = Path(a.file).read_text(encoding="utf-8") if a.file else a.text
            if not text:
                ap.error("give the text or --file")
            words = (tts_elevenlabs(text, a.out, a.voice.split(":", 1)[1]) if a.voice.startswith("elevenlabs:")
                     else tts_edge(text, a.out, a.voice, a.rate))
            if a.words:
                Path(a.words).write_text(json.dumps(words, ensure_ascii=False, indent=1), encoding="utf-8")
            if a.srt:
                write_srt(words, a.srt)
            print(f"{a.out}  {duration(a.out):.1f}s  {len(words)} words")
        elif a.cmd == "voices":
            for v in list_voices(a.lang):
                print(f"{v['ShortName']:34s} {v['Gender']:7s} {v['Locale']}")
        elif a.cmd == "transcribe":
            words = transcribe(a.media, a.model, a.lang)
            Path(a.out).write_text(json.dumps(words, ensure_ascii=False, indent=1), encoding="utf-8")
            write_srt(words, Path(a.out).with_suffix(".srt"))
            print(f"{len(words)} words -> {a.out}")
        elif a.cmd == "subs":
            src = Path(a.source)
            words = read_srt(src) if src.suffix.lower() == ".srt" else json.loads(src.read_text(encoding="utf-8"))
            if a.out.lower().endswith(".srt"):
                write_srt(words, a.out)
            else:
                write_ass(words, a.out, style=a.style, size=parse_size(a.size), highlight=not a.no_highlight)
            print(a.out)
        elif a.cmd == "burn":
            print(burn(a.video, a.subs, a.out, a.fonts))
        elif a.cmd == "music":
            print(add_music(a.video, a.music, a.out, a.volume, not a.no_duck))
        elif a.cmd == "hook":
            info = probe(a.video)
            png = Path(tempfile.mkdtemp(prefix="vf_")) / "hook.png"
            render_hook_png(a.text, png, (info["width"], info["height"]), a.style, a.fonts)
            print(overlay_hook(a.video, png, a.out, a.secs))
        elif a.cmd == "cut":
            names = None
            if a.csv:
                import csv
                with open(a.csv, encoding="utf-8-sig", newline="") as fh:
                    rows = list(csv.DictReader(fh))
                ranges = [(ts(r["start"]), ts(r["end"])) for r in rows]
                names = [r.get("name", "") for r in rows]
            elif a.at:
                ranges = parse_ranges(a.at)
            else:
                ap.error("give --at or --csv")
            for f in cut(a.video, ranges, a.out_dir, vertical=None if a.vertical == "none" else a.vertical,
                         names=names):
                print(f)
        elif a.cmd == "loudnorm":
            print(loudnorm(a.src, a.out, a.target))
        elif a.cmd == "export":
            print(export(a.src, a.out, a.preset, a.fit))
        elif a.cmd == "probe":
            print(json.dumps(probe(a.src), indent=2))
            probs = check_video(a.src, a.preset)
            print("\n".join(probs) if probs else "OK")
            return 1 if probs else 0
    except VFError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
