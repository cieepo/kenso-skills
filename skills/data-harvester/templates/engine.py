"""data-harvester - scrapes / monitors list pages (+ optional detail pages), saves
clean CSV/XLSX, detects new items, price drops and changes, and pings you.
Built with kenso-skills (https://github.com/cieepo/kenso-skills).

jobs.csv = the pages to watch, one row each (it is re-run every period):
    id,url,spec
    books,https://books.toscrape.com/,books

config.yaml `specs:` says how to read each kind of page (selectors with fallbacks).
`harvest.every` decides how often a target counts as "to do" again: day | hour | run.

Selector syntax (CSS, 2-3 fallbacks per field, first that matches wins):
    "h3 a"            text of the first match
    "h3 a@title"      an attribute (href/src are made absolute)
    "h3 a@html"       inner HTML
    "all: .tags a"    text of ALL matches joined with ", "
"""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import json
import random
import re
import time
from pathlib import Path
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

from kenso_kit import HumanNeeded, SkipJob  # noqa: F401

ROOT = Path(__file__).resolve().parent


def _boot_cfg(path: str, default):
    try:
        from kenso_kit.config import load_config
        v = load_config(ROOT / "config.yaml").get_path(path, default)
        return default if v is None else v
    except Exception:
        return default


MODE = str(_boot_cfg("harvest.mode", "http")).lower()          # http | browser
NEEDS_BROWSER = MODE == "browser"
NEEDS_FFMPEG = False
REQUIRES = ["bs4"] + (["openpyxl"] if str(_boot_cfg("output.format", "csv")) in ("xlsx", "both") else [])
LOGIN_URL = _boot_cfg("harvest.login_url", None) or None       # only for sites where YOUR account is needed
LOGGED_IN: list[str] = list(_boot_cfg("harvest.logged_in", []) or [])


# ------------------------------------------------------------------ periodic queue
def _period_stamp(every: str) -> str:
    now = dt.datetime.now()
    return {"day": now.strftime("%Y%m%d"), "hour": now.strftime("%Y%m%d-%H"),
            "week": now.strftime("%G-W%V")}.get(every, now.strftime("%Y%m%d-%H%M%S"))


def _make_period_queue() -> None:
    """jobs.csv lists targets; state/queue_now.csv = targets with this period's ids.
    (main.py builds the queue right after importing this module.)"""
    src = ROOT / str(_boot_cfg("harvest.targets", "jobs.csv"))
    dst = ROOT / "state" / "queue_now.csv"
    if not src.exists():
        return
    stamp = _period_stamp(str(_boot_cfg("harvest.every", "day")))
    with src.open(encoding="utf-8-sig", newline="") as fh:
        rows = [r for r in csv.DictReader(fh) if (r.get("id") or "").strip() and not r["id"].startswith("#")]
    dst.parent.mkdir(exist_ok=True)
    fields = ["id", "target"] + [k for k in (rows[0].keys() if rows else []) if k and k != "id"]
    with dst.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({**r, "id": f"{r['id'].strip()}@{stamp}", "target": r["id"].strip()})


_make_period_queue()


# ------------------------------------------------------------------ helpers
def _c(ctx, path, default=None):
    v = ctx.cfg.get_path(path, default)
    return default if v is None else v


def _sels(spec) -> list[str]:
    return [spec] if isinstance(spec, str) else list(spec or [])


def number(text) -> float | None:
    """'£1,299.50' -> 1299.5 ; '1.299,50 zł' -> 1299.5 ; '' -> None"""
    if text in (None, ""):
        return None
    s = re.sub(r"[^\d.,\-]", "", str(text))
    if not s:
        return None
    if "," in s and "." in s:
        s = s.replace(",", "") if s.rfind(".") > s.rfind(",") else s.replace(".", "").replace(",", ".")
    elif "," in s:
        s = s.replace(",", ".") if len(s.rsplit(",", 1)[1]) in (1, 2) else s.replace(",", "")
    try:
        return float(s)
    except ValueError:
        return None


