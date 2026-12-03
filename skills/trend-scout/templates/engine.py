"""trend-scout - finds what sells / trends BEFORE content is made: TikTok Creative
Center, Google Trends, marketplace best-seller pages and analytics sites you have an
account on (Kalodata, FastMoss, ...). Writes output/trends_YYYY-MM-DD.csv, then
(optionally) ranks the fresh rows - one cheap batched AI call or plain sales signals -
and adds the top N to output/picks.csv for the next engine.
Built with kenso-skills (https://github.com/cieepo/kenso-skills).

jobs.csv = the sources, one row each, re-run every period (scout.every: day):
    id,type,url,country,category,spec
    cc-products-us,creative_center,https://ads.tiktok.com/...,US,,
    gtrends-us,google_trends,https://trends.google.com/trending?geo=US&hours=24,US,,
    amazon-home,amazon_bestsellers,https://www.amazon.com/Best-Sellers-Home-Kitchen/zgbs/home-garden,US,home,
    kalodata,csv_download,https://www.kalodata.com/product,US,,kalodata
    shop-x,table,https://shop.example.com/bestsellers,US,,shopx

Types: creative_center | google_trends | amazon_bestsellers | csv_download | table
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import re
import time
from pathlib import Path
from urllib.parse import urljoin

from kenso_kit import HumanNeeded, SkipJob  # noqa: F401

ROOT = Path(__file__).resolve().parent
COLUMNS = ["rank", "product", "price", "sales_signal", "growth", "top_video_links", "category", "country",
           "source", "source_url", "fetched_at"]


def _boot_cfg(path: str, default):
    try:
        from kenso_kit.config import load_config
        v = load_config(ROOT / "config.yaml").get_path(path, default)
        return default if v is None else v
    except Exception:
        return default


NEEDS_BROWSER = True
NEEDS_FFMPEG = False
REQUIRES = ["bs4"]
LOGIN_URL = _boot_cfg("scout.login_url", "") or None   # login.bat opens this (e.g. Creative Center); sources check their own login
LOGGED_IN: list[str] = []


# ------------------------------------------------------------------ periodic queue
def _make_period_queue() -> None:
    """jobs.csv lists sources; state/queue_now.csv = sources with this period's ids."""
    src = ROOT / str(_boot_cfg("scout.sources", "jobs.csv"))
    dst = ROOT / "state" / "queue_now.csv"
    if not src.exists():
        return
    every = str(_boot_cfg("scout.every", "day"))
    now = dt.datetime.now()
    stamp = {"day": now.strftime("%Y%m%d"), "hour": now.strftime("%Y%m%d-%H"),
             "week": now.strftime("%G-W%V")}.get(every, now.strftime("%Y%m%d-%H%M%S"))
    with src.open(encoding="utf-8-sig", newline="") as fh:
        rows = [r for r in csv.DictReader(fh) if (r.get("id") or "").strip() and not r["id"].startswith("#")]
    dst.parent.mkdir(exist_ok=True)
    fields = ["id", "source_id"] + [k for k in (rows[0].keys() if rows else []) if k and k != "id"]
    with dst.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({**r, "id": f"{r['id'].strip()}@{stamp}", "source_id": r["id"].strip()})


_make_period_queue()


# ------------------------------------------------------------------ helpers
def _c(ctx, path, default=None):
    v = ctx.cfg.get_path(path, default)
    return default if v is None else v


def _sels(spec) -> list[str]:
    return [spec] if isinstance(spec, str) else list(spec or [])


def number(text) -> float | None:
    """'$1,299.50' -> 1299.5 ; '12.5K' -> 12500 ; '3M+' -> 3000000 ; '1.299,50' -> 1299.5"""
    if text in (None, ""):
        return None
    m = re.search(r"(\d[\d.,]*)\s*([KMB])?(?![A-Z])", str(text).upper())   # first number in the text
    if not m:
        return None
    s, mult = m.group(1).rstrip(".,"), {"K": 1e3, "M": 1e6, "B": 1e9}.get(m.group(2) or "", 1.0)
    if "," in s and "." in s:
        s = s.replace(",", "") if s.rfind(".") > s.rfind(",") else s.replace(".", "").replace(",", ".")
    elif "," in s:
        s = s.replace(",", ".") if len(s.rsplit(",", 1)[1]) in (1, 2) else s.replace(",", "")
    try:
        return float(s) * mult
    except ValueError:
        return None


