# Weekly CEO review

Purpose: once a week, decide where effort goes. Cheap by design: the numbers come from a
script, you only read ~5 small files and write one.

## Inputs (gather, do not explore)
```bash
python "<hq skill>/scripts/hq_report.py" --write --status-files
```
Then read: `_shared/hq/ideas.md`, `_shared/hq/usage-log.md`, last file in `_shared/hq/reviews/`,
and the STATUS.md of any engine flagged in the report. Nothing else.

## The five questions
1. **What ran?** Per engine: jobs done this week vs. last review, vs. what the user expected.
   Idle engines with a full queue = a scheduling or login problem.
2. **What failed?** Group failed jobs by cause (selector, login/CAPTCHA, data, network).
   Same cause twice = fix at the root: `fix-bot`, add a QA step, add a dismiss step.
3. **What to automate next?** Run `find-automations` on the week's manual work (what did the
   user or Claude do by hand more than twice?). Rank by usage/time saved per hour of build.
4. **What earns money?** Be honest and numeric. For each engine/project that is meant to earn:
   output volume, any real revenue/clicks/followers the user can report, cost (time, subscriptions,
   usage). Do not invent figures: ask the user for the three numbers they have, or write "unknown".
   Double down on what moved a number; pause what did not after 3-4 weeks of honest effort.
5. **What to stop or simplify?** Engines nobody uses, schedules that cost attention (alerts
   with no action), duplicate engines, scope creep.

## Output: `_shared/hq/reviews/YYYY-Www.md`
```markdown
# Review 2026-W49
**Ran:** engine-a 34 done (+8), engine-b 0 (login expired Tue)
**Failed:** 3 x publish button selector (engine-a) -> fixed by fix-bot 2026-12-02
**Earned / signal:** engine-a: +120 followers, 0 sales. engine-b: unknown (ask user)
**Usage:** ~high Mon (build), low rest. Saved ~25 manual runs.
**Decisions:** keep 2 posts/day cap (decisions.md row added)
**Next week (max 3):**
1. Re-login engine-b, schedule 09:00 (autopilot)
2. Build caption-batch step with cheap model (find-automations #1)
3. Review idea "X" after 2 weeks of data
**Stop:** nothing
```
Then: reorder `ideas.md` (top 3 = next week's list), add rows to `decisions.md`, update each
engine's STATUS.md "Next", add the usage row. Give the user the next-week list in 5 lines.

## Rules
- Max 3 priorities per week. A review that outputs 10 tasks is a failed review.
- Every priority names a skill that executes it (`automate`, `fix-bot`, `autopilot`, ...).
- Use a standard-tier model; the strongest only if the money strategy itself is in question.
- Scheduling the review: a Claude Desktop scheduled task (weekly, Monday morning) with the prompt
  "Run the hq weekly CEO review" is the one place where a scheduled Claude task fits: it is
  judgment work over a few files. Engines themselves are never scheduled this way (see `autopilot`).
