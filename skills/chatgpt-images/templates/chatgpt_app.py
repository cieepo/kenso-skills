"""Drive the ChatGPT DESKTOP app (Windows) through UI Automation - no browser, no API key.

Verified live 2026-12-03 (ChatGPT app for Windows, Polish UI): new chat -> paste prompt ->
Enter -> wait for "Generated image" -> open viewer -> Download -> Windows "Save as" dialog
-> file on disk. The desktop app does not show the website's Cloudflare check.

Labels are translated, so every lookup takes a list (English + Polish built in; add your
language in config.yaml `chatgpt.app_labels`). Standard Windows dialogs are driven by their
fixed control ids (file name box 1001, Save button 1) - never by clicking the file list.
"""
from __future__ import annotations

import re
import subprocess
import time
from pathlib import Path

DEFAULT_LABELS = {
    "new_chat": ["New chat", "Nowy czat"],
    "stop": ["Stop", "Stop generating", "Zatrzymaj"],
    "generated": ["Generated image", "Wygenerowany obraz"],
    "download": ["Download", "Pobierz"],
    "close_viewer": ["Close preview", "Close", "Zamknij podgląd"],
    "no": ["No", "Nie"],
}


class AppError(RuntimeError):
    pass


def _pywinauto():
    try:
        from pywinauto import Desktop
        from pywinauto.keyboard import send_keys
        return Desktop, send_keys
    except ImportError as exc:
        raise AppError("pywinauto is missing - run setup.bat (requirements: pywinauto, pyperclip)") from exc


def _app_id(name: str = "ChatGPT") -> str | None:
    """Start-menu AppID of the installed ChatGPT app (Microsoft Store package names differ per version)."""
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-Command",
                              f"(Get-StartApps | Where-Object {{ $_.Name -eq '{name}' }} | Select-Object -First 1).AppID"],
                             capture_output=True, text=True, timeout=30)
        return out.stdout.strip() or None
    except Exception:
        return None


