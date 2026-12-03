#!/usr/bin/env python3
"""caption-writer - titles, captions, hashtags and descriptions in bulk, near-zero usage.

Two modes:
  template  spintax templates + your columns, no AI at all (free, instant, deterministic per id)
  ai        ONE batched AI call per 40 items (kenso_kit.ai: claude CLI / OpenAI / Gemini / Ollama),
            falls back to templates when no AI is available

Then deterministic clean-up: platform limits, hashtag rules, banned words, CTA, multi-language.

    python captions.py products.csv --out captions.csv --platforms tiktok,instagram,youtube
    python captions.py products.csv --out captions.csv --mode ai --tone "casual, Gen Z" --langs en,pl
    python captions.py products.csv --out captions.csv --sidecar-dir ../tiktok-poster/inbox
    python captions.py --check "Best price guaranteed! #ad" --platform tiktok
    python captions.py --spin "{Hi|Hello} {name}" --field name=Ana --seed P1

Input csv: one row per item, column `id` required, any other columns are fields for templates
and context for AI (product, benefit, price, niche, lang, platform, hashtags, cta ...).
Output csv: id, lang, platform, title, caption, hashtags, description, full_text, chars, problems.
Built with kenso-skills - https://github.com/cieepo/kenso-skills
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import random
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

# Platform rules (verify yearly - see references/platform-limits.md).
LIMITS = {
    "tiktok": dict(caption=4000, visible=150, hashtags=5, title=0, description=0),
    "instagram": dict(caption=2200, visible=125, hashtags=5, title=0, description=0),
    "youtube": dict(caption=0, visible=0, hashtags=3, title=100, description=5000),
    "facebook": dict(caption=5000, visible=125, hashtags=3, title=0, description=0),
    "x": dict(caption=280, visible=280, hashtags=2, title=0, description=0),
}
ALIASES = {"ig": "instagram", "reels": "instagram", "shorts": "youtube", "yt": "youtube", "twitter": "x", "fb": "facebook"}


def find_data(name: str, explicit: str | None = None) -> Path | None:
    for cand in ([Path(explicit)] if explicit else []) + [Path.cwd() / name, HERE / name,
                                                          HERE.parent / "templates" / name]:
        if cand and cand.exists():
            return cand
    return None


# --------------------------------------------------------------------------- spintax + fields
SPIN_RE = re.compile(r"\{([^{}]*\|[^{}]*)\}")
FIELD_RE = re.compile(r"\{([a-zA-Z_][a-zA-Z0-9_]*)\}")


def rng_for(*keys) -> random.Random:
    seed = hashlib.sha1("|".join(map(str, keys)).encode()).hexdigest()
    return random.Random(int(seed[:12], 16))


def spin(text: str, rnd: random.Random) -> str:
    """'{Hi|Hello} there' -> 'Hello there'. Nested spintax works (innermost first)."""
    while True:
        new = SPIN_RE.sub(lambda m: rnd.choice(m.group(1).split("|")), text)
        if new == text:
            return new
        text = new


def fill(text: str, fields: dict) -> str:
    def rep(m):
        v = fields.get(m.group(1))
        return str(v) if v not in (None, "") else ""
    out = FIELD_RE.sub(rep, text)
    out = re.sub(r"[ \t]{2,}", " ", out)
    return re.sub(r"\s+([,.!?])", r"\1", out).strip()


# --------------------------------------------------------------------------- hashtags / banned / limits
def norm_tag(tag: str) -> str:
    t = re.sub(r"[^\w]", "", tag.strip().lstrip("#"), flags=re.UNICODE)
    return f"#{t}" if t else ""


def parse_tags(value) -> list[str]:
    if not value:
        return []
    items = value if isinstance(value, list) else re.split(r"[\s,;]+", str(value))
    out, seen = [], set()
    for it in items:
        t = norm_tag(it)
        if t and t.lower() not in seen:
            seen.add(t.lower())
            out.append(t)
    return out


def load_banned(path: str | Path | None) -> list[tuple[re.Pattern, str]]:
    """banned_words.txt lines: 'word' (flag + remove) or 'word => replacement'. # = comment."""
    p = find_data("banned_words.txt", str(path) if path else None)
    rules = []
    if not p:
        return rules
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip() if not line.strip().startswith("#") else ""
        if not line:
            continue
        word, _, repl = line.partition("=>")
        word = word.strip()
        if word:
            rules.append((re.compile(r"(?<!\w)" + re.escape(word) + r"(?!\w)", re.I), repl.strip()))
    return rules


