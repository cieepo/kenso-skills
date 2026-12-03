# Troubleshooting

| Problem | Fix |
|---|---|
| `setup.bat` says Python is not installed | `winget install Python.Python.3.12` in PowerShell (or python.org, tick "Add to PATH"), then double-click `setup.bat` again. |
| Window closes instantly | Open the engine folder, type `cmd` in the address bar, run `run.bat` there to read the message. |
| "browser profile is in use" | Close other windows of this engine (and any Chrome window opened by it), run again. |
| It keeps asking me to log in | Double-click `login.bat`, log in, wait for "Logged in - session saved". Check `browser.channel` in `config.yaml` (use `chrome`). |
| "Needs you: CAPTCHA / verification" | Solve it in the open engine window. It continues by itself within a few seconds. |
| Jobs marked failed | Double-click `status.bat`. Details: `logs/fail_*.txt` + `.png`. Website changed? Ask Claude `/kenso:fix-bot <engine-name>`. Then `run.bat retry-failed`. |
| "daily limit reached" | Working as intended. Raise `limits.per_day` in `config.yaml` carefully. |
| "outside active hours" | Change `schedule.active_hours` in `config.yaml` (e.g. `"always"`). |
| I don't have my passwords in the engine window (they are saved in Opera / another browser) | Set `browser.channel: opera-gx` (or `opera`, `edge`, `brave`) in `config.yaml`, run `login.bat`, and sign in to your browser account in that window to sync passwords - or log in with a QR code / email code where the site offers it. |
| ffmpeg not found | `winget install Gyan.FFmpeg`, then close and reopen the window. |
| Nothing happens, "nothing to do" | The queue is empty or everything is done. Add rows to `jobs.csv` / files to `inbox/`. |
| Notifications do not arrive | Fill `.env` (see `.env.example`), then `run.bat doctor --ping`. |
| I want to start over | Delete `state/state.json` (keeps your login) - all jobs become new again. |

Still stuck? Open Claude Code in the engine folder and say: *"read AUTOMATION.md and the
latest logs and tell me what is wrong"*.
