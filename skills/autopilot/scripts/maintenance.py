#!/usr/bin/env python3
"""maintenance.py - nightly housekeeping for one kenso engine. No Claude, no AI.

    python maintenance.py <engine-folder> [--keep-days 30] [--fail-days 14] [--no-retry] [--dry-run]

1. deletes logs/run_*.log older than --keep-days and failure artifacts (logs/fail_*) older than --fail-days
   (the newest 3 failure sets are always kept, so fix-bot still has something to read)
2. trims logs/scheduled.log and logs/launchd.log to their last 2000 lines
3. removes leftover state/.tmp_* files from crashed writes
4. runs `main.py retry-failed` so jobs that used up their attempts get a fresh try on the next run

It only touches files inside <engine-folder>/logs and <engine-folder>/state, never the queue,
output, browser profile or config. Exit code 0 always (maintenance must not look like a failed run),
unless the folder is not an engine (3).

Schedule it nightly with:  schedule.py add <engine> --daily 02:30 --maintenance
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import time
from pathlib import Path


def old(p: Path, days: float) -> bool:
    return (time.time() - p.stat().st_mtime) > days * 86400


def trim(path: Path, keep_lines: int, dry: bool) -> bool:
    if not path.exists():
        return False
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    if len(lines) <= keep_lines:
        return False
    if not dry:
        path.write_text("\n".join(lines[-keep_lines:]) + "\n", encoding="utf-8")
    return True


def engine_python(folder: Path) -> str:
    for cand in (folder / ".venv" / "Scripts" / "python.exe", folder / ".venv" / "bin" / "python"):
        if cand.exists():
            return str(cand)
    return sys.executable


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder")
    ap.add_argument("--keep-days", type=float, default=30, help="keep run logs this long (default 30)")
    ap.add_argument("--fail-days", type=float, default=14, help="keep failure artifacts this long (default 14)")
    ap.add_argument("--no-retry", action="store_true", help="skip retry-failed")
    ap.add_argument("--dry-run", action="store_true", help="show what would be done")
    args = ap.parse_args()

    folder = Path(args.folder).expanduser().resolve()
    if not (folder / "main.py").exists():
        print(f"{folder} is not an engine folder (no main.py)")
        return 3
    logs, state = folder / "logs", folder / "state"
    deleted, freed = 0, 0

    def rm(p: Path) -> None:
        nonlocal deleted, freed
        freed += p.stat().st_size
        deleted += 1
        print(f"  {'would delete' if args.dry_run else 'delete'} {p.relative_to(folder)}")
        if not args.dry_run:
            p.unlink(missing_ok=True)

    if logs.exists():
        for p in logs.glob("run_*.log"):
            if old(p, args.keep_days):
                rm(p)
        fails = sorted(logs.glob("fail_*.txt"), key=lambda p: p.stat().st_mtime, reverse=True)
        protected = {p.stem for p in fails[:3]}
        for txt in fails:
            if txt.stem in protected or not old(txt, args.fail_days):
                continue
            for ext in (".txt", ".png", ".html"):
                f = txt.with_suffix(ext)
                if f.exists():
                    rm(f)
        for name in ("scheduled.log", "launchd.log"):
            if trim(logs / name, 2000, args.dry_run):
                print(f"  trimmed logs/{name} to 2000 lines")
    if state.exists():
        for p in state.glob(".tmp_*"):
            if old(p, 1):
                rm(p)
    print(f"cleanup: {deleted} file(s), {freed / 1024:.0f} KB {'would be ' if args.dry_run else ''}freed")

    if not args.no_retry:
        if args.dry_run:
            print("would run: main.py retry-failed")
        else:
            r = subprocess.run([engine_python(folder), "main.py", "retry-failed"], cwd=folder,
                               capture_output=True, text=True, encoding="utf-8", errors="replace")
            print("retry-failed:", (r.stdout or r.stderr).strip().splitlines()[-1] if (r.stdout or r.stderr).strip() else f"exit {r.returncode}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