def apply_banned(text: str, rules) -> tuple[str, list[str]]:
    hits = []
    for pat, repl in rules:
        if pat.search(text):
            hits.append(pat.pattern.replace("(?<!\\w)", "").replace("(?!\\w)", "").replace("\\", ""))
            text = pat.sub(repl, text)
    text = re.sub(r"[ \t]{2,}", " ", text)
    text = re.sub(r"\s+([,.!?])", r"\1", text).strip()
    if hits:  # re-capitalise sentence starts that lost their first word
        text = re.sub(r"(^|[.!?]\s+|\n)([a-z])", lambda m: m.group(1) + m.group(2).upper(), text)
    return text, hits


def cut_words(text: str, limit: int) -> str:
    if not limit or len(text) <= limit:
        return text
    cut = text[: limit - 1].rsplit(" ", 1)[0].rstrip(",;:-")
    return cut + "…"


# --------------------------------------------------------------------------- templates mode
def load_templates(path: str | None = None) -> dict:
    p = find_data("caption_templates.json", path)
    if not p:
        raise FileNotFoundError("caption_templates.json not found (copy it from skills/caption-writer/templates)")
    return json.loads(p.read_text(encoding="utf-8"))


def from_template(row: dict, platform: str, lang: str, tpl: dict) -> dict:
    t = tpl.get(lang) or tpl.get(lang.split("-")[0]) or tpl["en"]
    rnd = rng_for(row["id"], platform, lang)
    fields = dict(row)
    pick = lambda key: spin(rnd.choice(t[key]), rnd) if t.get(key) else ""  # noqa: E731
    cap_key = f"caption_{platform}" if t.get(f"caption_{platform}") else "caption"
    out = {"caption": fill(pick(cap_key), fields)}
    if platform == "youtube":
        out["title"] = fill(pick("title"), fields)
        out["description"] = fill(pick("description") or pick("caption"), fields)
    base_tags = list(t.get("hashtags", []))
    rnd.shuffle(base_tags)
    out["hashtags"] = base_tags
    return out


# --------------------------------------------------------------------------- AI mode
def ai_batch(rows: list[dict], platform: str, lang: str, *, tone: str = "", niche: str = "", chunk: int = 40,
             extra: str = "", provider: str = "auto") -> list[dict]:
    """One AI call per `chunk` rows. Returns [{caption, hashtags, title, description}] in order."""
    try:
        from kenso_kit import ai
    except ImportError:
        sys.path.insert(0, str(HERE.parent.parent / "automate" / "kit"))
        from kenso_kit import ai  # type: ignore
    lim = LIMITS[platform]
    want = ('{"title": max %d chars, "description": 2-4 short lines, "hashtags": [3 tags]}' % lim["title"]
            if platform == "youtube" else
            '{"caption": hook first, max %d chars before hashtags, "hashtags": [%d tags]}' % (lim["visible"] + 60,
                                                                                            lim["hashtags"]))
    instr = (f"You write {platform} post copy in language '{lang}'. Tone: {tone or 'natural, friendly, not salesy'}."
             f" Niche: {niche or 'general'}. For each item return a JSON object {want}. Rules: first words are the "
             f"hook, no false claims, no medical/financial promises, no 'link in bio' for TikTok Shop, no prices "
             f"unless given, max 1-2 emoji, hashtags specific to the item (mix 1 broad + niche ones). {extra}")
    out: list[dict] = []
    for i in range(0, len(rows), chunk):
        part = rows[i:i + chunk]
        items = "\n".join(f"{n}. " + json.dumps({k: v for k, v in r.items() if v and not k.startswith("_")},
                                                ensure_ascii=False) for n, r in enumerate(part, 1))
        res = ai.ask_json(f"{instr}\n\nItems:\n{items}\n\nReturn a JSON array of exactly {len(part)} objects, "
                          f"same order.", provider=provider)
        if not isinstance(res, list) or len(res) != len(part):
            raise RuntimeError(f"AI returned {len(res) if isinstance(res, list) else 'no list'} for {len(part)} items")
        out += [r if isinstance(r, dict) else {"caption": str(r)} for r in res]
    return out


