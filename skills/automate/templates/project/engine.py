"""__ENGINE_NAME__ - the engine-specific logic. main.py handles everything else
(queue, state, retries, limits, pace, logging, notifications, login, dry-run).

Contract:
    process(job, ctx) -> dict | None   do ONE job; return anything worth remembering
        job.id, job["column"], job.get("column", default)
        ctx.cfg  ctx.log  ctx.pace  ctx.browser (if NEEDS_BROWSER)  ctx.dry_run  ctx.out  ctx.notify
    raise SkipJob("why")      -> job skipped (not a failure)
    raise StopRun("why")      -> run stops quietly, job stays pending (quota reached, too early...)
    raise GiveUp("why")       -> job failed for good, no retries (refused, bad input) - fix + retry-failed
    raise HumanNeeded("why")  -> run stops, job stays pending, you get pinged
    any other exception       -> job failed (screenshot + html + traceback saved), retried later
"""
from __future__ import annotations

from kenso_kit import GiveUp, HumanNeeded, SkipJob, StopRun  # noqa: F401

NEEDS_BROWSER = __NEEDS_BROWSER__
NEEDS_FFMPEG = False
REQUIRES: list[str] = []          # extra python modules doctor should check, e.g. ["PIL"]

# Browser engines: where to log in and what proves you are logged in (2-3 fallbacks).
LOGIN_URL = None                  # e.g. "https://www.example.com/"
LOGGED_IN: list[str] = []         # e.g. ['[data-e2e="profile-icon"]', 'img[alt*="avatar" i]']


def prepare(ctx) -> None:
    """Runs on every `run`, before the queue is read - even when it is empty (optional).
    Use it to rebuild the queue file, refresh data, or do check-only work."""


def setup(ctx) -> None:
    """Runs once before the batch, after the browser is open and logged in (optional)."""


def process(job, ctx) -> dict | None:
    ctx.log.info(f"  processing {job.id}")
    # --- replace with the real work -----------------------------------------
    if ctx.dry_run:
        ctx.log.info("  dry run: stopping before the final action")
        return None
    return {"note": "done"}


def teardown(ctx) -> None:
    """Runs once after the batch, even on errors (optional)."""
