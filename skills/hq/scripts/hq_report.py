#!/usr/bin/env python3
"""hq_report.py - status of every kenso engine, no AI, no tokens.

Scans ~/kenso-automations/<engine>/ (every folder with main.py):
  state/state.json  -> done / failed / pending / skipped, done today, done this week, last errors
  logs/             -> last run time, last run result, "HUMAN NEEDED" in the last run, failure artifacts
  jobs.csv | inbox/ -> how many jobs are waiting (approximate for xlsx)
  state/last_run.json (optional, if the engine writes it) -> exit code of the last run
and HQ.md -> registered / unregistered engines.

Usage:
    python hq_report.py                       print the report
    python hq_report.py --write               also refresh the auto block in HQ.md (registry table untouched)
    python hq_report.py --write --status-files   also refresh the auto block in each engine's STATUS.md
    python hq_report.py --json                machine-readable output
    python hq_report.py --init                create _shared/hq/ notes + missing STATUS.md files from templates
    python hq_report.py --root PATH           another workspace (default ~/kenso-automations)
    python hq_report.py --stale-days 3        flag engines with no activity for N days (default 3)

Exit code: 0 = nothing needs attention, 1 = at least one engine needs attention.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import re
import sys
from pathlib import Path

START, END = "<!-- kenso:status:start -->", "<!-- kenso:status:end -->"
TEMPLATES = Path(__file__).resolve().parent.parent / "templates"
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def parse_ts(value: str | None) -> dt.datetime | None:
    if not value:
        return None
    try:
        return dt.datetime.fromisoformat(value)
    except ValueError:
        return None


def ago(ts: dt.datetime | None, now: dt.datetime) -> str:
    if ts is None:
        return "never"
    secs = (now - ts).total_seconds()
    if secs < 90:
        return "just now"
    if secs < 3600:
        return f"{int(secs // 60)} min ago"
    if secs < 86400:
        return f"{int(secs // 3600)} h ago"
    return f"{int(secs // 86400)} d ago"


def load_json(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def engine_name(folder: Path) -> str:
    cfg = folder / "config.yaml"
    if cfg.exists():
        m = re.search(r"^\s*name:\s*([^\s#]+)", cfg.read_text(encoding="utf-8", errors="replace"), re.M)
        if m:
            return m.group(1).strip("\"'")
    return folder.name


def _finished_ids(folder: Path) -> set[str]:
    """Job ids the engine will not pick up again (done / skipped)."""
    try:
        data = json.loads((folder / "state" / "state.json").read_text(encoding="utf-8"))
        return {jid for jid, rec in data.get("jobs", {}).items() if rec.get("status") in ("done", "skipped")}
    except Exception:
        return set()


def count_queue(folder: Path) -> tuple[int | None, str]:
    """Jobs still waiting: queue entries minus done/skipped ones (comment rows '#...' ignored)."""
    cfg = folder / "config.yaml"
    source = "jobs.csv"
    if cfg.exists():
        m = re.search(r"^\s*source:\s*([^\s#]+)", cfg.read_text(encoding="utf-8", errors="replace"), re.M)
        if m:
            source = m.group(1).strip("\"'")
    p = folder / source
    finished = _finished_ids(folder)
    try:
        ids: list[str] = []
        if p.is_dir():
            sidecars = {".txt", ".json", ".srt", ".ass", ".vtt"}
            ids = [x.stem if x.is_file() else x.name for x in p.iterdir()
                   if not x.name.startswith((".", "~")) and (x.is_dir() or x.suffix.lower() not in sidecars)]
        elif p.suffix.lower() == ".csv" and p.exists():
            with p.open(encoding="utf-8-sig", newline="") as fh:
                ids = [str(r.get("id") or "").strip() for r in csv.DictReader(fh)]
        elif p.suffix.lower() == ".xlsx" and p.exists():
            import openpyxl  # optional
            ws = openpyxl.load_workbook(p, read_only=True).active
            rows = list(ws.iter_rows(values_only=True))
            col = [str(h).strip().lower() if h else "" for h in rows[0]].index("id") if rows else 0
            ids = [str(r[col] or "").strip() for r in rows[1:]]
        else:
            return None, source
        return sum(1 for i in ids if i and not i.startswith("#") and i not in finished), source
    except Exception:
        return None, source


def last_run_info(folder: Path) -> dict:
    info = {"last_run": None, "human_needed": False, "exit_code": None, "last_line": ""}
    logs = folder / "logs"
    runs = sorted(logs.glob("run_*.log")) if logs.exists() else []
    if runs:
        newest = runs[-1]
        info["last_run"] = dt.datetime.fromtimestamp(newest.stat().st_mtime)
        try:
            lines = newest.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            lines = []
        tail = lines[-80:]
        last_human = max((i for i, ln in enumerate(tail) if "HUMAN NEEDED" in ln), default=-1)
        last_done = max((i for i, ln in enumerate(tail) if re.search(r"\] done", ln)), default=-1)
        info["human_needed"] = last_human > last_done  # stopped for a human and nothing succeeded after
        summaries = [ln for ln in lines if "summary:" in ln]
        info["last_line"] = (summaries[-1] if summaries else (lines[-1] if lines else ""))[:160]
    lr = load_json(folder / "state" / "last_run.json")
    if lr:
        info["exit_code"] = lr.get("exit_code")
        ts = parse_ts(lr.get("finished") or lr.get("time"))
        if ts and (info["last_run"] is None or ts > info["last_run"]):
            info["last_run"] = ts
    return info


def scan_engine(folder: Path, now: dt.datetime, stale_days: int) -> dict:
    state = load_json(folder / "state" / "state.json")
    jobs = state.get("jobs", {}) if isinstance(state, dict) else {}
    today = now.date()
    week_ago = now - dt.timedelta(days=7)
    counts = {"done": 0, "failed": 0, "pending": 0, "skipped": 0}
    done_today = done_week = 0
    last_activity = None
    failed = []
    for jid, rec in jobs.items():
        st = rec.get("status", "pending")
        counts[st] = counts.get(st, 0) + 1
        ts = parse_ts(rec.get("updated")) or parse_ts(rec.get("done_at"))
        if ts and (last_activity is None or ts > last_activity):
            last_activity = ts
        if st == "done":
            d = parse_ts(rec.get("done_at"))
            if d:
                done_today += d.date() == today
                done_week += d >= week_ago
        elif st == "failed":
            failed.append((jid, (rec.get("error") or "")[:110], rec.get("attempts", 0)))
    queued, source = count_queue(folder)
    waiting = None
    if queued is not None:
        waiting = max(queued - counts["done"] - counts["skipped"], 0)
    run = last_run_info(folder)
    artifacts = sorted((folder / "logs").glob("fail_*.txt"), key=lambda p: p.stat().st_mtime, reverse=True) \
        if (folder / "logs").exists() else []
    recent_fail_files = [p.name for p in artifacts if (now - dt.datetime.fromtimestamp(p.stat().st_mtime)).days < 7]
    last_seen = max([t for t in (last_activity, run["last_run"]) if t], default=None)

    reasons = []
    if run["human_needed"] or run["exit_code"] == 2:
        reasons.append("human needed (login / CAPTCHA / verification)")
    if run["exit_code"] == 3:
        reasons.append("config error")
    if counts["failed"]:
        reasons.append(f"{counts['failed']} failed job(s)")
    if waiting and last_seen and (now - last_seen).days >= stale_days:
        reasons.append(f"{waiting} waiting but no activity for {(now - last_seen).days} d")
    return {
        "engine": engine_name(folder), "folder": str(folder), "counts": counts, "done_today": done_today,
        "done_week": done_week, "waiting": waiting, "queue_source": source, "last_run": run["last_run"],
        "last_activity": last_activity, "human_needed": run["human_needed"] or run["exit_code"] == 2,
        "exit_code": run["exit_code"], "failed": failed[:5], "fail_files": recent_fail_files[:3],
        "last_line": run["last_line"], "attention": reasons,
        "has_status_md": (folder / "STATUS.md").exists(), "has_automation_md": (folder / "AUTOMATION.md").exists(),
    }


def read_registry(hq: Path) -> dict[str, dict]:
    reg: dict[str, dict] = {}
    if not hq.exists():
        return reg
    text = re.sub(re.escape(START) + r".*?" + re.escape(END), "", hq.read_text(encoding="utf-8", errors="replace"), flags=re.S)
    for line in text.splitlines():
        if not line.startswith("|") or line.startswith("|---") or line.lower().startswith("| engine"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) >= 5 and cells[0]:
            reg[cells[0]] = {"what": cells[1], "runs": cells[2], "status": cells[3], "folder": cells[4].strip("`")}
    return reg


def render_table(rows: list[dict], now: dt.datetime) -> str:
    head = "| Engine | Today | 7 days | Waiting | Failed | Last run | State |\n|---|---|---|---|---|---|---|\n"
    body = []
    for r in rows:
        state = "NEEDS YOU: " + "; ".join(r["attention"]) if r["attention"] else "ok"
        waiting = "?" if r["waiting"] is None else str(r["waiting"])
        body.append(f"| {r['engine']} | {r['done_today']} | {r['done_week']} | {waiting} | "
                    f"{r['counts']['failed']} | {ago(r['last_run'], now)} | {state} |")
    return head + "\n".join(body)


def render_block(rows: list[dict], extra: list[str], now: dt.datetime) -> str:
    lines = [START, f"## Live status (auto, {now:%Y-%m-%d %H:%M}) - refresh: `python hq_report.py --write`", "",
             render_table(rows, now) if rows else "_no engines found_"]
    if extra:
        lines += ["", "Notes:"] + [f"- {e}" for e in extra]
    lines.append(END)
    return "\n".join(lines)


def replace_block(path: Path, block: str, default_header: str = "") -> None:
    text = path.read_text(encoding="utf-8") if path.exists() else default_header
    if START in text and END in text:
        text = re.sub(re.escape(START) + r".*?" + re.escape(END), lambda _m: block, text, flags=re.S)
    else:
        text = text.rstrip() + "\n\n" + block + "\n"
    path.write_text(text, encoding="utf-8")


def engine_block(r: dict, now: dt.datetime) -> str:
    c = r["counts"]
    lines = [START, f"## Live status (auto, {now:%Y-%m-%d %H:%M})",
             f"- done today {r['done_today']}, last 7 days {r['done_week']}, total {c['done']}; "
             f"failed {c['failed']}, skipped {c['skipped']}, waiting {'?' if r['waiting'] is None else r['waiting']}",
             f"- last run: {ago(r['last_run'], now)}" + (f" - {r['last_line'].strip()}" if r["last_line"] else "")]
    if r["attention"]:
        lines.append("- NEEDS ATTENTION: " + "; ".join(r["attention"]))
    for jid, err, att in r["failed"]:
        lines.append(f"- failed `{jid}` (attempts {att}): {err}")
    if r["fail_files"]:
        lines.append("- recent failure artifacts: " + ", ".join(r["fail_files"]))
    lines.append(END)
    return "\n".join(lines)


def init_notes(root: Path, engines: list[Path]) -> list[str]:
    made = []
    hq_dir = root / "_shared" / "hq"
    (hq_dir / "reviews").mkdir(parents=True, exist_ok=True)
    for name in ("decisions.md", "models.md", "usage-log.md", "ideas.md"):
        dst = hq_dir / name
        if not dst.exists() and (TEMPLATES / name).exists():
            dst.write_text((TEMPLATES / name).read_text(encoding="utf-8"), encoding="utf-8")
            made.append(str(dst))
    tpl = TEMPLATES / "STATUS.md"
    for folder in engines:
        dst = folder / "STATUS.md"
        if not dst.exists() and tpl.exists():
            text = tpl.read_text(encoding="utf-8").replace("__ENGINE__", engine_name(folder)) \
                .replace("__DATE__", dt.date.today().isoformat())
            dst.write_text(text, encoding="utf-8")
            made.append(str(dst))
    return made


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=str(Path.home() / "kenso-automations"))
    ap.add_argument("--write", action="store_true", help="refresh the auto block in HQ.md")
    ap.add_argument("--status-files", action="store_true", help="with --write: also each engine's STATUS.md auto block")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--init", action="store_true", help="create hq notes folder and missing STATUS.md files")
    ap.add_argument("--stale-days", type=int, default=3)
    args = ap.parse_args()

    root = Path(args.root).expanduser()
    if not root.exists():
        print(f"No workspace at {root}. Build an engine first (automate skill).")
        return 0
    now = dt.datetime.now()
    folders = sorted(p for p in root.iterdir() if p.is_dir() and not p.name.startswith(("_", ".")) and (p / "main.py").exists())

    if args.init:
        for m in init_notes(root, folders) or ["nothing to create - all notes exist"]:
            print("created" if m.startswith(str(root)) else "", m)

    rows = [scan_engine(f, now, args.stale_days) for f in folders]
    registry = read_registry(root / "HQ.md")
    extra = []
    names = {r["engine"] for r in rows} | {Path(r["folder"]).name for r in rows}
    for r in rows:
        if r["engine"] not in registry and Path(r["folder"]).name not in registry:
            extra.append(f"`{r['engine']}` has a folder but is not in the HQ.md registry - add a row")
        if not r["has_automation_md"]:
            extra.append(f"`{r['engine']}` has no AUTOMATION.md")
    for name, rec in registry.items():
        if name not in names and not (rec["folder"] and Path(rec["folder"].replace("`", "")).expanduser().exists()):
            extra.append(f"registry row `{name}` points to a folder that does not exist")

    if args.json:
        def ser(o):
            return o.isoformat() if isinstance(o, dt.datetime) else str(o)
        print(json.dumps({"generated": now.isoformat(timespec="seconds"), "engines": rows, "notes": extra},
                         default=ser, indent=2))
    else:
        print(f"\nHQ report - {now:%Y-%m-%d %H:%M} - {len(rows)} engine(s) in {root}\n")
        print(render_table(rows, now) if rows else "(no engines found)")
        for r in rows:
            if r["attention"] or r["failed"]:
                print(f"\n  {r['engine']}: " + ("; ".join(r["attention"]) or "ok"))
                for jid, err, att in r["failed"]:
                    print(f"    ! {jid} (x{att}): {err}")
                if r["fail_files"]:
                    print(f"    artifacts: {', '.join(r['fail_files'])}  -> fix-bot")
        for e in extra:
            print(f"  note: {e}")
        print()

    if args.write:
        replace_block(root / "HQ.md", render_block(rows, extra, now),
                      "# HQ - all my engines\n\n| Engine | What it does | How it runs | Status | Folder |\n|---|---|---|---|---|\n")
        print(f"updated auto block in {root / 'HQ.md'}")
        if args.status_files:
            for f, r in zip(folders, rows):
                if (f / "STATUS.md").exists():
                    replace_block(f / "STATUS.md", engine_block(r, now))
                    print(f"updated {f.name}/STATUS.md")
    return 1 if any(r["attention"] for r in rows) else 0


if __name__ == "__main__":
    sys.exit(main())