def extract(node, specs, base_url: str) -> str:
    """First non-empty value of a fallback list of field selectors."""
    for spec in _sels(specs):
        spec = spec.strip()
        many = spec.startswith("all:")
        if many:
            spec = spec[4:].strip()
        sel, _, attr = spec.partition("@")
        sel, attr = sel.strip(), (attr.strip() or "text")
        try:
            found = node.select(sel) if sel else [node]
        except Exception:
            continue
        if not many:
            found = found[:1]
        vals = []
        for el in found:
            if attr == "text":
                v = el.get_text(" ", strip=True)
            elif attr == "html":
                v = el.decode_contents()
            else:
                v = el.get(attr) or ""
                if isinstance(v, list):
                    v = " ".join(v)
                if attr in ("href", "src") and v:
                    v = urljoin(base_url, v)
            if v:
                vals.append(re.sub(r"\s+", " ", v).strip())
        if vals:
            return ", ".join(vals)
    return ""


class Fetcher:
    """Polite page fetcher: http (requests) or the engine's browser."""

    def __init__(self, ctx):
        self.ctx = ctx
        self.requests_made = 0
        self.max_requests = int(_c(ctx, "politeness.max_requests_per_run", 300))
        self.delay = _c(ctx, "politeness.delay", [2, 5])
        self.ua = str(_c(ctx, "politeness.user_agent", "Mozilla/5.0 (compatible; kenso-data-harvester/1.0)"))
        self.robots: dict[str, RobotFileParser | None] = {}
        self.session = None
        if not NEEDS_BROWSER:
            import requests
            self.session = requests.Session()
            self.session.headers.update({"User-Agent": self.ua, "Accept-Language": "en-US,en;q=0.8"})

    def allowed(self, url: str) -> bool:
        if not _c(self.ctx, "politeness.respect_robots", True):
            return True
        host = "{0.scheme}://{0.netloc}".format(urlparse(url))
        if host not in self.robots:
            rp = RobotFileParser()
            try:
                import requests
                r = requests.get(host + "/robots.txt", headers={"User-Agent": self.ua}, timeout=15)
                rp.parse(r.text.splitlines() if r.status_code == 200 else [])
            except Exception:
                rp.parse([])
            self.robots[host] = rp
        return self.robots[host].can_fetch(self.ua, url)

    def _wait(self) -> None:
        if self.requests_made:
            lo, hi = (self.delay, self.delay) if isinstance(self.delay, (int, float)) else self.delay
            time.sleep(random.uniform(float(lo), float(hi)))

    def get(self, url: str, spec: dict) -> str:
        if self.requests_made >= self.max_requests:
            raise RuntimeError(f"politeness.max_requests_per_run ({self.max_requests}) reached - the rest waits for the next run")
        if not self.allowed(url):
            raise SkipJob(f"robots.txt of {urlparse(url).netloc} does not allow {url}")
        self._wait()
        self.requests_made += 1
        if NEEDS_BROWSER:
            return self._browser_get(url, spec)
        for attempt in range(3):
            r = self.session.get(url, timeout=30)
            if r.status_code in (429, 503):
                wait = float(r.headers.get("Retry-After", 30 * (attempt + 1)))
                self.ctx.log.info(f"  site says slow down ({r.status_code}) - waiting {wait:.0f}s")
                time.sleep(min(wait, 300))
                continue
            if r.status_code in (401, 403):
                raise SkipJob(f"{r.status_code} for {url}: the site refuses automated access - "
                              f"try harvest.mode: browser or ask the site owner")
            r.raise_for_status()
            if not r.encoding or r.encoding.lower() == "iso-8859-1":
                r.encoding = r.apparent_encoding
            return r.text
        raise RuntimeError(f"{url} kept answering 'too many requests'")

    def _browser_get(self, url: str, spec: dict) -> str:
        b = self.ctx.browser
        b.goto(url)
        if spec.get("wait_for"):
            b.wait_for(_sels(spec["wait_for"]), timeout=30_000)
        else:
            b.wait_idle(10_000)
        item_css = ", ".join(_sels(spec.get("item")))
        rounds = int(spec.get("scroll_rounds", 0) or 0)
        more = _sels(spec.get("load_more"))
        cap = int(_c(self.ctx, "politeness.max_items", 500))
        last = -1
        for _ in range(max(rounds, 30 if more else 0)):
            count = b.page.locator(item_css).count() if item_css else 0
            if count == last or count >= cap:
                break
            last = count
            if more and b.exists(more, timeout=1_500):
                b.click(more)
            elif rounds:
                b.page.mouse.wheel(0, 4000)
            else:
                break
            time.sleep(random.uniform(1.5, 3.0))
            b.wait_idle(5_000)
        return b.page.content()


