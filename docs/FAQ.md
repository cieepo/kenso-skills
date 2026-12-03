# FAQ

**Do I need to know how to code?**
No. You describe what you want in normal words. Claude builds the engine, tests it with
you, and leaves you `run.bat` to double-click. Every engine has a plain-language README.

**Does it really use zero usage?**
Running an engine uses no Claude usage at all - it is plain Python on your PC. Building
it uses some usage once. Engines that need judgment (e.g. writing captions) make one
small batched AI call per run, often with the cheapest model.

**Which Claude plan do I need?**
Any plan with Claude Code works. Bigger plans just let you build more engines per week.

**Windows, Mac or Linux?**
All three. Windows gets `.bat` files to double-click, Mac/Linux get `.sh` files.

**I use Opera GX / Opera / Edge / Brave. Does it work?**
Yes - any Chromium browser. Set `browser.channel` in the engine's `config.yaml` to `opera-gx`,
`opera`, `edge`, `brave`, `vivaldi` or `chrome` (or a full path to the browser's .exe). The engine
opens its own window of that browser with its own profile; log in there once. Opera users can sign
in to their Opera account in that window to get their saved passwords.

**Do I need API keys?**
No. Engines use the normal websites in a real browser window. Keys are optional.

**Can it run while I sleep?**
Yes - `/kenso:autopilot` schedules engines (Windows Task Scheduler, cron/launchd).
The computer must be on (sleep can be prevented while a run is due).

**What happens if TikTok/ChatGPT changes its website?**
The engine fails safely, saves a screenshot, and pings you. Run `/kenso:fix-bot <engine>` -
Claude reads the engine's notes and the screenshot and fixes the selectors in minutes.

**Can I run several accounts?**
Yes - one engine folder per account, each with its own browser profile and limits.

**Will my account get banned?**
Engines are built to behave like a careful person (human pace, daily caps, stop on
verification, approval mode). No tool can promise zero risk - follow platform rules,
start slowly. Read [SAFETY.md](SAFETY.md).

**Where are my engines?**
`C:\Users\<you>\kenso-automations\` (Mac/Linux `~/kenso-automations/`). `HQ.md` lists all of them.

**How do I update kenso-skills?**
Plugin: `/plugin update kenso@kenso-skills` (or `/plugin marketplace update kenso-skills`).
Script install: run the install command again. Existing engines keep working - each has
its own copy of the kit.