def extract(node, specs, base_url: str) -> str:
    """Same syntax as data-harvester: 'css', 'css@attr', 'all: css'."""
    for spec in _sels(specs):
        spec = spec.strip()
        many = spec.startswith("all:")
        sel, _, attr = (spec[4:] if many else spec).partition("@")
        sel, attr = sel.strip(), (attr.strip() or "text")
        try:
            found = node.select(sel) if sel else [node]
        except Exception:
            continue
        vals = []
        for el in (found if many else found[:1]):
            v = el.get_text(" ", strip=True) if attr == "text" else (el.get(attr) or "")
            if isinstance(v, list):
                v = " ".join(v)
            if attr in ("href", "src") and v:
                v = urljoin(base_url, v)
            if v:
                vals.append(re.sub(r"\s+", " ", v).strip())
        if vals:
            return " ".join(vals) if many and attr in ("href", "src") else ", ".join(vals)
    return ""


def soup_rows(html: str, url: str, spec: dict) -> list[dict]:
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html, "html.parser")
    nodes = []
    for sel in _sels(spec.get("item")):
        nodes = soup.select(sel)
        if nodes:
            break
    return [{k: extract(n, fs, url) for k, fs in (spec.get("fields") or {}).items()} for n in nodes]


# JSON -> rows: Creative Center (and most SPA dashboards) load their tables as JSON.
KEYMAP = {
    "product": ["product_name", "title", "name", "hashtag_name", "song_name", "keyword", "ad_title", "item_name"],
    "price": ["price", "avg_price", "min_price", "price_text", "sale_price"],
    "sales_signal": ["sales", "sold_count", "sale_cnt", "gmv", "post", "publish_cnt", "video_views", "vv",
                     "impression", "popularity", "like", "ctr", "cost"],
    "growth": ["rank_diff", "trend", "growth", "post_change", "rate"],
    "top_video_links": ["video_url", "videos", "items", "top_videos", "video_list"],
    "category": ["category", "first_ecom_category", "industry_info", "ecom_category"],
    "source_url": ["url", "detail_url", "link", "landing_page"],
}


def _largest_list(obj, best=None):
    if isinstance(obj, list) and obj and all(isinstance(x, dict) for x in obj[:5]):
        if best is None or len(obj) > len(best):
            best = obj
    if isinstance(obj, dict):
        for v in obj.values():
            best = _largest_list(v, best)
    elif isinstance(obj, list):
        for v in obj[:50]:
            best = _largest_list(v, best)
    return best


def _flat(v) -> str:
    if isinstance(v, dict):
        for k in ("value", "label", "name", "url", "text"):
            if k in v:
                return _flat(v[k])
        return json.dumps(v)[:120]
    if isinstance(v, list):
        urls = [x if isinstance(x, str) else (x.get("url") or x.get("video_url") or x.get("item_url") or "")
                for x in v[:5] if isinstance(x, (str, dict))]
        return " ".join(u for u in urls if u) or ", ".join(_flat(x) for x in v[:5])
    return "" if v is None else str(v)


def rows_from_json(obj, keymap=None) -> list[dict]:
    items = _largest_list(obj) or []
    km = {**KEYMAP, **(keymap or {})}
    out = []
    for it in items:
        lower = {str(k).lower(): v for k, v in it.items()}
        row = {}
        for col, keys in km.items():
            for k in _sels(keys):
                if k.lower() in lower and lower[k.lower()] not in (None, "", []):
                    row[col] = _flat(lower[k.lower()])
                    break
        if row.get("product"):
            out.append(row)
    return out


