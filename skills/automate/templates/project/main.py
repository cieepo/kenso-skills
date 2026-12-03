"""__ENGINE_NAME__ - entry point. Built with kenso-skills (https://github.com/cieepo/kenso-skills).

Usage (or just double-click the .bat files):
    python main.py                  process the queue (same as: run)
    python main.py run --limit 5    process at most 5 jobs
    python main.py run --dry-run    walk through everything but do NOT post/send/buy
    python main.py run --only ID    process one job
    python main.py login            open the browser and log in once by hand
    python main.py status           what is done / pending / failed
    python main.py retry-failed     put failed jobs back in the queue
    python main.py doctor           check that everything is installed and configured
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))

from kenso_kit import EXIT_CONFIG, EXIT_HUMAN, EXIT_OK, ConfigError, HumanNeeded  # noqa: E402
from kenso_kit.config import load_config  # noqa: E402
from kenso_kit.jobs import JobQueue, run_lock  # noqa: E402
from kenso_kit.log import get_logger, save_failure, utf8_console  # noqa: E402
from kenso_kit.notify import configured as notify_channels, notify  # noqa: E402
from kenso_kit.pace import Pace  # noqa: E402

import engine  # noqa: E402  (the engine-specific logic lives in engine.py)


def build_ctx(cfg, args) -> SimpleNamespace:
    log = get_logger(cfg.get_path("engine.name", ROOT.name), ROOT / "logs")
    os.environ.setdefault("KENSO_ENGINE_NAME", str(cfg.get_path("engine.name", ROOT.name)))
    dry = bool(getattr(args, "dry_run", False) or cfg.get("dry_run", False))
    return SimpleNamespace(cfg=cfg, log=log, pace=Pace.from_config(cfg), browser=None, dry_run=dry,
                           root=ROOT, out=ROOT / "output", notify=notify, args=args)


def make_queue(cfg, dry: bool) -> JobQueue:
    q = cfg.get("queue") or {}
    return JobQueue(q.get("source", "jobs.csv"), root=ROOT, id_field=q.get("id_field", "id"),
                    max_attempts=int(q.get("max_attempts", 3)), persist=not dry)


def open_browser(ctx):
    from kenso_kit.browser import Browser
    headless = True if getattr(ctx.args, "headless", False) else None
    kw = {"headless": headless} if headless else {}
    return Browser.from_config(ctx.cfg, logger=ctx.log, pace=ctx.pace, logs=ROOT / "logs",
                               downloads=ROOT / "output", login_check=getattr(engine, "LOGGED_IN", None), **kw)


def cmd_run(cfg, args) -> int:
    ctx = build_ctx(cfg, args)
    ctx.out.mkdir(exist_ok=True)
    if hasattr(engine, "prepare"):
        # runs every time, even with an empty queue: rebuild the queue, refresh data,
        # or do check-only work (e.g. post checks) before jobs are read
        engine.prepare(ctx)
    queue = make_queue(cfg, ctx.dry_run)
    if not queue.pending() and not args.only:
        ctx.log.info("nothing to do - add jobs to the queue first")
        return EXIT_OK
    if ctx.dry_run:
        ctx.log.info("DRY RUN - nothing will be posted, sent or saved as done")
    limits = cfg.get("limits") or {}
    with run_lock(ROOT / "state"):
        browser = None
        try:
            if getattr(engine, "NEEDS_BROWSER", False):
                browser = open_browser(ctx).start()
                ctx.browser = browser
                if getattr(engine, "LOGIN_URL", None):
                    browser.ensure_logged_in(engine.LOGIN_URL, getattr(engine, "LOGGED_IN", None))
            if hasattr(engine, "setup"):
                engine.setup(ctx)

            def on_fail(job, exc):
                path = save_failure(job.id, exc, ROOT / "logs", page=browser._page if browser else None)
                ctx.log.info(f"  details saved: {path.name}")

            report = queue.run(lambda job: engine.process(job, ctx), logger=ctx.log,
                               limit=args.limit if args.limit is not None else (1 if args.once else limits.get("per_run")),
                               per_day=limits.get("per_day"), pace=ctx.pace, only=args.only, on_fail=on_fail)
        except HumanNeeded as exc:
            ctx.log.warning(f"HUMAN NEEDED: {exc}")
            notify(f"Stopped - needs you: {exc}")
            return EXIT_HUMAN
        finally:
            if hasattr(engine, "teardown"):
                try:
                    engine.teardown(ctx)
                except Exception as exc:
                    ctx.log.warning(f"teardown: {exc}")
            if browser:
                browser.close()
    events = set(cfg.get_path("notify.on", ["human_needed", "run_failed"]) or [])
    if report.human_needed and "human_needed" in events:
        notify(f"Stopped - needs you: {report.human_needed}")
    elif report.failed and "run_failed" in events:
        notify(f"Run finished with problems: {report.summary()}. Failed: {', '.join(report.failed[:10])}")
    elif "run_summary" in events and (report.done or report.failed):
        notify(f"Run finished: {report.summary()}")
    return report.exit_code


def cmd_login(cfg, args) -> int:
    if not getattr(engine, "NEEDS_BROWSER", False):
        print("This engine does not use a browser - nothing to log in to.")
        return EXIT_OK
    ctx = build_ctx(cfg, args)
    url = getattr(engine, "LOGIN_URL", None) or "about:blank"
    mode = str(cfg.get_path("browser.login_mode", "plain")).lower()
    if mode == "plain" and not cfg.get_path("browser.cdp_url"):
        from kenso_kit.browser import open_plain_browser
        print()
        print("  Your browser opens in a separate window (the engine's own profile).")
        print("  1. Log in like you normally do (password, QR code, phone prompt...).")
        print("  2. When you see you are logged in, CLOSE that browser window.")
        print("  The engine never sees your password; it only reuses the saved session.")
        print()
        if open_plain_browser(cfg.get_path("browser.channel", "chrome"), ROOT / cfg.get_path(
                "browser.profile", "state/browser-profile"), url):
            print("  Window closed - checking the login...")
            import time as _time
            ok = False
            for attempt in range(3):  # the browser may still be shutting down for a few seconds
                _time.sleep(3)
                try:
                    with open_browser(ctx) as b:
                        b.goto(url)
                        _time.sleep(3)
                        ok = b.is_logged_in(getattr(engine, "LOGGED_IN", None), timeout=10_000)
                    break
                except HumanNeeded:
                    print("  The site shows a check (CAPTCHA / verification) - the engine will ask you on its first run.")
                    ok = True
                    break
                except Exception as exc:  # noqa: BLE001
                    if attempt == 2:
                        print(f"  Could not check the login automatically ({type(exc).__name__}). Just run the engine.")
            print("  Logged in - session saved. You can run the engine now." if ok else
                  "  Not logged in yet (or the site needs a moment). Run login again if run.bat asks for it.")
            return EXIT_OK
        print("  (no installed browser found - using the engine's own window instead)")
    with open_browser(ctx) as b:
        b.login_session(url, getattr(engine, "LOGGED_IN", None))
    return EXIT_OK


def cmd_status(cfg, args) -> int:
    q = make_queue(cfg, dry=True)
    s = q.summary()
    print(f"\n  {cfg.get_path('engine.name', ROOT.name)}")
    print(f"  pending: {s['pending']}   done: {s['done']} (today {s['done_today']})   "
          f"failed: {s['failed']}   skipped: {s['skipped']}")
    for jid, err in q.last_errors():
        print(f"  ! {jid}: {err}")
    print()
    return EXIT_OK


def cmd_retry(cfg, args) -> int:
    n = make_queue(cfg, dry=False).retry_failed()
    print(f"{n} job(s) moved back to the queue")
    return EXIT_OK


def cmd_doctor(cfg, args) -> int:
    import importlib
    import shutil
    ok = True

    def line(good: bool, text: str, fix: str = "") -> None:
        nonlocal ok
        ok &= good
        print(f"  [{'OK' if good else '!!'}] {text}" + (f"\n        fix: {fix}" if not good and fix else ""))

    print()
    line(sys.version_info >= (3, 10), f"Python {sys.version.split()[0]}", "install Python 3.10+")
    for mod in getattr(engine, "REQUIRES", []) + ["yaml", "requests"]:
        try:
            importlib.import_module(mod)
            line(True, f"module {mod}")
        except ImportError:
            line(False, f"module {mod}", "double-click setup.bat")
    if getattr(engine, "NEEDS_FFMPEG", False):
        line(bool(shutil.which("ffmpeg")), "ffmpeg", "Windows: winget install Gyan.FFmpeg")
    try:
        q = make_queue(cfg, dry=True)
        line(True, f"queue {q.source.name}: {len(q.jobs())} job(s), {len(q.pending())} pending")
    except Exception as exc:
        line(False, f"queue: {exc}", "check queue.source in config.yaml")
    chans = notify_channels()
    line(True, f"notifications: {', '.join(chans) if chans else 'off (optional - see .env.example)'}")
    if chans and getattr(args, "ping", False):
        notify("Test notification - it works!")
    if hasattr(engine, "doctor"):
        for good, text, fix in engine.doctor(cfg):
            line(good, text, fix)
    print("\n  All good!\n" if ok else "\n  Fix the items marked !! and run doctor again.\n")
    return EXIT_OK if ok else EXIT_CONFIG


def main() -> int:
    utf8_console()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd")
    run = sub.add_parser("run", help="process the queue")
    for p in (ap, run):
        p.add_argument("--limit", type=int, default=None, help="max jobs this run")
        p.add_argument("--once", action="store_true", help="process a single job")
        p.add_argument("--dry-run", action="store_true", help="do everything except the final post/send")
        p.add_argument("--only", default=None, help="process only this job id")
        p.add_argument("--headless", action="store_true", help="hide the browser window")
    sub.add_parser("login", help="log in once by hand")
    sub.add_parser("status", help="show progress")
    sub.add_parser("retry-failed", help="re-queue failed jobs")
    doc = sub.add_parser("doctor", help="check the setup")
    doc.add_argument("--ping", action="store_true", help="send a test notification")
    args = ap.parse_args()
    try:
        cfg = load_config(ROOT / "config.yaml")
    except ConfigError as exc:
        print(f"CONFIG ERROR: {exc}")
        return EXIT_CONFIG
    commands = {None: cmd_run, "run": cmd_run, "login": cmd_login, "status": cmd_status,
                "retry-failed": cmd_retry, "doctor": cmd_doctor}
    try:
        return commands[args.cmd](cfg, args)
    except ConfigError as exc:
        print(f"CONFIG ERROR: {exc}")
        return EXIT_CONFIG
    except RuntimeError as exc:
        if "already in progress" in str(exc):
            print("Another run of this engine is already going. Wait for it to finish.")
            return EXIT_OK
        raise
    except KeyboardInterrupt:
        print("\nStopped by you. Progress is saved - run again to continue.")
        return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
