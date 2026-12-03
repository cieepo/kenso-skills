# Platform text limits (verify yearly - platforms change these)

Last checked: 2026-12. Values live in `LIMITS` in `scripts/captions.py`; edit there.

| platform | caption max | shown before "more" | hashtags (code default) | title | description |
|---|---|---|---|---|---|
| tiktok | 4000 chars | ~150 (first line matters) | 5 (3-5 specific tags work best) | - | - |
| instagram (feed, reels, carousel) | 2200 chars | ~125 | 5 (Instagram moved to a 5-hashtag cap in late 2025 - verify; the old max was 30) | - | - |
| youtube (Shorts) | - | - | 3 (first 3 show above the title; >60 tags = all ignored) | 100 chars (~40-60 show on mobile) | 5000 chars |
| facebook | ~5000 practical | ~125 | 3 | - | - |
| x | 280 (free accounts) | 280 | 2 | - | - |

Notes
- Hashtags count toward the caption length; captions.py reserves room for them.
- `#shorts` in a YouTube title is optional (vertical <= 3 min videos are Shorts anyway);
  keep it if the user likes it.
- Emoji count as 1-2 characters depending on the platform; stay well under the limit.
- TikTok Shop: product claims follow TikTok Shop content policy (no medical claims, no
  exaggerated discounts, no redirecting buyers off TikTok).
- When a platform rejects a caption, compare it here first, then update `LIMITS` and
  this table with the date.
