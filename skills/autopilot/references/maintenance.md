# Maintenance patterns

## Nightly maintenance (one command)
```bash
python "<autopilot>/scripts/schedule.py" add <engine> --daily 02:30 --maintenance
```
Creates a second task `<engine>-maintenance` that runs `scripts/maintenance.py <engine-folder>`:
- deletes run logs older than 30 days and failure artifacts older than 14 days (newest 3 failure
  sets always kept so `fix-bot` has evidence); trims `scheduled.log` / `launchd.log`;
- runs `main.py retry-failed`, so jobs that used up all attempts get a fresh try on the next run.
It never touches the queue, `output/`, config, state of done jobs, or the browser profile.
Preview: `python maintenance.py <engine-folder> --dry-run`. Remove: `schedule.py remove <engine>-maintenance`.

Schedule the maintenance a few hours before the first daily run, not at the same minute.

## Retry policy (what already happens without any schedule)
- Inside a run: a failed job is retried once after the batch (`queue.max_attempts` default 3 per job).
- Next run: failed jobs with attempts left are picked up again automatically.
- Nightly `retry-failed` resets exhausted jobs (transient causes: site down, locked profile).
- A job that fails every night for 3 nights is a real problem: `fix-bot`, not more retries.

## Active hours and pausing
- `schedule.active_hours: "08:00-23:00"` in config.yaml: the engine idles outside the window
  (the run exits 0 with "outside active hours"). Use it instead of clever scheduler rules.
- Overnight window: `"22:00-06:00"` works.
- Pause an engine for a while: `schedule.py remove <engine>` (re-add later; the queue is kept), or set
  `limits.per_day: 0`, or on Windows disable the task in `taskschd.msc`.
- Weekends off: `schedule.py add <engine> --daily 09:00 --days MON,TUE,WED,THU,FRI`.
- Holidays / account cool-down after a platform warning: remove the schedule, tell the user, wait.

## Health check as a schedule
Run the schedule health check daily and get pinged only when something is wrong. It needs the
`requests` package, so use an engine's own Python:
```powershell
schtasks /Create /TN "kenso\_health" /SC DAILY /ST 10:00 /F /TR "\"C:\Users\me\kenso-automations\my-engine\.venv\Scripts\python.exe\" \"<autopilot>\scripts\schedule.py\" check --notify"
```
(Linux/mac: a crontab line with the engine's `.venv/bin/python`.) Or simply ask Claude to run
`schedule.py check` / `hq_report.py` when the user opens a chat: both cost almost nothing.

## Reading health by hand
```bash
python "<autopilot>/scripts/schedule.py" list      # next/last run + last result + ATTENTION reasons
python "<hq skill>/scripts/hq_report.py"           # per-engine done / failed / human-needed
```
Reasons shown by `list`: `HUMAN NEEDED` (exit 2: log in / solve a CAPTCHA by hand, then it continues
next run), `CONFIG ERROR` (exit 3: `python main.py doctor`), `some jobs failed` (exit 1: look at
`logs/fail_*`, use `fix-bot`), `overdue` (PC off, asleep, logged out, or task disabled),
`never ran since it was created` (wrong path, run `schedule.py run <engine>` and read the log).

## Updating an engine that is scheduled
Pause is not needed: the engine's run lock means a scheduled start during your edit simply
runs the code on disk. For bigger changes, `schedule.py remove`, edit/test, `add` again.
Moving the engine folder: remove the schedule first, then add it from the new path.
