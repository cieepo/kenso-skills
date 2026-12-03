# video-factory recipes

## Voices

| option | cost | languages | timings for subtitles | notes |
|---|---|---|---|---|
| edge-tts (default) | free, no key | 100+ locales, e.g. `en-US-AndrewNeural`, `en-US-AvaMultilingualNeural`, `pl-PL-MarekNeural`, `pl-PL-ZofiaNeural`, `de-DE-ConradNeural` | yes (word boundaries) | online service; retries built in. `rate: "+8%"` sounds more "TikTok" |
| own recording (`voice_file`) | free | any | local Whisper | most authentic; record in a quiet room, phone is fine |
| ElevenLabs (`elevenlabs:<voice_id>`) | paid, API key | 29+ | yes (character alignment) | best quality / cloned voice; key in `.env` as `ELEVENLABS_API_KEY` |

Script writing: 2.3-2.8 words per second. 30 s video = ~75 words. Write numbers as
words ("twenty dollars") so the voice reads them naturally; the hook text can still say "$20".

## Subtitles

- Sources: TTS word timings (exact, free) > local Whisper (`faster-whisper`, models
  `tiny` 75 MB fast .. `small` 460 MB good .. `large-v3` 3 GB best; first use downloads
  the model) > existing `.srt` (`vf.py subs x.srt`).
- Styles (`sub_style`): `tiktok` (Poppins ExtraBold, white, yellow active word),
  `bold` (Anton caps, 2 words), `box` (dark text on white box), `clean` (smaller, 5 words).
- Fonts: libass finds fonts by family name in `fontsdir` (the engine's `fonts/`):
  `Poppins ExtraBold`, `Poppins Bold`, `Poppins SemiBold`, `Anton`. A brand font: put the
  file in `fonts/`, use its family name (`python -c "from PIL import ImageFont;
  print(ImageFont.truetype('fonts/X.ttf',10).getname())"`).
- Position: `margin_v` 0.36 of height from the bottom = above the TikTok caption.

## Music

- Use tracks the user has rights to: YouTube Audio Library (download, check "attribution
  not required"), Pixabay Music, own purchases with a license for social video. Store
  source + license in AUTOMATION.md.
- Trending platform sounds cannot be baked in by code legally; add them in the app
  (the poster engine can pick a sound if the site allows).
- Ducking: `sidechaincompress` lowers music while the voice talks (threshold 0.03,
  ratio 10, release 350 ms). Without voice the music plays at `music_volume`.
- Loop + fade in 0.8 s + fade out 1.5 s automatically.

## Slideshow look

- 3-6 s per image; with voice the length follows the voice (`tail` 0.6 s after).
- `kenburns`: zoom in, zoom out, pan left, pan right (cycled). Images are upscaled 2x
  before zoompan to avoid jitter.
- `transition`: `fade` (safe), `mix` (fade/smoothleft/smoothup/circleopen/slideleft/dissolve).
- Carousel slides with text as input: set `subtitles: false` or `sub_style: clean` so
  text does not pile up.

## Cutting long videos into clips

```bash
python vf.py transcribe podcast.mp4 --out pod.json --model small     # words + pod.srt
# pick moments (by hand, or ONE batched AI call over pod.srt that returns start-end + title)
python vf.py cut podcast.mp4 --csv cuts.csv --out-dir clips --vertical blur   # start,end,name
python vf.py transcribe clips/x.mp4 --out x.json && python vf.py subs x.json --out x.ass && \
python vf.py burn clips/x.mp4 x.ass --out final/x.mp4 --fonts fonts
```
`--vertical`: `blur` (video centred over its blurred self - safe for any content),
`crop` (centre crop, for talking heads centred in frame), `pad` (black bars).

## Presets

| preset | size | fps | max length | notes |
|---|---|---|---|---|
| tiktok | 1080x1920 | 30 | 600 s | h264 high, CRF 18, AAC 192k 48 kHz, +faststart |
| reels | 1080x1920 | 30 | 180 s | same encode |
| shorts | 1080x1920 | 30 | 180 s | same encode |
| square | 1080x1080 | 30 | 600 s | feed posts |

Limits change; if a platform rejects a file, `python vf.py probe file --preset X` first.

## Speed

A 15 s video with 4 images renders in ~20-60 s on a normal laptop (zoompan is the slow
part). For hundreds of videos set `kenburns: false` (3-4x faster) or run overnight with
`autopilot`. Rendering is local: zero Claude usage, zero cost.

## Troubleshooting

- `edge-tts ... ConnectionClosedBeforeAudio`: service hiccup or rate limit. vf retries;
  if it persists, wait an hour, change voice, or switch network.
- Subtitles in the wrong font: family name mismatch - check with the getname() snippet.
- `No such filter: subtitles`: ffmpeg without libass. Install the full build
  (`winget install Gyan.FFmpeg`).
- Audio too quiet/loud on the platform: keep `loudness: -14`.