def read_table_file(path: Path) -> list[dict]:
    if path.suffix.lower() in (".xlsx", ".xlsm"):
        from openpyxl import load_workbook
        ws = load_workbook(path, read_only=True, data_only=True).worksheets[0]
        rows = list(ws.iter_rows(values_only=True))
        head = [str(h or "").strip() for h in rows[0]]
        return [{head[i]: ("" if v is None else str(v)) for i, v in enumerate(r) if i < len(head)} for r in rows[1:]]
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    lines = text.splitlines()
    start = next((i for i, l in enumerate(lines) if l.count(",") >= 1 or l.count(";") >= 1 or "\t" in l), 0)
    body = "\n".join(lines[start:])
    try:
        dialect = csv.Sniffer().sniff(body[:4096], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    return [{(k or "").strip(): (v or "").strip() for k, v in r.items()} for r in csv.DictReader(body.splitlines(), dialect=dialect)]


def map_columns(rows: list[dict], mapping: dict) -> list[dict]:
    """mapping: {product: "Product Name", price: ["Price", "Avg. Price"], ...}"""
    out = []
    for r in rows:
        low = {k.lower().strip(): v for k, v in r.items()}
        row = {}
        for col, names in mapping.items():
            for n in _sels(names):
                if n.lower().strip() in low and low[n.lower().strip()]:
                    row[col] = low[n.lower().strip()]
                    break
        if row.get("product"):
            out.append(row)
    return out


# ------------------------------------------------------------------ sources
def src_creative_center(job, ctx) -> list[dict]:
    b = ctx.browser
    captured = []

    def on_resp(r):
        try:
            if any(k in r.url for k in _sels(_c(ctx, "creative_center.api_hints", ["creative_radar_api", "/api/"]))) \
                    and "json" in (r.headers.get("content-type") or ""):
                captured.append(r.json())
        except Exception:
            pass

    b.page.on("response", on_resp)
    try:
        b.goto(job["url"])
        b.wait_idle(20_000)
        time.sleep(3)
        more = _sels(_c(ctx, "creative_center.view_more", ['role=button[name=/view more|load more/i]', 'text=/^\\s*View more\\s*$/i']))
        for _ in range(int(_c(ctx, "creative_center.view_more_clicks", 2))):
            if not b.exists(more, timeout=2_000):
                break
            b.click(more)
            b.wait_idle(10_000)
    finally:
        b.page.remove_listener("response", on_resp)
    rows = []
    for obj in captured:
        got = rows_from_json(obj, _c(ctx, "creative_center.keymap", None))
        if len(got) > len(rows):
            rows = got
    if not rows:                                           # fallback: read the cards from the page
        rows = soup_rows(b.page.content(), b.page.url, _c(ctx, "creative_center.dom", {}) or {})
    if not rows:
        if b.exists(['text=/log ?in|sign ?in/i'], timeout=1_000):
            raise HumanNeeded("Creative Center shows a login wall - run login.bat and log in to TikTok for Business")
        raise ValueError("no rows found on Creative Center (layout changed? see references/sources.md)")
    return rows


def src_google_trends(job, ctx) -> list[dict]:
    b = ctx.browser
    b.goto(job["url"])
    b.wait_idle(15_000)
    export = ['role=button[name=/export/i]', 'button:has-text("Export")', '[aria-label*="Export" i]']
    dl_csv = ['role=menuitem[name=/download csv/i]', 'text=/^\\s*Download CSV\\s*$/i', 'li:has-text("Download CSV")']
    b.click(export)
    path = b.download(dl_csv, ctx.root / "state" / "downloads" / f"gtrends_{job.get('source_id')}.csv")
    rows = map_columns(read_table_file(path), {
        "product": ["Trends", "Trend", "Title", "Query"], "sales_signal": ["Search volume", "Traffic", "Searches"],
        "growth": ["Started", "Trend breakdown"], "source_url": ["Explore link", "Link"]})
    for r in rows:
        r["category"] = r.get("category") or "search trend"
    return rows


AMAZON = {
    "item": ['div[id^="gridItemRoot"]', 'div.zg-grid-general-faceout', 'li.zg-item-immersion', 'div.p13n-sc-uncoverable-faceout'],
    "fields": {
        "rank": ['.zg-bdg-text', 'span.zg-badge-text'],
        "product": ['div[class*="line-clamp"]', 'a.a-link-normal span div', 'img@alt'],
        "price": ['span.a-price span.a-offscreen', 'span[class*="p13n-sc-price"]', 'span.a-color-price'],
        "sales_signal": ['a[href*="product-reviews"] span.a-size-small', 'span.a-size-small:-soup-contains(",")',
                         'i[class*="a-icon-star"] span.a-icon-alt'],
        "source_url": ['a.a-link-normal[href*="/dp/"]@href', 'a[href*="/dp/"]@href'],
        "_sym": ['span.a-price span.a-price-symbol'],          # whole + fraction: a-offscreen sometimes
        "_whole": ['span.a-price span.a-price-whole'],         # loses its decimal point ("PLN9729")
        "_frac": ['span.a-price span.a-price-fraction'],
    },
}


def src_amazon_bestsellers(job, ctx) -> list[dict]:
    b = ctx.browser
    b.goto(job["url"])
    b.wait_idle(15_000)
    for _ in range(4):                                     # page lazy-loads the second half of the list
        b.page.mouse.wheel(0, 3000)
        time.sleep(1.2)
    spec = {**AMAZON, **(_c(ctx, "amazon", {}) or {})}
    rows = soup_rows(b.page.content(), b.page.url, spec)
    for r in rows:
        sym, whole, frac = r.pop("_sym", ""), re.sub(r"[^\d,]", "", r.pop("_whole", "")), r.pop("_frac", "")
        if whole and frac:
            r["price"] = f"{sym} {whole}.{frac}".strip()
        r["rank"] = re.sub(r"\D", "", r.get("rank", "")) or r.get("rank", "")
        r["sales_signal"] = (f"reviews {r['sales_signal']}" if r.get("sales_signal") else "") + \
                            (f"; best-seller rank {r['rank']}" if r.get("rank") else "")
    return rows


def _spec(ctx, job) -> dict:
    name = job.get("spec") or job.get("source_id")
    spec = (ctx.cfg.get("specs") or {}).get(name)
    if not spec:
        raise ValueError(f"no spec '{name}' under specs: in config.yaml")
    return spec


def src_csv_download(job, ctx) -> list[dict]:
    """Analytics sites you have an account on: open page, optional clicks, Export -> file."""
    b = ctx.browser
    spec = _spec(ctx, job)
    if spec.get("logged_in"):
        b.ensure_logged_in(job["url"], _sels(spec["logged_in"]))
    else:
        b.goto(job["url"])
    b.wait_idle(15_000)
    for step in spec.get("steps") or []:                   # e.g. pick country, period, sort by sales
        if isinstance(step, dict) and step.get("fill"):
            b.fill(_sels(step["fill"]), str(step.get("text", "")))
        elif isinstance(step, dict) and step.get("wait"):
            time.sleep(float(step["wait"]))
        else:
            b.click(_sels(step.get("click") if isinstance(step, dict) else step))
        b.wait_idle(8_000)
    for sel in _sels(spec.get("before_export")):
        b.click(sel)
    path = b.download(_sels(spec["export"]), ctx.root / "state" / "downloads" /
                      f"{job.get('source_id')}{spec.get('file_ext', '.csv')}")
    rows = map_columns(read_table_file(path), spec.get("columns") or {})
    if not rows:
        raise ValueError(f"export downloaded but no rows matched columns {list((spec.get('columns') or {}).values())}")
    return rows


def src_table(job, ctx) -> list[dict]:
    b = ctx.browser
    spec = _spec(ctx, job)
    if spec.get("logged_in"):
        b.ensure_logged_in(job["url"], _sels(spec["logged_in"]))
    else:
        b.goto(job["url"])
    if spec.get("wait_for"):
        b.wait_for(_sels(spec["wait_for"]), timeout=30_000)
    else:
        b.wait_idle(10_000)
    return soup_rows(b.page.content(), b.page.url, spec)


SOURCES = {"creative_center": src_creative_center, "google_trends": src_google_trends,
           "amazon_bestsellers": src_amazon_bestsellers, "csv_download": src_csv_download, "table": src_table}


# ------------------------------------------------------------------ output
def trends_file(ctx, day: dt.date | None = None) -> Path:
    return ctx.out / f"trends_{(day or dt.date.today()).isoformat()}.csv"


def save_rows(ctx, rows: list[dict]) -> Path:
    """Merge into today's file: replace this source's old rows, keep the others."""
    path = trends_file(ctx)
    keep = []
    if path.exists():
        with path.open(encoding="utf-8-sig", newline="") as fh:
            sources = {r["source"] for r in rows}
            keep = [r for r in csv.DictReader(fh) if r.get("source") not in sources]
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=COLUMNS, extrasaction="ignore")
        w.writeheader()
        w.writerows(keep + rows)
    return path