def parse_list(html: str, url: str, spec: dict) -> tuple[list[dict], str]:
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html, "html.parser")
    nodes = []
    for sel in _sels(spec.get("item")):
        nodes = soup.select(sel)
        if nodes:
            break
    items = [{name: extract(n, fs, url) for name, fs in (spec.get("fields") or {}).items()} for n in nodes]
    nxt = extract(soup, spec.get("next_page"), url) if spec.get("next_page") else ""
    return items, nxt


def item_key(item: dict, spec: dict) -> str:
    keys = _sels(spec.get("key") or "url")
    raw = "|".join(str(item.get(k, "")) for k in keys)
    if not raw.strip("|"):
        raw = json.dumps(item, sort_keys=True)
    return raw if len(raw) <= 200 else hashlib.sha1(raw.encode()).hexdigest()


def compare(old: dict, items: list[dict], spec: dict, ctx, complete: bool) -> list[dict]:
    """Change events vs the previous run (new / price_drop / price_up / changed / gone)."""
    events = []
    price_f = spec.get("price_field") or ""
    drop_pct = float(_c(ctx, "alerts.price_drop_pct", 5))
    watch = _sels(spec.get("watch"))
    seen = set()
    for it in items:
        k = item_key(it, spec)
        seen.add(k)
        prev = (old.get(k) or {}).get("data")
        label = it.get(spec.get("label_field") or "title") or k
        if prev is None:
            events.append({"kind": "new", "key": k, "label": label, "field": "", "old": "", "new": ""})
            continue
        if price_f:
            a, b2 = number(prev.get(price_f)), number(it.get(price_f))
            if a and b2 is not None and a != b2:
                pct = (a - b2) / a * 100
                if pct >= drop_pct:
                    events.append({"kind": "price_drop", "key": k, "label": label, "field": price_f,
                                   "old": prev.get(price_f), "new": it.get(price_f), "pct": round(pct, 1)})
                elif pct <= -drop_pct and _c(ctx, "alerts.price_up", False):
                    events.append({"kind": "price_up", "key": k, "label": label, "field": price_f,
                                   "old": prev.get(price_f), "new": it.get(price_f), "pct": round(pct, 1)})
        for f in watch:
            if f != price_f and str(prev.get(f, "")) != str(it.get(f, "")):
                events.append({"kind": "changed", "key": k, "label": label, "field": f,
                               "old": prev.get(f, ""), "new": it.get(f, "")})
    if complete and _c(ctx, "alerts.gone", False):
        for k, rec in old.items():
            if k not in seen and not rec.get("gone"):
                events.append({"kind": "gone", "key": k, "label": (rec.get("data") or {}).get("title", k),
                               "field": "", "old": "", "new": ""})
    return events


