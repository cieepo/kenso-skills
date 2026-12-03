"""caption-writer engine - captions, titles and hashtags for every row of jobs.csv.

All pending rows are written in ONE batch before the run (templates = no AI at all;
ai = one call per 40 rows), then each job just saves its texts:
    output/captions.csv                       every caption (posters read this)
    output/<id>_<lang>_<platform>.txt         one file per caption
    <sidecar_dir>/<id>.txt (+ .json youtube)  next to the matching video/image of an inbox engine

Needs captions.py, caption_templates.json and banned_words.txt (skills/caption-writer)
next to this file.
"""
from __future__ import annotations

import csv
from pathlib import Path

from kenso_kit.jobs import JobQueue

import captions  # copied from skills/caption-writer/scripts/captions.py

NEEDS_BROWSER = False
REQUIRES: list[str] = []
_CACHE: dict[str, list[dict]] = {}
_NEW: list[dict] = []


def _c(ctx) -> dict:
    return ctx.cfg.get("captions") or {}


def _platforms(c) -> list[str]:
    p = c.get("platforms", ["tiktok"])
    return p if isinstance(p, list) else str(p).split(",")


def doctor(cfg):
    root = Path(cfg.get("_root", "."))
    for name in ("caption_templates.json", "banned_words.txt"):
        yield ((root / name).exists(), name, f"copy skills/caption-writer/templates/{name} here")
    c = cfg.get("captions") or {}
    if c.get("mode") == "ai":
        from kenso_kit import ai
        have = ai.available()
        yield (bool(have), f"AI provider: {', '.join(have) or 'none'} (falls back to templates)",
               "install Claude Code, or set OPENAI_API_KEY / GEMINI_API_KEY in .env, or run Ollama")


def _generate(rows, ctx) -> list[dict]:
    c = _c(ctx)
    langs = c.get("langs")
    return captions.generate(
        rows, platforms=_platforms(c), langs=(langs if isinstance(langs, list) else str(langs).split(",")) if langs
        else None, mode=c.get("mode", "template"), templates=str(ctx.root / "caption_templates.json"),
        banned=str(ctx.root / "banned_words.txt"), tone=c.get("tone", ""), niche=c.get("niche", ""),
        cta_mode=c.get("cta", "auto"), chunk=int(c.get("chunk", 40)), log=ctx.log.info)


def setup(ctx) -> None:
    """Write captions for all pending rows at once (one AI call per 40 rows, or none)."""
    q = ctx.cfg.get("queue") or {}
    queue = JobQueue(q.get("source", "jobs.csv"), root=ctx.root, id_field=q.get("id_field", "id"), persist=False)
    jobs = queue.pending()
    if getattr(ctx.args, "only", None):
        jobs = [j for j in queue.jobs() if j.id == ctx.args.only]
    limit = ctx.args.limit if getattr(ctx.args, "limit", None) else (1 if getattr(ctx.args, "once", False) else
                                                                    (ctx.cfg.get("limits") or {}).get("per_run"))
    if limit:
        jobs = jobs[: int(limit)]
    if not jobs:
        return
    rows = [dict(j.data, id=j.id) for j in jobs]
    for r in _generate(rows, ctx):
        _CACHE.setdefault(r["id"], []).append(r)


def process(job, ctx) -> dict | None:
    c = _c(ctx)
    results = _CACHE.get(job.id) or _generate([dict(job.data, id=job.id)], ctx)
    for r in results:
        ctx.log.info(f"  {r['platform']}/{r['lang']}: {r['full_text'][:70]!r}" + (f"  ({r['problems']})"
                                                                                    if r["problems"] else ""))
    if ctx.dry_run:
        return None
    ctx.out.mkdir(exist_ok=True)
    for r in results:
        (ctx.out / f"{r['id']}_{r['lang']}_{r['platform']}.txt").write_text(r["full_text"], encoding="utf-8")
    if c.get("sidecar_dir"):
        folder = Path(c["sidecar_dir"])
        folder = folder if folder.is_absolute() else ctx.root / folder
        captions.write_sidecars(results, folder, platform=c.get("sidecar_platform") or None,
                                all_ids=bool(c.get("sidecar_all", False)), overwrite=bool(c.get("overwrite", False)))
    _NEW.extend(results)
    return {"platforms": sorted({r["platform"] for r in results}), "problems": sum(bool(r["problems"]) for r in results)}


def teardown(ctx) -> None:
    """Merge this run's captions into output/captions.csv (one row per id + lang + platform)."""
    if not _NEW or ctx.dry_run:
        return
    out = ctx.out / "captions.csv"
    rows: dict[tuple, dict] = {}
    if out.exists():
        with out.open(encoding="utf-8-sig", newline="") as fh:
            for r in csv.DictReader(fh):
                rows[(r["id"], r["lang"], r["platform"])] = r
    for r in _NEW:
        rows[(r["id"], r["lang"], r["platform"])] = r
    captions.write_csv(list(rows.values()), out)
    ctx.log.info(f"  {len(_NEW)} caption(s) saved to {out.name}")
