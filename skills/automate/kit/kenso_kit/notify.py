"""Notifications + YES/NO approvals. Never raises - a failed ping must not kill a run.

Configure any of these in .env (or ~/kenso-automations/_shared/notify.env):
    TELEGRAM_BOT_TOKEN=123:abc       # from @BotFather
    TELEGRAM_CHAT_ID=123456789       # send /start to your bot, then run: python main.py doctor
    DISCORD_WEBHOOK_URL=https://discord.com/api/webhooks/...
    NTFY_TOPIC=my-secret-topic-name  # free, install the ntfy app and subscribe
    NTFY_SERVER=https://ntfy.sh      # optional
"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

TIMEOUT = 15


def _say(text: str) -> None:
    try:
        print(text)
    except UnicodeEncodeError:
        print(text.encode("ascii", "replace").decode("ascii"))


def _requests():
    import requests
    return requests


def configured() -> list[str]:
    out = []
    if os.environ.get("TELEGRAM_BOT_TOKEN") and os.environ.get("TELEGRAM_CHAT_ID"):
        out.append("telegram")
    if os.environ.get("DISCORD_WEBHOOK_URL"):
        out.append("discord")
    if os.environ.get("NTFY_TOPIC"):
        out.append("ntfy")
    return out


def notify(text: str, image: str | Path | None = None, title: str | None = None) -> bool:
    """Send text (and optionally a screenshot) to every configured channel."""
    title = title or os.environ.get("KENSO_ENGINE_NAME", "kenso engine")
    full = f"[{title}] {text}"
    sent = False
    channels = configured()
    if not channels:
        _say(f"NOTIFY: {full}")
        return False
    req = _requests()
    img = Path(image) if image and Path(image).exists() else None
    if "telegram" in channels:
        token, chat = os.environ["TELEGRAM_BOT_TOKEN"], os.environ["TELEGRAM_CHAT_ID"]
        try:
            if img:
                with img.open("rb") as fh:
                    r = req.post(f"https://api.telegram.org/bot{token}/sendPhoto",
                                 data={"chat_id": chat, "caption": full[:1000]}, files={"photo": fh}, timeout=TIMEOUT)
            else:
                r = req.post(f"https://api.telegram.org/bot{token}/sendMessage",
                             data={"chat_id": chat, "text": full[:4000]}, timeout=TIMEOUT)
            sent |= r.ok
        except Exception as exc:
            _say(f"telegram notify failed: {exc}")
    if "discord" in channels:
        try:
            url = os.environ["DISCORD_WEBHOOK_URL"]
            if img:
                with img.open("rb") as fh:
                    r = req.post(url, data={"content": full[:1900]}, files={"file": (img.name, fh)}, timeout=TIMEOUT)
            else:
                r = req.post(url, json={"content": full[:1900]}, timeout=TIMEOUT)
            sent |= r.ok
        except Exception as exc:
            _say(f"discord notify failed: {exc}")
    if "ntfy" in channels:
        try:
            server = os.environ.get("NTFY_SERVER", "https://ntfy.sh").rstrip("/")
            topic = os.environ["NTFY_TOPIC"]
            headers = {"Title": title.encode("utf-8")}
            if img:
                headers["Filename"] = img.name
                headers["Message"] = text[:3000].encode("utf-8")
                with img.open("rb") as fh:
                    r = req.put(f"{server}/{topic}", data=fh, headers=headers, timeout=TIMEOUT)
            else:
                r = req.post(f"{server}/{topic}", data=text.encode("utf-8"), headers=headers, timeout=TIMEOUT)
            sent |= r.ok
        except Exception as exc:
            _say(f"ntfy notify failed: {exc}")
    return sent


def telegram_chat_ids() -> list[tuple[str, str]]:
    """Helper for setup: returns (chat_id, name) of people who wrote to the bot."""
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    if not token:
        return []
    try:
        data = _requests().get(f"https://api.telegram.org/bot{token}/getUpdates", timeout=TIMEOUT).json()
    except Exception:
        return []
    seen = {}
    for upd in data.get("result", []):
        chat = (upd.get("message") or {}).get("chat") or {}
        if chat.get("id"):
            seen[str(chat["id"])] = chat.get("username") or chat.get("first_name") or ""
    return list(seen.items())


def ask_approval(text: str, timeout_minutes: float = 30, image: str | Path | None = None) -> bool:
    """Ask the human YES/NO. Telegram if configured, otherwise the console.

    Returns True only on an explicit yes. No answer in time = False (safe default).
    """
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if token and chat:
        req = _requests()
        base = f"https://api.telegram.org/bot{token}"
        try:
            offset = 0
            old = req.get(f"{base}/getUpdates", params={"timeout": 0}, timeout=TIMEOUT).json().get("result", [])
            if old:
                offset = old[-1]["update_id"] + 1
            notify(f"{text}\n\nReply YES to approve or NO to cancel.", image=image)
            deadline = time.time() + timeout_minutes * 60
            while time.time() < deadline:
                resp = req.get(f"{base}/getUpdates", params={"offset": offset, "timeout": 25}, timeout=40).json()
                for upd in resp.get("result", []):
                    offset = upd["update_id"] + 1
                    msg = upd.get("message") or {}
                    if str((msg.get("chat") or {}).get("id")) != str(chat):
                        continue
                    answer = (msg.get("text") or "").strip().lower()
                    if answer in ("yes", "y", "tak", "ok", "go", "approve"):
                        return True
                    if answer in ("no", "n", "nie", "stop", "cancel"):
                        return False
            notify("No answer in time - skipped (not approved).")
            return False
        except Exception as exc:
            _say(f"approval via telegram failed: {exc}")
    if sys.stdin and sys.stdin.isatty():
        answer = input(f"{text}\nApprove? [y/N]: ").strip().lower()
        return answer in ("y", "yes", "t", "tak")
    return False
