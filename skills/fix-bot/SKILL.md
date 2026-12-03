---
name: fix-bot
description: Repair a kenso engine (automation bot) that stopped working because a website or app changed - broken selector, button moved, new popup, layout change, "it worked yesterday", "the bot fails now", "my TikTok/Instagram/YouTube/ChatGPT poster stopped", "selector not found", "timeout", failed jobs with logs/fail_*.png. Use whenever an engine returns exit code 1/2 repeatedly, `status` shows failed jobs, or the user pastes an error from an engine. Diagnoses with the minimum tokens (reads AUTOMATION.md, the failure log, the screenshot, then only a few elements of the saved HTML) instead of re-exploring the site.
---

# fix-bot - repair an engine with minimum tokens

An engine is a script that runs at zero Claude usage. When the site changes it breaks,
and you are called back. Repairing must stay cheap: **never re-learn the whole site,
never dump the HTML into context**. The engine already saved everything needed in
`logs/fail_<job>_<time>.{txt,png,html}`, and `AUTOMATION.md` says how it works.

This skill covers browser-engine breakage (the common case). For problems that are
not a site change (login expired, CAPTCHA, bad config) see step 2.

## Procedure (follow the order, stop as soon as you know the cause)

### 1. Orient (one read)
- Engine folder = where the user is, or `~/kenso-automations/<name>`.
- Read `STATUS.md` if it exists (from `hq`), then `AUTOMATION.md`: Flow, Selectors table,
  Known issues, Changelog. If this exact problem is already in Known issues/Changelog, apply that fix.
- `python main.py status` - which jobs failed and the last errors.

### 2. Triage: is it really a selector problem?
Run the inspector (it does steps 3-5 for you):
```bash
python "<this skill folder>/scripts/inspect_failure.py" <engine-folder>
```
Read its output top to bottom:
- **HUMAN-NEEDED?** line or the screenshot shows login / CAPTCHA / verification / "unusual
  activity": not a selector bug. Tell the user to run `login.bat` (or solve it by hand);
  never edit selectors, never bypass. See `references/triage.md`.
- Error is `FileNotFoundError`, `ConfigError`, ffmpeg, network, disk: a local problem. Fix that.
- `TimeoutError: none of the selectors appeared ...` or `waiting for locator`: selector problem, continue.

### 3. Look at the screenshot (cheap, high value)
`Read` the `.png` named in the output. Answer three questions: right page? a new popup /
cookie banner / "new feature" dialog covering the target? did the button move, get renamed
or become an icon? A popup means *add a dismiss step*, not a new selector.

### 4. Inspect the HTML - only through the script
The inspector already ranks the interactive elements most similar to the failed selector and
prints ready-to-paste candidates (role+name > data-e2e/testid > aria-label > text > id).
Need more? narrow, never widen:
```bash
... inspect_failure.py <engine> --query "publish post" --max 20
... inspect_failure.py <engine> --region dialog --all --max 30   # only elements inside a dialog/form
... inspect_failure.py <engine> --selector 'text=Next'            # look for a different step
```
Do not `Read` the `.html` file. If a specific region is still unclear, grep it:
`grep -o '.\{200\}Publish.\{200\}' logs/fail_*.html | head -3`.

### 5. Decide the fix (`references/patch-playbook.md`)
- Prefer: `role=` + accessible name > `data-e2e`/`data-testid`/`aria-label` > text > stable CSS.
- Give **2-3 fallbacks** per step, put the new best first, **keep the old primary as a
  fallback** (the site may A/B test).
- Never use generated class names (`.css-1x2y3z`) or positional XPath.
- The element lives in an iframe / shadow DOM / appears late? Fix the wait/frame, not the selector.
- Text changed language or wording: match several variants in the fallbacks.

### 6. Patch and verify
1. Edit only the selector lines in `engine.py` (or the `SELECTORS` dict). One edit, whole block.
2. `python main.py run --dry-run --once` (walks the flow, stops before the final post/send).
   Open the new `logs/` screenshot to confirm the form is filled right.
3. Still failing at a *later* step? That is a new failure file: re-run the inspector, repeat from 2.
   Max 3 loops; after that stop, report what you learned, ask the user for a screenshot of
   the manual flow.
4. If the dry-run passes: ask before the real run (`python main.py run --once` publishes
   something for real). Then `python main.py retry-failed` and a normal `run`.

### 7. Record it (this is what makes the next repair cheaper)
- `AUTOMATION.md` > **Selectors** table: new primary, fallbacks, today's date.
- `AUTOMATION.md` > **Changelog**: `YYYY-MM-DD fix-bot: <step> selector changed (<old> -> <new>), reason`.
- **Known issues**: add the site quirk if it can recur (popup, A/B variant).
- If `hq` is in use, one line in the engine's `STATUS.md` and a row in `decisions.md`.

## Token discipline
- Do not browse the live site with browser tools to "have a look" - the saved artifacts are
  the evidence. Use a live browser only if the artifacts are missing or inconclusive, and then
  open the one page, not the whole flow.
- Do not rewrite the engine. Change the smallest set of lines.
- If the site changed so much that the flow differs (new steps, new login), say so and
  switch to `automate` / `browser-bot` site discovery for that part only.
- Cheap model is enough for this skill (see `hq` model-per-step table); use a stronger one
  only after two failed loops.

## References
- `references/triage.md` - failure types and the right response to each
- `references/patch-playbook.md` - selector patterns, popup dismissal, iframes, waits, examples
- `scripts/inspect_failure.py` - `--help` for options (`--list`, `--job`, `--region`, `--all`)
