# Selectors and tricky widgets

All examples use `kenso_kit.browser.Browser` (`b = ctx.browser`). Every action takes a
LIST of selectors; the kit polls them together and uses the first one that is visible.
Raw Playwright is always available as `b.page` for anything the kit does not wrap.

## Strategy (best first)

| Rank | Selector | Example | Why |
|---|---|---|---|
| 1 | Test ids | `[data-e2e="post-button"]`, `[data-testid="caption"]` | Put there for automation; survive redesigns |
| 2 | Role + accessible name | `role=button[name="Post"]`, `role=textbox[name="Title"]` | What users and screen readers see |
| 3 | aria-label / name / placeholder | `button[aria-label="Upload"]`, `input[name="email"]`, `[placeholder="Search"]` | Stable form attributes |
| 4 | Visible text | `button:has-text("Post")`, `text=/^Post$/` | Breaks on language change - set the account language and note it |
| 5 | Stable CSS | `form#upload > button[type=submit]`, `#title` | Only ids/classes that read like words |
| 6 | XPath / nth | `xpath=//...`, `.item >> nth=2` | Last resort, comment why |

Rules:
- 2-3 fallbacks per step, different kinds (test id + role + text), so one UI change
  does not break all of them.
- Never generated classes (`.css-1x2y3z`, `.sc-bdVaJa`, `._a9zs`, `.jsx-123`) or ids with
  long numbers / hashes (`#react-select-7-input`, `#:r3:`).
- Role names are case-insensitive substring matches; for an exact match use
  `role=button[name="Post"s]` (note the `s`). Use exact when "Post" vs "Post later" exist.
- Scope ambiguous selectors: `[role=dialog] >> role=button[name="Done"]`,
  `form >> text=Save`. `>>` chains any selector types.
- Text and names depend on the UI language. Record the language in AUTOMATION.md and
  prefer test ids / aria on multi-language sites; or use a regex `text=/^(Post|Publicar)$/i`.
- Always visible-state checks: `b.find()` returns only visible elements (except
  `state="attached"`, used for hidden file inputs).

## Text inputs and rich editors (contenteditable)

```python
b.fill(['input[name="title"]', 'role=textbox[name="Title"]'], job["title"])   # input/textarea
b.fill(['[data-testid="caption-editor"]', 'div[contenteditable="true"][role="textbox"]'], text)
```
`b.fill` clicks, selects all, deletes, then types at human speed (`Shift+Enter` for new
lines, so chat boxes do not send early). Editors (Draft.js, Lexical, ProseMirror, Quill)
ignore `locator.fill()`; typing or `keyboard.insert_text` works. Gotchas:
- Hashtags / mentions open a suggestion popup: the kit inserts `#` and `@` raw; after
  the tag type a space, or press `Escape` to close the picker before the next word.
- Very long text (> 1500 chars): `b.fill(..., human=False)` (inserts at once) - still
  natural for pasted content.
- Verify what landed: `b.find(SEL["caption"]).inner_text()` and compare (editors may
  trim or convert line breaks).
- Some editors need a real click at the end of existing text: `loc.click(); b.press("End")`.

## Selects, dropdowns, checkboxes

```python
b.find('select[name="visibility"]').select_option(label="Only me")      # native <select>
b.click(['role=combobox[name="Who can see"]', '[data-e2e="privacy-select"]'])  # custom dropdown
b.click(['role=option[name="Only me"]', 'li:has-text("Only me")'])
loc = b.find('role=checkbox[name="Allow comments"]')
if loc.is_checked() != want: loc.click()        # set state, do not toggle blindly
```
Custom dropdowns render options in a portal at the end of `<body>`: map them with
`--do 'click:<dropdown>'` without a scope.

## Hidden file inputs (uploads)

Almost every "Select file" button hides an `<input type=file>`. Set files on the input
directly - no OS file dialog, works headless:
```python
b.upload(path, input_selectors=['input[type="file"][accept*="video"]', 'input[type="file"]'],
         click_selectors=['role=button[name="Select file"]', '[data-e2e="select-file"]'])
```
The kit finds the input even when hidden (`state="attached"`); if none exists it clicks
the button and answers the file chooser. Multiple files: pass a list (input needs
`multiple`). Drag-and-drop-only zones still have an input in 95% of cases; if not, use
`b.page.dispatch_event` with a DataTransfer (rare, document it in AUTOMATION.md).

## Waiting for uploads, processing, generation

