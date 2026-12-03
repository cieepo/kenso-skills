# Patch playbook

How to change selectors in a kenso engine. Fallback lists are plain Python lists passed to
`kenso_kit.browser.Browser` methods: the first selector that is visible wins, all are polled
together, so a dead primary does not slow down a working fallback.

## Preference order (conventions section 13)
1. `role=button[name="Publish"]` - accessible role + name (survives CSS rewrites)
2. `[data-e2e="post-button"]`, `[data-testid=...]`, `[aria-label="..."]`
3. visible text: `button:has-text("Publish")`, `text=Publish`
4. stable CSS: `form#upload button[type=submit]`
5. XPath - last resort

Never: generated classes (`.css-1x2y3z`, `.x1a2b3c`), `nth-child` chains, absolute XPath.

## Typical patch

Before:
```python
ctx.browser.click('[data-e2e="post-button"]')
```
After (new primary from inspector, old one kept, one text fallback):
```python
ctx.browser.click([
    'role=button[name="Publish video"]',
    '[data-e2e="publish-btn"]',
    '[data-e2e="post-button"]',          # old, kept in case of A/B variants
    'button:has-text("Publish")',
])
```
If the engine keeps selectors in a dict at the top of `engine.py`, patch there (one place).

## Wording / language changes
Match variants: `'button:has-text("Post"), button:has-text("Publish"), button:has-text("Share")'`
(comma = CSS OR in Playwright). For multilingual UIs list the engine's language first.

## Popups, banners, "new feature" dialogs
The screenshot shows an overlay. Add a tolerant dismiss helper called before the failing step:
```python
DISMISS = ['role=button[name="Got it"]', 'role=button[name="Not now"]', '[aria-label="Close"]']

def dismiss_popups(ctx):
    for sel in DISMISS:
        if ctx.browser.exists(sel, timeout=800):
            ctx.browser.click(sel)
```
Never click "Accept"/"Allow" for permissions or "Subscribe/Upgrade" style buttons by guess;
use "Not now" / "Close" / "Skip". Cookie banners: choose the minimal option.

## Element appears late / behind a spinner
Wait for the cause, not a longer sleep:
```python
ctx.browser.wait_gone('[aria-busy="true"]', timeout=120_000)   # upload spinner
ctx.browser.wait_for('role=button[name="Publish"]', timeout=60_000)
```
Raise a timeout only for the step that is slow; record it in AUTOMATION.md.

## iframes / shadow DOM / new tab
- Playwright pierces open shadow DOM automatically for CSS selectors.
- iframe: `frame = ctx.browser.page.frame_locator('iframe[title="Editor"]')` then
  `frame.get_by_role("button", name="Publish").click()`.
- Link opens a new tab: `with ctx.browser.page.expect_popup() as p: click(...)`;
  `ctx.browser.use_page(p.value)`.
- The inspector found nothing similar? the target is probably one of these; read the `.png`.

## File inputs
Do not click the visible "Select file" button; set the hidden input directly:
`ctx.browser.upload(path, 'input[type=file]')`. If the site now has several file inputs,
use `input[type=file][accept*="video"]`.

## Contenteditable / rich text fields
`fill` may not work on a `div[contenteditable]`; click it, then `ctx.browser.type_human(text)`.

## After patching
1. `python main.py run --dry-run --once` and open the new screenshot in `logs/`.
2. Update AUTOMATION.md Selectors table + Changelog (date, step, old -> new, why).
3. `python main.py retry-failed`, then a normal `run --limit 3`.

## Changelog line format
`2026-12-03 fix-bot: Publish button - data-e2e="post-button" -> role=button[name="Publish video"]; added popup dismiss "Not now"`
