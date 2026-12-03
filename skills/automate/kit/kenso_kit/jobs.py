"""Crash-safe job queue.

Input  : jobs.csv | jobs.xlsx | inbox/ folder (never modified by the engine)
Progress: state/state.json (atomic writes after every job)

    from kenso_kit.jobs import JobQueue
    q = JobQueue("jobs.csv")
    report = q.run(process, logger=log, limit=20, per_day=30, pace=pace)
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import os
import sys
import tempfile
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterator

from . import EXIT_FAILED, EXIT_HUMAN, EXIT_OK, GiveUp, HumanNeeded, SkipJob, StopRun

MEDIA_SIDECARS = {".txt", ".json", ".srt", ".ass", ".vtt"}
IGNORED_NAMES = {"desktop.ini", "thumbs.db", ".ds_store"}


@dataclass
class Job:
    id: str
    data: dict[str, Any]
    status: str = "pending"
    attempts: int = 0
    error: str | None = None
    result: dict[str, Any] = field(default_factory=dict)

    def get(self, key: str, default: Any = None) -> Any:
        value = self.data.get(key, default)
        return default if value in ("", None) else value

    def __getitem__(self, key: str) -> Any:
        return self.data[key]


@dataclass
class RunReport:
    done: list[str] = field(default_factory=list)
    failed: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    human_needed: str | None = None
    stopped_reason: str | None = None

    @property
    def exit_code(self) -> int:
        if self.human_needed:
            return EXIT_HUMAN
        return EXIT_FAILED if self.failed else EXIT_OK

    def summary(self) -> str:
        parts = [f"done {len(self.done)}", f"failed {len(self.failed)}", f"skipped {len(self.skipped)}"]
        if self.human_needed:
            parts.append(f"HUMAN NEEDED: {self.human_needed}")
        if self.stopped_reason:
            parts.append(f"stopped: {self.stopped_reason}")
        return ", ".join(parts)


def _now() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


def atomic_write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp_", suffix=".json")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
    for _ in range(10):  # Windows: antivirus/indexer may hold the file briefly
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            time.sleep(0.2)
    os.replace(tmp, path)


# ---------------------------------------------------------------- sources

def read_csv(path: Path, id_field: str) -> list[dict[str, Any]]:
    with path.open("r", encoding="utf-8-sig", newline="") as fh:
        sample = fh.read(4096)
        fh.seek(0)
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
        except csv.Error:
            dialect = csv.excel
        rows = []
        for row in csv.DictReader(fh, dialect=dialect):
            row = {(k or "").strip(): (v or "").strip() for k, v in row.items() if k}
            rows.append(row)
    return rows


def read_xlsx(path: Path, id_field: str) -> list[dict[str, Any]]:
    from openpyxl import load_workbook

    wb = load_workbook(path, read_only=True, data_only=True)
    ws = wb.worksheets[0]
    rows = list(ws.iter_rows(values_only=True))
    wb.close()
    if not rows:
        return []
    header = [str(h).strip() if h is not None else "" for h in rows[0]]
    out = []
    for raw in rows[1:]:
        row = {header[i]: ("" if v is None else str(v).strip()) for i, v in enumerate(raw) if i < len(header) and header[i]}
        out.append(row)
    return out


def read_inbox(folder: Path) -> list[dict[str, Any]]:
    """Each file or sub-folder is a job. Sidecars <stem>.txt / <stem>.json add fields."""
    folder.mkdir(parents=True, exist_ok=True)
    entries = sorted(p for p in folder.iterdir()
                     if not p.name.startswith((".", "~")) and p.name.lower() not in IGNORED_NAMES)
    stems_with_media = {p.stem for p in entries if p.is_file() and p.suffix.lower() not in MEDIA_SIDECARS}
    out = []
    for p in entries:
        if p.is_file() and p.suffix.lower() in MEDIA_SIDECARS and p.stem in stems_with_media:
            continue  # sidecar, merged below
        row: dict[str, Any] = {"id": p.stem if p.is_file() else p.name, "path": str(p.resolve()), "name": p.name}
        if p.is_dir():
            row["files"] = [str(f.resolve()) for f in sorted(p.iterdir()) if f.is_file()
                            and f.name.lower() not in IGNORED_NAMES and not f.name.startswith(".")]
            meta_txt, meta_json = p / "caption.txt", p / "meta.json"
        else:
            meta_txt, meta_json = p.with_suffix(".txt"), p.with_suffix(".json")
            if p.suffix.lower() == ".txt":  # a lone .txt is itself the job
                meta_txt = p
        if meta_txt.exists():
            row["caption"] = meta_txt.read_text(encoding="utf-8").strip()
        if meta_json.exists():
            try:
                row.update(json.loads(meta_json.read_text(encoding="utf-8")))
            except json.JSONDecodeError:
                row["meta_error"] = f"invalid json in {meta_json.name}"
        out.append(row)
    return out


# ---------------------------------------------------------------- lock

@contextmanager
def run_lock(state_dir: Path) -> Iterator[None]:
    """Prevent two runs of the same engine at once (manual + scheduler).

    Uses an OS file lock, so a crashed run never leaves a stale lock behind.
    """
    state_dir.mkdir(parents=True, exist_ok=True)
    fh = open(state_dir / "run.lock", "a+")
    try:
        if sys.platform == "win32":
            import msvcrt
            fh.seek(0)
            try:
                msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError as exc:
                raise RuntimeError("another run of this engine is already in progress") from exc
        else:
            import fcntl
            try:
                fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError as exc:
                raise RuntimeError("another run of this engine is already in progress") from exc
        yield
    finally:
        try:
            if sys.platform == "win32":
                import msvcrt
                fh.seek(0)
                msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
        except OSError:
            pass
        fh.close()


# ---------------------------------------------------------------- queue

class JobQueue:
    def __init__(self, source: str | Path = "jobs.csv", *, root: str | Path | None = None,
                 state_file: str | Path = "state/state.json", id_field: str = "id",
                 max_attempts: int = 3, persist: bool = True):
        self.root = Path(root) if root else Path.cwd()
        self.source = Path(source) if Path(source).is_absolute() else self.root / source
        self.state_path = Path(state_file) if Path(state_file).is_absolute() else self.root / state_file
        self.id_field = id_field
        self.max_attempts = max_attempts
        self.persist = persist  # False in --dry-run: nothing is saved
        self.state = self._load_state()
        self.warnings: list[str] = []

    # -- state
    def _load_state(self) -> dict[str, Any]:
        if self.state_path.exists():
            try:
                data = json.loads(self.state_path.read_text(encoding="utf-8"))
                data.setdefault("jobs", {})
                return data
            except json.JSONDecodeError:
                backup = self.state_path.with_suffix(f".corrupt_{int(time.time())}.json")
                self.state_path.replace(backup)
        return {"version": 1, "jobs": {}}

    def save(self) -> None:
        if self.persist:
            atomic_write_json(self.state_path, self.state)

    def _rec(self, job_id: str) -> dict[str, Any]:
        return self.state["jobs"].setdefault(job_id, {"status": "pending", "attempts": 0})

    # -- input
    def rows(self) -> list[dict[str, Any]]:
        src = self.source
        if src.is_dir() or str(src).endswith(("/", "\\")) or src.suffix == "":
            return read_inbox(src)
        if not src.exists():
            raise FileNotFoundError(f"queue source not found: {src}")
        if src.suffix.lower() == ".csv":
            return read_csv(src, self.id_field)
        if src.suffix.lower() in (".xlsx", ".xlsm"):
            return read_xlsx(src, self.id_field)
        raise ValueError(f"unsupported queue source: {src.name} (use .csv, .xlsx or a folder)")

    def jobs(self) -> list[Job]:
        out, seen = [], set()
        for row in self.rows():
            job_id = str(row.get(self.id_field) or row.get("id") or "").strip()
            if not job_id or job_id.startswith("#"):
                continue
            if job_id in seen:
                self.warnings.append(f"duplicate id {job_id} ignored")
                continue
            seen.add(job_id)
            rec = self.state["jobs"].get(job_id, {})
            out.append(Job(id=job_id, data=row, status=rec.get("status", "pending"),
                           attempts=rec.get("attempts", 0), error=rec.get("error"),
                           result=rec.get("result", {})))
        return out

    def pending(self, include_failed: bool = True) -> list[Job]:
        all_jobs = self.jobs()
        fresh = [j for j in all_jobs if j.status == "pending"]
        retry = [j for j in all_jobs if include_failed and j.status == "failed" and j.attempts < self.max_attempts]
        return fresh + retry

    # -- transitions
    def mark_done(self, job: Job, result: dict[str, Any] | None = None) -> None:
        rec = self._rec(job.id)
        rec.update(status="done", attempts=job.attempts, error=None, result=result or {},
                   done_at=_now(), updated=_now())
        job.status = "done"
        self.save()

    def mark_failed(self, job: Job, error: BaseException | str) -> None:
        rec = self._rec(job.id)
        msg = f"{type(error).__name__}: {error}" if isinstance(error, BaseException) else str(error)
        rec.update(status="failed", attempts=job.attempts, error=msg[:500], updated=_now())
        job.status, job.error = "failed", msg
        self.save()

    def mark_skipped(self, job: Job, reason: str = "") -> None:
        rec = self._rec(job.id)
        rec.update(status="skipped", attempts=job.attempts, error=reason[:500] or None, updated=_now())
        job.status = "skipped"
        self.save()

    def mark_pending(self, job: Job) -> None:
        rec = self._rec(job.id)
        rec.update(status="pending", attempts=job.attempts, updated=_now())
        job.status = "pending"
        self.save()

    def retry_failed(self) -> int:
        n = 0
        for rec in self.state["jobs"].values():
            if rec.get("status") in ("failed", "skipped"):
                rec.update(status="pending", attempts=0, error=None)
                n += 1
        self.save()
        return n

    def reset(self, job_id: str) -> None:
        self.state["jobs"].pop(job_id, None)
        self.save()

    # -- stats
    def done_today(self) -> int:
        today = dt.date.today().isoformat()
        return sum(1 for r in self.state["jobs"].values()
                   if r.get("status") == "done" and str(r.get("done_at", "")).startswith(today))

    def summary(self) -> dict[str, int]:
        counts = {"pending": 0, "done": 0, "failed": 0, "skipped": 0}
        for job in self.jobs():
            status = job.status
            if status == "failed" and job.attempts < self.max_attempts:
                status = "failed"  # still retryable, shown as failed
            counts[status] = counts.get(status, 0) + 1
        counts["done_today"] = self.done_today()
        return counts

    def last_errors(self, n: int = 5) -> list[tuple[str, str]]:
        failed = [(jid, r.get("error", ""), r.get("updated", "")) for jid, r in self.state["jobs"].items()
                  if r.get("status") == "failed"]
        failed.sort(key=lambda t: t[2], reverse=True)
        return [(a, b) for a, b, _ in failed[:n]]

    # -- runner
    def run(self, process: Callable[[Job], dict[str, Any] | None], *, logger=None,
            limit: int | None = None, per_day: int | None = None, pace=None,
            retry_after_batch: bool = True, only: str | None = None,
            on_fail: Callable[[Job, BaseException], None] | None = None) -> RunReport:
        """Process pending jobs. process(job) returns an optional result dict.

        Inside process(): raise SkipJob("reason") to skip, HumanNeeded("reason")
        to stop the whole run (job goes back to pending).
        """
        log = logger.info if logger else print
        report = RunReport()
        todo = self.pending()
        if only:
            todo = [j for j in self.jobs() if j.id == only]
        for w in self.warnings:
            log(f"warning: {w}")
        if not todo:
            log("nothing to do - queue is empty or everything is done")
            return report
        log(f"{len(todo)} job(s) pending")
        retry_list: list[Job] = []
        retrying = False

        def attempt(job: Job) -> bool:
            job.attempts += 1
            log(f"[{job.id}] start (attempt {job.attempts}/{self.max_attempts})")
            try:
                result = process(job)
            except SkipJob as exc:
                self.mark_skipped(job, str(exc))
                report.skipped.append(job.id)
                log(f"[{job.id}] skipped: {exc}")
                return True
            except StopRun as exc:
                job.attempts -= 1  # not the job's fault
                self.mark_pending(job)
                report.stopped_reason = str(exc) or "stopped by the engine"
                return False
            except HumanNeeded as exc:
                job.attempts -= 1  # not the job's fault
                self.mark_pending(job)
                report.human_needed = str(exc)
                log(f"[{job.id}] HUMAN NEEDED: {exc}")
                return False
            except KeyboardInterrupt:
                job.attempts -= 1
                self.mark_pending(job)
                raise
            except Exception as exc:  # noqa: BLE001 - one bad job must not stop the batch
                if isinstance(exc, GiveUp):
                    job.attempts = max(job.attempts, self.max_attempts)  # no retries
                self.mark_failed(job, exc)
                if job.id in report.failed:
                    pass
                else:
                    report.failed.append(job.id)
                (logger.error if logger else print)(f"[{job.id}] FAILED: {type(exc).__name__}: {exc}")
                if on_fail:
                    try:
                        on_fail(job, exc)
                    except Exception:
                        pass
                if not retrying and job.attempts < self.max_attempts:
                    retry_list.append(job)  # one more try after the batch; later runs retry again
                return True
            self.mark_done(job, result if isinstance(result, dict) else None)
            if job.id in report.failed:
                report.failed.remove(job.id)
            report.done.append(job.id)
            log(f"[{job.id}] done" if self.persist else f"[{job.id}] rehearsed OK (dry run - not marked done)")
            return True

        processed = 0
        for i, job in enumerate(todo):
            if limit is not None and processed >= limit:
                report.stopped_reason = f"per-run limit {limit} reached"
                break
            if per_day is not None and self.done_today() >= per_day:
                report.stopped_reason = f"daily limit {per_day} reached"
                break
            if pace is not None and not pace.in_active_hours():
                report.stopped_reason = "outside active hours"
                break
            if not attempt(job):
                break
            processed += 1
            if pace is not None and i < len(todo) - 1:
                pace.between_jobs()

        if retry_after_batch and retry_list and not report.human_needed and not (
                report.stopped_reason and not report.stopped_reason.startswith("per-run limit")):
            retrying = True
            log(f"retrying {len(retry_list)} failed job(s) after the batch")
            for job in list(retry_list):
                if per_day is not None and self.done_today() >= per_day:
                    break
                if pace is not None:
                    pace.between_jobs()
                if not attempt(job):
                    break
        if report.stopped_reason:
            log(report.stopped_reason)
        log("summary: " + report.summary())
        return report