class ChatGPTApp:
    def __init__(self, labels: dict | None = None, log=None, window_title: str = "ChatGPT"):
        self.labels = {k: list(v) for k, v in DEFAULT_LABELS.items()}
        for k, v in (labels or {}).items():
            self.labels[k] = list(v) + [x for x in self.labels.get(k, []) if x not in v]
        self.log = log.info if log else print
        self.title = window_title
        self.Desktop, self.send_keys = _pywinauto()
        self.win = None

    # ------------------------------------------------------------ window
    def connect(self, start_timeout: float = 40) -> None:
        win = self.Desktop(backend="uia").window(title=self.title, class_name="Chrome_WidgetWin_1")
        if not win.exists(timeout=2):
            app_id = _app_id()
            if not app_id:
                raise AppError("ChatGPT app is not installed (Microsoft Store: ChatGPT by OpenAI)")
            self.log("  starting the ChatGPT app...")
            subprocess.Popen(["explorer.exe", f"shell:AppsFolder\\{app_id}"])
            if not win.exists(timeout=start_timeout):
                raise AppError("the ChatGPT app window did not appear")
            time.sleep(4)
        self.win = win
        try:
            win.restore()
        except Exception:
            pass
        win.set_focus()

    def _buttons(self, names: list[str]):
        out = []
        for c in self.win.descendants(control_type="Button"):
            t = c.window_text()
            if t and any(t == n or t.startswith(n + " ") for n in names):
                out.append(c)
        return out

    def _click_first(self, key: str, timeout: float = 10) -> None:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            btns = self._buttons(self.labels[key])
            if btns:
                btns[0].click_input()
                return
            time.sleep(0.5)
        raise AppError(f"button not found: {self.labels[key]} (add your UI language in chatgpt.app_labels)")

    def logged_in(self) -> bool:
        return bool(self._buttons(self.labels["new_chat"]))

    # ------------------------------------------------------------ chat
    def new_chat(self) -> None:
        self.win.set_focus()
        self._click_first("new_chat")
        time.sleep(2)

    def _composer(self):
        edits = [e for e in self.win.descendants(control_type="Edit") if e.is_visible()]
        edits = [e for e in edits if e.rectangle().width() > 300]   # the prompt box, not the search field
        if not edits:
            raise AppError("prompt box not found")
        return max(edits, key=lambda e: e.rectangle().width())

    def paste_image(self, path: str | Path) -> None:
        """Put a reference image on the clipboard and paste it into the prompt box (language independent)."""
        import io

        import win32clipboard
        from PIL import Image

        with Image.open(path) as im:
            buf = io.BytesIO()
            im.convert("RGB").save(buf, "BMP")
        data = buf.getvalue()[14:]   # strip BMP file header -> CF_DIB
        win32clipboard.OpenClipboard()
        try:
            win32clipboard.EmptyClipboard()
            win32clipboard.SetClipboardData(win32clipboard.CF_DIB, data)
        finally:
            win32clipboard.CloseClipboard()
        self._composer().click_input()
        self.send_keys("^v")
        time.sleep(3)

    def send(self, text: str, refs: list[str] | None = None) -> int:
        """Paste the prompt (+ reference images) and press Enter. Returns images on screen before."""
        import pyperclip

        before = len(self.images())
        for r in refs or []:
            self.paste_image(r)
        box = self._composer()
        box.click_input()
        time.sleep(0.3)
        pyperclip.copy(text)
        self.send_keys("^v")
        time.sleep(0.8)
        self.send_keys("{ENTER}")
        return before

    def images(self) -> list:
        names = self.labels["generated"]
        out = []
        for c in self.win.descendants(control_type="Image"):
            r = c.rectangle()
            if r.width() > 200 and r.height() > 200 and any(n.lower() in c.window_text().lower() for n in names):
                out.append(c)
        return out

    def busy(self) -> bool:
        return bool(self._buttons(self.labels["stop"]))

    def page_text(self, chars: int = 1500) -> str:
        try:
            doc = self.win.child_window(control_type="Document", found_index=0)
            texts = [t.window_text() for t in doc.descendants(control_type="Text") if t.window_text().strip()]
            return " ".join(texts)[-chars:]
        except Exception:
            return ""

    def wait_image(self, before: int, timeout: float = 420, stable: float = 4) -> object:
        """Wait until a new generated image is on screen and the app is no longer busy."""
        deadline = time.monotonic() + timeout
        seen_at = None
        while time.monotonic() < deadline:
            imgs = self.images()
            if len(imgs) > before and not self.busy():
                seen_at = seen_at or time.monotonic()
                if time.monotonic() - seen_at >= stable:
                    return imgs[-1]
            else:
                seen_at = None
            if not self.busy() and len(imgs) <= before and time.monotonic() > deadline - timeout + 25:
                return None   # answered without an image (refusal / limit) - caller reads page_text()
            time.sleep(2)
        raise TimeoutError("no image after the timeout (chatgpt.generation_timeout_s)")

    # ------------------------------------------------------------ save
    def save_image(self, img, dest: Path) -> Path:
        """Open the viewer, Download, fill the standard Save-as dialog by its fixed ids."""
        import pyperclip

        dest = Path(dest).resolve()
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.exists():
            dest.unlink()                     # never trigger an "overwrite?" question
        img.click_input()
        time.sleep(2)
        self._click_first("download")
        dlg = self.Desktop(backend="uia").window(class_name="#32770", found_index=0)
        if not dlg.exists(timeout=15):
            raise AppError("the Save dialog did not open")
        dlg.set_focus()
        box = dlg.child_window(auto_id="1001", control_type="Edit")   # "File name" box, any language
        box.click_input()
        self.send_keys("^a{DELETE}")
        pyperclip.copy(str(dest))
        self.send_keys("^v")
        time.sleep(0.4)
        self.send_keys("{ENTER}")
        time.sleep(1.5)
        confirm = dlg.child_window(class_name="#32770", control_type="Window")
        if dlg.exists(timeout=0.5) and confirm.exists(timeout=0.5):
            # any extra question here means a different file was about to be touched: say No, cancel
            for b in confirm.descendants(control_type="Button"):
                if b.window_text() in self.labels["no"]:
                    b.click_input()
                    break
            self.send_keys("{ESC}")
            raise AppError("the Save dialog asked an unexpected question - nothing was overwritten")
        for _ in range(40):
            if dest.exists() and dest.stat().st_size > 10_000:
                break
            time.sleep(0.5)
        self.close_viewer()
        if not dest.exists():
            raise AppError("download did not arrive")
        return dest

    def close_viewer(self) -> None:
        btns = self._buttons(self.labels["close_viewer"])
        if btns:
            try:
                btns[0].click_input()
            except Exception:
                pass
        else:
            self.send_keys("{ESC}")
        time.sleep(1)


def strip_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()