# --------------------------------------------------------------------------- finish
def finish(row: dict, raw: dict, platform: str, lang: str, *, tpl: dict, banned, cta_mode: str = "auto",
           max_tags: int | None = None) -> dict:
    lim = LIMITS[platform]
    rnd = rng_for(row["id"], platform, lang, "cta")
    t = tpl.get(lang) or tpl.get(lang.split("-")[0]) or tpl.get("en", {})
    problems: list[str] = []
    tags = parse_tags(row.get("hashtags")) + parse_tags(raw.get("hashtags"))
    tags = parse_tags(tags)[: (max_tags or lim["hashtags"])]
    cap = re.sub(r"\s*#\w+", "", str(raw.get("caption", ""))).strip()  # hashtags go in their own field
    cta = row.get("cta") or (spin(rnd.choice(t["cta"]), rnd) if cta_mode != "off" and t.get("cta") else "")
    if cta and cta_mode != "off" and cta.lower() not in cap.lower():
        cap = f"{cap}\n{cta}" if cap else cta
    title = str(raw.get("title", "")).strip()
    desc = str(raw.get("description", "")).strip()
    hits: list[str] = []
    cap, h = apply_banned(cap, banned)
    hits += h
    title, h = apply_banned(title, banned)
    hits += h
    desc, h = apply_banned(desc, banned)
    hits += h
    tags = [x for x in tags if not any(p.search(x.lstrip("#")) for p, _ in banned)]
    if hits:
        problems.append("banned words removed: " + ", ".join(sorted(set(hits))))
    tag_str = " ".join(tags)
    if platform == "youtube":
        if not title:
            title = cut_words(cap.split("\n")[0], lim["title"])
        if len(title) > lim["title"]:
            problems.append(f"title cut to {lim['title']} chars")
            title = cut_words(title, lim["title"])
        desc = desc or cap
        full = f"{desc}\n\n{tag_str}".strip()
        if len(full) > lim["description"]:
            desc = cut_words(desc, lim["description"] - len(tag_str) - 2)
            full = f"{desc}\n\n{tag_str}".strip()
            problems.append("description cut")
        caption = ""
    else:
        room = lim["caption"] - len(tag_str) - 2
        if len(cap) > room:
            cap = cut_words(cap, room)
            problems.append(f"caption cut to fit {lim['caption']} chars")
        first = cap.split("\n")[0]
        if lim["visible"] and len(first) > lim["visible"]:
            problems.append(f"hook line {len(first)} chars - only ~{lim['visible']} show before 'more'")
        caption = cap
        full = f"{cap}\n\n{tag_str}".strip() if tag_str else cap
    return {"id": row["id"], "lang": lang, "platform": platform, "title": title, "caption": caption,
            "hashtags": tag_str, "description": desc if platform == "youtube" else "", "full_text": full,
            "chars": len(full), "problems": "; ".join(problems)}


def generate(rows: list[dict], *, platforms: list[str], langs: list[str] | None = None, mode: str = "template",
             templates: str | None = None, banned: str | None = None, tone: str = "", niche: str = "",
             cta_mode: str = "auto", chunk: int = 40, provider: str = "auto", log=print) -> list[dict]:
    tpl = load_templates(templates)  # AI mode uses it for CTAs and as the fallback
    rules = load_banned(banned)
    results = []
    platforms = [ALIASES.get(p.strip().lower(), p.strip().lower()) for p in platforms if p.strip()]
    for platform in platforms:
        if platform not in LIMITS:
            raise ValueError(f"unknown platform {platform} (use {', '.join(LIMITS)})")
        groups: dict[str, list[dict]] = {}
        for r in rows:
            for lang in (langs or [r.get("lang") or "en"]):
                groups.setdefault(lang, []).append(r)
        for lang, group in groups.items():
            raws = None
            if mode == "ai":
                try:
                    raws = ai_batch(group, platform, lang, tone=tone, niche=niche, chunk=chunk, provider=provider)
                    log(f"  ai: {len(group)} {platform}/{lang} item(s) in {-(-len(group) // chunk)} call(s)")
                except Exception as exc:  # no AI available or bad answer -> templates, never stop
                    log(f"  ai failed ({str(exc)[:120]}) - using templates for {platform}/{lang}")
            if raws is None:
                raws = [from_template(r, platform, lang, tpl) for r in group]
            for r, raw in zip(group, raws):
                results.append(finish(r, raw, platform, lang, tpl=tpl, banned=rules, cta_mode=cta_mode))
    return results


# --------------------------------------------------------------------------- io
def read_rows(path: str | Path) -> list[dict]:
    p = Path(path)
    if p.suffix.lower() in (".xlsx", ".xlsm"):
        from openpyxl import load_workbook
        ws = load_workbook(p, read_only=True, data_only=True).worksheets[0]
        rows = list(ws.iter_rows(values_only=True))
        head = [str(h or "").strip() for h in rows[0]]
        data = [{head[i]: ("" if v is None else str(v).strip()) for i, v in enumerate(r) if i < len(head)}
                for r in rows[1:]]
    else:
        with p.open(encoding="utf-8-sig", newline="") as fh:
            sample = fh.read(4096)
            fh.seek(0)
            try:
                dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
            except csv.Error:
                dialect = csv.excel
            data = [{(k or "").strip(): (v or "").strip() for k, v in r.items() if k}
                    for r in csv.DictReader(fh, dialect=dialect)]
    return [r for r in data if r.get("id") and not r["id"].startswith("#")]


FIELDS = ["id", "lang", "platform", "title", "caption", "hashtags", "description", "full_text", "chars", "problems"]


