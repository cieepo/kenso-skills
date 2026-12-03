---
name: trend-scout
description: Build an engine that finds what sells and trends before content is made - TikTok Creative Center top products/hashtags/songs/ads, Google Trends, Amazon and marketplace best-seller pages, and analytics sites the user has an account on (Kalodata, FastMoss, exports) - into a dated CSV with prices, sales signals and top video links, refuses stale data, and optionally ranks the top products (one cheap batched AI call) into the next engine's queue. Use when the user asks what products to promote, wants winning / trending TikTok Shop products, product research, "find me products to sell", daily trend reports, or to feed a content engine with fresh picks automatically.
---

# trend-scout - daily product and trend research, zero usage after setup

The engine reads `jobs.csv` (one row = one source), visits each source in its own
browser profile like a person, and writes `output/trends_YYYY-MM-DD.csv` with one row
per product/trend: `rank, product, price, sales_signal, growth, top_video_links,
category, country, source, source_url, fetched_at`. After the batch it can rank the
fresh rows (deterministic, or ONE batched cheap AI call) and append the top N to
`output/picks.csv`, which the next engine (`caption-writer`, `slide-maker`,
`video-factory`...) uses as its queue. Built once by Claude, then runs daily via
`autopilot` at zero Claude usage.

Read `<skills>/automate/references/conventions.md` first if not read this session.

## Workflow

### 1. Understand (skip what you know)
- Market/country, niches/categories, price band, how many picks per day.
- Which sources: public ones (Creative Center, Google Trends, Amazon best sellers) and
  paid tools the user already has an account for (Kalodata, FastMoss, ...). Own
  accounts only; their exports are the cleanest data.
- What "a good product" means for them (goes into `rank.criteria`).
- Which engine consumes the picks.

### 2. Scaffold
```bash
python "<skills>/automate/scripts/new_engine.py" trend-scout --browser --queue csv --req "beautifulsoup4" \
    --desc "Daily product + trend research -> picks.csv" --skill trend-scout \
    --set queue.source=state/queue_now.csv --set limits.per_day=50 --set pace.job_delay=[10,30] \
    --set schedule.active_hours=always --set notify.on=[human_needed,run_failed,picks]
```
This copies `engine.py`, `jobs.csv` and appends the config sections. In `jobs.csv` keep
only the sources wanted and set country/category. `queue.source: state/queue_now.csv`
matters: the engine regenerates it from `jobs.csv` with today's ids, so every source
runs again each day; the user only edits `jobs.csv`.

### 3. Per source (details and selectors: `references/sources.md`)
- `creative_center`: reads the JSON the page loads (no fragile HTML); DOM fallback.
  If it needs a TikTok for Business login, the user runs `login.bat` once.
- `google_trends`: "Trending now" -> Export -> Download CSV.
- `amazon_bestsellers`: best-seller grid (rank, title, price, reviews, link).
- `csv_download`: logged-in analytics site -> optional clicks -> Export -> file ->
  `columns:` mapping to the standard columns. Write one `specs.<name>` per site after
  mapping the page with browser-bot's `site_map.py --profile state/browser-profile`.
- `table`: any other list page with a CSS spec (same syntax as `data-harvester`).

### 4. Ranking and freshness
- Freshness: rows older than `scout.max_data_age_hours` (default 24) and rows without
  a price (`rank.require_price`) are never ranked or handed on. Every pick carries
  `fetched_at`; posters skip jobs whose `fetched_at` is older than their own limit.
- `rank.method: signal` = free (position inside each source, growth as tie-break).
- `rank.method: ai` = one call with up to `max_candidates` compact rows via
  `kenso_kit.ai` (claude CLI with haiku by default, or the user's key / Ollama), falls
  back to `signal` if AI is unavailable. Never one call per product.
- Same product from several sources is merged (`source` = `a+b`).

### 5. Test (cheap)
1. `python main.py doctor` (checks AI availability when `method: ai`).
2. `python main.py run --dry-run` -> `output/trends_<today>.csv` filled, ranking
   printed but `picks.csv` untouched.
3. `python main.py run` -> check `top_<today>.csv` and `picks.csv` with the user.
   Re-running the same day does nothing (sources are done for today); for testing set
   `scout.every: run`, then back to `day`.

### 6. Hand over
README.md: what sources, where the daily file is, what `picks.csv` is for.
AUTOMATION.md: sources, specs/selectors with date, ranking settings. Offer
`autopilot` (daily, e.g. 07:00, before the content engines) and `hq`.

## Rules
- Read-only: the engine never buys, posts or changes anything on these sites.
- Polite: one visit per source per day, small caps (`max_rows_per_source`), human pace.
- Public pages or the user's own paid accounts only; never share/resell exported data
  if the tool's terms forbid it.
- CAPTCHA / login walls -> ping + wait for the human (never solved by the engine).
- Prices are shown in the currency the site gives this browser (Amazon follows the
  PC's location/settings): tell the user, or set the site's currency once by hand.

## References
- `references/sources.md` - every source type: URLs, selectors, JSON capture, quirks
- `templates/engine.py`, `templates/config-snippet.yaml`, `templates/jobs.csv`
