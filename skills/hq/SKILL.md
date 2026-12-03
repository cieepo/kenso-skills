---
name: hq
description: Headquarters for all the user's automation engines and projects - keeps the HQ.md registry, per-engine STATUS.md handover notes, a decisions log, a model-per-step table and a usage log, runs a weekly "CEO review", and prints a no-AI status report (what ran, what failed, what needs the user). Use when the user says "what's the status of my bots", "where did we stop", "continue the project", "new chat, pick up where we left off", "which engines do I have", "weekly review", "what should I automate next", "what earns money", "track my usage", "which model should I use for this", or when starting a new chat about an existing engine. Also use after automate finishes an engine, to register and hand over it.
---

# hq - headquarters for engines and projects

HQ is **files, not memory**. A new chat must be able to continue any engine by reading
two small files, never by re-exploring the project (which burns usage and redoes work).
Everything lives in `~/kenso-automations/` (Windows: `%USERPROFILE%\kenso-automations`):

```
HQ.md                          registry: one row per engine/project (format owned by new_engine.py)
_shared/hq/decisions.md        decisions nobody should re-litigate
_shared/hq/models.md           which model / runtime AI for which kind of step
_shared/hq/usage-log.md        where Claude usage went, what engines replaced
_shared/hq/ideas.md            ranked candidate automations + money ideas
_shared/hq/reviews/YYYY-Www.md weekly CEO reviews
<engine>/STATUS.md             handover note for that engine (next to AUTOMATION.md)
```
Templates are in `templates/`. Create everything missing with one command:
```bash
python "<this skill folder>/scripts/hq_report.py" --init
```

## The five rules

1. **Read before you work.** At the start of any chat about an existing engine/project:
   `HQ.md` -> that engine's `STATUS.md` -> `AUTOMATION.md`. Do not list or read the rest of the folder
   until those say you must.
2. **Anti-repetition.** Anything under STATUS.md "Done (do not redo)" or in `decisions.md` is settled.
   Do not rebuild, re-research or re-decide it. If the user asks for something already done, say
   where it is (file + date) and ask what is different. Re-open a decision only when its
   "Revisit if" condition is true or the user explicitly overrules it.
3. **Write before you leave.** Before ending a work session, update `STATUS.md` (Done / Next /
   Blocked / Gotchas) and add a row to `decisions.md` for every real decision. Two minutes now saves
   a re-exploration later. Keep STATUS.md under ~40 lines: replace, do not append forever.
4. **Pick the cheapest model that is good enough** per step (`_shared/hq/models.md`, see
   `references/model-routing.md`). Mechanical = cheap; design/money strategy = strongest.
5. **Measure with files, not with AI.** Status comes from `scripts/hq_report.py` (reads
   `state.json` and logs, zero usage). Claude only interprets it.

## Workflows

### A. Register a new engine / project
`new_engine.py` already adds the row (`status: building`). You maintain it:
- Update the row's **How it runs** (`manual (run.bat)` / `scheduled daily 09:00`) and **Status**
  (`building` -> `testing` -> `ready` -> `running` / `paused` / `broken`). Edit only that line; keep
  the 5-column format `| Engine | What it does | How it runs | Status | Folder |`.
- Non-engine project (a content plan, a channel, a store): add a row, How it runs = `project (chat)`,
  Folder = its path, and give it a `STATUS.md` there.
- Create `<engine>/STATUS.md` from the template (`hq_report.py --init` does it).

### B. Status report ("how are my bots doing?")
```bash
python "<this skill folder>/scripts/hq_report.py"                  # print
python "<this skill folder>/scripts/hq_report.py" --write --status-files   # refresh HQ.md + STATUS.md auto blocks
```
Shows per engine: done today / 7 days, waiting, failed, last run, human-needed. Exit code 1 =
something needs the user. Then act: failed jobs -> `fix-bot`; human needed -> tell the user to run
`login.bat`; nothing scheduled -> `autopilot`; stale -> ask why.

### C. Handover to a new chat
Ask the finishing chat (or do it yourself) to leave STATUS.md in this shape and say:
"New chat: read `~/kenso-automations/HQ.md`, then `<engine>/STATUS.md`." See
`references/handover.md` for the exact checklist and a ready prompt.

### D. Weekly CEO review (15 minutes, mostly scripted)
Run once a week (or when the user asks "what next?"). Procedure in `references/ceo-review.md`:
1. `hq_report.py --write --status-files` -> what ran, what failed.
2. Read `ideas.md`, `usage-log.md`, last review. 3. Answer five questions: what ran, what failed
and why, what to automate next (use `find-automations`), what earns money, what to stop.
4. Write `reviews/YYYY-Www.md` (template in the reference) and update `ideas.md` ranking and
`decisions.md`. A Claude Desktop scheduled task can trigger it weekly (judgment work), see `autopilot`.

### E. Usage log and model table
- Append a row to `usage-log.md` after any substantial session: task, rough usage (low/med/high),
  and "runs it replaced per week" so savings are visible. Never invent numbers; say "unknown".
- When the user asks "which model for this?" answer from `models.md`; if the step type is missing,
  classify it with `references/model-routing.md` and add a row.

## What not to do
- Do not store passwords, tokens or cookies in any HQ file. Secrets stay in `.env`.
- Do not rewrite the registry table layout or other skills' files. Registry cell edits only.
- Do not paste logs into STATUS.md: summarize and point to the file.
- Do not let STATUS.md grow into a diary; it is a snapshot.

## References
- `references/handover.md` - STATUS.md rules and the new-chat prompt
- `references/ceo-review.md` - the weekly review procedure and template
- `references/model-routing.md` - which model for which step, runtime AI rules
- `templates/` - STATUS.md, decisions.md, models.md, usage-log.md, ideas.md
- `scripts/hq_report.py` - no-AI status report (`--help`)
