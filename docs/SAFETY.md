# Safety and account health

Engines act for you, on your own accounts. These rules keep your accounts healthy
and your data private. They are built into every engine by default.

## Your logins and passwords

- You log in **by hand**, once, in the engine's own browser window (`login.bat`).
  The engine never sees, types or stores your password.
- The saved session lives in the engine's `state/browser-profile/` folder.
  **Never share that folder** or upload it anywhere - it is as good as being logged in.
- Optional secrets (Telegram bot token, API keys) live in `.env`. Never share `.env`.

## CAPTCHAs and verification

When a website asks "are you human?", a 2FA code or a security check, the engine
**stops, pings you and waits**. You solve it in the open window, the engine continues by
itself. kenso engines never solve or bypass CAPTCHAs - that is exactly the kind of
behaviour that gets accounts banned.

## Pace and limits (why your engine is "slow" on purpose)

- Random pauses between clicks and between jobs, human typing speed.
- Daily caps (`limits.per_day`) and working hours (`schedule.active_hours`).
- New accounts: start with 1-3 posts per day and grow slowly.
- One browser profile per account; never run two engines on the same profile.

## Before anything goes public

- `run.bat run --dry-run` rehearses everything and stops before the final click
  (it saves a screenshot of the filled form in `logs/`).
- `require_approval: true` in `config.yaml` sends you the screenshot on Telegram and
  waits for YES before posting.

## Platform rules

You are responsible for following the rules of every platform you automate (for example
labels for AI-generated content, affiliate disclosure, copyright). Automating a website
through its normal interface can still be against some sites' terms - check them, start
slowly, and keep approval mode on until you trust the engine. Only use content you own or
have rights to.

## Your data stays on your computer

Engines run locally. Nothing is sent anywhere except to the websites you automate and
to the notification channel you configured.
