# ChatGPT selectors (verify on first run)

`SEL` in `templates/engine.py`. Best first, fallbacks after. Status as shipped: written
from the public UI and tested against a local mock; **verify on the user's first run**
and record the result in the engine's AUTOMATION.md (date + what changed).

| step | primary | fallbacks |
|---|---|---|
| logged in | `[data-testid="accounts-profile-button"]` | `button[aria-label*="profile" i]`, `nav a[href^="/c/"]` |
| prompt box | `#prompt-textarea` | `textarea[name="prompt"]`, `div.ProseMirror[contenteditable="true"]`, `form textarea` |
| file input | `input[type="file"][accept*="image"]` | `input[type="file"][multiple]`, `input[type="file"]` |
| attach button | `[data-testid="composer-plus-btn"]` | `button[aria-label*="Add photos" i]`, `button[aria-label*="Attach" i]` |
| upload busy | `[role="progressbar"]` | `[data-testid*="upload-progress" i]` |
| send | `[data-testid="send-button"]` | `#composer-submit-button`, `form button[type="submit"]`, `button[aria-label*="Send" i]`, `button[aria-label*="Wyślij" i]` |
| stop (generating) | `[data-testid="stop-button"]` | `button[aria-label*="Stop" i]` |
| result image | `[data-message-author-role="assistant"] img[alt*="Generated" i]` | `img[alt^="Generated image" i]`, `... img[src*="oaiusercontent" i]` |
| download | nearest `button`/`a` with "download" in aria-label/text around the image | `button[aria-label*="Download" i]`, `[data-testid="download-button"]` |
| last answer text | `[data-message-author-role="assistant"] >> nth=-1` | `article >> nth=-1` |

Text patterns (regex in engine.py): `LIMIT_RE` (limit reached / resets), `REFUSAL_RE`
(content policy), `RETRY_AT_RE` / `RETRY_IN_RE` (when the limit resets). English and Polish
wordings are built in; for another UI language add its wording to both regexes, or set
ChatGPT's language to English once (Settings -> General -> Language) in the engine's window.

### Live check 2026-12-03 (logged out, Polish UI)
- Composer: `textarea[name="prompt"]` (`#mobile-composer-prompt`), no `data-testid`.
- Send: `button[type="submit"]` inside the composer `form`, label "Wyślij wiadomość".
- File inputs: `#octane-mobile-composer-photos-input` (`accept="image/*"`) - matched by
  `input[type="file"][accept*="image"]`.
- Attach: button labelled "Dodaj pliki i inne elementy" (translated - use the file input).
- Logged-in pages (image result, download, stop) still need the first-run check.

## Re-learn the selectors (10 minutes, cheap)

Use browser-bot's discovery script; never paste the full HTML into context.

```bash
# 1. logged-in profile of THIS engine (close the engine first; one window per profile)
python <skills>/browser-bot/scripts/site_map.py https://chatgpt.com \
    --profile "<engine>/state/browser-profile" --wait-for "#prompt-textarea" --scope "form"
# 2. after an image exists in a chat (open that chat URL), map the answer area
python <skills>/browser-bot/scripts/site_map.py "<chat url>" \
    --profile "<engine>/state/browser-profile" --scope '[data-message-author-role="assistant"]' --shot logs/answer.png
```
Copy the `=>` selectors into `SEL` (keep the old ones as fallbacks), run
`main.py run --dry-run --once`, then `run --once`. Update the table above in AUTOMATION.md.

## Symptoms -> which selector broke

| log says | check |
|---|---|
| `none of the selectors appeared ... prompt-textarea` | prompt box; or not logged in (run `login.bat`) |
| hangs then `no finished image after 420s` | `image` or `stop` selectors; or generation really slow (raise `generation_timeout_s`) |
| `download button failed - saving image source` (every time) | `download`; harmless, src fallback works |
| `image download HTTP 403` | src URL needs the page context: set `download: button` and fix the button |
| refs never appear | `file_input` / `attach_btn`; ChatGPT may need the plus menu first |

`fix-bot` reads `logs/fail_<job>_*.png/.html/.txt` + AUTOMATION.md to repair this cheaply.
