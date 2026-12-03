# Triage: what broke?

Decide before touching code. Most "the bot is broken" reports are NOT selector problems.

| Symptom (txt / log / screenshot) | Cause | Response |
|---|---|---|
| `none of the selectors appeared` / `waiting for locator`, page looks normal | selector changed | steps 4-6 of SKILL.md |
| same, but a dialog / banner / overlay covers the page | new popup | add a dismiss step (patch-playbook, "Popups") |
| same, page is a login form | session expired | tell user: double-click `login.bat`, log in by hand. No code change |
| screenshot shows CAPTCHA / "verify you are human" / puzzle | bot detection | engine already paused and notified; user solves it by hand. Never solve or bypass. If it repeats daily: lower `limits.per_day`, raise `pace`, run at normal hours, keep browser headful |
| "unusual activity", "temporarily blocked", account warning | rate / policy flag | stop the engine (remove the schedule with `autopilot`), reduce volume, wait days, tell user |
| exit code 2, log says `HUMAN NEEDED` | login / CAPTCHA / 2FA | same as above; nothing to fix in code |
| exit code 3 / `CONFIG ERROR` | config.yaml / queue file invalid | `python main.py doctor` and fix what it names |
| `Another run ... already in progress` | previous run still alive or hung browser | close leftover Chrome windows of the engine profile; `state/run.lock` is an OS lock, no stale file to delete |
| `TargetClosedError`, profile locked, `user data directory is already in use` | browser profile open elsewhere (user's own Chrome on same profile, or crashed run) | close that window; retry |
| `TimeoutError` on `goto` / page never loads | network, VPN, site down | retry later; not a code issue |
| upload "succeeds" but nothing posted / stuck at 0% | site changed upload flow or file rejected (size/codec/duration) | check screenshot for the site's error text; check `output` file meets the site limits |
| works with `--dry-run`, fails on real run only | final-action step changed (publish confirm dialog) | inspect the failure of that step specifically |
| fails only for some jobs | data problem (long caption, emoji, missing file) | compare failing vs passing job fields; fix the data or add validation |
| passes now, failed overnight | flaky / slow network | raise the wait timeout for that step, keep selectors |

## Quick checks before any edit
1. `python main.py doctor` - deps and config OK?
2. Is the site's UI language the same as when the engine was built? (text selectors depend on it)
3. Is the browser profile logged in? (`python main.py login` shows it)
4. Does the failure repeat for 2+ jobs the same way? One-off failures are usually data or network.

## When to stop and ask the user
- Three inspect/patch loops did not fix it.
- The flow needs a step the engine never had (new mandatory consent, 2FA, paywall).
- The platform's terms changed to forbid what the engine does. Do not work around it.
