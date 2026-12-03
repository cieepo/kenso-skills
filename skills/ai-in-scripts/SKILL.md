---
name: ai-in-scripts
description: Decide where an engine really needs AI judgment and wire it in the cheapest reliable way - pure code first, rules/templates second, batched cheap AI last (claude CLI with haiku on the user's plan, optional OpenAI/Gemini keys, free local Ollama, or driving ChatGPT/Gemini web through a browser engine). Use when an engine must choose, write, rate, classify or check images ("pick the best products", "write 100 captions", "check the generated images", "sort these into categories"), when the user asks "which model should my script use", "make it cheaper", "do I need an API key", or worries about AI cost/usage in automations.
---

# ai-in-scripts - judgment at runtime, at the lowest cost

Engines run forever at zero Claude usage; AI inside them is the one place that can
still cost money or plan usage. Use it only for real judgment, batch it, cache it, cap
it, and pick the cheapest model that keeps quality. `templates/ai_steps.py` implements
all of that on top of `kenso_kit.ai`.

## 1. Does this step need AI at all? (decide per step, cheapest row that works)

| Level | Use when | Examples | Cost |
|---|---|---|---|
| 0. Pure code | The rule can be written down | resize/crop, file size/ratio checks, dedupe, price > X, date filters, regex extraction, sort by numbers, text on images at fixed positions | free, exact |
| 1. Templates / rules / lists | Output varies only by fields | caption = `"{name} - {benefit} {hashtags}"`, rotating hook lists, keyword -> category tables, lookup CSVs the user edits | free, predictable |
| 2. Batched cheap AI | Taste, language, open-ended judgment | pick the 3 best of 50 products, write 100 unique captions, classify messy titles, rate a generated image | cents / a few plan tokens per batch |
| 3. Bigger model, still batched | Level 2 output is measurably not good enough | long-form scripts, nuanced brand voice | only after a test shows the gap |

Always do Level 0 filters BEFORE Level 2: send 20 pre-filtered candidates, not 2000 rows.
If the user is happy with Level 1 output, stop there.

## 2. Providers (`kenso_kit.ai`, `provider: auto` tries them in this order)

| Provider | Needs | Cost | Notes |
|---|---|---|---|
| `claude` | Claude Code installed (`claude` CLI) | tiny share of the user's plan per call | `claude -p --model haiku` run from an empty temp dir (no project files loaded). Default. ~5-15 s per call |
| `openai` | `OPENAI_API_KEY` in `.env` | pay per token (gpt-4o-mini: very cheap) | optional; never required |
| `gemini` | `GEMINI_API_KEY` in `.env` | free tier exists | optional |
| `ollama` | Ollama running locally (`OLLAMA_MODEL`) | free, private | quality below haiku for writing; fine for classify; needs a decent PC |
| Web UI via browser | ChatGPT / Gemini account, no API | covered by the user's subscription | slow (30-90 s), use for images or when no other provider exists; see below |

Keys go in `.env` only. `python -c "from kenso_kit import ai; print(ai.available())"`
inside the engine shows what is usable.

**No API at all, but a ChatGPT/Gemini subscription?** Drive the web UI with a browser
engine (`browser-bot`): open a new chat, paste ONE prompt containing the whole batch
(ask for a JSON block), wait until generation finishes (stop button gone), read the last
answer's code block, `ai.extract_json()` it. For images, follow the `chatgpt-images`
skill - it has the tested flow (prompt, wait, download, limits). Respect plan limits;
stop on "limit reached" (add it to `browser.extra_blockers`).

## 3. Wiring it into an engine

1. Copy `templates/ai_steps.py` into the engine folder (next to engine.py).
2. Add to config.yaml:
   ```yaml
   ai:
     provider: auto           # auto | claude | openai | gemini | ollama
     model: ""                # "" = provider default (claude: haiku)
     max_calls_per_run: 30    # budget cap: the run stops AI work past this
     chunk: 40                # items per call
     steps:                   # optional per-step override
       write_captions: {provider: claude, model: haiku}
   ```
3. In engine.py:
   ```python
   from ai_steps import AISteps, BudgetExceeded
   def setup(ctx):
       ctx.ai = AISteps.from_ctx(ctx)
       rows = load_candidates(ctx)                         # Level 0 filtering first
       ctx.captions = dict(zip([r["id"] for r in rows],
                               ctx.ai.write_captions(rows, style=ctx.cfg.get_path("captions.style", ""),
                                                     max_chars=150, lang="en")))
   def process(job, ctx):
       caption = ctx.captions.get(job.id) or template_caption(job)    # fallback = Level 1
   ```
   Batch in `setup()` (one call for the whole queue) rather than per job in `process()`.
4. Add `REQUIRES` nothing extra (requests is already there); vision with OpenAI/Gemini
   uses requests, claude uses the CLI.

Functions in `ai_steps.py` (all batched, cached, budgeted, validated):
- `classify(items, labels, instruction="")` -> one label per item, always from `labels`.
- `pick_best(items, criteria, k=3)` -> `[{"index", "item", "reason"}]` best first.
- `write_captions(items, style=, max_chars=, lang=, examples=)` -> list of str; length
  enforced with code, never trusted to the model.
- `rate_image(path, rubric, pass_score=7)` -> `{"score", "ok", "problems"}` (vision).
- `ask_image(prompt, path)` -> raw vision answer, any provider.
- Lower level: `kenso_kit.ai.ask`, `ask_json`, `map_batch(items, instruction)`.

## 4. Rules that keep it cheap and reliable

- **Batch**: one call per 20-50 items (`chunk`). 100 captions = 3 calls, not 100.
- **Cache in state**: answers are stored in `state/ai_cache.json` by a hash of
  step + instruction + item. Re-runs, retries and crashes never pay twice. Changing the
  style/instruction naturally misses the cache. Delete the file to force fresh answers.
- **Budget cap**: `max_calls_per_run`; past it `BudgetExceeded` is raised, the job
  fails cleanly and continues next run. Set it to ~2x the expected calls.
- **Structured output**: ask for JSON only, validate with code (count, allowed labels,
  number ranges), retry once, then fail the job - never post unvalidated AI output.
- **Deterministic checks before vision**: `kenso_kit.media.check_image` (size, ratio,
  file exists) first; `rate_image` only for what code cannot judge (text legible, product
  visible, no watermark). Cap regenerations at 2 per item, then mark for a human.
- **Short prompts**: instruction + numbered items + exact output shape. No essays, no
  examples beyond 3-5. Put fixed parts (brand voice, banned words) in config.yaml.
- **Fallback path**: if every provider is down, use the Level 1 template instead of
  failing a publishing run - say so in the log.
- **Human approval** for public output until the user trusts it (`require_approval`).

## 5. Model per step

| Step | Default | Upgrade only if | Never |
|---|---|---|---|
| Classify / tag / route / extract fields | haiku, gpt-4o-mini, gemini flash, local llama3.1 | labels are subtle -> better instruction first | per-item calls |
| Pick best of N (N <= 60) | haiku | picks look random in a blind check -> sonnet for that step only | sending N > 200 rows |
| Short captions, hooks, titles (< 300 chars) | haiku | brand voice off after better examples -> sonnet | trusting it on character counts |
| Long scripts / articles | sonnet (batched, few calls) | - | opus in a daily loop |
| Image QA (vision) | haiku via claude CLI, gpt-4o-mini, gemini flash | misses obvious defects -> stricter rubric, then bigger model | rating what code can measure |
| Translation | haiku / flash | legal or medical text -> human review | - |
| Image / video generation | the user's ChatGPT/Gemini/other web tool via browser engine (`chatgpt-images`, `ai-video-bot`) | - | API keys the user does not have |

Set per-step models in `ai.steps` - one expensive step does not make the whole
engine expensive.

## 6. Test before handing over

1. `python -c "from kenso_kit import ai; print(ai.available())"` in the engine.
2. Run the AI step on 3-5 real items; show the user the output; tune the instruction.
3. Run twice: the second run must make 0 AI calls (cache) - check the log lines
   `ai call n/max`.
4. Note in AUTOMATION.md: which steps use AI, provider/model, prompt location, budget.

## Files
- `templates/ai_steps.py` - AISteps (classify, pick_best, write_captions, rate_image),
  AICache, BudgetExceeded, ask_image (claude / openai / gemini / ollama vision)
