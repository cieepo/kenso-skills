"""Post-publish check: opens every post in output/posted.csv that is older than
post_check.after_minutes and not checked yet, confirms it is live (and that the
product link is there), writes output/checks.csv and pings you about problems.

    .venv\\Scripts\\python check_posts.py            (Windows)
    .venv/bin/python check_posts.py                  (mac / Linux)
    python check_posts.py --limit 5 --recheck        (also re-check posts that failed before)

Exit codes like main.py: 0 ok, 1 some posts have problems, 2 human needed.
Schedule it with autopilot (e.g. every 2 hours) or run it by hand.
Built with kenso-skills - https://github.com/cieepo/kenso-skills
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import sys
from types import SimpleNamespace

import main  # sets the working folder and import path, loads engine.py
from kenso_kit import EXIT_FAILED, EXIT_HUMAN, EXIT_OK, HumanNeeded
from kenso_kit.config import load_config
from kenso_kit.notify import notify


def run() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--limit", type=int, default=20)
    ap.add_argument("--recheck", action="store_true", help="check again posts that had a problem")
    ap.add_argument("--headless", action="store_true")
    args = ap.parse_args()
    cfg = load_config(main.ROOT / "config.yaml")
    ctx = main.build_ctx(cfg, SimpleNamespace(headless=args.headless, dry_run=False, only=None))
    posted = ctx.out / "posted.csv"
    if not posted.exists():
        print("nothing posted yet")
        return EXIT_OK
    state_f = main.ROOT / "state" / "checks.json"
    state = json.loads(state_f.read_text(encoding="utf-8")) if state_f.exists() else {}
    after = dt.timedelta(minutes=float(cfg.get_path("post_check.after_minutes", 30)))
    with posted.open(encoding="utf-8", newline="") as fh:
        rows = [r for r in csv.DictReader(fh) if r.get("mode") == "post"]
    due = []
    for r in rows:
        prev = state.get(r["id"], {})
        if prev.get("ok") or (prev and not args.recheck):
            continue
        if dt.datetime.now() - dt.datetime.fromisoformat(r["posted_at"]) < after:
            continue
        due.append(r)
    if not due:
        print("no posts due for a check")
        return EXIT_OK
    problems = []
    out_f = ctx.out / "checks.csv"
    new_file = not out_f.exists()
    try:
        with main.open_browser(ctx) as b, out_f.open("a", encoding="utf-8", newline="") as fh:
            ctx.browser = b
            w = csv.writer(fh)
            if new_file:
                w.writerow(["checked_at", "id", "post_url", "ok", "note"])
            for r in due[: args.limit]:
                try:
                    ok, note = main.engine.check_post(r, ctx)
                except HumanNeeded:
                    raise
                except Exception as exc:  # noqa: BLE001
                    ok, note = False, f"check error: {exc}"
                now = dt.datetime.now().isoformat(timespec="seconds")
                state[r["id"]] = {"ok": ok, "note": note, "at": now}
                w.writerow([now, r["id"], r.get("post_url", ""), "yes" if ok else "NO", note])
                fh.flush()
                ctx.log.info(f"check {r['id']}: {'OK' if ok else 'PROBLEM'} - {note}")
                if not ok:
                    problems.append(f"{r['id']}: {note}")
                ctx.pace.between_jobs() if len(due) > 1 else None
    except HumanNeeded as exc:
        notify(f"Post check stopped - needs you: {exc}")
        return EXIT_HUMAN
    finally:
        state_f.parent.mkdir(exist_ok=True)
        state_f.write_text(json.dumps(state, indent=2), encoding="utf-8")
    if problems:
        notify("Post check found problems:\n" + "\n".join(problems[:10]))
        return EXIT_FAILED
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(run())
