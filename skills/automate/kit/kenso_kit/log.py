"""Logging to console + logs/run_YYYY-MM-DD.log, and failure artifacts."""
from __future__ import annotations

import datetime as dt
import logging
import re
import traceback
from pathlib import Path

_LOGGERS: dict[str, logging.Logger] = {}


def utf8_console() -> None:
    """Make print()/logging safe for any character (Polish letters, emoji, currency) on Windows."""
    import sys
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def get_logger(name: str = "engine", log_dir: str | Path = "logs") -> logging.Logger:
    utf8_console()
    if name in _LOGGERS:
        return _LOGGERS[name]
    log_dir = Path(log_dir)
    log_dir.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger(f"kenso.{name}")
    logger.setLevel(logging.INFO)
    logger.propagate = False
    fmt = logging.Formatter("%(asctime)s  %(levelname)-7s %(message)s", "%H:%M:%S")
    fh = logging.FileHandler(log_dir / f"run_{dt.date.today():%Y-%m-%d}.log", encoding="utf-8")
    fh.setFormatter(logging.Formatter("%(asctime)s  %(levelname)-7s %(message)s"))
    sh = logging.StreamHandler()
    sh.setFormatter(fmt)
    logger.addHandler(fh)
    logger.addHandler(sh)
    _LOGGERS[name] = logger
    return logger


def safe_name(text: str, limit: int = 60) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", str(text))[:limit].strip("_") or "item"


def save_failure(job_id: str, error: BaseException | str, log_dir: str | Path = "logs",
                 page=None, screenshot_fn=None) -> Path:
    """Write logs/fail_<job>_<time>.txt (+ .png/.html when a Playwright page is given).

    fix-bot reads exactly these files. Returns the .txt path.
    """
    log_dir = Path(log_dir)
    log_dir.mkdir(parents=True, exist_ok=True)
    stem = log_dir / f"fail_{safe_name(job_id)}_{dt.datetime.now():%Y%m%d_%H%M%S}"
    if isinstance(error, BaseException):
        text = "".join(traceback.format_exception(type(error), error, error.__traceback__))
    else:
        text = str(error)
    if page is not None:
        try:
            text = f"URL: {page.url}\n\n{text}"
            page.screenshot(path=str(stem.with_suffix(".png")), full_page=True)
            stem.with_suffix(".html").write_text(page.content(), encoding="utf-8")
        except Exception as exc:  # page may be dead
            text += f"\n(could not capture page: {exc})"
    elif screenshot_fn is not None:  # e.g. desktop engines: lambda path: pyautogui.screenshot(path)
        try:
            screenshot_fn(str(stem.with_suffix(".png")))
        except Exception as exc:
            text += f"\n(could not take screenshot: {exc})"
    stem.with_suffix(".txt").write_text(text, encoding="utf-8")
    return stem.with_suffix(".txt")