def process(job, ctx) -> dict | None:
    kind = str(job.get("type") or "").strip()
    fn = SOURCES.get(kind)
    if fn is None:
        raise ValueError(f"unknown source type {kind!r} (use {', '.join(SOURCES)})")
    rows = fn(job, ctx)
    limit = int(job.get("limit") or _c(ctx, "scout.max_rows_per_source", 100))
    now = dt.datetime.now().isoformat(timespec="seconds")
    clean = []
    for i, r in enumerate(rows[:limit], 1):
        r = {k: re.sub(r"\s+", " ", str(v)).strip() for k, v in r.items()}
        r.setdefault("rank", str(i))
        r["rank"] = r.get("rank") or str(i)
        r["country"] = r.get("country") or job.get("country") or ""
        r["category"] = r.get("category") or job.get("category") or ""
        r["source"] = job.get("source_id") or job.id
        r["source_url"] = r.get("source_url") or job["url"]
        r["fetched_at"] = now
        clean.append(r)
    path = save_rows(ctx, clean)
    with_price = sum(1 for r in clean if number(r.get("price")) is not None)
    ctx.log.info(f"  {len(clean)} rows ({with_price} with price) -> {path.name}")
    return {"rows": len(clean), "file": path.name}


# ------------------------------------------------------------------ ranking (after the batch)
def fresh_rows(ctx) -> list[dict]:
    path = trends_file(ctx)
    if not path.exists():
        return []
    max_h = float(_c(ctx, "scout.max_data_age_hours", 24))
    need_price = bool(_c(ctx, "rank.require_price", True))
    cutoff = dt.datetime.now() - dt.timedelta(hours=max_h)
    out, stale, no_price = [], 0, 0
    with path.open(encoding="utf-8-sig", newline="") as fh:
        for r in csv.DictReader(fh):
            if dt.datetime.fromisoformat(r["fetched_at"]) < cutoff:
                stale += 1
                continue
            if need_price and number(r.get("price")) is None:      # also drops search-trend rows (no product)
                no_price += 1
                continue
            out.append(r)
    if stale or no_price:
        ctx.log.info(f"ranking: ignored {stale} stale row(s) (> {max_h:g}h) and {no_price} without a price")
    merged: dict[str, dict] = {}                     # same product from several sources -> one row
    for r in out:
        k = re.sub(r"[^a-z0-9]+", " ", r["product"].lower()).strip()[:60]
        if k in merged:
            merged[k]["source"] += "+" + r["source"]
            merged[k]["top_video_links"] = (merged[k].get("top_video_links") or r.get("top_video_links") or "")
        else:
            merged[k] = dict(r)
    return list(merged.values())


