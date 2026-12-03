# trend-scout sources - verify on first run

All selectors have 2-3 fallbacks. Sites change; when a source returns 0 rows the job
fails with a screenshot in `logs/` -> `fix-bot`, or re-learn with
`python <skills>/browser-bot/scripts/site_map.py <url> --profile state/browser-profile --text`.

## creative_center (TikTok Creative Center)
- Pages (by country/period via the page's own filters or URL params):
  top products `https://ads.tiktok.com/business/creativecenter/top-products/pc/en`,
  hashtags `.../inspiration/popular/hashtag/pc/en`, songs `.../inspiration/popular/music/pc/en`,
  top ads `.../inspiration/topads/pc/en`.
- Status when this skill was written (Dec 2026, tested from Europe): these URLs now
  redirect to `https://ads.tiktok.com/creative/creativeCenter/...`, which returned an
  HTTP error / empty page to a logged-out automated browser. Expect to need a (free)
  TikTok for Business login: `scout.login_url` = the Creative Center page, then `login.bat`,
  or log in during the first `run` when the engine pings. Some data is region-limited.
- How the engine reads it: it listens to the page's own JSON responses (URLs containing
  `creative_center.api_hints`, default `creative_radar_api`, `/api/`), takes the largest
  list of objects and maps keys with `KEYMAP` (+ `creative_center.keymap`):
  product <- `product_name` / `title` / `hashtag_name` / `song_name`; price <- `price`,
  `avg_price`; sales_signal <- `sales`, `post`, `video_views`, `popularity`, `ctr`;
  growth <- `rank_diff`, `trend`; videos <- `videos[].item_url` / `video_url`.
  No HTML parsing needed, so layout changes rarely break it. If key names differ, run
  once with the browser open, look at one response in DevTools (Network -> filter
  `api`) and add the names to `creative_center.keymap`.
- Fallback: `creative_center.dom` CSS spec on the rendered cards.
- "View more": clicked `view_more_clicks` times (each loads ~20 more rows).

## google_trends
- `https://trends.google.com/trending?geo=US&hours=24` (geo = country code;
  `hours=4|24|48|168`; `&category=` id for shopping-related topics).
- Flow: Export -> "Download CSV" -> columns `Trends, Search volume, Started, Ended,
  Trend breakdown, Explore link` -> mapped to product / sales_signal / growth / source_url.
- Tested live: 100 rows, public, no login. Rows have no price, so they are context in
  the trends file and are never picked when `rank.require_price: true`.

## amazon_bestsellers
- Any best-seller list: `https://www.amazon.<tld>/Best-Sellers-<Dept>/zgbs/<dept>`
  (also "Movers & Shakers": `/gp/movers-and-shakers/<dept>` - better growth signal).
- Cards `div[id^="gridItemRoot"]` (fallbacks `div.zg-grid-general-faceout`,
  `li.zg-item-immersion`); rank `.zg-bdg-text`; title `div[class*="line-clamp"]` /
  `img@alt`; price = `.a-price-symbol` + `.a-price-whole` + `.a-price-fraction`
  (the `a-offscreen` text sometimes loses its decimal point), fallback
  `span[class*="p13n-sc-price"]`; reviews; link `a[href*="/dp/"]`. Scrolls 4x (lazy load).
- Tested live: 50 rows. Currency follows the PC's location (PLN from Poland on
  amazon.com) - set "Currency settings" once by hand in the profile if needed.
- Robot check page -> the engine pings and waits; reduce frequency if it repeats.

## csv_download (Kalodata, FastMoss, other analytics tools - user's own account)
```yaml
specs:
  kalodata:
    logged_in: ['img[alt*="avatar" i]']            # proves the session is alive
    steps:                                        # clicks before export, in order
      - click: ['text=/^\s*Last 7 days\s*$/i']
      - fill: ['input[placeholder*="Search" i]']
        text: "lamp"
      - wait: 3
    export: ['role=button[name=/export/i]', 'button:has-text("Export")']
    file_ext: .xlsx                               # .csv or .xlsx (needs openpyxl)
    columns:                                      # standard column <- the site's header names
      product: ["Product Name", "Product"]
      price: ["Avg. Unit Price", "Price"]
      sales_signal: ["Revenue", "Items Sold"]
      growth: ["Revenue Growth"]
      top_video_links: ["Top Video"]
```
- Header names are matched case-insensitively; first name found wins.
- Exports often need a paid plan; if the export button opens an upgrade dialog, use
  the `table` type on the on-screen table instead (same login, CSS spec).
- Mapping the page: `site_map.py <url> --profile state/browser-profile --wait-for '<avatar>'`.

## table (any list page)
```yaml
specs:
  shopx:
    item: ["li.product", "div.product-card"]
    fields:
      product: ["h3", ".title"]
      price: [".price", "[itemprop=price]@content"]
      sales_signal: [".sold", ".reviews"]
      source_url: ["a@href"]
    wait_for: ["li.product"]                       # optional
    logged_in: ['a[href*="logout"]']               # optional, own account
```
Syntax: `css`, `css@attr`, `all: css` (see data-harvester `references/specs.md`).

## Output columns
`rank, product, price, sales_signal, growth, top_video_links, category, country,
source, source_url, fetched_at` - one file per day, each source replaces its own rows
when re-run the same day. `top_<day>.csv` adds `score, why`; `picks.csv` (cumulative,
stable `id` = `<yyyymmdd>-<product-slug>`) is the next engine's queue.
