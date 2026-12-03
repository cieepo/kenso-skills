---
name: video-factory
description: Build an ffmpeg engine that mass-produces short-form videos with zero AI usage per video - image slideshows with Ken Burns motion and crossfades, free AI voice-over (edge-tts, 100+ voices incl. Polish) or ElevenLabs, word-highlighted burned subtitles (local Whisper or TTS timings), hook text in the first 2 seconds, ducked music bed, loudness normalisation, and TikTok/Reels/Shorts export; also cuts long videos into vertical clips. Use when the user wants faceless shorts, slideshow videos, "turn my carousel into a video", voice-over, captions/subtitles on videos, clips from a podcast/stream, or any repetitive video editing.
---

# video-factory - videos by ffmpeg, not by an editor

The engine reads `jobs.csv` (one row = one video) and runs a deterministic pipeline:
script -> voice (word timings) -> 9:16 slideshow sized to the voice -> hook overlay ->
karaoke subtitles -> music ducked under speech -> -14 LUFS -> export -> QA. Each video
costs zero Claude usage. Everything is in `scripts/vf.py` (library + CLI).

## Workflow

### 1. Understand
- What goes in: images (AI images, slide-maker slides, photos) or a long video to cut.
- Voice: free edge-tts (default; `python vf.py voices --lang <xx>` to pick, play 2-3 to the
  user), user's own recording (`voice_file`, subtitles via local Whisper), or ElevenLabs
  (`voice: elevenlabs:<voice_id>`, needs `ELEVENLABS_API_KEY` in `.env`).
- Music: user supplies royalty-free tracks (see `references/recipes.md` "Music"). Never
  download copyrighted music.
- Platform: `tiktok` / `reels` / `shorts` (all 1080x1920, h264, AAC 48 kHz, faststart).

### 2. Scaffold
```bash
python "<skills>/automate/scripts/new_engine.py" <name> --ffmpeg --desc "Makes voiced slideshow videos" \
    --req "pillow>=10,edge-tts>=7" --skill video-factory \
    --add video-factory/scripts/vf.py --add slide-maker/scripts/slides.py \
    --set pace.job_delay=[0,0] --set schedule.active_hours=always
```
This copies `engine.py`, `jobs.csv`, `vf.py`, `slides.py` and appends the `video:` config
section (local rendering, no website, so no pauses). Add `faster-whisper>=1.0` to `--req`
only if the user brings own voice recordings or cuts long videos with subtitles (large
download).
- fonts: `.venv\Scripts\python slides.py fonts --dest fonts`; music: `<engine>/music/`.

### 3. Test
1. `python main.py doctor` (ffmpeg, fonts, slides.py, music file).
2. `python main.py run --dry-run --once` -> video in `logs/dry_*.mp4`. Extract 2 frames
   (`ffmpeg -ss 1 -i X -frames:v 1 f1.png`, `-ss <mid>`) and Read them: hook readable,
   subtitles above the caption area, no black frames. Check the audio level by ear with the user.
3. `python main.py run --limit 2` -> user watches; tune voice, `rate`, `music_volume`, style.
Intermediate files live in `work/<id>/` so a retry reuses the voice (no new TTS call).

### 4. Hand over
README: add a row, put images in the folder, double-click run. AUTOMATION.md: voice,
styles, music source + license, known issues. Offer `tiktok-poster` / `youtube-poster`
(`video.write_srt: true` also saves `<video>.srt` for platforms that take caption files).

## Standalone commands (no engine)
```bash
python vf.py make spec.json --out final.mp4 --work work/        # whole pipeline from JSON
python vf.py cut long.mp4 --at "1:10-1:45, 2:00-2:31" --out-dir clips --vertical blur
python vf.py transcribe clip.mp4 --out clip.json --model small   # + clip.srt
python vf.py subs clip.json --out clip.ass --style bold && python vf.py burn clip.mp4 clip.ass --out s.mp4 --fonts fonts
python vf.py music v.mp4 bed.mp3 --out m.mp4 --volume 0.15
python vf.py hook v.mp4 "Wait for it" --out h.mp4 --secs 2
python vf.py loudnorm v.mp4 --out n.mp4 && python vf.py probe n.mp4 --preset tiktok
```
`make` spec keys are listed in the `vf.make` docstring; the engine maps csv columns +
`video:` config onto them.

## Rules
- Subtitles and hook text stay inside the safe zone (subtitles sit at ~64% height,
  above the TikTok caption; the hook uses slide-maker's safe zone).
- Slides that already carry text (slide-maker output) use `video.kenburns: gentle`
  (4% zoom) so the motion never pushes text against the edge; `true` (16%) is for photos.
- Long-video clips: cut by timestamps the user (or one batched AI call over the
  transcript) chose; never upload other people's content.
- Keep QA deterministic: `vf.check_video()` (size, audio, length, codec). A failed check
  fails the job with the reason in the log.
- edge-tts is a free online service without a key; it can hiccup (vf retries 3x and falls
  back to another voice). For guaranteed uptime or a cloned voice use ElevenLabs.

## References
- `references/recipes.md` - voices, subtitle styles, music + ducking, clip cutting,
  presets, speed tips, troubleshooting
- `templates/` - engine.py, config.yaml snippet, example jobs.csv
