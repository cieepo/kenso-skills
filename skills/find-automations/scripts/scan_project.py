#!/usr/bin/env python3
"""scan_project.py - find repetitive work in a project folder and in past Claude Code sessions. No AI, local only.

    python scan_project.py [folder]              default: current folder
    python scan_project.py <folder> --no-history skip the Claude Code session history
    python scan_project.py <folder> --min 3      only show things repeated at least 3 times (default 2)
    python scan_project.py <folder> --json       machine-readable

What it looks at (read-only; nothing leaves your computer, nothing is sent anywhere):
  1. already-automated things: scripts, .bat/.sh/.ps1, package.json scripts, Makefile targets
  2. CLAUDE.md / AGENTS.md / .claude/commands / skills: "every time", "each session", "always", "manually",
     numbered procedures - instructions Claude re-reads and re-executes by hand
  3. file families: many files with the same naming pattern (batch work: 01.png, 02.png ...)
  4. past Claude Code sessions of this folder (~/.claude/projects/<folder>/*.jsonl): shell commands and
     user requests that came back again and again

Output is a short Markdown report. Candidates are hints for the audit, not conclusions.
"""
from __future__ import annotations

import argparse
import collections
import json
import re
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", ".idea", ".vscode", "dist", "build",
             ".next", ".cache", "browser-profile"}
SCRIPT_EXT = {".py", ".bat", ".cmd", ".ps1", ".sh", ".js", ".ts", ".mjs"}
DOC_NAMES = {"claude.md", "agents.md"}
REPEAT_WORDS = re.compile(r"\b(every time|each time|each session|every session|always|never forget|manually|by hand|"
                          r"step \d|then run|copy (?:and|&) paste|repeat|daily|weekly|every day|every week|for each|"
                          r"one by one|batch)\b", re.I)
SECRET = re.compile(r"(sk-[A-Za-z0-9_-]{12,}|ghp_[A-Za-z0-9]{20,}|xox[bp]-[A-Za-z0-9-]{10,}|AIza[0-9A-Za-z_-]{20,}|"
                    r"\b\d{8,10}:[A-Za-z0-9_-]{30,}\b|(?:password|token|secret|apikey|api_key)\s*[=:]\s*\S+)", re.I)


def clip(text: str, n: int = 110) -> str:
    text = SECRET.sub("<redacted>", " ".join(text.split()))
    return text if len(text) <= n else text[: n - 1] + "…"


def walk(root: Path, limit: int = 20000):
    count = 0
    for p in root.rglob("*"):
        if any(part in SKIP_DIRS for part in p.relative_to(root).parts):
            continue
        if p.is_file():
            count += 1
            if count > limit:
                return
            yield p


def scan_existing(root: Path, files: list[Path]) -> list[str]:
    out = []
    scripts = [p for p in files if p.suffix.lower() in SCRIPT_EXT and p.stat().st_size < 400_000]
    if scripts:
        out.append(f"{len(scripts)} script file(s), e.g. " + ", ".join(str(p.relative_to(root)) for p in scripts[:6]))
    pkg = root / "package.json"
    if pkg.exists():
        try:
            names = list((json.loads(pkg.read_text(encoding="utf-8")).get("scripts") or {}))
            if names:
                out.append("package.json scripts: " + ", ".join(names[:12]))
        except ValueError:
            pass
    mk = root / "Makefile"
    if mk.exists():
        targets = re.findall(r"^([A-Za-z0-9_.-]+):(?!=)", mk.read_text(encoding="utf-8", errors="replace"), re.M)
        if targets:
            out.append("Makefile targets: " + ", ".join(targets[:12]))
    if (root / ".github" / "workflows").exists():
        out.append("GitHub Actions workflows present (CI already automates something)")
    return out


def scan_docs(root: Path, files: list[Path]) -> list[tuple[str, int, str]]:
    hits = []
    docs = [p for p in files if p.name.lower() in DOC_NAMES or ".claude" in p.parts and p.suffix.lower() == ".md"
            or p.name == "SKILL.md"]
    for p in docs[:60]:
        try:
            lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        per_file = 0
        for i, ln in enumerate(lines[:600], 1):
            if REPEAT_WORDS.search(ln) and 12 < len(ln.strip()) < 300 and not ln.strip().startswith("#"):
                hits.append((str(p.relative_to(root)), i, clip(ln.strip(" -*>"))))
                per_file += 1
                if per_file >= 4:  # a few per file is enough of a hint
                    break
    return hits[:25]


def file_families(files: list[Path], min_n: int) -> list[tuple[str, int, str]]:
    fam: dict[tuple[str, str], list[str]] = collections.defaultdict(list)
    for p in files:
        stem = re.sub(r"\d+", "#", p.stem)
        if stem != p.stem:
            fam[(str(p.parent), stem + p.suffix.lower())].append(p.name)
    rows = [(parent + "/" + pat, len(names), names[0]) for (parent, pat), names in fam.items() if len(names) >= max(min_n, 5)]
    return sorted(rows, key=lambda r: -r[1])[:10]


