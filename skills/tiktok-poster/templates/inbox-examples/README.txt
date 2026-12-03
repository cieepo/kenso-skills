Examples of inbox/ jobs for tiktok-poster. Copy the pattern, not these files
(a .txt/.json without its media file is skipped).

1) One video = one job
   inbox/lamp-review.mp4      the video
   inbox/lamp-review.txt      the caption (optional) - hashtags and @mentions allowed
   inbox/lamp-review.json     options (optional), see below

2) Photo carousel = one folder
   inbox/lamp-carousel/01.jpg, 02.jpg, ...   images in name order (max 35)
   inbox/lamp-carousel/caption.txt          the caption
   inbox/lamp-carousel/meta.json            options

Options (.json / meta.json), all optional:
   mode           "post" | "draft" | "schedule"
   schedule_at    "2026-12-05 18:30"   (local time, 20 min to 10 days ahead, rounded to 5 min)
   hashtags       ["tiktokmademebuyit", "lamp"]
   visibility     "everyone" | "friends" | "only_me"
   product_id     TikTok Shop product id (best) - or product_query: "search text"
   product_title  name shown on the video (max 30 characters)
   ai_generated   true | false
   cover          "cover.jpg" (next to the video)
   fetched_at     when the product/price data was fetched (old data = job skipped)

The job id is the file or folder name: never reuse a name for a different post.