def write_csv(results: list[dict], out: str | Path) -> Path:
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8-sig", newline="") as fh:  # utf-8-sig: Excel shows emoji/accents right
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        w.writeheader()
        for r in results:
            w.writerow({k: r.get(k, "") for k in FIELDS})
    return out


def write_sidecars(results: list[dict], folder: str | Path, *, platform: str | None = None, all_ids: bool = False,
                   overwrite: bool = False) -> list[Path]:
    """inbox/ engines: <media>.txt = caption (+hashtags); youtube also <media>.json {title, description}."""
    folder = Path(folder)
    media = {p.stem: p for p in folder.iterdir() if p.is_file() and p.suffix.lower() not in (".txt", ".json")} \
        if folder.exists() else {}
    written = []
    for r in results:
        if platform and r["platform"] != platform:
            continue
        # media named "<id>.mp4" or by the naming convention "<id>_<lang>_..._<WxH>.mp4" (same language)
        stems = [s for s in media if s == r["id"] or (s.startswith(r["id"] + "_") and
                                                     (f"_{r['lang']}_" in s[len(r['id']):] or s.count("_") < 2))]
        if not stems and all_ids:
            stems = [r["id"]]
        for stem in stems:
            txt = folder / f"{stem}.txt"
            if txt.exists() and not overwrite:
                continue
            folder.mkdir(parents=True, exist_ok=True)
            txt.write_text(r["full_text"], encoding="utf-8")
            written.append(txt)
            if r["platform"] == "youtube":
                js = folder / f"{stem}.json"
                if overwrite or not js.exists():
                    js.write_text(json.dumps({"title": r["title"], "description": r["full_text"]},
                                             ensure_ascii=False, indent=1), encoding="utf-8")
                    written.append(js)
    return written


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input", nargs="?", help="csv/xlsx with an id column")
    ap.add_argument("--out", default="captions.csv")
    ap.add_argument("--platforms", default="tiktok", help="tiktok,instagram,youtube,facebook,x")
    ap.add_argument("--langs", default=None, help="en,pl (default: each row's lang column, else en)")
    ap.add_argument("--mode", default="template", choices=["template", "ai"])
    ap.add_argument("--templates", default=None, help="caption_templates.json")
    ap.add_argument("--banned", default=None, help="banned_words.txt")
    ap.add_argument("--tone", default="")
    ap.add_argument("--niche", default="")
    ap.add_argument("--cta", default="auto", choices=["auto", "off"])
    ap.add_argument("--chunk", type=int, default=40, help="items per AI call")
    ap.add_argument("--provider", default="auto", help="claude | openai | gemini | ollama | auto")
    ap.add_argument("--sidecar-dir", default=None, help="write <id>.txt next to matching media files")
    ap.add_argument("--sidecar-platform", default=None)
    ap.add_argument("--sidecar-all", action="store_true", help="write sidecars even without a media file")
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--check", default=None, help="check one text against banned words + limits")
    ap.add_argument("--platform", default="tiktok")
    ap.add_argument("--spin", default=None, help="expand one spintax string")
    ap.add_argument("--field", action="append", default=[], help="name=value for --spin")
    ap.add_argument("--seed", default="x")
    a = ap.parse_args(argv)

    if a.spin:
        fields = dict(f.split("=", 1) for f in a.field)
        print(fill(spin(a.spin, rng_for(a.seed)), fields))
        return 0
    if a.check:
        p = ALIASES.get(a.platform, a.platform)
        text, hits = apply_banned(a.check, load_banned(a.banned))
        lim = LIMITS[p]
        tags = re.findall(r"#\w+", a.check)
        print(f"chars {len(a.check)} / {lim['caption'] or lim['description']}, hashtags {len(tags)} / {lim['hashtags']}")
        print("banned: " + (", ".join(hits) if hits else "none"))
        print("clean : " + text)
        return 1 if hits else 0
    if not a.input:
        ap.error("give an input csv")
    rows = read_rows(a.input)
    res = generate(rows, platforms=a.platforms.split(","), langs=a.langs.split(",") if a.langs else None,
                   mode=a.mode, templates=a.templates, banned=a.banned, tone=a.tone, niche=a.niche, cta_mode=a.cta,
                   chunk=a.chunk, provider=a.provider)
    write_csv(res, a.out)
    print(f"{len(res)} caption(s) -> {a.out}")
    if a.sidecar_dir:
        got = write_sidecars(res, a.sidecar_dir, platform=a.sidecar_platform, all_ids=a.sidecar_all,
                             overwrite=a.overwrite)
        print(f"{len(got)} sidecar file(s) in {a.sidecar_dir}")
    bad = [r for r in res if r["problems"]]
    for r in bad[:10]:
        print(f"  note {r['id']}/{r['platform']}: {r['problems']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
