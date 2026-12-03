Examples of inbox/ jobs for youtube-poster. Copy the pattern, not these files
(a .txt/.json without its video is skipped).

   inbox/lamp-short.mp4     the video (vertical and up to 3 minutes = a Short)
   inbox/lamp-short.txt     line 1 = title (max 100 chars), next lines = description
   inbox/lamp-short.json    options (optional)

Options:
   title, description   override the .txt
   tags                 ["sunset lamp", "room decor"]
   visibility           "public" | "unlisted" | "private"
   schedule_at          "2026-12-05 18:30"  (published publicly at that local time)
   made_for_kids        true | false
   altered_content      true | false   (realistic AI-generated or altered video)
   thumbnail            "lamp-thumb.jpg" next to the video (verified channels only)
   shorts               true = add #Shorts
   fetched_at           when price/product data was fetched (old data = job skipped)

No < or > characters in title/description (YouTube rejects them; the engine removes them).
