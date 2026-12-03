---
name: find-automations
description: Audit a workflow, a described work day, a Claude Code project or the current repo and list every step that can become a script (a kenso "engine") so Claude stops spending usage on it, ranked by usage and time saved, without lowering output quality or speed. Use when the user asks "which steps of my workflow can be done by Python scripts", "what can I automate", "how do I save usage / tokens", "what repetitive work do I do", "audit my project", "where does Claude waste usage", "what should I automate first", "find what a script could do for me", describes their day or process step by step, or has a Claude Code project where Claude repeats the same tasks every session.
---

# find-automations - find what a script can do instead of Claude

Goal: turn "I do this every day" into a ranked list of steps that a Python **engine** can run
at zero Claude usage (see `automate`), and say honestly which steps must stay with a human or
with Claude. The standing condition for every recommendation: **output quality and speed must
not drop** compared with doing it today. A script that is cheaper but worse, or slower, is not
a win; flag it, fix it (QA step, better template) or leave that step manual.

The classic prompt this skill answers:
> Which steps of my workflow can be done by Python scripts so you don't spend usage,
> without lowering quality or speed?

## Workflow

### 1. Choose the source of truth
- **User describes it** (a day, a process, a list): go to step 3.
- **A project folder / the current repo / "my Claude Code project"**: run the scanner first.
  It is local, read-only, uses no AI, and also reads past Claude Code sessions of that folder to
  find commands and requests that keep coming back:
  ```bash
  python "<this skill folder>/scripts/scan_project.py" "<folder>"      # add --no-history to skip sessions
  ```
  Then read only what the report points at (a CLAUDE.md, one SKILL.md, one script), never the
  whole repo. Method for project audits: `references/audit-playbook.md` section "Claude Code project".
- **Existing engines** (`~/kenso-automations`): run `hq` status first; the audit may be "what is
  still manual around my engines?".

### 2. Ask at most 5 questions (skip what you know)
1. What do you do, in order, on a normal day/week? (rough list is fine)
2. Which of these repeat? How often, how long each, how many items?
3. What are the inputs and where does the result go (site, app, folder, sheet)?
4. Which steps need your taste or a decision (picking, approving, replying)?
5. Which accounts/sites/apps are involved, and do you have a login in a normal browser?

### 3. Break the workflow into atomic steps
One action per line (open site, paste prompt, wait, download, rename, resize, upload, fill title,
click publish, log to sheet). Note for each: frequency, minutes per run, items per run, and what
Claude does there today (reads, writes, clicks via computer-use, calls tools). Claude usage is
burned most by: repeated generation, long chats, screenshots/computer-use clicking, re-reading
the same files each session, and mechanical edits done token by token.

### 4. Classify every step (`references/audit-playbook.md`, section "Classes")
- **A. Pure code**: clicking, typing, uploading, renaming, resizing, cutting video, filling forms,
  copying data, scheduling, checks, reports. Zero AI at runtime.
- **B. Code + batched AI**: the step needs judgment on text/images (pick, write 100 captions, rate).
  One batched call at the cheapest tier that holds quality (`ai-in-scripts`, `hq` model table).
- **C. Human or Claude only**: strategy, taste, approvals, one-off creative, anything risky or
  where the platform forbids automation. Keep it, but shrink it (a script prepares, a human approves).
- **X. Do not automate**: breaks a site's terms, needs bypassing CAPTCHA/verification, uses
  other people's accounts, runs once. Say so plainly.

### 5. Apply the quality and speed guard to each A/B step
Write one line: *how do we know the engine is as good as today?* (QA check, side-by-side of 5 outputs,
dry-run screenshot, approval before publish) and *is it as fast or faster?* (batch, parallel files,
pace limits are intentional for human-like posting). If the honest answer is "worse", the step stays
manual or becomes hybrid. Never promise equal quality without a check.

### 6. Rank
Score each candidate: **saving = runs per week x (minutes or Claude usage per run) x share
automatable**, divided by **effort** (S = under 1 h of building, M = a few hours, L = multi-session).
Highest saving per effort first; reliability risks (login walls, fragile sites) lower the rank.
Use numbers the user gave; mark anything else as an estimate ("~"). Do not invent precision.

### 7. Output: a short table, then one recommendation
```
| # | Step | Today's cost | Engine idea | Built by | Effort |
|---|------|--------------|-------------|----------|--------|
| 1 | Generate + download 40 product images in ChatGPT | ~90 min/week, ~60k tokens | chatgpt-images engine: reads prompts.csv, saves to output/ | chatgpt-images | M |
| 2 | Post 3 TikToks/day | ~45 min/week | tiktok-poster engine, inbox/ folder, daily cap | tiktok-poster | M |
| 3 | Rename + resize screenshots | ~10 min/day | file batch engine, Pillow | automate | S |
```
Rules for the table: max 8 rows (merge small ones), columns exactly as above, "Built by" = a
kenso skill (`references/step-catalog.md` maps steps to skills; use `automate` when none fits),
one-line cost with units and "~" for estimates. Below it: the A/B/C/X split in two lines, what
stays manual and why, and the quality/speed note for the top 3.

Then **offer to build #1 with `automate`** (name the engine, its input, output, steps and how it
will run), and wait for a yes. When the user agrees, start the `automate` workflow with that brief;
do not start building before. If several rows share a platform login (e.g. 3 TikTok steps), propose
one engine with several commands rather than three.

### 8. Record it
Append the ranked rows to `~/kenso-automations/_shared/hq/ideas.md` (see `hq`) so the next
chat/weekly review does not redo the audit, and note the chosen #1 in HQ.md once built.

## Style
- Plain language; the user may not code. No jargon like "selectors" or "idempotent" in the table.
- Be concrete about savings, honest about uncertainty, short about everything else.
- Do not start any engine, do not touch the user's files, do not run their scripts during an audit.

## References
- `references/audit-playbook.md` - classes, questions, scoring, Claude Code project audit, red flags
- `references/step-catalog.md` - common steps -> engine idea -> which kenso skill builds it
- `scripts/scan_project.py` - local scanner for folders and Claude Code session history (`--help`)
