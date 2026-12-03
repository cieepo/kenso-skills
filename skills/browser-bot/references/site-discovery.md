# Site discovery - learn a site once, cheaply

Goal: every selector the engine needs, verified, in as few tokens as possible.
Budget guide: a 5-step flow should cost 5-10 `site_map.py` calls and 2-4 small
screenshots. If you are past 20 calls, stop and ask the user to record the flow.

## Procedure

1. **Scaffold first, discover second.** Use the engine's own profile
   (`--profile "<engine>/state/browser-profile"`) so the login done during discovery is
   the same login the engine will use. Close any other window using that profile.
2. **Log in once.** `python main.py login` in the engine folder (needs `LOGIN_URL` /
   `LOGGED_IN` set), or `site_map.py <url> --profile ... --wait-for '<avatar selector>'`.
   The user types the password; you never see it.
3. **Map the start screen, scoped.** First call unscoped with `--max 60` to see the
   layout; then scope to the region that matters (`--scope "form"`,
   `--scope "[role=dialog]"`, `--scope "main"`).
4. **Walk the flow with `--do`.** Each call replays the steps from the start URL, then
   maps the next state:
   ```bash
   site_map.py URL --profile P --do 'click:role=button[name="Create"]' --do "wait:2" --scope "[role=dialog]"
   site_map.py URL --profile P --do 'click:role=button[name="Create"]' --do 'fill:[data-testid="title"]=test' \
       --do "press:Tab" --text --scope "[role=dialog]"
   ```
   Actions: `click:SEL  fill:SEL=TEXT  press:KEY  wait:SECONDS  waitfor:SEL  goto:URL
   scroll:PIXELS  hover:SEL`. A click that opens a new tab is followed automatically.
   Never use `--do` to press the final Post / Send / Buy button - stop one step before
   and confirm the last selector from the map.
5. **Long flows: keep one Chrome open (CDP).** Replaying gets slow after 4-5 steps:
   ```bash
   site_map.py --launch-cdp --profile "<engine>/state/cdp-profile" --port 9222 URL
   site_map.py --cdp http://localhost:9222 --scope "form"            # maps the CURRENT page
   site_map.py --cdp http://localhost:9222 --do 'click:text=Next' --scope "form"
   ```
   The page state survives between calls, and the user can click along by hand. Close
   that Chrome when done (it is a separate profile, so log in to the engine profile with
   `login.bat` afterwards - or set `browser.cdp_url` and keep using it).
6. **Look only when the list is ambiguous.** `--shot logs/x.png` (scoped when
   `--scope` is set) and open that one image. Two similar "Post" buttons, an icon-only
   button without a name, a canvas editor: those need eyes. Everything else does not.
7. **Watch the asynchronous parts.** After an upload or "Generate", map with `--text`
   to find the status text ("Uploading 45%", "Processing", "Ready") and the element that
   appears or becomes enabled when it is done. That is the engine's wait condition.
8. **Record as you go.** Write each chosen selector and its fallbacks straight into
   `SEL` in engine.py and the Selectors table in AUTOMATION.md with today's date.
9. **Verify with the engine, not with more mapping.** `python main.py run --dry-run --once`
   is the real test. Fix failures from `logs/fail_*.txt` and the screenshot.

## Reading site_map output

```
  9 button[disabled] "Post" [data-e2e=post-button type=button id=post]  => [data-e2e="post-button"] | role=button[name="Post"] | #post
  7 input[hidden] [type=file accept=video/*]  => input[type="file"][accept="video/*"]
  5 div[editor] role=textbox "Caption" [data-testid=caption-editor]  => [data-testid="caption-editor"] | role=textbox[name="Caption"]
f1:  0 button "Open help"  => role=button[name="Open help"]
```
- Number = index in this map only (not stable; never put it in code).
- Flags: `hidden` (file inputs are listed even when hidden - that is what `upload()` wants),
  `disabled` (becomes enabled later = a wait condition), `editor` (contenteditable rich
  editor, see selectors.md), `shadow` (inside a shadow root; Playwright CSS pierces open
  shadow roots, so the selector works as is), `offscreen` (needs scrolling).
- Selectors after `=>`: best first. `(x3)` = matches 3 elements, `(x0?)` = check failed:
  add a scope (`form >> role=button[name="Post"]`) or pick another.
- `f1:` lines live inside an iframe: use `b.page.frame_locator('<iframe selector>')`.
- `--text` adds short visible text blocks (status messages, errors, counters).
- `--json` for the full detail (bounding boxes, all attributes) when you need it.

## Let the user record it (often the cheapest path)

For long or fiddly flows, ask the user to do the task once while Playwright records:
```bash
cd <engine>
.venv\Scripts\python -m playwright codegen --channel chrome --user-data-dir state\browser-profile --target python -o logs\recording.py "<start url>"
```
(mac/Linux: `.venv/bin/python ...`, forward slashes). A Chrome window plus an
inspector open; the user does the task for ONE item (stopping before the final
public button if they prefer), then closes the window. `logs/recording.py` contains
every click with Playwright's chosen locators (`get_by_role`, `get_by_test_id`,
`get_by_placeholder`). Translate them into `SEL` lists:
`page.get_by_role("button", name="Post")` -> `'role=button[name="Post"]'`,
`get_by_test_id("x")` -> `'[data-testid="x"]'`, `get_by_placeholder("y")` ->
`'[placeholder="y"]'`, `get_by_text("z")` -> `'text=z'`; then add 1-2 fallbacks from
`site_map.py`. Delete typed passwords from the recording if any appear (codegen records
keystrokes) and never copy them anywhere.

## Token-saving rules

- Never `page.content()` / view-source into context. Never full-page screenshots of long pages.
- Scope early. A dialog or form is 10-30 lines; a whole feed page can be 150+.
- `--max 40` for a first look at a busy page.
- Prefer `--text` over screenshots to read status messages.
- One flow step per call; do not re-map screens you already recorded.
- Failure HTML (`logs/fail_*.html`) can be 500 KB: grep it for the selector or text
  you expect (`grep -o 'data-e2e="[^"]*"' fail_x.html | sort -u`), never read it whole.
- If the same site is used by an existing kenso skill, read that skill's AUTOMATION
  notes instead of discovering again.