Wait for the real "done" signal - never `time.sleep(60)`:
```python
b.wait_for(['text=/upload(ed)? complete|100%/i', '[data-e2e="upload-success"]'], timeout=600_000)
b.wait_gone(['text=/uploading|processing/i', 'role=progressbar'], timeout=600_000)
wait_enabled(b, SEL["post"], timeout=600_000)       # template helper: button turns enabled
```
For AI generators (image/video): count results before, click Generate, wait until the
count grows AND the "stop generating" / spinner element is gone, then wait 1-2 s for
the final render (images often swap from blurred preview to final `src`):
```python
before = b.page.locator(SEL["result_img"][0]).count()
b.click(SEL["generate"])
wait_until(lambda: b.page.locator(SEL["result_img"][0]).count() > before, timeout=300)
b.wait_gone(SEL["busy"], timeout=300_000)
```
Size timeouts for the slowest realistic case (big video on slow upload: 10+ minutes).
`b.find()` checks for CAPTCHA/verification when it times out, so long waits stay safe.

## Dynamic lists and infinite scroll

```python
seen, rows = set(), []
for _ in range(max_scrolls):                      # always cap
    for card in b.page.locator('[data-e2e="item-card"]').all():
        key = card.get_attribute("data-id") or card.inner_text()[:80]
        if key not in seen:
            seen.add(key); rows.append(parse(card))
    if len(rows) >= want: break
    b.page.mouse.wheel(0, 1200); ctx.pace.action()
    if not grew_since_last(): break               # end of list
```
- Key items by a stable attribute (id, href), not by position - lists re-render.
- Virtualized lists remove off-screen items from the DOM: collect while scrolling.
- Click inside a card with a scoped locator:
  `b.page.locator('[data-e2e="item-card"]', has_text=title).locator('role=button[name="Edit"]')`.

## Shadow DOM

Playwright CSS and `role=` selectors pierce OPEN shadow roots automatically:
`[data-testid="shadow-btn"]` works even inside a web component (site_map flags these
`shadow`). XPath does not pierce. Closed shadow roots are unreachable: use keyboard
navigation (Tab / Enter) or the page's visible text with a mouse click at the element's
box as last resort (document it).

## Iframes

Elements inside iframes (site_map `f1:` lines) need a frame locator:
```python
frame = b.page.frame_locator('iframe[title="Editor"]')         # stable iframe selector
frame.locator('role=button[name="Save"]').click()
```
The kit's list-of-selectors helpers act on the main page only; for iframe steps use
`frame.locator(sel)` with your own small fallback loop (see template `in_frame`).
Cross-origin payment / login iframes: never automate typing secrets into them.

## New tabs and popups

```python
with b.context.expect_page() as new:
    b.click(SEL["open_editor"])
tab = new.value
tab.wait_for_load_state("domcontentloaded")
b.use_page(tab)              # kit actions now target the new tab
... 
tab.close(); b.use_page(b.context.pages[0])
```
OAuth / "Sign in with Google" popups: let the HUMAN do it during `login`; never script it.

## Downloads

```python
path = b.download(['role=button[name="Download"]', '[data-e2e="download"]'],
                  ctx.out / f"{job.id}.mp4", timeout=300_000)
```
If the site opens the file in a new tab instead of downloading (images), take the URL:
`src = b.find(SEL["result_img"]).get_attribute("src")` then fetch it with the page's
cookies: `data = b.page.request.get(src).body()`; `Path(out).write_bytes(data)`.
For `blob:` URLs, right-click save is not scriptable: use the site's own download
button or `locator.screenshot()` only as a last resort (loses quality - say so).

## Dialogs

- Native `alert/confirm/beforeunload`: Playwright auto-dismisses them. To accept:
  `b.page.once("dialog", lambda d: d.accept())` right before the click.
- In-page modals ("Discard changes?", cookie banners, "What's new" tours): close them
  where they appear with an optional step:
  ```python
  if b.exists(SEL["tour_close"], timeout=1500): b.click(SEL["tour_close"])
  ```
  Cookie banners: click the most privacy-preserving option ("Reject all" /
  "Only necessary") once during `login`; the profile remembers it.

## Hover menus and keyboard

`b.find(sel).hover()` reveals menus. Many sites have shortcuts (`Control+Enter` to send,
`Escape` to close) - often more stable than a button: `b.press("Control+Enter")`.

## Timing rules

- After each navigation `b.goto` waits for DOMContentLoaded; heavy SPAs may need
  `b.wait_for(<first element you need>)` rather than `wait_idle()`.
- No `sleep` > 2 s except as pace; poll for a condition instead.
- Timeouts in ms in the kit (`timeout=60_000`), seconds in `wait_until`.
