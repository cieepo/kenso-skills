---
name: data-harvester
description: Build an engine that scrapes and monitors websites on its own - list pages and detail pages, pagination and infinite scroll, robust field selectors, clean CSV/XLSX (optional Google Sheets), and alerts for new items, price drops and changes. Use when the user wants to scrape a site, collect product/price/listing data, track competitor prices, watch for new listings or restocks, "check this page every day and tell me when it changes", export a site's table to Excel, or stop copying data from websites by hand.
---

# data-harvester - scrape and watch websites, zero usage after setup

The engine reads `jobs.csv` (one row = one page to watch), fetches it politely
(plain HTTP, or the engine's own browser for JavaScript sites and the user's own
logins), extracts fields with fallback selectors, writes `output/<target>_latest.csv`
(+ dated snapshots, optional XLSX / Google Sheet), compares with the last run and pings
on new items / price drops / changes. Claude writes the selectors once; afterwards it
runs at zero Claude usage, e.g. daily via `autopilot`.

Read `<skills>/automate/references/conventions.md` first if not read this session.

## Workflow

### 1. Understand (skip what you know)
- Which pages (example URLs), which fields, how many items, how often.
- What counts as an alert: new items, price drops (by how many %), stock changes, gone.
- Output: CSV (default), XLSX, a Google Sheet (needs a service account - optional).
- Does the site need the user's login (their own account only)? Does it load content
  with JavaScript or infinite scroll? -> `harvest.mode: browser`.
- Check the site's terms / robots.txt with the user; skip sites that forbid scraping.

### 2. Scaffold
```bash
python "<skills>/automate/scripts/new_engine.py" <name> --queue csv --req "beautifulsoup4" --skill data-harvester \
    --set queue.source=state/queue_now.csv --set limits.per_run=20 --set limits.per_day=200 \
    --set pace.job_delay=[5,15] --set schedule.active_hours=always   [--browser]  # browser mode only
```
This copies `engine.py`, `jobs.csv` and appends the config sections. Edit the `jobs.csv`
rows. `queue.source: state/queue_now.csv` matters: the engine regenerates it from
`jobs.csv` each run with this period's ids, so every target runs again each
`harvest.every` period; the user only edits `jobs.csv`.
Add `openpyxl` (XLSX) or `gspread` (Sheets) with `--req` when needed.

### 3. Learn the page once and write the spec
- Plain pages: `python <skills>/browser-bot/scripts/site_map.py <url> --headless --text`
  or fetch once and inspect only the item container (never paste whole pages).
- Write `specs.<name>`: `item` (one element per row), `fields` (2-3 fallbacks each),
  `next_page` or `page_url` + `pages`, `key`, `price_field`, `watch`, optional `detail`.
  Syntax and recipes: `references/specs.md`.
- Login sites: `harvest.login_url` + `harvest.logged_in`, user runs `login.bat` once.

### 4. Test (cheap)
1. `python main.py doctor`.
2. `python main.py run --dry-run --limit 1` -> look at `output/<target>_latest.csv`
   (dry run writes the CSV but does not update memory or send alerts).
3. `python main.py run` twice: first run = baseline (no alerts), second = "no changes".
4. To prove alerts, edit one price in `state/items_<target>.json` and run again
   (needs `harvest.every: run` while testing - set it back after).

### 5. Hand over
README.md: what is watched, where the files are, what a ping means, how to add a
page (a row in `jobs.csv`). AUTOMATION.md: specs, selectors with date, limits.
Offer `autopilot` (daily or hourly to match `harvest.every`) and `hq`.

## What the engine does (engine.py)
- Pagination: `next_page` link, numbered `page_url: ".../page-{n}.html"`, or in browser
  mode `scroll_rounds` (infinite scroll) / `load_more` button, capped by
  `politeness.max_pages` / `max_items`.
- Detail pages: `detail.fields` read from each item's own URL (capped by `detail.max_items`).
- Every row gets `fetched_at` + `source_url` (freshness for later engines).
- Memory `state/items_<target>.json`; events `new`, `price_drop` (>= `price_drop_pct`),
  `price_up`, `changed` (fields in `watch`), `gone` (only after a complete crawl) ->
  `output/changes.csv` + one ping per target. First run = baseline, no alerts.
- Politeness: random delay between requests, per-run request cap, robots.txt check,
  honest user agent, backs off on 429/503, stops on 401/403 instead of fighting.
  Browser mode: CAPTCHA / verification -> ping + wait for the human, never solved.
- A layout change (0 items on page 1) fails the job with a screenshot -> `fix-bot`.

## Rules
- Public data or the user's own account only; no scraping behind other people's
  logins, no personal data harvesting, respect robots.txt and terms.
- Keep delays >= 1-2 s and caps low; scrape what is needed, not whole sites.
- Prefer a site's official export / API / RSS when it exists (cheaper, stable).
- Prices in alerts are only as fresh as the last run: downstream engines must check
  `fetched_at` (`max_data_age_hours`).

## References
- `references/specs.md` - selector syntax, pagination, detail pages, keys, recipes, Sheets
- `templates/engine.py`, `templates/config-snippet.yaml`, `templates/jobs.csv`
