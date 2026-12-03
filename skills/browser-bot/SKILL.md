---
name: browser-bot
description: Build a self-running Playwright engine for ANY website or web app (studios, dashboards, shops, AI web tools, forms, admin panels) that clicks, types, uploads and downloads like a person in a real Chrome window, so the user never repeats the web task by hand and Claude never clicks through it step by step. Use when the user says "automate this website", "fill this form every day", "upload these to <site>", "click through <site> for me", "bot for <web app>", "scrape/act on a page that needs login", or when another kenso skill needs a site flow learned. Learns the site once with a cheap element map, then hardcodes selectors with fallbacks.
---

# browser-bot - learn a site once, then drive it forever for free

The engine is a Python script that opens the user's own Chrome (a persistent profile
the user logged into once by hand) and does the web task like a person: clicks,
types at human speed, uploads, waits, downloads. You spend tokens ONCE to learn the
site and test the flow; after that every run costs zero Claude usage.

Read `../automate/references/conventions.md` first if not read this session. If a
ready-made skill covers the site (`chatgpt-images`, `tiktok-poster`, `instagram-poster`,
`youtube-poster`, `ai-video-bot`), use it instead - its selectors are already tested.

## Golden rules

1. **Never do the task itself with browser tools / computer-use.** One discovery pass
   to learn selectors is allowed; the work is done by the engine.
2. **Never dump page HTML into context.** Use `scripts/site_map.py` (compact element
   list, 3-8 KB) and a scoped screenshot. See `references/site-discovery.md`.
3. **Selectors: 2-3 fallbacks each**, role/aria/data-e2e first, never generated
   classes. See `references/selectors.md`.
4. **Human pace, conservative limits, one profile per account.** Login by hand once.
   CAPTCHA / verification = pause + notify + wait (kit does it). Never solve, bypass
   or spoof fingerprints. See `references/human-like.md`.
5. **Every selector goes into AUTOMATION.md** (step, primary, fallbacks, verified date).

## Workflow

### 1. Understand (skip what you know)
Ask (bundle, max 5): the URL where the task starts, the click-by-click steps for ONE
item, where items come from (CSV / folder / list), what "done" looks like (posted,
saved draft, file downloaded), volume per day, which account. A screenshot or a short
screen recording from the user beats any description. Offer: the user can record the
flow themselves with `playwright codegen` (see `references/site-discovery.md`, "Let the
user record it") - that gives you every selector for free.

### 2. Scaffold the engine
```bash
python "<skills>/automate/scripts/new_engine.py" <engine-name> --browser --desc "<one line>" --skill browser-bot [--queue csv|inbox]
```
`--skill browser-bot` installs `templates/engine_browser.py` as the engine's `engine.py`. It already has: a `SEL` table
with fallbacks, a config-driven start URL, fill/upload/wait-until-ready/dry-run/approval/
submit/verify steps, and helpers for editors, new tabs, dialogs and downloads.

### 3. Log in once (user does it)
`cd <engine> && python main.py login` (or `login.bat`). The user logs in by hand in
the window that opens. Set `LOGIN_URL` and `LOGGED_IN` (2-3 selectors that only exist
when logged in, e.g. avatar) in engine.py first so `login` knows when it is done.

### 4. Learn the site (cheap discovery, `references/site-discovery.md`)
Map each screen of the flow, scoped, with the engine's own profile:
```bash
python "<this skill>/scripts/site_map.py" "<url>" --profile "<engine>/state/browser-profile" --scope "form" --shot "<engine>/logs/map_step1.png"
python "<this skill>/scripts/site_map.py" "<url>" --profile ... --do 'click:role=button[name="Create"]' --do "wait:2" --scope "[role=dialog]"
```
Look at the screenshot only when the list is ambiguous. For a long multi-screen flow
start Chrome once with `--launch-cdp` and map each state with `--cdp` while the user
(or `--do`) moves through it. Close other windows using the same profile first.

### 5. Write engine.py
Fill `SEL` from the map (primary + fallbacks), set the flow steps in `process()`, put
site URLs and knobs in `config.yaml` (`site:` section). Keep each step a short block
with a log line. Wait for real signals (button enabled, "Uploaded", progress gone),
never fixed sleeps longer than a second or two. Patterns for the hard parts
(contenteditable, shadow DOM, iframes, hidden file inputs, infinite scroll, popups,
downloads, dialogs, upload/generation progress): `references/selectors.md`.

### 6. Test (in this order, read logs not the screen)
1. `python main.py doctor`
2. `python main.py run --dry-run --once` -> open the `logs/*_ready_*.png` screenshot:
   the form must be filled correctly and nothing posted.
3. `python main.py run --once` -> confirm the real result with the user.
4. `python main.py run --limit 3`. Failures leave `logs/fail_<job>_*.png/.html/.txt`;
   read the `.txt` and grep the `.html` for the selector - do not open the whole file.

### 7. Hand over
Fill README.md (user's language, no jargon) and AUTOMATION.md (Purpose, Flow,
Selectors table, Data, Known issues, Changelog). Suggest `require_approval: true` for
anything public or paid until the user trusts it. Offer `autopilot` to schedule it.

## Using the user's already-open Chrome (option)
When a site refuses automation-launched browsers or the user wants to watch in their
normal Chrome, run Chrome with remote debugging and a SEPARATE profile folder (Chrome
blocks remote debugging on the default profile):
```bash
python "<this skill>/scripts/site_map.py" --launch-cdp --port 9222 --profile "<engine>/state/cdp-profile"
```
(or by hand: `chrome.exe --remote-debugging-port=9222 --user-data-dir="<engine>\state\cdp-profile"`).
Log in there once; then set `browser.cdp_url: http://localhost:9222` in config.yaml.
The kit connects to it instead of launching its own browser. Chrome must be running
before `run.bat` (add the launch line to `run.bat` or the autopilot task). Anyone on the
PC can control a browser with an open debugging port - keep it on localhost, close it
when not needed, never use it with the user's main profile.

## Cost discipline
- One `site_map.py` call per screen, scoped (`--scope`) whenever the page is busy.
- Screenshots of one region, not full pages; never paste HTML; grep failure `.html`.
- Write the whole engine.py in one go, then test; fix from logs.

## References
- `references/site-discovery.md` - discovery procedure, token-saving rules, codegen
- `references/selectors.md` - selector strategy and every tricky widget
- `references/human-like.md` - pace, limits, profiles, sessions, CAPTCHA policy
- `scripts/site_map.py` - compact element map (`--help`)
- `templates/engine_browser.py` - annotated engine.py for a browser flow
