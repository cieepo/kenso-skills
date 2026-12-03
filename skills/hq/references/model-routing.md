# Model per step

Usage is spent per token and stronger models cost more per token. Match the tier to the step.
Model names change; the tiers do not. Keep the tier in `_shared/hq/models.md`, update the examples.

## Build-time (Claude in chat / Claude Code)
| Step | Tier | Why |
|---|---|---|
| Read logs, status, STATUS.md, update docs, rename/move files, edit CSV, run commands | cheap | no judgment |
| `fix-bot` first pass (selector patch, popup dismiss) | cheap-standard | small, well-specified |
| Write/modify `engine.py`, config, tests, scripts | standard | the default workhorse |
| Design a new workflow, choose between approaches, money strategy, niche selection | strongest | one expensive decision saves many cheap runs |
| Hard debugging after 2 failed loops, security-sensitive changes, big refactors | strongest | escalate, do not start here |
| Weekly CEO review | standard | reads a few files |

Rules of thumb:
- **Start cheap, escalate on evidence** (two failed attempts), not on mood.
- **Strongest model plans, cheaper model executes**: have the strongest one write a numbered
  plan into STATUS.md "Next", then switch (`/model`) and execute it.
- Long chats cost more per message than fresh chats with a handover (see `handover.md`).

## Runtime AI (inside an engine, every run costs)
Default: **no AI at runtime**. Code does clicking, resizing, renaming, scheduling, templating.
Use AI only for judgment: write captions, pick the best item, rate an image, summarize.
- **Batch**: one call for 100 items, not 100 calls. Ask for strict JSON back.
- **Cheapest that keeps quality**: classification/short copy -> small model; long-form or
  nuanced writing -> standard. Test 5 samples at the cheap tier first; upgrade only if bad.
- **Cache**: store results in the queue/state; never ask twice for the same input.
- **Fallback chain** is in `kenso_kit.ai` (claude CLI / OpenAI / Gemini / local Ollama);
  a local model costs no usage at all for easy steps.
- Record each runtime-AI step in `models.md` (table "Runtime AI") and in the engine's
  AUTOMATION.md so nobody adds AI calls back "just to be safe".

## Quality gate
Cheaper is only a win if output quality holds. For any step moved to a cheaper tier: compare
5 outputs side by side with the previous tier; keep the cheaper one only if the user cannot
tell, otherwise revert and note it in `decisions.md`.