def history_dir(folder: Path) -> Path:
    mangled = re.sub(r"[^A-Za-z0-9]", "-", str(folder.resolve()))
    return Path.home() / ".claude" / "projects" / mangled


def normalize_cmd(cmd: str) -> str:
    cmd = SECRET.sub("<redacted>", cmd.strip().splitlines()[0] if cmd.strip() else "")
    cmd = re.sub(r"[A-Za-z]:[\\/][^\s\"']+|/[\w.\-/]+", "<path>", cmd)   # paths
    cmd = re.sub(r"\b\d+\b", "N", cmd)
    cmd = re.sub(r"(['\"]).*?\1", "<str>", cmd)
    return " ".join(cmd.split())[:100]


def normalize_req(text: str) -> str:
    t = re.sub(r"<[^>]+>.*?</[^>]+>", " ", text, flags=re.S)          # system-reminder style tags
    t = re.sub(r"[^A-Za-z0-9 ]+", " ", t.lower())
    return " ".join(t.split()[:9])


def scan_history(folder: Path, min_n: int):
    hdir = history_dir(folder)
    if not hdir.exists():
        return None, [], [], 0
    cmds: collections.Counter = collections.Counter()
    examples: dict[str, str] = {}
    reqs: collections.Counter = collections.Counter()
    req_ex: dict[str, str] = {}
    sessions = 0
    for f in sorted(hdir.glob("*.jsonl"))[-60:]:
        sessions += 1
        seen_cmds: set[str] = set()
        try:
            lines = f.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        for ln in lines:
            try:
                rec = json.loads(ln)
            except ValueError:
                continue
            msg = rec.get("message") or {}
            content = msg.get("content")
            if rec.get("type") == "user" and isinstance(content, str) and len(content) > 8 and not rec.get("isMeta"):
                key = normalize_req(content)
                if len(key.split()) >= 3:
                    reqs[key] += 1
                    req_ex.setdefault(key, clip(content, 120))
            if rec.get("type") == "assistant" and isinstance(content, list):
                for item in content:
                    if item.get("type") == "tool_use" and item.get("name") in ("Bash", "PowerShell"):
                        cmd = (item.get("input") or {}).get("command", "")
                        key = normalize_cmd(cmd)
                        if key and key not in seen_cmds and not re.match(r"^(ls|cd|cat|echo|pwd|git (status|diff|log))\b", key):
                            seen_cmds.add(key)           # count once per session = "came back in N sessions"
                            cmds[key] += 1
                            examples.setdefault(key, clip(cmd, 120))
    top_cmds = [(examples[k], n) for k, n in cmds.most_common(15) if n >= min_n]
    top_reqs = [(req_ex[k], n) for k, n in reqs.most_common(15) if n >= min_n]
    return hdir, top_cmds, top_reqs, sessions


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder", nargs="?", default=".")
    ap.add_argument("--min", type=int, default=2, help="minimum repetitions to report (default 2)")
    ap.add_argument("--no-history", action="store_true", help="skip ~/.claude/projects session history")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    root = Path(args.folder).expanduser().resolve()
    if not root.is_dir():
        print(f"{root} is not a folder")
        return 3
    files = list(walk(root))
    existing = scan_existing(root, files)
    docs = scan_docs(root, files)
    fams = file_families(files, args.min)
    hdir, cmds, reqs, sessions = (None, [], [], 0) if args.no_history else scan_history(root, args.min)

    if args.json:
        print(json.dumps({"folder": str(root), "files": len(files), "existing": existing, "doc_hints": docs,
                          "file_families": fams, "repeated_commands": cmds, "repeated_requests": reqs,
                          "sessions": sessions}, indent=2))
        return 0

    ext = collections.Counter(p.suffix.lower() or "(none)" for p in files)
    print(f"# Project scan: {root}\n")
    print(f"{len(files)} files; most common types: " + ", ".join(f"{e} {n}" for e, n in ext.most_common(6)) + "\n")
    print("## Already automated")
    print("\n".join(f"- {x}" for x in existing) if existing else "- nothing found (no scripts / task runner)")
    print("\n## Instructions that smell repetitive (CLAUDE.md, commands, skills, README)")
    print("\n".join(f"- {f}:{i}  {t}" for f, i, t in docs) if docs else "- none")
    print("\n## File families (batch work: same pattern, many files)")
    print("\n".join(f"- {n} files like `{ex}`  in {pat}" for pat, n, ex in fams) if fams else "- none")
    print("\n## Past Claude Code sessions")
    if args.no_history:
        print("- skipped (--no-history)")
    elif hdir is None:
        print(f"- no session history found for this folder (looked for {history_dir(root)})")
    else:
        print(f"- {sessions} session file(s) read from {hdir}")
        print("\nShell commands that came back in several sessions (count = sessions):")
        print("\n".join(f"- x{n}  {c}" for c, n in cmds) if cmds else "- none repeated")
        print("\nSimilar requests the user typed more than once (count = times):")
        print("\n".join(f"- x{n}  {c}" for c, n in reqs) if reqs else "- none repeated")
    print("\nNext: feed these hints into the audit (references/audit-playbook.md); confirm each with the user.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
