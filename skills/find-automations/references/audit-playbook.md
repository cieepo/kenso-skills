# Audit playbook

## Classes (decide per step)

| Class | Meaning | Runtime AI | Examples |
|---|---|---|---|
| A | Pure code | none | click/type/upload in a site, rename, resize, crop, convert, cut video, place text on image, fill a form, copy rows between sheets, schedule, size/format checks, daily report from a log |
| B | Code + batched AI | one batched call, cheapest tier that holds quality | write 100 captions, choose the best 10 of 100 products, rate/caption images, classify emails, translate |
| C | Human / Claude | n/a | choose niche and offer, approve a post, reply to a real customer, design a new look, negotiate |
| X | Do not automate | n/a | breaks a site's terms; needs CAPTCHA/verification bypass; someone else's account; one-off job |

Heuristics:
- Same click path done more than ~5 times a week = A.
- "Look at it and decide" over many items = B (the AI sees all items in one call; the script acts on the answer).
- Real taste/risk/money decisions = C, but let a script prepare the options and a human press approve.
- A step Claude does with screenshots/computer-use over and over is almost always A in disguise: learn it once
  (`browser-bot` site discovery), then it is code.

## Where Claude usage actually goes (look here first)
1. Generating the same kind of output many times in chat (images, captions, scripts) - move to an engine, batch the AI.
2. Computer-use / browser tools clicking through a site - replace with a Playwright engine.
3. Re-reading the same files and re-explaining the project at the start of each chat - `hq` STATUS.md handover.
4. Mechanical file edits done token by token (rename 200 files, convert formats) - a 20-line script.
5. Long single chats (every message re-reads history) - split chats, hand over via files.
6. Using the strongest model for mechanical work - `hq` model-per-step table.

## Quality and speed guard (write one line per A/B step)
- **Quality**: what is the check? e.g. render 5 samples and compare with last week's manual output;
  dry-run screenshot of the filled form; automatic rules (resolution, duration, text overflow);
  `require_approval: true` before anything public or paid.
- **Speed**: batch instead of one by one; run several files at once; keep intentional human pace only
  where a platform needs it (posting). Compare minutes per item with the manual path.
- If either is worse: say so, design the fix, or keep the step manual/hybrid. Never claim "same quality" untested.

## Questions that surface hidden steps
- "What do you do right before and right after the part you described?" (naming, exporting, logging, notifying)
- "What do you check by eye each time?" (an automatic check candidate)
- "What do you copy from one place to another?" (a script, often 5 minutes to write)
- "What do you wait for?" (a wait/poll step; unattended runs fix this)
- "What breaks when you are away on holiday?" (needs a schedule: `autopilot`)

## Scoring
```
saving/week = runs_per_week x cost_per_run x automatable_share
cost_per_run  = minutes (human) and/or tokens-or-messages (Claude); use whichever hurts more
effort        = S (<1 h) | M (few hours) | L (several sessions)
priority      = saving/week / effort, then adjust:  -1 step for fragile sites or login walls,
                +1 step when the engine unlocks others (shared login, shared data)
```
Tie-break: the step that is repeated most often and is most boring. First engine should be M or smaller and
reach a visible result in one session; building trust matters more than the biggest saving.

## Claude Code project audit
Goal: find what Claude redoes in this folder every session.
1. Run `scripts/scan_project.py <folder>` (reads the folder + `~/.claude/projects/<folder>/*.jsonl`, local only).
2. Read the report, then only the files it names. Typical findings and the engine behind each:
   - CLAUDE.md says "every time you start, do X / run Y / check Z" -> a script (or a hook) does it;
     put the result in a file Claude reads instead of re-deriving.
   - Same shell command in many sessions (build, lint, deploy, sync, export) -> a `run` script / scheduled task.
   - Same request typed again ("make the weekly report", "resize these", "post these") -> an engine with a queue.
   - Batch families (`img_01.png`... 100 files) -> a file-batch engine.
   - Claude re-reads big docs each session -> `hq` STATUS.md + a short summary file.
   - Manual data entry or copy/paste between tools -> browser/desktop/data engine.
3. Check for existing automation first (package.json scripts, Makefile, CI, hooks) - extend, do not duplicate.
4. Ask the user to confirm each candidate and give frequency; then rank as usual.
Claude Code hooks (settings.json) can run a script automatically before/after tool calls; mention them only for
developer-style projects (formatting, tests), the audience of kenso mostly wants engines.

## Red flags (say them out loud)
- The automation needs the user's password in a script, a CAPTCHA solver, or another person's account: X.
- The platform forbids automation of that action in its terms: X (suggest the official tool or manual).
- Volume would look inhuman (hundreds of posts/day): cap it; frequency is not the goal.
- Output must be unique/creative each time and quality is judged by taste: C or B with human approval.
- The task runs less than once a month: not worth an engine unless it is very painful.
- Requires data that is not available without an API the user does not have: say what is missing.
