# Recipe: long video -> many clips

**Earns:** clipping campaigns that pay per view, creator programs, traffic to your own offer.
Only clip content you own or have permission to use.

## Chain
```
[1 inbox]       drop long videos (podcasts, streams, webinars) into inbox/
[2 transcribe]  video-factory: local Whisper -> transcript with timestamps (free, offline)
[3 pick]        ONE cheap AI call per video: return JSON of 5-10 best moments
                {start, end, hook_title} 20-60 s each, self-contained, strong first line
[4 cut]         video-factory: cut, crop to 9:16 (center or face-tracked crop), subtitles, hook text
[5 post]        posters, spread over days (not 10 clips in one hour)
```
## Tips
- Keep a `used_moments` record in state so the same moment is never cut twice.
- Title = hook_title; caption-writer adds hashtags per platform.
