# kenso engine conventions (the contract)

Every engine any kenso skill builds follows this contract. One shape for every
engine means the user learns it once, `autopilot` can schedule any engine,
`fix-bot` can repair any engine, and `hq` can track any engine. Do not invent
new layouts.

**Paths in skills.** `<this skill folder>` = the base directory shown when a skill loads.
`<skills>` = its parent folder (all kenso skills are siblings there, whether installed as
the `kenso` plugin or copied into `~/.claude/skills`). Example:
`python "<skills>/automate/scripts/new_engine.py" ...`. On Windows use `py -3` if `python`
is not found.

## 1. The engine principle

- **Claude builds, scripts run.** Claude spends tokens once to build and test an
  engine. After that the engine does the work forever at **zero** Claude usage.
- **Deterministic code everywhere it can be.** Clicking, typing, uploading,
  renaming, resizing, cutting video, placing text on images, filling forms,
  scheduling, checking sizes: all plain code.
- **AI only for judgment** (pick the best product, write 100 captions, rate an
  image). Even then: batch it (one call for 100 items, not 100 calls) and use the
  cheapest option that keeps quality (see `ai-in-scripts`).
- **No API keys required by default.** The engine acts like a human at the
  keyboard: it drives a real browser (Playwright) or a desktop app. An official
  API is only an *option* when the user already has one.
- **Never computer-use at runtime.** The engine never asks Claude to look at the
  screen. Claude only comes back when something breaks (`fix-bot`).

## 2. Workspace

```
~/kenso-automations/              (Windows: %USERPROFILE%\kenso-automations)
  HQ.md                           registry of all engines (owned by the hq skill)
  _shared/
    notify.env                    optional shared notification settings
  <engine-name>/                  one folder per engine, kebab-case name
```

## 3. Engine folder layout

```
<engine-name>/
  START-HERE.txt      3-line plain-language "double-click X to do Y"
  setup.bat|.sh       one-time install: venv + requirements + browser
  run.bat|.sh         double-click = process the queue
  login.bat|.sh       (browser engines) opens the browser to log in once by hand
  status.bat|.sh      prints what is done / pending / failed
  main.py             CLI entry point (see section 5)
  engine.py           the engine-specific logic: process(job, ctx)
  config.yaml         every knob, commented, human-editable
  .env.example        names of optional secrets; real values go in .env
  requirements.txt    pinned-enough deps
  jobs.csv | jobs.xlsx | inbox/     the input queue (pick ONE, see section 6)
  output/             results the user cares about
  logs/               run logs + failure artifacts (png + html + txt)
  state/              state.json, browser-profile/, counters (never edit by hand)
  kenso_kit/          copy of the shared kit (engine never depends on the repo)
  README.md           for the human, in the user's language, no jargon
  AUTOMATION.md       for Claude: how it works, selectors, known issues, changelog
```

Rules:
- The engine folder is self-contained and portable. Copy it to another PC, run
  `setup.bat`, it works.
- Paths inside code are relative to the engine folder (`Path(__file__).parent`).
- Never write outside the engine folder except `~/kenso-automations/HQ.md`
  (through the hq skill) and user-chosen output folders from config.

## 4. Double-click scripts (Windows first, mac/Linux twins)

Copy from `<skills>/automate/templates/project/`. They:
- `cd` to their own folder, so they work from anywhere and from Task Scheduler.
- Call `setup.bat` automatically if `.venv` is missing.
- `run.bat` with **no arguments** (double-click) runs and then `pause`s so the
  window stays open. With arguments (scheduler) it does not pause.
- Exit code: 0 = ok, 1 = some jobs failed, 2 = human needed (login / CAPTCHA /
  verification), 3 = config error. `autopilot` relies on these codes.

## 5. CLI contract (main.py)

```
python main.py run [--limit N] [--once] [--dry-run] [--only ID] [--headless]
python main.py login          # browser engines: open persistent profile, wait for user
python main.py status         # counts + last errors
python main.py retry-failed   # move failed jobs back to pending
python main.py doctor         # check deps, config, profile, disk, ffmpeg
```
`run` is the default when no command is given. `--dry-run` must never post,
send, buy, or delete anything; it walks the flow and stops before the final
action (screenshot of the filled form is saved to `logs/`).

## 6. The queue (input)

Choose the simplest that fits the user:
- `jobs.csv` - default. One row per job. First column `id`. Opens in Excel.
- `jobs.xlsx` - when the user lives in Excel (needs `openpyxl`).
- `inbox/` - when each job is a file or a folder (videos to post, images to
  edit). Job id = file/folder name. Optional sidecar files next to a media file:
  `<name>.txt` (caption), `<name>.json` (any fields).

`kenso_kit.jobs.JobQueue` reads all three. **Never** mark progress by editing the
user's CSV; progress lives in `state/state.json` so the input stays clean and
re-runs are idempotent (a done job is never done twice).

Job ids: stable and meaningful. Output file naming:
`<id>_<lang>_<part>_<WxH>.<ext>` e.g. `P1042_en_slide_01_1080x1920.png`.

## 7. Batch behaviour

- Process pending jobs in order; save state after **every** job (crash-safe).
- On failure: log, save artifacts, continue with the next job.
- After the batch: retry failed jobs once more (transient errors like a locked
  browser profile or slow network usually pass the second time).
