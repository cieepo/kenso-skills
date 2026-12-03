---
name: caption-writer
description: Write titles, captions, hashtags and descriptions for hundreds of posts at near-zero usage - free spintax templates with no AI, or one batched AI call per 40 items - with per-platform limits (TikTok, Instagram, YouTube Shorts, Facebook, X), multiple languages, banned-word/claim filtering, a CTA library, CSV output for poster engines and .txt sidecars for inbox folders. Use when the user needs captions, hashtags, titles or descriptions in bulk, "write captions for all my videos", multi-language posts, or wants to stop asking Claude for captions one by one.
---

# caption-writer - captions in bulk, not one by one

Never write 50 captions in chat. Build this engine (or run `scripts/captions.py` once):
it reads a CSV of items and writes every caption for every platform and language in one
pass. `template` mode costs nothing (spintax + the item's columns, stable per id);
`ai` mode makes ONE AI call per 40 items via `kenso_kit.ai` and falls back to templates
if no AI is available. Code then enforces limits, hashtag rules, banned words and CTAs.

## Workflow

### 1. Understand
- Platforms and languages; where the captions go (poster engine csv column, inbox
  sidecars, or the user copies them).
- Item data the user has (product, benefit, price, niche, own hashtags). Better columns
  = better captions in both modes.
- Template or AI? Template for big volumes of similar items and zero cost; AI when
  items differ a lot or quality matters more than 0 usage (still ~1 call / 40 items).
- Risky niche (beauty, health, money)? Extend `banned_words.txt` with the user.

### 2. Scaffold
```bash
python "<skills>/automate/scripts/new_engine.py" <name> --desc "Writes captions for my posts" \
    --skill caption-writer --add caption-writer/scripts/captions.py \
    --set pace.job_delay=[0,0] --set schedule.active_hours=always
```
This copies `engine.py`, `caption_templates.json`, `banned_words.txt`, `jobs.csv`,
`captions.py` and appends the config section. Replace `jobs.csv` rows with the user's items.

### 3. Make the templates the user's own
Edit `caption_templates.json` with 3-6 caption patterns in the user's voice per
language (spintax `{a|b}` multiplies variety, `{column}` inserts item data), their CTA
lines and 5-10 niche hashtags. See `references/writing.md` for hooks and hashtag mix.

### 4. Test
1. `python main.py doctor`
2. `python main.py run --dry-run --limit 5` -> captions printed in the log; read them.
3. `python main.py run` -> `output/captions.csv` (+ sidecars). Show 5 to the user.
`problems` column flags cut captions, hooks too long to show before "more", and removed
banned words - fix templates/data, do not ignore them.

### 5. Hand over
README: add rows, double-click run, where captions land. Chain it: poster engines read
`output/captions.csv` (`id` + `platform` + `lang`) or the sidecar `.txt` next to each
video (set `captions.sidecar_dir` to the poster's `inbox/`).

## Standalone (no engine)
```bash
python scripts/captions.py items.csv --out captions.csv --platforms tiktok,youtube --langs en,pl
python scripts/captions.py items.csv --out c.csv --mode ai --tone "funny" --sidecar-dir ../poster/inbox
python scripts/captions.py --check "Guaranteed results! link in bio" --platform tiktok
```
Library: `captions.generate(rows, platforms=[...], mode=...)`, `captions.write_csv`,
`captions.write_sidecars`, `captions.spin`, `captions.apply_banned`.

## Rules
- Batch always: one `generate()` per run (the engine does it in `setup()`), never one AI
  call per item.
- Hashtags live in their own field and are appended once; limits per platform come from
  `LIMITS` in captions.py (`references/platform-limits.md` - verify yearly).
- No claims the user cannot prove (health, income, "best price"); TikTok Shop posts send
  buyers to the product link, not "link in bio".
- Captions in the user's language; AI mode writes natively per language (not translated).

## References
- `references/platform-limits.md` - limits, visible characters, hashtag counts per platform
- `references/writing.md` - hooks, CTA, hashtag mix, spintax tips, AI prompt tuning
- `templates/` - engine.py, config.yaml, jobs.csv, caption_templates.json, banned_words.txt
