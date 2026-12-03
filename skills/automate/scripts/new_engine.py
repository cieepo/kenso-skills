#!/usr/bin/env python3
"""Scaffold a new kenso engine in one command (saves Claude from writing ~15 files).

    python new_engine.py tiktok-poster --browser --queue inbox --desc "Posts videos from inbox/ to TikTok"
    python new_engine.py caption-batch --queue csv --req pillow
    python new_engine.py my-bot --dest "D:/bots" --force
    python new_engine.py tiktok-main --browser --queue inbox --skill tiktok-poster         --set limits.per_day=3 --set schedule.active_hours="09:00-22:00"
    python new_engine.py promo-slides --skill slide-maker --add slide-maker/scripts/slides.py

--skill <name>  copies that skill's templates/ (engine.py, jobs.csv, helper files) into the
                engine and appends its config snippet to config.yaml.
--add <path>    extra file to copy into the engine folder (path relative to the skills folder
                or absolute), repeatable.
--set k.k=v     change a value in config.yaml (top-level or one level deep), repeatable.

Creates  <dest>/<name>/  (default dest: ~/kenso-automations) with the standard layout,
a private copy of kenso_kit, and registers the engine in ~/kenso-automations/HQ.md.
Prints the created path. After this Claude only edits engine.py, config.yaml,
README.md and AUTOMATION.md.
"""
from __future__ import annotations

import argparse
import datetime as dt
import re
import shutil
import stat
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent
TEMPLATE = SKILL / "templates" / "project"
KIT = SKILL / "kit" / "kenso_kit"
WORKSPACE = Path.home() / "kenso-automations"

QUEUES = {"csv": "jobs.csv", "xlsx": "jobs.xlsx", "inbox": "inbox"}
CONFIG_MARKER = "# ---- engine-specific settings below ----"
SKIP_TEMPLATE_FILES = {"readme.md", "readme.txt"}
KEEP = ("engine.py", "config.yaml", "jobs.csv", ".env", "README.md", "AUTOMATION.md", "START-HERE.txt")


