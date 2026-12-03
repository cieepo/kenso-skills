# Option: YouTube Data API v3 (not the default)

The default engine needs no keys. Offer the API only when the user already has a Google
Cloud project or explicitly prefers it.

## What it needs
- Google Cloud project with YouTube Data API v3 enabled, an OAuth client (desktop app),
  scope `https://www.googleapis.com/auth/youtube.upload`, one OAuth consent per channel
  -> refresh token stored in the engine's `state/` (never in config.yaml).
- Unverified apps: videos uploaded via the API are locked **private** until the app
  passes Google's audit. That alone makes the browser route better for most users.
- Quota: 10,000 units/day per project; one `videos.insert` costs ~1,600 units
  (about 6 uploads/day per project).

## What it can do
`videos.insert` (resumable upload) with `snippet` (title, description, tags,
categoryId) and `status` (privacyStatus, publishAt for scheduling,
selfDeclaredMadeForKids, containsSyntheticMedia); `thumbnails.set`; `playlistItems.insert`.

## How to plug it in
Keep queue/state/limits/notifications; replace `process()` with the upload call
(`google-api-python-client` + `google-auth-oauthlib` in REQUIRES), `NEEDS_BROWSER = False`,
write the video id to `output/posted.csv` the same way so `check_posts.py` keeps working.
Read Google's current docs before building.
