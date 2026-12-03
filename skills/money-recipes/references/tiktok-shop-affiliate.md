# Recipe: TikTok Shop affiliate (carousels + videos)

**Earns:** commission on products sold through your posts' product links.
**Needs:** a TikTok account eligible for TikTok Shop affiliate in your country (rules and
follower thresholds differ by country - check TikTok Shop Creator Center), ChatGPT account
(free or paid; paid generates more images per day).

## Chain

```
[1 trend-scout]  daily 07:00  -> output/trends_YYYY-MM-DD.csv  (top products, price, sales signals, fetched_at)
      |  batched AI pick (1 call): top N products for your niche
[2 product queue] products.csv  (id, product name, price, shop link/product id, angle)
      |
[3 chatgpt-images] 08:00  -> output/<id>_<lang>_slide_<n>_1080x1920.png   (TEXT-FREE product scenes)
      |
[4 slide-maker]   09:00  -> output/<id>/slide_01..05.png  (hook, benefit, price badge, CTA - text by code, safe zones)
      |
[5 caption-writer] 09:30 -> captions.csv / <id>.txt sidecars (caption, hashtags, disclosure)
      |
[6 tiktok-poster] 12:00-21:00 staggered -> posted with product link, URL saved
      |
[7 post-check]    +1h    -> confirms live + product link present, pings on problems
```

## Key settings
- Freshness: prices older than 24 h are refreshed before posting (`max_data_age_hours: 24`).
- Carousel: 4-6 slides. Slide 1 = hook ("3 gifts under 20 EUR he will actually use").
  Last slide = CTA ("link in the product tag").
- Text never goes into the AI image prompt; `slide-maker` writes it (no fix loops).
- Validation before posting: every slide's product matches the product in the queue
  (file name carries the product id; optional cheap vision check).
- Volume: start 1-3 posts/day/account, grow slowly. Multiple accounts = multiple
  poster engines with different time windows.

## Weekly loop
Export TikTok Studio analytics / Shop commission (or use `data-harvester` on your own
dashboard) -> `hq` review -> double down on winning products/angles -> feed the list into
step 2.