def write_table(path: Path, rows: list[dict], fmt: str) -> list[Path]:
    fields = list(dict.fromkeys(k for r in rows for k in r))
    out = []
    if fmt in ("csv", "both"):
        p = path.with_suffix(".csv")
        with p.open("w", encoding="utf-8-sig", newline="") as fh:     # utf-8-sig: Excel shows accents right
            w = csv.DictWriter(fh, fieldnames=fields)
            w.writeheader()
            w.writerows(rows)
        out.append(p)
    if fmt in ("xlsx", "both"):
        from openpyxl import Workbook
        wb = Workbook()
        ws = wb.active
        ws.append(fields)
        for r in rows:
            ws.append([r.get(f, "") for f in fields])
        p = path.with_suffix(".xlsx")
        wb.save(p)
        out.append(p)
    return out


def push_sheet(ctx, target: str, rows: list[dict]) -> None:
    """Optional: replace a worksheet with the latest rows (gspread + service account)."""
    import os
    import gspread
    creds = os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON") or str(_c(ctx, "sheets.credentials", ""))
    if not creds:
        raise RuntimeError("sheets.enabled but GOOGLE_SERVICE_ACCOUNT_JSON is not set in .env")
    gc = gspread.service_account(filename=creds)
    key = str(_c(ctx, "sheets.spreadsheet", ""))
    sh = gc.open_by_url(key) if key.startswith("http") else gc.open_by_key(key)
    try:
        ws = sh.worksheet(target)
    except gspread.WorksheetNotFound:
        ws = sh.add_worksheet(title=target, rows=max(100, len(rows) + 10), cols=30)
    fields = list(dict.fromkeys(k for r in rows for k in r))
    ws.clear()
    ws.update([fields] + [[str(r.get(f, "")) for f in fields] for r in rows])


def safe_notify(ctx, text: str) -> None:
    """A ping must never fail a job (e.g. a Windows console that cannot print a currency sign)."""
    try:
        ctx.notify(text)
    except Exception as exc:  # noqa: BLE001
        ctx.log.warning(f"  notification failed ({type(exc).__name__}) - see output/changes.csv")


# ------------------------------------------------------------------ engine hooks
def setup(ctx) -> None:
    ctx.fetcher = Fetcher(ctx)
    if NEEDS_BROWSER:
        ctx.browser.page.on("dialog", lambda d: d.dismiss())


