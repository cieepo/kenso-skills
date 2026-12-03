# Options instead of the browser (not the default)

## Meta Graph API - Instagram Content Publishing
- Needs: an Instagram **professional** account (business or creator), a Meta developer
  app, permissions `instagram_basic` + `instagram_content_publish` (with Facebook Login,
  the account linked to a Facebook Page), and a long-lived access token in `.env`.
- Flow: `POST /{ig-user-id}/media` with `image_url` / `video_url` (`media_type=REELS`)
  -> poll the container `status_code` until `FINISHED` -> `POST /{ig-user-id}/media_publish`.
  Carousels: one container per item (`is_carousel_item=true`), then a `CAROUSEL`
  container with `children`.
- Media must be on a **public URL** the API can fetch (not a local file) - the user
  needs hosting (S3, R2, a public bucket). That is the main reason the browser route
  is the default for non-programmers.
- Limits: ~50 API-published posts per 24 h per account; collaborators and location
  supported via fields (`collaborators`, `location_id`).
- Plug-in: keep queue/state/limits; replace `process()`; `NEEDS_BROWSER = False`.
  Read Meta's current docs before building - versions change yearly.

## Meta Business Suite scheduler (manual, but native scheduling)
Business/creator accounts can schedule posts in business.facebook.com. A browser engine
can drive that planner instead of instagram.com when the user insists on native
scheduling; build it with `browser-bot` (site discovery) using the same safety rules.
