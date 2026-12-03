# Acting like a person (and staying welcome on the site)

An engine is the user doing their own work faster - not a bot farm. Accounts stay
healthy when the engine looks and paces like that user on a busy day.

## Pace (kenso_kit.pace, set in config.yaml)

```yaml
pace:
  action_delay: [0.6, 1.8]     # between clicks / typing bursts
  job_delay: [20, 60]          # between jobs (posting sites: [120, 600])
  typing_delay_ms: [45, 140]   # per keystroke
```
- The kit pauses after every click/fill/press and types character by character.
- Between jobs `main.py` sleeps `job_delay`. Posting to social networks: minutes, not
  seconds. Internal tools / dashboards of the user's own business: the defaults.
- Spread work over the day with `autopilot` (several small runs inside
  `schedule.active_hours`) instead of one burst of 50.
- Do not set `pace.enabled: false` except in tests.

## Realistic limits (defaults - tighten for new or small accounts)

| Kind of site | per_day | job_delay | Notes |
|---|---|---|---|
| Social posting (TikTok, Instagram, YouTube, X) | 3-10 posts | 2-10 min | New accounts: 1-3/day for the first weeks |
| Comments / DMs / follows | do not automate mass actions | - | Spam rules; at most replies the user writes |
| AI web tools (ChatGPT, Gemini, image/video generators) | the plan's own fair-use cap | 30-120 s | Respect plan limits; stop on "limit reached" |
| Marketplaces / shops (listing, editing products) | 20-50 edits | 20-60 s | Bulk tools of the site are better if available |
| Own dashboards, forms, admin panels | per_run 50-200 | 5-20 s | Still paced - servers rate-limit too |
| Public data reading | see `data-harvester` | - | Robots/terms, caching, no hammering |

Detect "slow down" messages and stop the run instead of retrying:
`browser.extra_blockers: ['text=/try again later|too many requests|limit reached/i']`
turns them into a human-needed pause (exit code 2, job stays pending).

## One profile per account

- Each engine has its own `state/browser-profile`. One account per profile, one
  engine per profile. Two accounts = two engine folders (copy, rename `engine.name`).
- Never run two engines on the same profile at once (the kit's `run_lock` and Chrome's
  profile lock both block it; the kit retries then reports "profile in use").
- Never copy a profile between users/PCs to share an account.
- `channel: chrome` (the user's installed Chrome) looks like the user's normal browser
  and plays videos/codecs correctly; bundled Chromium is the fallback.

## Sessions that persist

- The user logs in by hand once (`login.bat`). Cookies live in the profile for weeks.
- Engines check `LOGGED_IN` at the start of every run; when the session expired the kit
  opens the login page, pings the user, waits `human.wait_minutes`, then continues.
- Do not clear cookies, do not use incognito, do not rotate user agents - all of these
  force more logins and look less like a person.
- 2FA prompts: the user approves on their phone during the wait; the engine continues.

## CAPTCHA, verification, "unusual activity" - the policy

1. The engine **stops and asks the human**. `b.goto()` / `b.find()` already detect
   CAPTCHA frames, challenge forms and "verify you are human / unusual activity" text,
   save a screenshot, notify ("Needs you: ..."), bring the window to the front and wait
   for the page to become normal again. Site-specific walls: add selectors to
   `browser.extra_blockers` or call
   `b.wait_for_human("approve the login on your phone", until=lambda: b.exists(LOGGED_IN))`.
2. If nobody comes within `human.wait_minutes`, the job goes back to pending and the run
   exits with code 2. `autopilot` retries later.
3. **Never**: solve CAPTCHAs (no solver services, no OCR, no audio tricks), click
   "I'm not a robot" automatically, bypass challenges, or retry in a loop to dodge them.
4. **No stealth.** No fingerprint spoofing, no `navigator.webdriver` patching, no
   stealth plugins, no residential proxies, no fake user agents. If a site blocks
   automation outright, tell the user: use the site's official API / export / bulk
   tool, the CDP option with the user watching, or keep that step manual.
5. Frequent verifications mean the pace is too fast or the volume too high: lower
   `per_day`, widen `job_delay`, and tell the user.

## Passwords and secrets

- The engine never types passwords and never stores them. Login is by hand in the
  profile. If a site logs out daily, accept a daily ping or use its "remember me".
- Optional tokens for notifications / official APIs go in `.env` (never in config.yaml,
  never in AUTOMATION.md, never in logs).
- Failure HTML/screenshots can contain personal data: they stay in `logs/` on the
  user's PC. Do not upload them anywhere.

## Headless or visible?

Visible (`headless: false`) by default: the user can see it work and step in for a
verification. Headless only after the engine runs clean for days, and only on sites
that do not treat headless differently. Human-needed events in headless mode fail fast
with a clear message ("set browser.headless: false and run again").

## Own accounts only

Only accounts the user owns and controls. No mass-created accounts, no account
farming, no actions on other people's accounts, no engagement manipulation (fake
likes/follows/views). Say no to these and offer the legitimate version of the goal.
