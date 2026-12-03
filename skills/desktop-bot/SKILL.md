---
name: desktop-bot
description: Build a self-running Python engine that drives a native desktop app (ChatGPT desktop, CapCut, Excel desktop, any Windows .exe, mac apps) through UI Automation instead of Claude computer-use, so repetitive clicking/typing in an app runs forever at zero Claude usage. Use when the user says "automate this program", "click through <app> for me", "fill this desktop app", "export from CapCut every day", "bot for an .exe", or when a task only exists in a native app.
---

# desktop-bot - drive a native app with code, not with screenshots

The engine controls the app through Windows UI Automation (pywinauto, backend "uia"):
real controls by automation id / name / type, so no screen reading and no Claude at
runtime. Image matching (pyautogui + opencv) is only a fallback for custom-drawn UIs.
You spend tokens once to learn the controls and test; then it runs for free.

**If the app has a web version (ChatGPT, Canva, CapCut web, Excel online), use
`browser-bot` instead** - web selectors are more stable, it runs headless-capable, and
it does not need the PC's screen. Desktop engines need an unlocked, awake session.

Read `../automate/references/conventions.md` first if not read this session.

## Workflow

1. **Understand** (max 5 questions): which app and version, the steps for ONE item,
   input (CSV / folder), output (exported file, saved document), volume, UI language.
2. **Scaffold**: `python "<skills>/automate/scripts/new_engine.py" <name> --desc "..." --req "pywinauto,pyperclip" --skill desktop-bot`
   (add `pyautogui,opencv-python-headless` to `--req` only if image fallback is needed).
   `--skill desktop-bot` installs `templates/engine_desktop.py` as `engine.py`. Add to config.yaml:
   ```yaml
   app:
     path: "C:/Program Files/App/app.exe"   # or a command: notepad.exe / "start ms-calculator:"
     title_re: "(?i)^(calculator|kalkulator)$"   # main window title regex (cover UI languages)
     process: ""              # optional, e.g. CapCut.exe (NOT for store/UWP apps: frame is ApplicationFrameHost.exe)
     start_timeout_s: 30
     close_after_run: false
   ```
3. **Learn the controls** with `scripts/ui_tree.py` (compact tree, ~0.1 s, no screenshots):
   ```bash
   python "<this skill>/scripts/ui_tree.py" --list
   python "<this skill>/scripts/ui_tree.py" --title "Calculator" --depth 6 --types Button,Edit,MenuItem
   python "<this skill>/scripts/ui_tree.py" --process CapCut.exe --find Export
   ```
   Each line ends with a ready lookup (`child_window(auto_id="SaveButton", control_type="Button")`).
   Prefer `auto_id` > `title` + `control_type` > `class_name`; put 2-3 per control in
   `CTRL` as dicts. `(x3)` = ambiguous: add `found_index` or search inside a parent.
   Window titles and control names are localized (a Polish PC shows "Notatnik",
   "Zapisz"): match by auto_id or `title_re` with several languages.
   Never open screenshots of windows that may show the user's private documents.
4. **Write engine.py**: `DesktopApp` helpers in the template give `focus()`, `find/click
   (lookups list)`, `set_text` (Value pattern -> clipboard paste -> typing), `read_text`,
   `press('^s')`, `paste`, `wait_for/wait_gone/wait_enabled`, `save_dialog/open_dialog`
   (standard Windows file dialogs, overwrite confirm), `click_image` (fallback),
   `screenshot`, and a failure screenshot `logs/fail_<job>_*.png`.
5. **Test**: `python main.py doctor` -> `run --dry-run --once` (check `logs/*_ready_*.png`)
   -> `run --once` -> `run --limit 3`.
6. **Hand over**: README.md (no jargon: "do not use the PC while it runs, or run it
   at night with the screen unlocked"), AUTOMATION.md with the controls table.
   Offer `autopilot`.

## Gotchas

- **Focus**: keys go to the focused window. Call `app.focus()` at the start of every
  job; prefer `invoke=True` clicks and `set_edit_text` (no focus needed) over typing.
- **Locked screen / sleep / RDP minimized**: UIA input fails. Scheduled runs need an
  unlocked session; tell the user.
- **DPI scaling and multi-monitor**: pywinauto makes the process DPI-aware on import, so
  its rectangles are physical pixels; pyautogui then matches. Image fallback crops must
  be taken at the same scaling (100/125/150%) and the window on the same monitor;
  negative x = monitor left of primary. Restrict image search to the window region.
- **Store/UWP and WinUI apps** (Calculator, new Notepad, Photos): connect by `title_re`,
  not by process. Electron apps (ChatGPT desktop, Discord, VS Code) expose a thin UIA
  tree - if `ui_tree.py` shows only a few panes, use the web version via `browser-bot`.
- **Elevated apps**: an app running as administrator cannot be driven by a non-admin
  engine.
- **Image fallback**: store PNG crops of buttons in the engine's `assets/`
  (`IMAGES = {"export": "assets/export.png"}`), `confidence` 0.8-0.9, grayscale; re-crop
  after app updates/themes change. Needs `opencv-python-headless` for confidence.
- **Pace**: `pace.action_delay` applies after each action; keep defaults.
- **Never** type passwords or solve CAPTCHAs/verification - raise `HumanNeeded`.

## macOS
No UIA: use AppleScript via `osascript` (`tell application "X" to activate`, System
Events `click button "Export" of window 1`, `keystroke "s" using command down`) plus
pyautogui for keys/images. The terminal needs Accessibility permission (System
Settings > Privacy & Security > Accessibility). Inspect with Accessibility Inspector
(Xcode) instead of `ui_tree.py`.

## Files
- `scripts/ui_tree.py` - compact UIA control tree of one window (`--help`)
- `templates/engine_desktop.py` - annotated engine.py with `DesktopApp` helpers
