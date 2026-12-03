#!/usr/bin/env python3
"""kenso-skills computer check. Prints what is ready and how to install what is missing.

    python doctor.py          check + create ~/kenso-automations
    python doctor.py --json   machine-readable result
"""
from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

WIN = sys.platform == "win32"
MAC = sys.platform == "darwin"
WORKSPACE = Path.home() / "kenso-automations"


def cmd_version(cmd: list[str]) -> str | None:
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
        text = (out.stdout or out.stderr).strip().splitlines()
        return text[0][:80] if out.returncode == 0 and text else None
    except Exception:
        return None


def find_chrome() -> str | None:
    candidates = []
    if WIN:
        for base in (os.environ.get("PROGRAMFILES"), os.environ.get("PROGRAMFILES(X86)"), os.environ.get("LOCALAPPDATA")):
            if base:
                candidates.append(Path(base) / "Google/Chrome/Application/chrome.exe")
    elif MAC:
        candidates.append(Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"))
    else:
        for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser"):
            if shutil.which(name):
                return shutil.which(name)
    return next((str(c) for c in candidates if c.exists()), None)


def fix(win: str, mac: str, linux: str) -> str:
    return win if WIN else mac if MAC else linux


def main() -> int:
    as_json = "--json" in sys.argv
    checks = []

    def add(name: str, ok: bool, detail: str, how: str = "", required: bool = True) -> None:
        checks.append({"name": name, "ok": ok, "detail": detail, "fix": how, "required": required})

    py_ok = sys.version_info >= (3, 10)
    add("Python 3.10+", py_ok, platform.python_version(),
        fix("winget install Python.Python.3.12", "brew install python", "sudo apt install python3 python3-venv"))
    try:
        import venv  # noqa: F401
        add("venv", True, "available")
    except ImportError:
        add("venv", False, "missing", "sudo apt install python3-venv")
    chrome = find_chrome()
    others = []
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "automate" / "kit"))
        from kenso_kit.browser import find_browser_executable
        for name in ("opera-gx", "opera", "brave", "vivaldi"):
            if find_browser_executable(name):
                others.append(name)
    except Exception:
        pass
    edge = WIN  # Microsoft Edge ships with Windows
    found = (["chrome"] if chrome else []) + (["edge"] if edge else []) + others
    add("Browser for engines", bool(found), ", ".join(found) if found else "no Chromium browser found",
        fix("winget install Google.Chrome", "brew install --cask google-chrome", "install Google Chrome"),
        required=False)
    if others and not chrome:
        add("Tip", True, f"engines can use your {others[0]}: set browser.channel: {others[0]} in config.yaml "
                         f"(or pass --set browser.channel={others[0]} to new_engine.py)", required=False)
    ff = cmd_version(["ffmpeg", "-version"])
    add("ffmpeg (video/audio)", bool(ff), ff or "not found",
        fix("winget install Gyan.FFmpeg", "brew install ffmpeg", "sudo apt install ffmpeg"), required=False)
    git = cmd_version(["git", "--version"])
    add("git (optional)", bool(git), git or "not found",
        fix("winget install Git.Git", "xcode-select --install", "sudo apt install git"), required=False)
    claude = shutil.which("claude")
    add("Claude Code CLI (for cheap AI steps)", bool(claude), claude or "not on PATH",
        "optional - engines can also use OpenAI/Gemini keys or local Ollama", required=False)

    WORKSPACE.mkdir(parents=True, exist_ok=True)
    hq = WORKSPACE / "HQ.md"
    if not hq.exists():
        hq.write_text("# HQ - all my engines\n\nManaged by kenso-skills (`/kenso:hq`). One line per engine.\n\n"
                      "| Engine | What it does | How it runs | Status | Folder |\n|---|---|---|---|---|\n",
                      encoding="utf-8")
    engines = [p.name for p in WORKSPACE.iterdir() if p.is_dir() and (p / "main.py").exists()]
    add("Workspace", True, f"{WORKSPACE} ({len(engines)} engine(s))")

    if as_json:
        print(json.dumps({"checks": checks, "engines": engines, "os": platform.platform()}, indent=2))
    else:
        print(f"\n  kenso-skills doctor - {platform.system()} {platform.release()}\n")
        for c in checks:
            mark = "OK" if c["ok"] else ("!!" if c["required"] else "--")
            print(f"  [{mark}] {c['name']}: {c['detail']}")
            if not c["ok"] and c["fix"]:
                print(f"        install: {c['fix']}")
        missing = [c for c in checks if not c["ok"] and c["required"]]
        print("\n  Ready to build engines!\n" if not missing else "\n  Install the items marked !! first.\n")
        if engines:
            print("  Your engines: " + ", ".join(engines) + "\n")
    return 0 if all(c["ok"] for c in checks if c["required"]) else 1


if __name__ == "__main__":
    sys.exit(main())
