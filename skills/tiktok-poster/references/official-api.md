# Option: TikTok Content Posting API (not the default)

The default engine needs no keys: it uses TikTok Studio like a person. Offer the
official API only when the user already has (or wants to go through) a TikTok
developer app.

## What it needs
- A TikTok for Developers app with the Content Posting API product, scopes
  `video.upload` (send to the user's inbox as a draft) and/or `video.publish`
  (direct post). Direct post requires an app audit; unaudited apps can only post
  privately (`SELF_ONLY`).
- OAuth login of each account once (Login Kit) -> access + refresh tokens stored in
  the engine's `.env` / `state/` (never in config.yaml).

## What it can and cannot do
- Can: upload video (FILE_UPLOAD in chunks or PULL_FROM_URL from a verified domain),
  photo posts, title/caption, privacy level, disable comments/duet/stitch,
  `is_aigc` (AI-generated label), and check the publish status.
- Cannot (at the time of writing): add TikTok Shop product links, schedule
  for later, or pick the cover from a custom image. For affiliate posts the browser
  route stays necessary.
- Rate limits per token (a few posts per minute, daily caps per account).

## How to plug it in
Keep the queue, state, limits and notifications; only `process()` changes:
`POST /v2/post/publish/video/init/` -> upload chunks to `upload_url` ->
poll `/v2/post/publish/status/fetch/` until `PUBLISH_COMPLETE`. Set
`NEEDS_BROWSER = False`, put `TIKTOK_CLIENT_KEY`, `TIKTOK_CLIENT_SECRET` and the
refresh token in `.env`, add `requests` to REQUIRES. Document the switch in
AUTOMATION.md. Read TikTok's current API docs before building - fields change.