def slug(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    if not s:
        sys.exit("engine name must contain letters or digits")
    return s


NL = chr(10)


def set_yaml_value(text: str, dotted: str, value: str) -> str:
    """Set 'a: v' or 'a.b: v' in a simple 2-space YAML file, keeping comments. Adds the key if missing."""
    parts = dotted.split(".")
    lines = text.splitlines()
    if ":" in value and not value.startswith(("'", '"', "[", "{")):
        value = f'"{value}"'  # times like 09:00-22:00 must stay strings
    if len(parts) == 1:
        for i, line in enumerate(lines):
            m = re.match(rf"^{re.escape(parts[0])}:(\s*)([^#]*?)(\s*#.*)?$", line)
            if m:
                lines[i] = f"{parts[0]}: {value}" + (f"  {m.group(3).strip()}" if m.group(3) else "")
                return NL.join(lines) + NL
        return text.rstrip(NL) + f"{NL}{parts[0]}: {value}{NL}"
    if len(parts) != 2:
        raise SystemExit(f"--set supports at most one level of nesting: {dotted}")
    top, key = parts
    for i, line in enumerate(lines):
        if re.match(rf"^{re.escape(top)}:\s*(#.*)?$", line):
            j = i + 1
            while j < len(lines) and (lines[j].startswith(" ") or not lines[j].strip()):
                m = re.match(rf"^(\s+){re.escape(key)}:(\s*)([^#]*?)(\s*#.*)?$", lines[j])
                if m:
                    comment = f"   {m.group(4).strip()}" if m.group(4) else ""
                    lines[j] = f"{m.group(1)}{key}: {value}{comment}"
                    return NL.join(lines) + NL
                j += 1
            lines.insert(i + 1, f"  {key}: {value}")
            return NL.join(lines) + NL
    return text.rstrip(NL) + f"{NL}{top}:{NL}  {key}: {value}{NL}"


def apply_skill(skill: str, dest: Path, fresh: bool) -> list[str]:
    """Copy <skills>/<skill>/templates/* into the engine; append config snippet. Returns notes."""
    src = SKILL.parent / skill / "templates"
    if not src.is_dir():
        raise SystemExit(f"skill '{skill}' has no templates/ folder ({src})")
    notes = []
    for f in sorted(src.iterdir()):
        if f.is_dir() or f.name.lower() in SKIP_TEMPLATE_FILES:
            continue
        if f.suffix in (".yaml", ".yml") and f.name.startswith("config"):
            cfg = dest / "config.yaml"
            text = cfg.read_text(encoding="utf-8")
            snippet = f.read_text(encoding="utf-8").strip(NL)
            if snippet in text:
                continue
            if CONFIG_MARKER not in text:
                text = text.rstrip(NL) + NL * 2 + CONFIG_MARKER
            text = text.rstrip(NL) + NL * 2 + snippet + NL
            cfg.write_text(text, encoding="utf-8")
            notes.append(f"config: appended {f.name}")
            continue
        name = f.name
        if name.startswith("engine_") and name.endswith(".py") and not (src / "engine.py").exists():
            name = "engine.py"  # e.g. browser-bot/templates/engine_browser.py
        out = dest / name
        if out.exists() and not fresh and name in KEEP:
            notes.append(f"kept your {f.name}")
            continue
        shutil.copy2(f, out)
        notes.append(f"copied {f.name}" + (f" -> {name}" if name != f.name else ""))
    return notes



def register_hq(name: str, path: Path, desc: str, workspace: Path = WORKSPACE) -> None:
    workspace.mkdir(parents=True, exist_ok=True)
    hq = workspace / "HQ.md"
    if not hq.exists():
        hq.write_text(
            "# HQ - all my engines\n\n"
            "Managed by kenso-skills (`/kenso:hq`). One line per engine.\n\n"
            "| Engine | What it does | How it runs | Status | Folder |\n"
            "|---|---|---|---|---|\n", encoding="utf-8")
    if f"| {name} |" in hq.read_text(encoding="utf-8"):
        return
    with hq.open("a", encoding="utf-8") as fh:
        fh.write(f"| {name} | {desc} | manual (run.bat) | building | `{path}` |\n")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("name")
    ap.add_argument("--desc", default="Automates a repetitive task.", help="one line: what the engine does")
    ap.add_argument("--dest", default=str(WORKSPACE))
    ap.add_argument("--browser", action="store_true", help="engine drives a browser (Playwright)")
    ap.add_argument("--ffmpeg", action="store_true", help="engine needs ffmpeg (adds pillow)")
    ap.add_argument("--queue", choices=list(QUEUES), default="csv")
    ap.add_argument("--req", default="", help="extra pip packages, comma separated")
    ap.add_argument("--force", action="store_true", help="refresh template files + kit in an existing engine")
    ap.add_argument("--no-hq", action="store_true", help="do not register in ~/kenso-automations/HQ.md")
    ap.add_argument("--skill", default=None, help="copy this kenso skill's templates/ into the engine")
    ap.add_argument("--add", action="append", default=[], help="extra file to copy in (repeatable)")
    ap.add_argument("--set", action="append", default=[], dest="sets", metavar="KEY=VALUE",
                    help="set a config.yaml value, e.g. limits.per_day=3 (repeatable)")
    args = ap.parse_args()

    name = slug(args.name)
    dest = Path(args.dest).expanduser().resolve() / name
    if dest.exists() and any(dest.iterdir()) and not args.force:
        sys.exit(f"{dest} already exists. Use --force to refresh template files and kit "
                 f"(your engine.py, config.yaml, jobs and docs are kept).")
    fresh = not any(dest.iterdir()) if dest.exists() else True
    dest.mkdir(parents=True, exist_ok=True)

    queue = QUEUES[args.queue]
    reqs: list[str] = []
    if args.browser:
        reqs.append("playwright>=1.44")
    if args.queue == "xlsx":
        reqs.append("openpyxl>=3.1")
    if args.ffmpeg:
        reqs.append("pillow>=10.0")
    reqs += [r.strip() for r in args.req.split(",") if r.strip()]
    reqs = list(dict.fromkeys(reqs))

    subs = {
        "__ENGINE_NAME__": name,
        "__ONE_LINE__": args.desc,
        "__QUEUE__": queue,
        "__NEEDS_BROWSER__": "True" if args.browser else "False",
        "__EXTRA_REQUIREMENTS__": "\n".join(reqs),
        "__LOGIN_STEP__": "   then  login.bat  (log in once)" if args.browser else "",
        "__LOGIN_SECTION__": ("2. Double-click **`login.bat`**. A browser opens - log in to your account like always.\n"
                              "   Your password goes only into the website; the engine never sees or stores it.\n"
                              if args.browser else ""),
        "__DATE__": dt.date.today().isoformat(),
    }

    for src in sorted(TEMPLATE.rglob("*")):
        if src.is_dir() or "__pycache__" in src.parts:
            continue
        rel = src.relative_to(TEMPLATE)
        out = dest / rel
        if rel.name == "jobs.csv" and args.queue != "csv":
            continue
        if not args.browser and rel.name in ("login.bat", "login.sh"):
            continue
        if out.exists() and rel.name in KEEP:
            continue  # never clobber the engine's own work
        text = src.read_text(encoding="utf-8")
        for key, value in subs.items():
            text = text.replace(key, value)
        if rel.name == "engine.py" and args.ffmpeg:
            text = text.replace("NEEDS_FFMPEG = False", "NEEDS_FFMPEG = True")
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("w", encoding="utf-8", newline="\r\n" if src.suffix == ".bat" else "\n") as fh:
            fh.write(text)
        if src.suffix == ".sh":
            out.chmod(out.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

    kit_dest = dest / "kenso_kit"
    if kit_dest.exists():
        shutil.rmtree(kit_dest)
    shutil.copytree(KIT, kit_dest, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))

    for folder in ("output", "logs", "state") + (("inbox",) if args.queue == "inbox" else ()):
        (dest / folder).mkdir(exist_ok=True)
    if args.queue == "xlsx" and not (dest / "jobs.xlsx").exists():
        try:
            from openpyxl import Workbook
            wb = Workbook()
            wb.active.append(["id", "note"])
            wb.active.append(["example-1", "replace with real jobs"])
            wb.save(dest / "jobs.xlsx")
        except ImportError:
            print("note: openpyxl is not installed for this Python - create jobs.xlsx in Excel "
                  "with an 'id' column (setup.bat installs openpyxl for the engine itself)")

    notes = []
    if args.skill:
        notes += apply_skill(args.skill, dest, fresh)
    for extra in args.add:
        path = Path(extra)
        if not path.is_absolute():
            path = SKILL.parent / extra if (SKILL.parent / extra).exists() else Path.cwd() / extra
        if not path.exists():
            raise SystemExit(f"--add file not found: {extra}")
        shutil.copy2(path, dest / path.name)
        notes.append(f"copied {path.name}")
    if args.sets:
        cfg = dest / "config.yaml"
        text = cfg.read_text(encoding="utf-8")
        for item in args.sets:
            if "=" not in item:
                raise SystemExit(f"--set needs KEY=VALUE, got {item}")
            key, value = item.split("=", 1)
            text = set_yaml_value(text, key.strip(), value.strip())
            notes.append(f"set {key.strip()} = {value.strip()}")
        cfg.write_text(text, encoding="utf-8")
        import yaml as _yaml  # validate the result
        try:
            _yaml.safe_load(text)
        except Exception as exc:  # noqa: BLE001
            raise SystemExit(f"config.yaml became invalid after --set: {exc}")

    if not args.no_hq:
        register_hq(name, dest, args.desc)
    for note in notes:
        print(f"  {note}")
    print(dest)
    return 0


if __name__ == "__main__":
    sys.exit(main())
