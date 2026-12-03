# Scheduling per operating system

`scripts/schedule.py` does all of this for you. This file explains what it creates, so you can
debug it or do it by hand.

## Windows (Task Scheduler)

Tasks live in the folder `\kenso\` (name = engine name). Command: `"<engine>\run.bat" run`.
`run.bat` does `cd` to its own folder, so no working directory setup is needed.

Manual equivalents:
```powershell
schtasks /Create /TN "kenso\my-engine" /TR "\"C:\Users\me\kenso-automations\my-engine\run.bat\" run" /SC DAILY /ST 09:00 /F
schtasks /Create /TN "kenso\my-engine" /TR "..." /SC HOURLY /MO 2 /F          # every 2 hours
schtasks /Create /TN "kenso\my-engine" /TR "..." /SC MINUTE /MO 30 /F         # every 30 minutes
schtasks /Create /TN "kenso\my-engine" /TR "..." /SC WEEKLY /D MON,WED,FRI /ST 09:00 /F
schtasks /Query  /TN "kenso\my-engine" /V /FO LIST                            # details, Last Result
schtasks /Run    /TN "kenso\my-engine"                                        # start now
schtasks /Delete /TN "kenso\my-engine" /F
```
- **At logon:** `schtasks /SC ONLOGON` needs an administrator window ("Access denied" otherwise).
  `schedule.py --at-logon` uses PowerShell `Register-ScheduledTask` with a per-user trigger instead,
  which works without admin rights (1 minute delay so the network is up).
- **Hardening** (done by `schedule.py` unless `--no-harden`): run on battery, do not stop when
  unplugged, catch up a missed run when the PC wakes (`StartWhenAvailable`), never start a second
  copy (`MultipleInstances IgnoreNew`), 6 h time limit.
  By hand:
  `Set-ScheduledTask -TaskPath '\kenso\' -TaskName 'my-engine' -Settings (New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -WakeToRun)`
- **Wake from sleep:** `--wake` sets `WakeToRun`. It also needs "Allow wake timers" enabled in the
  power plan (Control Panel > Power Options > Change plan settings > Advanced > Sleep > Allow wake
  timers). A shut-down PC never wakes. Laptops: lid-closed sleep may ignore wake timers.
- **Logged in or not?** By default the task runs *only when the user is logged on* (screen may be
  locked). That is what browser engines need: a real window on the desktop. "Run whether user is
  logged on or not" (needs the Windows password, run in a hidden session) breaks most headful
  browser engines and sites flag it; use it only for pure file/CLI engines that never open a window.
  `schedule.py` never asks for or stores a password.
- **Last Result = the engine exit code:** 0 ok, 1 some jobs failed, 2 human needed, 3 config error.
  Other values: `0x41303` (267011) never ran, `0x41301` (267009) running, `0x41306` (267014) stopped by
  time limit, `0x1` can also mean the launcher itself failed. Open `logs/run_<date>.log`.
- **GUI:** `taskschd.msc` > Task Scheduler Library > `kenso`. Users can disable a task there to pause it.
- Path limit: the command string must stay under ~260 characters; keep the engine folder path short.
- Output of a task is invisible; everything is in the engine's `logs/`.

## macOS (launchd LaunchAgent)

`schedule.py` writes `~/Library/LaunchAgents/com.kenso.<engine>.plist` and loads it:
```bash
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.kenso.my-engine.plist
launchctl kickstart gui/$(id -u)/com.kenso.my-engine      # run now
launchctl print gui/$(id -u)/com.kenso.my-engine | grep -i "last exit"
launchctl bootout gui/$(id -u)/com.kenso.my-engine        # unload (remove = also delete the plist)
```
- LaunchAgents run only while the user is logged in (what browser engines need). `RunAtLoad` = at login.
- `StartCalendarInterval` = daily/weekly at a time; if the Mac was asleep at that time it runs when it wakes.
  `StartInterval` = every N seconds.
- macOS asks once for permission when an engine controls other apps (Privacy settings); grant it.
- Wake a sleeping Mac for a run: `sudo pmset repeat wakeorpoweron MTWRFSU 08:55:00` (one time, ask the user).
- Output: `<engine>/logs/launchd.log`; the exit code is in `launchctl print`.

## Linux (cron)

`schedule.py` adds a tagged line to the user crontab (`crontab -l` to see it):
```
0 9 * * * cd '/home/me/kenso-automations/my-engine' && './run.sh' run >> logs/scheduled.log 2>&1; echo "$(date +\%Y-\%m-\%dT\%H:\%M:\%S) exit=$?" >> logs/scheduled.log  # kenso:my-engine
```
- `%` must be escaped as `\%` inside crontab lines (done above).
- Cron has no desktop. Browser engines need a display: put `DISPLAY=:0` (and for Wayland/GNOME
  possibly `XAUTHORITY`) on a line above, or run the engine under a user systemd timer
  (`systemctl --user`) started after login. Pure file/CLI engines need nothing.
- `--at-logon` becomes `@reboot` (cron cannot detect desktop login).
- Exit codes are appended to `logs/scheduled.log` as `exit=N`; `schedule.py list` reads them.

## Claude Desktop scheduled tasks - what they are for
They start a Claude chat on a schedule, which **spends usage every time**. Use them only for judgment
work that needs Claude: the weekly `hq` CEO review, "summarize this week's results and suggest changes",
drafting copy that a person approves. Do not use them to run an engine: the OS scheduler does that
for free and more reliably.

## Choosing a time
- Avoid exact :00 / :30 marks for several engines at once; stagger by 5-15 minutes.
- Posting engines: pick times the audience is active; keep `limits.per_day` small.
- Never schedule more runs than the PC can finish: a run takes (jobs x job_delay); the lock makes
  overlapping starts exit quietly, but they waste the slot.
