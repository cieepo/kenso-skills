#!/usr/bin/env python3
"""schedule.py - schedule a kenso engine on this computer (Windows / macOS / Linux). No Claude usage.

    python schedule.py add <engine> --daily 09:00 [--days MON,THU]
    python schedule.py add <engine> --every 2h            (also: 30m)
    python schedule.py add <engine> --at-logon
    python schedule.py list                               schedules + next run + last result + health
    python schedule.py run <engine>                       start it now through the scheduler (Windows/mac)
    python schedule.py add <engine> --daily 02:30 --maintenance     nightly cleanup + retry-failed (task id <engine>-maintenance)
    python schedule.py remove <engine>                    (maintenance task: remove <engine>-maintenance)
    python schedule.py check [--notify]                   health check: exit 1 + (optional) ping if something is wrong

<engine> = folder name under ~/kenso-automations, or a path to an engine folder.
The scheduled command is the engine's own launcher with arguments, `run.bat run` / `./run.sh run`
(arguments make the launcher skip its "press any key" pause). Change with --args "run --limit 5".
Browser engines stay headful (no --headless) unless proven otherwise: sites flag hidden browsers more often.

Options:
    --print            show exactly what would be created, change nothing (add several --platform to preview)
    --platform P       with --print only: windows | linux | mac
    --wake             Windows: wake the PC for the task (default off)
    --no-harden        Windows: keep Task Scheduler defaults (no battery / missed-run settings)

Windows: tasks live in the Task Scheduler folder \\kenso\\ and run only while the user is logged in
(needed so the browser window can open). Linux: user crontab lines tagged `# kenso:<engine>`.
macOS: a LaunchAgent ~/Library/LaunchAgents/com.kenso.<engine>.plist.
Exit codes of the engine are the health signal: 0 ok, 1 some jobs failed, 2 human needed, 3 config error.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import plistlib
import re
import shlex
import subprocess
import sys
from pathlib import Path

MAINTENANCE = Path(__file__).resolve().parent / "maintenance.py"
WORKSPACE = Path(os.environ.get("KENSO_WORKSPACE") or Path.home() / "kenso-automations")
REGISTRY = WORKSPACE / "_shared" / "schedules.json"
TASK_DIR = "kenso"
DAYS = ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"]
RESULT_TEXT = {0: "ok", 1: "some jobs failed", 2: "HUMAN NEEDED (login/CAPTCHA)", 3: "CONFIG ERROR",
               267009: "running now", 267011: "never ran yet", 267014: "stopped (time limit)",
               267008: "ready"}
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def die(msg: str, code: int = 3) -> None:
    print(f"ERROR: {msg}")
    sys.exit(code)


def host() -> str:
    return {"win32": "windows", "darwin": "mac"}.get(sys.platform, "linux")


# ------------------------------------------------------------------ plan
class Plan:
    def __init__(self, engine: str, folder: Path, args: argparse.Namespace, plat: str):
        self.engine, self.folder, self.plat = engine, folder, plat
        self.maintenance = bool(args.maintenance)
        self.task_id = engine + ("-maintenance" if self.maintenance else "")
        if self.maintenance:
            self.exe = sys.executable
            self.extra = [str(MAINTENANCE), str(folder), "--keep-days", "30"]
        else:
            self.exe = str(folder / ("run.bat" if plat == "windows" else "run.sh"))
            self.extra = shlex.split(args.args, posix=(os.name != "nt")) if args.args else ["run"]
        self.daily = args.daily
        self.days = [d.strip().upper()[:3] for d in args.days.split(",")] if args.days else []
        self.every = args.every
        self.logon = args.at_logon
        self.wake, self.harden = args.wake, not args.no_harden
        for d in self.days:
            if d not in DAYS:
                die(f"--days: '{d}' is not one of {','.join(DAYS)}")
        if self.daily:
            if not re.fullmatch(r"([01]?\d|2[0-3]):[0-5]\d", self.daily):
                die("--daily needs HH:MM, e.g. 09:00")
            self.daily = f"{int(self.daily.split(':')[0]):02d}:{self.daily.split(':')[1]}"
        self.every_n, self.every_unit = 0, ""
        if self.every:
            m = re.fullmatch(r"(\d+)\s*([mh])", self.every.lower())
            if not m or int(m.group(1)) < 1:
                die("--every needs e.g. 2h or 30m")
            self.every_n, self.every_unit = int(m.group(1)), m.group(2)
            if (self.every_unit == "h" and self.every_n > 23) or (self.every_unit == "m" and self.every_n > 1439):
                die("--every too large (max 23h / 1439m); use --daily")
            if self.every_unit == "m" and self.every_n < 5:
                die("--every: minimum 5m (engines need time to finish; a lock prevents overlaps anyway)")
        if sum(bool(x) for x in (self.daily, self.every, self.logon)) != 1:
            die("choose exactly one of --daily HH:MM | --every 2h | --at-logon")

    @property
    def kind(self) -> str:
        return "logon" if self.logon else "every" if self.every else ("weekly" if self.days else "daily")

    @property
    def text(self) -> str:
        if self.logon:
            return "at logon"
        if self.every:
            return f"every {self.every_n}{self.every_unit}"
        return f"daily {self.daily}" + (f" on {','.join(self.days)}" if self.days else "")

    @property
    def max_age(self) -> dt.timedelta | None:
        """How old the last run may be before we call the schedule overdue."""
        if self.kind == "every":
            return dt.timedelta(minutes=self.every_n * (60 if self.every_unit == "h" else 1) * 2 + 10)
        return {"daily": dt.timedelta(hours=26), "weekly": dt.timedelta(days=8)}.get(self.kind)


def resolve_engine(name: str) -> tuple[str, Path]:
    p = Path(name).expanduser()
    folder = p if (p / "main.py").exists() else WORKSPACE / name
    if not (folder / "main.py").exists():
        die(f"'{name}' is not an engine folder (no main.py). Looked in {folder}. "
            f"Build it first with the automate skill.")
    return folder.name, folder.resolve()


def safe_name(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "-", name)


# ------------------------------------------------------------------ windows
def win_task_name(engine: str) -> str:
    return f"{TASK_DIR}\\{safe_name(engine)}"


def win_create_cmd(plan: Plan) -> list[str]:
    tr = f'"{plan.exe}" ' + " ".join(f'"{a}"' if " " in a else a for a in plan.extra)
    if len(tr) > 250:
        die("the engine path is too long for Task Scheduler (limit 261 chars). Move the engine to a shorter path.")
    cmd = ["schtasks", "/Create", "/TN", win_task_name(plan.task_id), "/TR", tr, "/F", "/RL", "LIMITED"]
    if plan.kind == "logon":
        cmd += ["/SC", "ONLOGON", "/DELAY", "0001:00"]
    elif plan.kind == "every":
        cmd += ["/SC", "HOURLY" if plan.every_unit == "h" else "MINUTE", "/MO", str(plan.every_n)]
    elif plan.kind == "weekly":
        cmd += ["/SC", "WEEKLY", "/D", ",".join(plan.days), "/ST", plan.daily]
    else:
        cmd += ["/SC", "DAILY", "/ST", plan.daily]
    return cmd


def win_harden_ps(plan: Plan) -> str:
    flags = "-StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries " \
            "-MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 6)"
    if plan.wake:
        flags += " -WakeToRun"
    return (f"$s = New-ScheduledTaskSettingsSet {flags}; "
            f"Set-ScheduledTask -TaskPath '\\{TASK_DIR}\\' -TaskName '{safe_name(plan.task_id)}' -Settings $s | Out-Null")


def win_logon_ps(plan: Plan) -> str:
    """schtasks /SC ONLOGON needs admin rights; Register-ScheduledTask with a per-user trigger does not."""
    args = " ".join(plan.extra).replace("'", "''")
    flags = ("-StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries "
             "-MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 6)")
    if plan.wake:
        flags += " -WakeToRun"
    launcher = plan.exe.replace("'", "''")
    folder = str(plan.folder).replace("'", "''")
    return (f"$a = New-ScheduledTaskAction -Execute '{launcher}' -Argument '{args}' -WorkingDirectory '{folder}'; "
            '$t = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\\$env:USERNAME"; $t.Delay = "PT1M"; '
            f"$s = New-ScheduledTaskSettingsSet {flags}; "
            f"Register-ScheduledTask -TaskPath '\\{TASK_DIR}\\' -TaskName '{safe_name(plan.task_id)}' "
            "-Action $a -Trigger $t -Settings $s -Force | Out-Null")


def run(cmd: list[str], check: bool = True) -> subprocess.CompletedProcess:
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if check and r.returncode != 0:
        die(f"{' '.join(cmd[:2])} failed ({r.returncode}): {(r.stderr or r.stdout).strip()}", 1)
    return r


def ps(script: str) -> subprocess.CompletedProcess:
    return subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                          capture_output=True, text=True, encoding="utf-8", errors="replace")


def win_live() -> dict[str, dict]:
    script = ("$ErrorActionPreference='SilentlyContinue';"
              f"$r=@(Get-ScheduledTask -TaskPath '\\{TASK_DIR}\\' | ForEach-Object {{ $i=$_ | Get-ScheduledTaskInfo;"
              "[pscustomobject]@{name=$_.TaskName;state=[string]$_.State;"
              "next=$(if($i.NextRunTime){$i.NextRunTime.ToString('s')});"
              "last=$(if($i.LastRunTime){$i.LastRunTime.ToString('s')});result=$i.LastTaskResult} });"
              "ConvertTo-Json -InputObject $r -Compress")
    out = ps(script).stdout.strip()
    try:
        data = json.loads(out) if out else []
    except ValueError:
        return {}
    return {d["name"]: d for d in (data if isinstance(data, list) else [data])}


# ------------------------------------------------------------------ cron / launchd
def cron_line(plan: Plan) -> str:
    folder, log = shlex.quote(str(plan.folder)), "logs/scheduled.log"
    args = " ".join(shlex.quote(a) for a in plan.extra)
    if plan.kind == "logon":
        when = "@reboot"
    elif plan.kind == "every":
        when = f"*/{plan.every_n} * * * *" if plan.every_unit == "m" else f"0 */{plan.every_n} * * *"
    else:
        h, m = plan.daily.split(":")
        dow = ",".join(d.lower() for d in plan.days) if plan.days else "*"
        when = f"{int(m)} {int(h)} * * {dow}"
    stamp = "$(date +\\%Y-\\%m-\\%dT\\%H:\\%M:\\%S)"
    return (f"{when} cd {folder} && {shlex.quote(plan.exe)} {args} >> {log} 2>&1; "
            f'echo "{stamp} exit=$?" >> {log}  # kenso:{plan.task_id}')


def launchd_plist(plan: Plan) -> dict:
    d: dict = {"Label": f"com.kenso.{safe_name(plan.task_id)}",
               "ProgramArguments": [plan.exe, *plan.extra],
               "WorkingDirectory": str(plan.folder),
               "StandardOutPath": str(plan.folder / "logs" / "launchd.log"),
               "StandardErrorPath": str(plan.folder / "logs" / "launchd.log")}
    if plan.kind == "logon":
        d["RunAtLoad"] = True
    elif plan.kind == "every":
        d["StartInterval"] = plan.every_n * (3600 if plan.every_unit == "h" else 60)
    else:
        h, m = (int(x) for x in plan.daily.split(":"))
        if plan.days:
            d["StartCalendarInterval"] = [{"Weekday": DAYS.index(x) + 1, "Hour": h, "Minute": m} for x in plan.days]
        else:
            d["StartCalendarInterval"] = {"Hour": h, "Minute": m}
    return d


def plist_path(engine: str) -> Path:
    return Path.home() / "Library" / "LaunchAgents" / f"com.kenso.{safe_name(engine)}.plist"


def crontab_read() -> list[str]:
    r = run(["crontab", "-l"], check=False)
    return r.stdout.splitlines() if r.returncode == 0 else []


def crontab_write(lines: list[str]) -> None:
    p = subprocess.run(["crontab", "-"], input="\n".join(lines) + "\n", text=True, capture_output=True)
    if p.returncode != 0:
        die(f"crontab failed: {p.stderr.strip()}", 1)


# ------------------------------------------------------------------ registry
def reg_load() -> dict:
    try:
        return json.loads(REGISTRY.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def reg_save(data: dict) -> None:
    REGISTRY.parent.mkdir(parents=True, exist_ok=True)
    REGISTRY.write_text(json.dumps(data, indent=2), encoding="utf-8")


# ------------------------------------------------------------------ commands
def cmd_add(args) -> int:
    engine, folder = resolve_engine(args.engine)
    plat = args.platform or host()
    plan = Plan(engine, folder, args, plat)
    if args.platform and not args.print:
        die("--platform only works together with --print")
    if not plan.maintenance and not Path(plan.exe).exists() and not args.print:
        die(f"{plan.exe} is missing - rebuild the launcher with new_engine.py --force")

    if args.print:
        print(f"[{plat}] engine={plan.task_id} schedule={plan.text} folder={folder}")
        if plat == "windows":
            if plan.kind == "logon":
                print("powershell: " + win_logon_ps(plan))
            else:
                print("schtasks:   " + subprocess.list2cmdline(win_create_cmd(plan)))
                if plan.harden:
                    print("powershell: " + win_harden_ps(plan))
        elif plat == "linux":
            print("crontab line:\n  " + cron_line(plan))
        else:
            print(f"{plist_path(plan.task_id)}:\n" + plistlib.dumps(launchd_plist(plan)).decode())
        print("(nothing was changed)")
        return 0

    if plat == "windows":
        if plan.kind == "logon":
            r = ps(win_logon_ps(plan))
            if r.returncode != 0:
                die(f"could not create the logon task: {(r.stderr or r.stdout).strip()[:300]}", 1)
        else:
            run(win_create_cmd(plan))
        if plan.harden and plan.kind != "logon":
            r = ps(win_harden_ps(plan))
            if r.returncode != 0:
                print(f"note: task created, but battery/missed-run settings could not be applied: {r.stderr.strip()[:200]}")
        print(f"Scheduled '{plan.task_id}' {plan.text}  (Task Scheduler: \\{win_task_name(plan.task_id)})")
        print("It runs while you are logged in. Verify: python schedule.py list")
    elif plat == "linux":
        lines = [ln for ln in crontab_read() if not ln.rstrip().endswith(f"# kenso:{plan.task_id}")]
        crontab_write(lines + [cron_line(plan)])
        print(f"Scheduled '{plan.task_id}' {plan.text} in your crontab. Browser engines need a desktop session "
              f"(cron has no DISPLAY: add `DISPLAY=:0` above the line if needed). See references/os-notes.md")
    else:
        path = plist_path(plan.task_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        (folder / "logs").mkdir(exist_ok=True)
        label = f"gui/{os.getuid()}/com.kenso.{safe_name(plan.task_id)}"
        run(["launchctl", "bootout", label], check=False)
        path.write_bytes(plistlib.dumps(launchd_plist(plan)))
        run(["launchctl", "bootstrap", f"gui/{os.getuid()}", str(path)])
        print(f"Scheduled '{plan.task_id}' {plan.text} (LaunchAgent {path.name})")
    reg = reg_load()
    reg[plan.task_id] = {"schedule": plan.text, "kind": plan.kind, "folder": str(folder), "args": plan.extra, "maintenance": plan.maintenance,
                   "platform": plat, "created": dt.datetime.now().isoformat(timespec="seconds"),
                   "max_age_minutes": int(plan.max_age.total_seconds() // 60) if plan.max_age else None}
    reg_save(reg)
    return 0


def cmd_remove(args) -> int:
    engine = Path(args.engine).name if (Path(args.engine) / "main.py").exists() else args.engine
    plat = host()
    removed = False
    if plat == "windows":
        r = run(["schtasks", "/Delete", "/TN", win_task_name(engine), "/F"], check=False)
        removed = r.returncode == 0  # "not found" is fine: the registry entry is still cleaned below
    elif plat == "linux":
        lines = crontab_read()
        keep = [ln for ln in lines if not ln.rstrip().endswith(f"# kenso:{engine}")]
        removed = len(keep) != len(lines)
        if removed:
            crontab_write(keep)
    else:
        path = plist_path(engine)
        run(["launchctl", "bootout", f"gui/{os.getuid()}/com.kenso.{safe_name(engine)}"], check=False)
        removed = path.exists()
        path.unlink(missing_ok=True)
    reg = reg_load()
    if reg.pop(engine, None) is not None:
        reg_save(reg)
        removed = True
    print(f"Removed schedule for '{engine}'." if removed else f"No schedule found for '{engine}'.")
    return 0 if removed else 1


def parse_ts(s: str | None) -> dt.datetime | None:
    try:
        t = dt.datetime.fromisoformat(s) if s else None
    except ValueError:
        return None
    return t if t and t.year > 2000 else None


def gather() -> list[dict]:
    """One row per scheduled engine: schedule, next/last run, result, health."""
    reg, plat, now = reg_load(), host(), dt.datetime.now()
    live = win_live() if plat == "windows" else {}
    rows = []
    names = set(reg) | {n for n in live}
    for name in sorted(names):
        rec = reg.get(name, {})
        row = {"engine": name, "schedule": rec.get("schedule", "?"), "next": None, "last": None, "result": None,
               "state": "", "problem": ""}
        if plat == "windows":
            lv = live.get(safe_name(name))
            if lv is None:
                row["problem"] = "registered but not in Task Scheduler (deleted by hand?)"
            else:
                nxt = lv.get("next")
                row.update(next=nxt if isinstance(nxt, str) else None, last=parse_ts(lv.get("last")), result=lv.get("result"), state=lv.get("state"))
        else:  # cron/launchd: exit codes are appended to logs/scheduled.log
            folder = Path(rec.get("folder", WORKSPACE / name))
            lg = folder / "logs" / "scheduled.log"
            if lg.exists():
                m = re.findall(r"^(\S+) exit=(\d+)", lg.read_text(encoding="utf-8", errors="replace"), re.M)
                if m:
                    row["last"], row["result"] = parse_ts(m[-1][0]), int(m[-1][1])
            row["state"] = "scheduled"
        res = row["result"]
        if isinstance(res, int) and res not in (0, 267009, 267011, 267008) and not row["problem"]:
            row["problem"] = RESULT_TEXT.get(res, f"exit {res} (0x{res & 0xFFFFFFFF:X})")
        max_age = rec.get("max_age_minutes")
        if not row["problem"] and max_age and row["last"] and now - row["last"] > dt.timedelta(minutes=max_age):
            row["problem"] = f"overdue: last run {row['last']:%Y-%m-%d %H:%M} (PC off / asleep / logged out?)"
        if not row["problem"] and res == 267011 and rec.get("created"):
            created = parse_ts(rec["created"])
            if created and now - created > dt.timedelta(days=2) and rec.get("kind") != "logon":
                row["problem"] = "never ran since it was created"
        rows.append(row)
    return rows


def fmt(v) -> str:
    if v is None:
        return "-"
    t = parse_ts(v) if isinstance(v, str) else v
    return f"{t:%a %d %b %H:%M}" if isinstance(t, dt.datetime) else str(v)


def cmd_list(_args) -> int:
    rows = gather()
    if not rows:
        print("No kenso schedules. Add one: python schedule.py add <engine> --daily 09:00")
        return 0
    print(f"\n{'engine':<30}{'schedule':<20}{'next':<18}{'last':<18}{'result':<28}health")
    for r in rows:
        res = r["result"]
        res_text = "-" if res is None else RESULT_TEXT.get(res, f"exit {res}") if isinstance(res, int) else str(res)
        print(f"{r['engine']:<30}{r['schedule']:<20}{fmt(r['next']):<18}{fmt(r['last']):<18}{res_text:<28}"
              f"{'ATTENTION: ' + r['problem'] if r['problem'] else 'ok'}")
    print()
    return 0


def cmd_run(args) -> int:
    engine = Path(args.engine).name if (Path(args.engine) / "main.py").exists() else args.engine
    if host() == "windows":
        run(["schtasks", "/Run", "/TN", win_task_name(engine)])
    elif host() == "mac":
        run(["launchctl", "kickstart", f"gui/{os.getuid()}/com.kenso.{safe_name(engine)}"])
    else:
        die("on Linux run the engine directly: cd <engine> && ./run.sh run")
    print(f"Started '{engine}' through the scheduler.")
    return 0


def cmd_check(args) -> int:
    rows = [r for r in gather() if r["problem"]]
    if not rows:
        print("All schedules healthy.")
        return 0
    text = "; ".join(f"{r['engine']}: {r['problem']}" for r in rows)
    print("ATTENTION - " + text)
    if args.notify:
        sent = False
        for folder in [WORKSPACE / n for n in os.listdir(WORKSPACE)] if WORKSPACE.exists() else []:
            if (folder / "kenso_kit" / "notify.py").exists():
                sys.path.insert(0, str(folder))
                try:
                    from kenso_kit.config import load_config  # loads .env + _shared/notify.env into os.environ
                    from kenso_kit.notify import notify
                    try:
                        load_config(folder / "config.yaml")
                    except Exception:
                        pass
                    os.environ["KENSO_ENGINE_NAME"] = "kenso-health"
                    sent = notify(text)
                except Exception as exc:  # requests/yaml missing in this python
                    print(f"could not notify from system python ({exc}). Run this with an engine's python: "
                          f"{folder / '.venv' / 'Scripts' / 'python'} {Path(__file__).name} check --notify")
                break
        if not sent:
            print("(no notification channel configured - see references/notifications.md)")
    return 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    add = sub.add_parser("add", help="schedule an engine")
    add.add_argument("engine")
    add.add_argument("--daily", metavar="HH:MM")
    add.add_argument("--days", metavar="MON,THU", help="with --daily: only these weekdays")
    add.add_argument("--every", metavar="2h|30m")
    add.add_argument("--at-logon", action="store_true")
    add.add_argument("--maintenance", action="store_true",
                     help="schedule nightly housekeeping (log cleanup + retry-failed) instead of the engine run")
    add.add_argument("--args", default="", help='launcher arguments, default "run"')
    add.add_argument("--wake", action="store_true")
    add.add_argument("--no-harden", action="store_true")
    add.add_argument("--print", action="store_true", help="dry run: show what would be created")
    add.add_argument("--platform", choices=["windows", "linux", "mac"])
    sub.add_parser("list")
    rm = sub.add_parser("remove")
    rm.add_argument("engine")
    rn = sub.add_parser("run", help="start a scheduled engine now")
    rn.add_argument("engine")
    ck = sub.add_parser("check", help="health check")
    ck.add_argument("--notify", action="store_true", help="send a notification when something is wrong")
    args = ap.parse_args()
    return {"add": cmd_add, "list": cmd_list, "remove": cmd_remove, "run": cmd_run, "check": cmd_check}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
