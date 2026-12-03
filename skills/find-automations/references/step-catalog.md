# Step catalog: step -> engine idea -> skill

Use to fill "Engine idea" and "Built by". Skill names are kenso skills; `automate` is the generic
builder and the fallback. If a named skill is not installed, build with `automate` and the same idea.

| Step the user does today | Engine idea | Class | Built by |
|---|---|---|---|
| Generate many images in ChatGPT/Gemini/other web tool, download them | reads `prompts.csv`, opens the tool in its own browser profile, submits, waits, saves with clean names | A (+B for writing prompts in batch) | `chatgpt-images` |
| Generate AI video clips in a web tool and collect them | queue of prompts/images -> clips in `output/`, retries failed ones | A | `ai-video-bot` |
| Upload/post to TikTok | `inbox/` of videos + caption sidecars, daily cap, dry-run, approval option | A | `tiktok-poster` |
| Upload/post to Instagram (Reels/posts) | same pattern | A | `instagram-poster` |
| Upload to YouTube (Shorts/videos, title, description, tags) | same pattern | A | `youtube-poster` |
| Build slides / carousels / product cards from data | template + data rows -> images/PDF rendered by code (Pillow/HTML) | A | `slide-maker` |
| Cut, caption, resize, convert, assemble videos | ffmpeg pipeline over a folder; templates for hooks and subtitles | A | `video-factory` |
| Write captions, hooks, titles, descriptions for many items | one batched AI call, cheap model, validated length and banned words | B | `caption-writer` |
| Find what is trending / selling (products, hashtags, sounds) | scheduled fetch -> CSV with timestamp and freshness check | A (+B ranking) | `trend-scout` |
| Collect data from websites/lists into a sheet | scrape/read pages like a person, write CSV/XLSX, dedupe | A | `data-harvester` |
| Work in a desktop app (editor, spreadsheet app, legacy tool) | keyboard/mouse engine with window checks and screenshots on failure | A | `desktop-bot` |
| Repeated actions on any other website (forms, exports, bookings) | Playwright engine with persistent profile, selectors with fallbacks | A | `browser-bot` |
| Rename / sort / convert / resize / compress files | pure Python over a folder, idempotent, reports a summary | A | `automate` (file batch pattern) |
| Copy data between sheets/tools, merge, clean, compute | pandas/openpyxl script, queue = the sheet | A | `automate` |
| Daily/weekly report from logs, numbers, results | script writes a Markdown/XLSX report, optional batched AI summary | A/B | `automate`, status via `hq` |
| Monitor something (price, stock, mentions, uptime) and tell me | scheduled check, compare to last value, notify only on change | A | `automate` + `autopilot` |
| Run an engine every day / at night / when I log in | OS scheduler + health pings | A | `autopilot` |
| "The bot stopped working" | read failure artifacts, patch selectors, retest | A | `fix-bot` |
| Keep track of all my bots, decisions, what to do next | HQ.md, STATUS.md, weekly review | C/A | `hq` |
| Multi-step money workflow (research -> create -> post -> measure) | chain of engines sharing folders, one HQ row each | mixed | `money-recipes` |
| Reply to real people (DMs, comments, support) | draft with batched AI, **human approves**; never auto-send blindly | B + C | `automate` with `require_approval` |
| Choose niche, offer, brand voice, price | not scriptable; script can collect evidence for the decision | C | the user (+ strongest model once) |

## Phrases that signal a step (and its likely class)
- "copy the ... into ...", "download all", "rename them", "every morning I" -> A
- "make 20 variations", "write posts for each", "pick the best" -> B
- "I check if it looks right", "I decide which" -> C with an automatic pre-filter
- "I keep telling Claude to ..." (same instruction each session) -> script or STATUS.md/hook, see audit-playbook

## Typical savings (illustrative, always confirm with the user's numbers)
- Replacing computer-use clicking with an engine: the whole usage cost of that task goes to ~0 after build.
- Batched runtime AI: 1 call for N items instead of N calls: roughly N times fewer requests.
- Cheaper tier for mechanical steps: same output, lower usage per message.
- New chats with a STATUS.md handover instead of re-exploration: saves the re-reading of the whole history.
Do not quote these as promises; they are why the ranking favors engines over chat work.