def rank_signal(rows: list[dict], top: int) -> list[tuple[dict, float, str]]:
    """Free ranking: position inside each source (sources use different units), growth as tie-break."""
    by_src: dict[str, list[dict]] = {}
    for r in rows:
        by_src.setdefault(r["source"], []).append(r)
    scored = []
    for src_rows in by_src.values():
        src_rows.sort(key=lambda r: (number(r.get("sales_signal")) or 0, number(r.get("growth")) or 0), reverse=True)
        n = len(src_rows)
        for pos, r in enumerate(src_rows):
            scored.append((r, round(100 * (1 - pos / max(n, 1)), 1), f"#{pos + 1} of {n} in {r['source']}"))
    scored.sort(key=lambda t: (t[1], number(t[0].get("growth")) or 0), reverse=True)
    return scored[:top]


def rank_ai(rows: list[dict], top: int, ctx) -> list[tuple[dict, float, str]]:
    from kenso_kit import ai
    cand = rows[: int(_c(ctx, "rank.max_candidates", 150))]
    lines = "\n".join(f"{i}|{r['product'][:80]}|{r.get('price', '')}|{r.get('sales_signal', '')[:40]}|"
                      f"{r.get('growth', '')[:20]}|{r.get('category', '')[:30]}|{r['source']}" for i, r in enumerate(cand))
    prompt = (f"{_c(ctx, 'rank.criteria', 'Pick products a faceless TikTok Shop affiliate account can sell now.')}\n"
              f"Rows: index|product|price|sales signal|growth|category|source\n{lines}\n\n"
              f"Return a JSON list of the best {top}: "
              '[{"i": <index>, "score": <0-100>, "why": "<max 12 words>"}], best first.')
    kw = {"provider": _c(ctx, "rank.provider", "auto")}
    if _c(ctx, "rank.model", ""):
        kw["model"] = _c(ctx, "rank.model")
    answer = ai.ask_json(prompt, **kw)
    out = []
    for a in answer if isinstance(answer, list) else []:
        try:
            out.append((cand[int(a["i"])], float(a.get("score", 0)), str(a.get("why", ""))[:120]))
        except (KeyError, ValueError, IndexError, TypeError):
            continue
    return out[:top]


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40] or "item"


