Examples of inbox/ jobs for instagram-poster. Copy the pattern, not these files
(a .txt/.json without its media file is skipped).

1) Reel           inbox/lamp-reel.mp4  + lamp-reel.txt (caption) + lamp-reel.json (options)
2) Photo post     inbox/lamp-photo.jpg + lamp-photo.txt
3) Carousel       inbox/lamp-carousel/01.jpg, 02.jpg, 03.mp4 ... (name order, max 20)
                  inbox/lamp-carousel/caption.txt + meta.json

Options (.json / meta.json), all optional:
   hashtags       ["roomdecor", "lamp"]      (max 30 hashtags in total)
   aspect         "original" | "1:1" | "4:5" | "16:9"
   location       "Brooklyn, New York"
   collaborators  ["friend_account"]         (exact usernames; they must accept the invite)
   fetched_at     when price/product data was fetched (old data = job skipped)

Instagram web has no scheduler: posts go out when the engine runs. Use autopilot
(e.g. every 3 hours inside active_hours) to spread them out.
The job id is the file or folder name: never reuse a name for a different post.
