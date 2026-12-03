---
name: automate
description: Build a self-running Python "engine" for any repetitive task so the work runs forever at zero Claude usage instead of Claude doing it by hand. Use whenever the user wants to automate, script, batch, schedule or "do X every day" - posting/uploading to TikTok, Instagram, YouTube or any website, generating images or videos in ChatGPT/Gemini/other web tools, filling forms, scraping, renaming/converting files, editing media, data entry, or any task they repeat. Also use when the user says "make a script for this", "stop doing this manually", "save my usage/tokens", "automate my workflow", or describes a process step by step. Prefer this over doing the repetitive task yourself or driving the screen with computer-use.
---

# automate - build an engine, not a chat

You are building an **engine**: a small Python project on the user's PC that does a
repetitive job by itself, every time, without Claude. You spend tokens once to build
and test it; afterwards the user double-clicks `run.bat` (or it runs on a schedule)
and it costs **zero** usage. Your job is to make that engine reliable and so simple
that a non-programmer can run it forever.

Read `references/conventions.md` once per session before building. It is the contract
every kenso engine follows (layout, CLI, queue, state, logs, human-needed handling).

## Golden rules

1. **Never do the repetitive task by hand** (no clicking through the site 50 times with
   browser tools, no generating 100 items in chat). Build the engine, test it on 1 item,
   then let it run the rest.
2. **No API keys required.** Default route = act like a human: drive a real browser with
   Playwright (own persistent profile, the user logs in once by hand) or a desktop app.
   Use an official API only if the user already has one and prefers it.
3. **Deterministic code for everything that can be code.** AI at runtime only for real
   judgment, batched, cheapest model that keeps quality (see `ai-in-scripts` skill).
4. **Quality and speed must not drop** compared to doing it manually. If the engine
   would produce worse output, say so and design the fix (QA step, better prompt,
   template rendering with code).
5. **Use the shared kit, do not re-invent.** `kenso_kit` already has: crash-safe queue,
   retries, limits, human pace, login/CAPTCHA handling, notifications, cheap AI,
   ffmpeg/Pillow helpers. Read `kit/kenso_kit/<module>.py` docstrings only when needed.
6. **Never solve or bypass CAPTCHAs, never store passwords.** The kit pauses, pings the
   user, waits for them, continues.

## Workflow

### 1. Understand (max 5 questions, skip what you already know)
Use `references/interview.md`. You need: the exact steps they do today, input (where
the work comes from), output (what "done" looks like), volume and frequency, accounts
involved. If they can show it (a screenshot, a URL, an example file), ask for it.

### 2. Check for a ready-made skill
Before building from scratch, check whether a kenso skill already covers the job and
follow it instead (it has tested flows and selectors):
`chatgpt-images`, `ai-video-bot`, `tiktok-poster`, `instagram-poster`, `youtube-poster`,
`slide-maker`, `video-factory`, `caption-writer`, `trend-scout`, `data-harvester`,
`desktop-bot`, `browser-bot`. Multi-step money workflows: `money-recipes`.

### 3. Pick the route
`references/routes.md` has the decision table. Usually: web app -> Playwright engine;
native app -> `desktop-bot`; files/media -> pure Python + ffmpeg/Pillow; data from a
site -> `data-harvester`.

### 4. Present the plan in 5-8 lines
Engine name, what it reads, what it produces, steps, where AI is used (if anywhere),
how the user will run it, what it will cost in usage to build (rough). Get a yes.

### 5. Scaffold with one command (do not hand-write the boilerplate)
```bash
python "<this skill folder>/scripts/new_engine.py" <engine-name> --desc "<one line>" \
    [--browser] [--ffmpeg] [--queue csv|xlsx|inbox] [--req "pkg1,pkg2"]
```
It creates `~/kenso-automations/<engine-name>/` with main.py, run/setup/login/status
.bat+.sh, config.yaml, README.md, AUTOMATION.md, a private copy of kenso_kit, and
registers the engine in HQ.md. Then you edit **only**: `engine.py`, `config.yaml`
(engine section), the queue file, `README.md`, `AUTOMATION.md`.

### 6. Write engine.py
`process(job, ctx)` does ONE job. Patterns: `references/engine-patterns.md`
(browser flow, file batch, generate -> inspect -> assemble, QA + correction loop,
approval before publish, freshness checks). For browser flows learn the site ONCE:
see `browser-bot` skill (`references/site-discovery.md` there) - record selectors with
2-3 fallbacks each, write them into AUTOMATION.md.

### 7. Test like a pro (cheap and in this order)
1. `setup.bat` (or `.venv` + pip) -> `python main.py doctor`
2. Browser engines: `python main.py login` - the USER logs in by hand.
3. `python main.py run --dry-run --once` -> check `logs/` screenshot of the filled form.
4. `python main.py run --once` -> verify the real result with the user.
5. Fix, then `python main.py run --limit 3`. Only then hand over.
Run long commands in the background. Read logs, not the screen.

### 8. Hand over
- Fill `README.md` (user's language, no jargon) and `AUTOMATION.md` (for future Claude).
- Tell the user exactly: what to double-click, where to put work, where results appear.
- Offer `autopilot` (schedule it) and `hq` (track it). Update the HQ.md status to `ready`.

## Cost discipline while building
- Build in batches: write whole files, not line-by-line edits.
- Do not paste big HTML into context; inspect with targeted selectors / screenshots of
  one region (see `browser-bot`).
- One working end-to-end item beats a perfect untested engine.

## References
- `references/conventions.md` - the engine contract (read first)
- `references/interview.md` - questions that get the full picture fast
- `references/routes.md` - which technology for which task
- `references/engine-patterns.md` - copy-paste patterns for engine.py
- `scripts/new_engine.py` - scaffolder; `kit/kenso_kit/` - the shared kit; `templates/project/` - template