def teardown(ctx) -> None:
    """After all sources: rank today's fresh rows and hand the top N to the next engine."""
    if not _c(ctx, "rank.enabled", False):
        return
    rows = fresh_rows(ctx)
    if not rows:
        ctx.log.info("ranking: no fresh rows today - nothing picked")
        return
    top = int(_c(ctx, "rank.top_n", 10))
    method = str(_c(ctx, "rank.method", "ai"))
    try:
        picked = rank_ai(rows, top, ctx) if method == "ai" else rank_signal(rows, top)
    except Exception as exc:  # AI not available / bad answer -> deterministic fallback
        ctx.log.warning(f"ranking: AI failed ({exc}) - using sales signals instead")
        picked = rank_signal(rows, top)
    day = dt.date.today().isoformat()
    top_rows = [{**r, "score": round(s, 1), "why": why} for r, s, why in picked]
    if ctx.dry_run:
        ctx.log.info("ranking (dry run, not saved): " + "; ".join(r["product"][:40] for r in top_rows[:5]))
        return
    with (ctx.out / f"top_{day}.csv").open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=COLUMNS + ["score", "why"], extrasaction="ignore")
        w.writeheader()
        w.writerows(top_rows)
    picks = ctx.out / "picks.csv"                      # cumulative queue for the next engine
    seen = set()
    if picks.exists():
        with picks.open(encoding="utf-8-sig", newline="") as fh:
            seen = {r["id"] for r in csv.DictReader(fh)}
    fields = ["id", "product", "price", "sales_signal", "category", "country", "source", "source_url",
              "top_video_links", "fetched_at", "score", "why"]
    new = [{**r, "id": f"{day.replace('-', '')}-{_slug(r['product'])}"} for r in top_rows]
    new = [r for r in new if r["id"] not in seen]
    first = not picks.exists()
    with picks.open("a", encoding="utf-8-sig" if first else "utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        if first:
            w.writeheader()
        w.writerows(new)
    ctx.log.info(f"ranking ({method}): top {len(top_rows)} -> top_{day}.csv, {len(new)} new pick(s) -> picks.csv")
    if new and "picks" in (_c(ctx, "notify.on", []) or []):
        try:
            ctx.notify("Today's picks:\n" + "\n".join(f"{r['product'][:50]} ({r.get('price', '')})" for r in new[:10]))
        except Exception:
            pass


def doctor(cfg):
    out = []
    if cfg.get_path("rank.enabled", False) and cfg.get_path("rank.method", "ai") == "ai":
        try:
            from kenso_kit import ai
            av = ai.available()
            out.append((bool(av), f"AI for ranking: {', '.join(av) or 'none'}",
                        "install the claude CLI / set an API key in .env, or use rank.method: signal"))
        except Exception as exc:
            out.append((False, f"AI check failed: {exc}", "use rank.method: signal"))
    return out
