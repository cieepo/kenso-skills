# How it works

## The problem

Claude Code can already click through websites, write captions and make images.
But when Claude does the same task 50 times, step by step, every step costs usage.
Your weekly limit is gone after a few batches, and the work stops.

## The kenso idea: build an engine, not a chat

```mermaid
flowchart LR
    A["You describe the task<br/>/kenso:automate"] --> B["Claude builds an engine<br/>(once, some usage)"]
    B --> C["Test on 1 item<br/>together with you"]
    C --> D["run.bat / schedule"]
    D --> E["Engine works every day<br/>0 Claude usage"]
    E -->|website changed?| F["/kenso:fix-bot<br/>(small usage)"]
    F --> D
```

An **engine** is a small folder on your computer with a Python program in it. It:

- reads your to-do list (`jobs.csv`, an Excel file, or a folder of files),
- does each job like a person would - in its own Chrome window or desktop app,
- remembers what is done, so it never does a job twice,
- waits politely between actions and keeps daily limits,
- pings your phone if it needs you (login, verification),
- writes a log and a screenshot when something goes wrong.

Claude is only needed to **build** it and, rarely, to **fix** it.

## What is inside an engine folder

| File | For you | What it does |
|---|---|---|
| `setup.bat` | double-click once | installs everything the engine needs |
| `login.bat` | double-click once | opens the engine's browser so you log in by hand |
| `run.bat` | double-click any time | does the work |
| `status.bat` | double-click | shows done / waiting / failed |
| `config.yaml` | open in Notepad | settings with notes (limits, hours, style) |
| `jobs.csv` / `inbox/` | fill it | your to-do list |
| `output/` | open it | results |
| `logs/` | when something fails | what happened + screenshots |
| `README.md` | read it | the manual for that engine |

All engines live in one place: `C:\Users\<you>\kenso-automations\` (Mac/Linux:
`~/kenso-automations/`), with `HQ.md` listing them all.

## Where AI is still used (and how it stays cheap)

Some steps need judgment - choosing the best product, writing 100 captions, rating an
image. Engines do those in **one batched call** (100 captions in one go), with the
cheapest model that keeps quality, and they remember the answers. Most engines use no
AI at all while running. See the `ai-in-scripts` skill.

## Why it acts "like a human" instead of using APIs

Most apps (TikTok, ChatGPT web, Instagram) either have no public API for what you
want, or need approvals and keys most people do not have. The engine instead uses
the same website you use, in a real browser window, at a human pace, logged in as you.
No keys, no developer accounts. If you already have an official API key, engines can
use it as an option.

## The 20 skills

See the table in the [README](../README.md#-all-20-skills).
