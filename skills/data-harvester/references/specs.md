# Writing specs (config.yaml `specs:`)

Parsing is always BeautifulSoup + CSS (soupsieve), in both modes: browser mode only
renders/scrolls the page, then the same CSS runs on the HTML. So a spec works in both.

## Field selector syntax
| Write | Gives |
|---|---|
| `"h3 a"` | text of the first match (whitespace collapsed) |
| `"h3 a@title"` | attribute; `@href` / `@src` become absolute URLs |
| `"h3 a@html"` | inner HTML |
| `"all: .tags a"` | text of all matches, joined with ", " |
| `"all: img@src"` | all image URLs |
| `""` with `@attr` (`"@data-id"`) | attribute of the item element itself |

Each field is a list of 2-3 fallbacks; the first non-empty value wins. Prefer, in
order: `[itemprop=...]`, `[data-testid]`/`[data-*]`, semantic tags + stable classes,
`:-soup-contains("Price")` text anchors (soupsieve syntax), `:nth-of-type`. Never
generated classes like `.css-1x2y3z` or `._3mJ9Z`.

## Spec keys
```yaml
specs:
  shop:
    item: ["li.product", "[data-testid='product-card']"]   # one element per row
    fields: {title: [...], price: [...], url: ["a@href"]}
    next_page: ["a[rel=next]@href", "li.next a@href"]        # OR:
    page_url: "https://site.com/list?page={n}"               #   numbered pages
    pages: [1, 5]
    key: url                    # unique id of an item (or a list: [author, text])
    price_field: price          # numbers parsed from "£1,299.50", "1.299,50 zł"
    label_field: title          # what alerts show
    watch: [stock, rating]      # fields whose change is reported as "changed"
    max_pages: 5                # overrides politeness.max_pages for this spec
    wait_for: ["li.product"]    # browser mode: wait for this before reading
    scroll_rounds: 6            # browser mode: infinite scroll rounds
    load_more: ["button:has-text('Load more')"]   # browser mode (Playwright selector)
    detail:
      url_field: url
      max_items: 30             # one extra request per item - keep it small
      fields: {sku: ["[itemprop=sku]"], description: ["#description p"]}
```

## Recipes
- **JSON-LD** (many shops): field `["script[type='application/ld+json']@html"]`, then
  parse it in a small post-step in engine.py if needed.
- **Tables**: `item: ["table#results tbody tr"]`, fields `["td:nth-of-type(2)"]`.
- **Monitoring one product page**: one row per product URL in jobs.csv, `item: ["body"]`,
  fields for price/stock, `key: source_url` (added to every row before comparing).
- **Restock alert**: `watch: [stock]`, `alerts.notify_on: [changed]`.
- **Hourly**: `harvest.every: hour` + autopilot hourly. Never faster than the data changes.

## Google Sheets (optional)
1. Google Cloud -> service account -> JSON key file (the user does this; Claude guides).
2. Share the target spreadsheet with the service account e-mail (Editor).
3. `.env`: `GOOGLE_SERVICE_ACCOUNT_JSON=C:\path\key.json`; config `sheets.enabled: true`,
   `sheets.spreadsheet: <url or key>`; add `gspread` to requirements.txt.
The engine replaces one worksheet per target with `<target>_latest` after each run.

## Testing selectors without many requests
Save one page locally once (`curl -o page.html <url>`), then iterate in Python:
`BeautifulSoup(open("page.html", encoding="utf-8"), "html.parser").select("li.product")`.
Only then run the engine against the live site.
