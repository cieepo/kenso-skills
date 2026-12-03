"""Human pace, active hours and small timing helpers.

    pace = Pace.from_config(cfg)
    pace.action()        # short pause between clicks / typing bursts
    pace.between_jobs()  # longer pause between jobs
    pace.in_active_hours()
"""
from __future__ import annotations

import datetime as dt
import random
import time
from dataclasses import dataclass


def _pair(value, default):
    if value is None:
        return default
    if isinstance(value, (int, float)):
        return (float(value), float(value))
    lo, hi = value
    return (float(lo), float(hi))


def parse_hours(spec: str | None) -> tuple[dt.time, dt.time] | None:
    """'08:00-23:00' -> (08:00, 23:00). Overnight windows like '22:00-06:00' work."""
    if not spec or str(spec).strip().lower() in ("", "always", "any", "24/7"):
        return None
    start, end = str(spec).replace(" ", "").split("-")
    to_t = lambda s: dt.time(*map(int, s.split(":")))  # noqa: E731
    return to_t(start), to_t(end)


@dataclass
class Pace:
    action_delay: tuple[float, float] = (0.6, 1.8)
    job_delay: tuple[float, float] = (20.0, 60.0)
    typing_delay_ms: tuple[float, float] = (45.0, 140.0)
    active_hours: str | None = None
    enabled: bool = True

    @classmethod
    def from_config(cls, cfg) -> "Pace":
        p = (cfg.get("pace") or {}) if cfg else {}
        sched = (cfg.get("schedule") or {}) if cfg else {}
        return cls(
            action_delay=_pair(p.get("action_delay"), (0.6, 1.8)),
            job_delay=_pair(p.get("job_delay"), (20.0, 60.0)),
            typing_delay_ms=_pair(p.get("typing_delay_ms"), (45.0, 140.0)),
            active_hours=sched.get("active_hours"),
            enabled=p.get("enabled", True),
        )

    def sleep(self, lo: float, hi: float) -> float:
        if not self.enabled:
            return 0.0
        seconds = random.uniform(lo, hi)
        time.sleep(seconds)
        return seconds

    def action(self) -> float:
        return self.sleep(*self.action_delay)

    def between_jobs(self) -> float:
        return self.sleep(*self.job_delay)

    def keystroke_ms(self) -> float:
        return random.uniform(*self.typing_delay_ms) if self.enabled else 0.0

    def in_active_hours(self, now: dt.datetime | None = None) -> bool:
        window = parse_hours(self.active_hours)
        if window is None:
            return True
        start, end = window
        t = (now or dt.datetime.now()).time()
        if start <= end:
            return start <= t < end
        return t >= start or t < end  # overnight

    def seconds_until_active(self, now: dt.datetime | None = None) -> float:
        window = parse_hours(self.active_hours)
        now = now or dt.datetime.now()
        if window is None or self.in_active_hours(now):
            return 0.0
        start = dt.datetime.combine(now.date(), window[0])
        if start <= now:
            start += dt.timedelta(days=1)
        return (start - now).total_seconds()


def wait_until(predicate, timeout: float, interval: float = 2.0) -> bool:
    """Poll predicate() until it returns truthy or timeout (seconds) passes."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            if predicate():
                return True
        except Exception:
            pass
        time.sleep(interval)
    return False
