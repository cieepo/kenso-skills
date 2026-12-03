#!/usr/bin/env python3
"""ui_tree.py - compact Windows UI Automation tree of one app window (pywinauto, UIA).
Learn a desktop app ONCE without screenshots: every control with its type, name,
automation id and position, plus a ready-to-paste pywinauto lookup.

    python ui_tree.py --list                              # top-level windows (title, process, handle)
    python ui_tree.py --title "Notepad"                   # title contains "Notepad" (case-insensitive)
    python ui_tree.py --title-re ".*- Excel$" --depth 6
    python ui_tree.py --process CapCut.exe --types Button,Edit,MenuItem
    python ui_tree.py --start notepad.exe --title Notepad # start the app, wait for it, dump
    python ui_tree.py --title Notepad --find "Save"       # only controls whose name/auto_id contains "Save"
    python ui_tree.py --title Notepad --shot logs/notepad.png

Output, one line per control (indent = depth):
    Button "Save" id=SaveButton [812,40 90x30]  => child_window(auto_id="SaveButton", control_type="Button")
Lines with "(x2)" match more than one control with that lookup: add found_index or a parent.

Needs: pip install pywinauto (Windows only). On mac use AppleScript / Accessibility
Inspector instead (see desktop-bot SKILL.md, section macOS).
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
import time
from collections import Counter


def _utf8() -> None:
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def short(text: str | None, n: int = 60) -> str:
    t = re.sub(r"\s+", " ", text or "").strip()
    return t if len(t) <= n else t[: n - 1] + "…"


def proc_name(pid: int) -> str:
    try:
        import psutil  # optional
        return psutil.Process(pid).name()
    except Exception:
        pass
    try:
        out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"], capture_output=True,
                             text=True, timeout=5).stdout.strip()
        return out.split(",")[0].strip('"') if out and "," in out else "?"
    except Exception:
        return "?"


def pick_window(desktop, args):
    wins = desktop.windows()
    def ok(w):
        try:
            title = w.window_text()
        except Exception:
            return False
        if args.title and args.title.lower() not in title.lower():
            return False
        if args.title_re and not re.search(args.title_re, title, re.I):
            return False
        if args.process:
            try:
                if proc_name(w.process_id()).lower() != args.process.lower():
                    return False
            except Exception:
                return False
        return True
    hits = [w for w in wins if ok(w)]
    return hits


def lookup(info) -> tuple[str, tuple]:
    """Best pywinauto child_window() spec for a control, and a key for duplicate counting."""
    ct = info.control_type or ""
    aid = info.automation_id or ""
    name = info.name or ""
    if aid and not re.fullmatch(r"\d+", aid):
        return f'child_window(auto_id="{aid}", control_type="{ct}")', ("aid", aid, ct)
    if name:
        n = name.replace('"', '\\"')
        if len(n) > 50:
            pat = re.escape(name[:30]).replace('"', '\\"')
            return f'child_window(title_re="^{pat}", control_type="{ct}")', ("re", name[:30], ct)
        return f'child_window(title="{n}", control_type="{ct}")', ("name", name, ct)
    cls = info.class_name or ""
    if cls:
        return f'child_window(class_name="{cls}", control_type="{ct}")', ("cls", cls, ct)
    return f'child_window(control_type="{ct}")', ("ct", ct)


def walk(info, depth: int, max_depth: int, rows: list, max_rows: int, types: set | None, find: str | None) -> None:
    if len(rows) >= max_rows:
        return
    try:
        kids = info.children()
    except Exception:
        kids = []
    for child in kids:
        if len(rows) >= max_rows:
            return
        try:
            ct = child.control_type or ""
            name = child.name or ""
            aid = child.automation_id or ""
            r = child.rectangle
            rect = (r.left, r.top, r.width(), r.height())
            enabled = child.enabled
            visible = child.visible
        except Exception:
            continue
        show = True
        if types and ct not in types:
            show = False
        if find and find.lower() not in f"{name} {aid}".lower():
            show = False
        if rect[2] <= 0 or rect[3] <= 0:
            show = show and bool(find)  # off-screen / collapsed: only when explicitly searched
        if show:
            spec, key = lookup(child)
            rows.append({"depth": depth, "ct": ct, "name": name, "aid": aid, "cls": child.class_name or "",
                         "rect": rect, "enabled": enabled, "visible": visible, "spec": spec, "key": key})
        if depth < max_depth:
            walk(child, depth + 1, max_depth, rows, max_rows, types, find)


def main() -> int:
    _utf8()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--list", action="store_true", help="list visible top-level windows and exit")
    ap.add_argument("--title", help="window title contains this text (case-insensitive)")
    ap.add_argument("--title-re", help="window title matches this regex")
    ap.add_argument("--process", help="process name, e.g. notepad.exe")
    ap.add_argument("--start", help="start this program first (path or command), then wait for the window")
    ap.add_argument("--wait", type=float, default=15, help="seconds to wait for the window (default 15)")
    ap.add_argument("--depth", type=int, default=5, help="max depth below the window (default 5)")
    ap.add_argument("--max", type=int, default=250, help="max controls to print (default 250)")
    ap.add_argument("--types", help="only these control types, comma separated (Button,Edit,MenuItem,...)")
    ap.add_argument("--find", help="only controls whose name or automation id contains this text")
    ap.add_argument("--index", type=int, default=0, help="which matching window when several match (default 0)")
    ap.add_argument("--shot", help="save a screenshot of the window to this .png (needs pillow)")
    args = ap.parse_args()

    if sys.platform != "win32":
        print("ui_tree.py needs Windows (UI Automation). On mac see desktop-bot SKILL.md, section macOS.")
        return 3
    try:
        from pywinauto import Desktop
    except ImportError:
        print("pywinauto missing: pip install pywinauto")
        return 3

    desktop = Desktop(backend="uia")
    if args.list:
        for w in desktop.windows():
            try:
                t = w.window_text()
                if not t or not w.is_visible():
                    continue
                r = w.rectangle()
                print(f'"{short(t, 70)}"  process={proc_name(w.process_id())}  handle={w.handle}  '
                      f'[{r.left},{r.top} {r.width()}x{r.height()}]')
            except Exception:
                continue
        return 0
    if not (args.title or args.title_re or args.process):
        ap.error("give --title, --title-re or --process (or --list to see windows)")

    if args.start:
        subprocess.Popen(args.start, shell=True)
    deadline = time.monotonic() + args.wait
    hits = []
    while True:
        hits = pick_window(desktop, args)
        if hits or time.monotonic() > deadline:
            break
        time.sleep(0.5)
    if not hits:
        print("no matching window. Use --list to see open windows.")
        return 1
    if len(hits) > 1:
        print(f"# {len(hits)} windows match, using --index {args.index}: " +
              " | ".join(short(h.window_text(), 40) for h in hits[:6]))
    win = hits[min(args.index, len(hits) - 1)]
    info = win.element_info
    r = info.rectangle
    print(f'# window "{short(info.name, 80)}" process={proc_name(info.process_id)} class={info.class_name} '
          f'handle={info.handle} [{r.left},{r.top} {r.width()}x{r.height()}]')
    print(f'# connect: Application(backend="uia").connect(process={info.process_id})  or  '
          f'Desktop(backend="uia").window(title_re=".*{re.escape(short(info.name, 30))}.*")')
    types = {t.strip() for t in args.types.split(",")} if args.types else None
    rows: list = []
    t0 = time.monotonic()
    walk(info, 0, args.depth, rows, args.max, types, args.find)
    dup = Counter(r["key"] for r in rows)
    for row in rows:
        x, y, w, h = row["rect"]
        flags = []
        if not row["enabled"]:
            flags.append("disabled")
        if not row["visible"]:
            flags.append("hidden")
        line = "  " * row["depth"] + row["ct"]
        if flags:
            line += f"[{','.join(flags)}]"
        if row["name"]:
            line += f' "{short(row["name"])}"'
        if row["aid"]:
            line += f" id={short(row['aid'], 40)}"
        if not row["name"] and not row["aid"] and row["cls"]:
            line += f" class={short(row['cls'], 40)}"
        line += f" [{x},{y} {w}x{h}]  => {row['spec']}"
        if dup[row["key"]] > 1:
            line += f" (x{dup[row['key']]})"
        print(line)
    if len(rows) >= args.max:
        print(f"# ... stopped at {args.max} controls: use --find, --types or --depth to narrow")
    print(f"# {len(rows)} controls in {time.monotonic() - t0:.1f}s")
    if args.shot:
        try:
            img = win.capture_as_image()
            from pathlib import Path
            Path(args.shot).parent.mkdir(parents=True, exist_ok=True)
            img.save(args.shot)
            print(f"# screenshot: {args.shot}")
        except Exception as exc:
            print(f"# screenshot failed ({exc}) - pip install pillow")
    return 0


if __name__ == "__main__":
    sys.exit(main())