def process(job, ctx) -> dict | None:
    target = job.get("target") or job.id.split("@")[0]
    spec_name = job.get("spec") or target
    spec = (ctx.cfg.get("specs") or {}).get(spec_name)
    if not spec:
        raise ValueError(f"no spec '{spec_name}' under specs: in config.yaml")
    url = job["url"]
    max_pages = int(job.get("max_pages") or spec.get("max_pages") or _c(ctx, "politeness.max_pages", 10))
    max_items = int(_c(ctx, "politeness.max_items", 500))
    f = ctx.fetcher
    now = dt.datetime.now().isoformat(timespec="seconds")

    pages = []
    if spec.get("page_url"):                                    # numbered pages
        lo, hi = (spec.get("pages") or [1, max_pages])[:2]
        pages = [spec["page_url"].format(n=n) for n in range(int(lo), min(int(hi), int(lo) + max_pages - 1) + 1)]
    items, page_url, visited, complete = [], (pages[0] if pages else url), 0, True
    while page_url and visited < max_pages and len(items) < max_items:
        html = f.get(page_url, spec)
        visited += 1
        got, nxt = parse_list(html, page_url, spec)
        if not got and visited == 1:
            shot = ctx.browser.screenshot(f"{target}_empty") if NEEDS_BROWSER else None
            raise ValueError(f"no items found with {spec.get('item')} on {page_url}"
                             + (f" (see logs/{shot.name})" if shot else "") + " - the page layout changed? re-learn selectors")
        items += got
        ctx.log.info(f"  page {visited}: {len(got)} items ({len(items)} total)")
        page_url = pages[visited] if pages and visited < len(pages) else (nxt if not pages else "")
    if page_url:
        complete = False                                        # stopped by a cap - do not report "gone"
    items = items[:max_items]

    det = spec.get("detail") or {}
    if det.get("fields"):
        url_f = det.get("url_field", "url")
        cap = int(det.get("max_items", 50))
        for i, it in enumerate(items[:cap]):
            if not it.get(url_f):
                continue
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(f.get(it[url_f], det), "html.parser")
            for name, fs in det["fields"].items():
                it[name] = extract(soup, fs, it[url_f])
        if len(items) > cap:
            ctx.log.info(f"  detail pages: first {cap} items only (detail.max_items)")
    for it in items:
        it["fetched_at"] = now
        it["source_url"] = url

    state_f = ctx.root / "state" / f"items_{target}.json"
    old = json.loads(state_f.read_text(encoding="utf-8")) if state_f.exists() else {}
    first_run = not old
    events = compare(old, items, spec, ctx, complete)
    fmt = str(_c(ctx, "output.format", "csv"))
    stamp = dt.datetime.now().strftime("%Y-%m-%d_%H%M")
    files = write_table(ctx.out / f"{target}_latest", items, fmt)
    if _c(ctx, "output.snapshots", True):
        files += write_table(ctx.out / f"{target}_{stamp}", items, fmt)
    if ctx.dry_run:
        ctx.log.info(f"  dry run: {len(items)} items, {len(events)} change(s) - state not updated")
        return {"items": len(items), "dry_run": True}

    real = [] if (first_run and not _c(ctx, "alerts.on_first_run", False)) else events
    if real:
        ch = ctx.out / "changes.csv"
        new_file = not ch.exists()
        with ch.open("a", encoding="utf-8-sig", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=["at", "target", "kind", "label", "field", "old", "new", "pct", "key"],
                               extrasaction="ignore")
            if new_file:
                w.writeheader()
            for e in real:
                w.writerow({"at": now, "target": target, **e})
        kinds = set(_sels(_c(ctx, "alerts.notify_on", ["new", "price_drop"])))
        hits = [e for e in real if e["kind"] in kinds]
        if hits:
            lines = [f"{e['kind']}: {str(e['label'])[:60]}" + (f" {e['old']} -> {e['new']}" if e["old"] or e["new"] else "")
                     for e in hits[:8]]
            counts = ", ".join(f"{sum(1 for e in hits if e['kind'] == k)} {k}" for k in sorted({e['kind'] for e in hits}))
            safe_notify(ctx, f"{target}: {counts}\n" + "\n".join(lines) + ("\n... see output/changes.csv" if len(hits) > 8 else ""))
    if _c(ctx, "sheets.enabled", False):
        try:
            push_sheet(ctx, target, items)
        except Exception as exc:
            ctx.log.warning(f"  google sheets update failed: {exc}")
    for it in items:                                            # update memory last (crash = alerts again, never lost)
        k = item_key(it, spec)
        rec = old.get(k) or {"first_seen": now}
        rec.update(data=it, last_seen=now, gone=False)
        old[k] = rec
    for e in events:
        if e["kind"] == "gone":
            old[e["key"]]["gone"] = True
    state_f.write_text(json.dumps(old, ensure_ascii=False, indent=1), encoding="utf-8")
    summary = {k: sum(1 for e in real if e["kind"] == k) for k in ("new", "price_drop", "changed", "gone")}
    changes = ", ".join(f"{v} {k}" for k, v in summary.items() if v) or "no changes"
    ctx.log.info(f"  {len(items)} items -> {files[0].name}; "
                 + ("first run: baseline saved, no alerts" if first_run else changes))
    return {"items": len(items), "pages": visited, "file": str(files[0]), **summary}


def doctor(cfg):
    out = []
    specs = cfg.get("specs") or {}
    out.append((bool(specs), f"specs: {', '.join(specs) or 'none'}", "add a spec under specs: in config.yaml"))
    delay = cfg.get_path("politeness.delay", [2, 5])
    lo = delay if isinstance(delay, (int, float)) else delay[0]
    out.append((float(lo) >= 1, f"politeness.delay: {delay}", "keep at least 1-2 seconds between requests"))
    return out