- Respect `limits.per_run`, `limits.per_day`, and `schedule.active_hours`.
- Human-like pace between actions and between jobs (`kenso_kit.pace`).
- Data freshness: if a job depends on fetched data (prices, trends), store the
  fetch time and refuse to publish stale data (`max_data_age_hours`).

## 7b. engine.py hooks and signals

| In engine.py | When / effect |
|---|---|
| `prepare(ctx)` | every `run`, before the queue is read (even if empty): rebuild a generated queue, refresh data, check-only passes |
| `setup(ctx)` | once before the batch, browser already open + logged in |
| `process(job, ctx)` | one job; return a dict worth remembering (URL, file, ids) |
| `teardown(ctx)` | once after the batch, also after errors |
| `doctor(cfg)` | yield `(ok, text, fix)` lines for `main.py doctor` |
| `raise SkipJob("why")` | skip, not a failure |
| `raise GiveUp("why")` | failed for good, no retries (refused prompt, broken input) |
| `raise StopRun("why")` | stop the batch quietly, job stays pending (site quota, minimum gap) - exit 0 |
| `raise HumanNeeded("why")` | stop, job stays pending, user is pinged - exit 2 |
| any other exception | failed + artifacts saved, retried once after the batch and on later runs up to `max_attempts` |

## 8. Human-needed events (login, CAPTCHA, verification, 2FA)

The engine never types passwords and never solves or bypasses CAPTCHAs.
When it detects one (`kenso_kit.browser.Browser.check_blockers`):
1. Save a screenshot, send a notification ("needs you: <reason>"), keep the
   browser window open.
2. Wait up to `human.wait_minutes` for the page to become normal again
   (the user solves it by hand), then continue exactly where it stopped.
3. If nobody comes, mark the job `pending` again, stop the run with exit code 2.

Logins happen once, by hand, in the engine's own persistent browser profile
(`login.bat`). `login.bat` opens the user's NORMAL browser (not controlled by a script,
`browser.login_mode: plain`) on that profile, because sites like Google refuse sign-in in
script-controlled windows. The user logs in, closes the window, and the engine reuses the
session (weeks). Engines also decline optional cookies on banners automatically.

## 9. config.yaml shape

```yaml
engine:
  name: tiktok-poster
  version: 1
queue:
  source: jobs.csv            # jobs.csv | jobs.xlsx | inbox/
  id_field: id
  max_attempts: 3
limits:
  per_run: 20
  per_day: 30
schedule:
  active_hours: "08:00-23:00" # engine idles outside this window
pace:
  action_delay: [0.6, 1.8]    # seconds between clicks/typing bursts
  job_delay: [20, 60]         # seconds between jobs
browser:
  profile: state/browser-profile
  channel: chrome             # chrome = the user's installed Chrome, "" = bundled chromium
  headless: false
human:
  wait_minutes: 20
notify:
  on: [human_needed, run_failed, run_summary]
dry_run: false
# ... engine-specific sections below
```

Secrets (bot tokens, optional API keys) go in `.env`, never in config.yaml.

## 10. Logs and artifacts

- `logs/run_YYYY-MM-DD.log` - human-readable, one line per step.
- On any failure: `logs/fail_<job>_<time>.png` + `.html` + `.txt` (traceback).
  `fix-bot` reads exactly these three files plus AUTOMATION.md, so keep them.

## 11. AUTOMATION.md (Claude's memory of the engine)

Fixed sections: `Purpose`, `Flow` (numbered steps), `Selectors` (table: step,
primary selector, fallbacks, last verified date), `Data` (inputs/outputs),
`Known issues`, `Changelog`. Keep it short and current. A future Claude reads
this file instead of re-exploring the site: that is how repairs stay cheap.

## 12. README.md (the human's manual)

Written in the user's language, zero jargon, max one screen:
what it does, first-time setup (double-click `setup.bat`, then `login.bat`),
daily use (fill `jobs.csv`, double-click `run.bat`), where results go, what to
do when it pings you, how to change settings. Footer:
`Built with kenso-skills - https://github.com/cieepo/kenso-skills`.

## 13. Selectors (browser engines)

Order of preference: `role=` with accessible name > `[data-e2e]` /
`[data-testid]` / `aria-label` > visible text > stable CSS > XPath (last).
Always give 2-3 fallbacks per step (`browser.click(["...", "...", "..."])`).
Avoid generated class names (`.css-1x2y3z`). Record every selector in
AUTOMATION.md.

**Sites are translated.** Users run websites in their own language (Polish, German...),
so `role=button[name="Send"]` or `text=Post` fail for them. Prefer language-independent
hooks first (`data-testid`, `data-e2e`, `name=`, `id`, `type="submit"`, structure like
`form textarea`), and when a text/label selector is unavoidable add the user's language as
a fallback (`button[aria-label*="Send" i]`, `button[aria-label*="Wyślij" i]`). Same for
message regexes (limits, refusals, success toasts). Alternative: switch the site's language
to English once in the engine's own browser profile and note it in AUTOMATION.md.

## 14. Safety rails built into every engine

- Own accounts only, one browser profile per account.
- `--dry-run` and optional `require_approval: true` (Telegram YES/NO before the
  final action) for anything public or paid.
- Daily caps and human pace on by default.
- Stop and notify on CAPTCHA / verification / unusual-activity warnings.

## 15. Registering

Every new engine gets one line in `~/kenso-automations/HQ.md` (see the hq
skill): name, what it does, how it runs (manual / scheduled), status.
