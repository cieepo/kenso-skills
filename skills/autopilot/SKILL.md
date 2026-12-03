---
name: autopilot
description: Schedule a kenso engine to run by itself - daily at a time, every N hours, at logon, on certain weekdays - on Windows (Task Scheduler / schtasks), macOS (launchd) or Linux (cron), with health checks and phone notifications (Telegram bot, Discord webhook, ntfy). Use when the user says "run it every day", "schedule it", "make it run automatically", "run overnight", "every morning at 9", "I don't want to double-click it", "notify me when it fails", "set up Telegram alerts", "why didn't it run", "it stopped running", or after automate finishes an engine and the user wants hands-off operation. Also use for nightly maintenance (retry failed jobs, clean logs) and active-hours rules.
---

# autopilot - make engines run on their own

An engine already runs at zero Claude usage when the user double-clicks `run.bat`. Autopilot
removes the double-click: the operating system starts the engine on a schedule, and the
engine's **exit code** and **notifications** tell the user when something needs them.

Scheduled **engines** use the OS scheduler, never Claude. Claude Desktop scheduled tasks are
only for *judgment* work (e.g. the weekly `hq` CEO review, a summary you want written). Never
schedule an engine through Claude: it would burn usage for work a script does for free.

## Workflow

### 1. Check the engine is ready for unattended runs
- It works by hand: `python main.py run --once` succeeded at least once, `doctor` is clean.
- Browser engine: `login.bat` was done (the session persists for weeks).
- Caps are sane: `limits.per_run`, `limits.per_day`, `schedule.active_hours` in config.yaml.
  The engine idles outside active hours, so a schedule that fires "too often" is harmless;
  put the window in config, not in the scheduler.
- Overlaps are impossible: the engine takes a run lock; a second start exits quietly.

### 2. Ask three things (skip what you know)
When should it run (time / interval / at logon)? Is the PC on and the user logged in at that
time? Where should alerts go (phone via Telegram/ntfy/Discord, or none yet)?

### 3. Create the schedule (one command)
```bash
python "<this skill folder>/scripts/schedule.py" add <engine> --daily 09:00
python "<this skill folder>/scripts/schedule.py" add <engine> --every 2h
python "<this skill folder>/scripts/schedule.py" add <engine> --daily 08:30 --days MON,WED,FRI
python "<this skill folder>/scripts/schedule.py" add <engine> --at-logon
python "<this skill folder>/scripts/schedule.py" add <engine> --daily 09:00 --print   # preview only
```
`<engine>` = folder name under `~/kenso-automations/` or a path. The script creates the OS task
that calls `run.bat run` (Windows) / `./run.sh run` (mac, Linux). The argument `run` matters:
the launcher only pauses ("press any key") when started without arguments. Browser engines
stay **headful** (no `--headless`): sites detect hidden browsers more often. Add
`--args "run --headless"` only if the engine is proven to work hidden.
Details and caveats per OS: `references/os-notes.md`.

### 4. Verify, then watch the first scheduled run
```bash
python "<this skill folder>/scripts/schedule.py" list      # next run, last run, last result, health
python "<this skill folder>/scripts/schedule.py" run <engine>   # start it now through the scheduler
```
Tell the user the truth about the conditions (they decide whether the schedule is reliable):
- Windows task runs **only while the user is logged in** (so the browser window can open),
  the PC must be on. `--wake` can wake a sleeping laptop; a locked screen is fine, a signed-out
  or shut-down PC is not. "Run whether logged in or not" runs in a hidden session where browser
  engines usually break; do not use it for them.
- Laptop on battery / lid closed: see `references/os-notes.md` (`schedule.py` already allows battery and
  catches up a missed run when the PC wakes).

### 5. Health: exit codes + notifications
Exit code of the engine: **0** ok, **1** some jobs failed, **2** human needed (login / CAPTCHA),
**3** config error. Windows Task Scheduler stores it as "Last Result"; on mac/Linux the cron/launchd
line appends `exit=N` to `logs/scheduled.log`. `schedule.py list` and `check` read them and also flag
"overdue" (no run for 2 intervals) and "never ran".
- Set up phone alerts once (shared by all engines): `references/notifications.md`
  (Telegram bot via BotFather, Discord webhook, ntfy). The engine already notifies on
  `human_needed` / `run_failed`; `config.yaml notify.on` chooses what.
- Daily safety net: schedule `check --notify` (see `references/maintenance.md`) so a dead
  schedule (PC off for days, task deleted) is reported even when the engine itself never ran.

### 6. Nightly maintenance (optional, recommended for busy engines)
Retry failed jobs once a night and delete old logs: `references/maintenance.md`
(`retry-failed` then `run`, log cleanup one-liners, active-hours and pause patterns).

### 7. Hand over
- Tell the user: what runs when, how to see status (`status.bat`, `schedule.py list`), how to
  pause (`schedule.py remove <engine>` or disable the task), what a ping means.
- Update the engine's row in `~/kenso-automations/HQ.md` (`How it runs` -> `scheduled daily 09:00`,
  Status `running`) and `STATUS.md` (see `hq`). Note the schedule in `AUTOMATION.md` > Known issues if relevant.

## Rules
- Respect platform limits: do not schedule a posting engine more often than `limits.per_day`
  allows; frequency is not the goal, safe volume at human pace is.
- Never store passwords in the scheduler. Tasks run as the current user with their existing session.
- Do not create tasks outside `\kenso\` (Windows) or without the `# kenso:<engine>` tag (cron),
  so `list` and `remove` stay accurate.
- If the user wants "run when the PC is off", say that needs an always-on machine (a spare PC or
  mini-server); do not promise it.

## References
- `references/os-notes.md` - Windows schtasks/PowerShell details, macOS launchd, Linux cron, wake/battery, manual commands
- `references/notifications.md` - Telegram / Discord / ntfy walkthroughs using `kenso_kit.notify`
- `references/maintenance.md` - nightly retry + cleanup, active hours, pausing, health-check schedule
- `scripts/schedule.py` - `add | list | remove | run | check`, `--help`
