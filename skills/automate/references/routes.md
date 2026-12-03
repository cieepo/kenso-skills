# Routes - which technology for which task

Pick the FIRST row that fits. All routes run with zero Claude usage once built.

| The task touches... | Route | Kit / skill |
|---|---|---|
| Files on disk only (rename, sort, convert, resize, merge PDFs, spreadsheets) | Pure Python | `kenso_kit.jobs`, Pillow, openpyxl, pypdf |
| Video / audio / images that need editing, captions, voice-over | ffmpeg + Pillow | `video-factory`, `slide-maker`, `kenso_kit.media` |
| A website / web app (TikTok Studio, ChatGPT, Gemini, Canva, shops, dashboards, forms) | **Playwright** with the engine's own persistent Chrome profile | `browser-bot`, `kenso_kit.browser` |
| A website that already serves clean JSON you can see in DevTools (Network tab) without login tricks | `requests` against that JSON (faster, lighter) - only if allowed and stable | `data-harvester` |
| A native desktop app (ChatGPT desktop, CapCut, Excel desktop, any .exe) | pywinauto (Windows UI Automation) -> pyautogui + image matching as fallback | `desktop-bot` |
| An official API the user ALREADY has keys for (YouTube Data API, Meta Graph API, OpenAI) | `requests` / official SDK | optional, never required |
| Needs judgment (choose, write, rate, describe images) | Batched cheap AI | `ai-in-scripts`, `kenso_kit.ai` |

## Never at runtime
- Claude computer-use or Claude browser tools driving the screen step by step.
- Claude in a loop doing one item per message.
Those are fine for ONE discovery pass while building - not for the work itself.

## Web app: browser vs. "secret API"
Prefer the browser. Reverse-engineered private endpoints break silently and look
nothing like a person using the site. A visible, paced browser session in the user's
own profile is the most robust, human-like route.

## Combining routes
Most money workflows are chains: `trend-scout` (data) -> `ai-in-scripts` (pick) ->
`chatgpt-images` (generate) -> `slide-maker` (text overlay with code) ->
`caption-writer` -> `tiktok-poster`. Build each link as its own engine with its own
queue; link them by folders (one engine's `output/` is the next engine's `inbox/`)
or by a shared CSV. Small engines are easier to fix than one giant script.
See `money-recipes`.
