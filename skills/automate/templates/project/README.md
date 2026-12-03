# __ENGINE_NAME__

__ONE_LINE__

> This engine runs on your computer with plain Python. It does **not** use Claude
> or any AI credits while it works.

## First time (5 minutes)

1. Double-click **`setup.bat`** (Mac/Linux: `./setup.sh`). Wait until it says *Setup finished*.
__LOGIN_SECTION__
## Every day

1. Add work to **`__QUEUE__`** (one row / file per job). <!-- describe columns here -->
2. Double-click **`run.bat`**.
3. Results: **`output/`**. Progress: double-click **`status.bat`**.

It remembers what is already done, so running it twice never does a job twice.
Want it fully automatic? Ask Claude: *"/kenso:autopilot schedule __ENGINE_NAME__ every day at 9:00"*.

## When it pings you

| Message | What to do |
|---|---|
| *Needs you: log in* | Log in in the open browser window. It continues by itself. |
| *Needs you: CAPTCHA / verification* | Solve it in the open window. It continues by itself. |
| *Run finished with problems* | Double-click `status.bat`. Details are in `logs/`. If a website changed, ask Claude: *"/kenso:fix-bot __ENGINE_NAME__"*. |

## Settings

Open **`config.yaml`** in Notepad. Every line has a note. Main ones: `limits.per_day`,
`schedule.active_hours`, `dry_run` (rehearsal without posting).

## Files

| File / folder | What it is |
|---|---|
| `run.bat` | start |
| `status.bat` | progress |
| `config.yaml` | settings |
| `__QUEUE__` | your to-do list |
| `output/` | results |
| `logs/` | what happened + screenshots of problems |
| `state/` | memory + saved login (do not share) |

---
Built with [kenso-skills](https://github.com/cieepo/kenso-skills)
