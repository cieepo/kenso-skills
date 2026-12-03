import json

import pytest

from kenso_kit import HumanNeeded, SkipJob
from kenso_kit.jobs import JobQueue, run_lock


def write_csv(path, rows):
    path.write_text("id,title\n" + "\n".join(f"{i},{t}" for i, t in rows) + "\n", encoding="utf-8")


def test_csv_queue_runs_and_is_idempotent(tmp_path):
    write_csv(tmp_path / "jobs.csv", [("A1", "one"), ("A2", "two"), ("#x", "comment"), ("", "blank")])
    q = JobQueue("jobs.csv", root=tmp_path)
    seen = []
    rep = q.run(lambda j: seen.append(j.id) or {"ok": j["title"]})
    assert seen == ["A1", "A2"]
    assert rep.exit_code == 0 and rep.done == ["A1", "A2"]
    # second run: nothing pending
    q2 = JobQueue("jobs.csv", root=tmp_path)
    assert q2.pending() == []
    state = json.loads((tmp_path / "state/state.json").read_text())
    assert state["jobs"]["A1"]["result"] == {"ok": "one"}


def test_failure_retry_after_batch_and_max_attempts(tmp_path):
    write_csv(tmp_path / "jobs.csv", [("B1", "x"), ("B2", "y")])
    calls = {"B1": 0}

    def process(job):
        if job.id == "B1":
            calls["B1"] += 1
            if calls["B1"] == 1:
                raise RuntimeError("flaky")
        return None

    q = JobQueue("jobs.csv", root=tmp_path, max_attempts=3)
    rep = q.run(process)
    assert calls["B1"] == 2  # retried after the batch
    assert set(rep.done) == {"B1", "B2"} and rep.failed == []


def test_permanent_failure_stops_after_max_attempts(tmp_path):
    write_csv(tmp_path / "jobs.csv", [("C1", "x")])
    q = JobQueue("jobs.csv", root=tmp_path, max_attempts=2)
    rep = q.run(lambda j: (_ for _ in ()).throw(ValueError("bad")))
    assert rep.exit_code == 1
    assert JobQueue("jobs.csv", root=tmp_path, max_attempts=2).pending() == []
    assert q.last_errors()[0][0] == "C1"
    assert q.retry_failed() == 1
    assert [j.id for j in JobQueue("jobs.csv", root=tmp_path).pending()] == ["C1"]


def test_skip_and_human_needed(tmp_path):
    write_csv(tmp_path / "jobs.csv", [("D1", "x"), ("D2", "y"), ("D3", "z")])

    def process(job):
        if job.id == "D1":
            raise SkipJob("not needed")
        if job.id == "D2":
            raise HumanNeeded("captcha")

    q = JobQueue("jobs.csv", root=tmp_path)
    rep = q.run(process)
    assert rep.skipped == ["D1"] and rep.human_needed == "captcha" and rep.exit_code == 2
    pend = [j.id for j in JobQueue("jobs.csv", root=tmp_path).pending()]
    assert pend == ["D2", "D3"]  # D2 back to pending, not counted as attempt


def test_limits(tmp_path):
    write_csv(tmp_path / "jobs.csv", [(f"E{i}", "x") for i in range(5)])
    q = JobQueue("jobs.csv", root=tmp_path)
    rep = q.run(lambda j: None, limit=2)
    assert len(rep.done) == 2
    rep = JobQueue("jobs.csv", root=tmp_path).run(lambda j: None, per_day=3)
    assert len(rep.done) == 1 and "daily" in rep.stopped_reason


def test_dry_run_persists_nothing(tmp_path):
    write_csv(tmp_path / "jobs.csv", [("F1", "x")])
    JobQueue("jobs.csv", root=tmp_path, persist=False).run(lambda j: None)
    assert not (tmp_path / "state/state.json").exists()


def test_inbox_with_sidecars(tmp_path):
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    (inbox / "vid1.mp4").write_bytes(b"x")
    (inbox / "vid1.txt").write_text("my caption #fyp", encoding="utf-8")
    (inbox / "vid1.json").write_text('{"schedule": "2026-01-01 18:00"}', encoding="utf-8")
    (inbox / "post2").mkdir()
    (inbox / "post2" / "1.jpg").write_bytes(b"x")
    (inbox / "post2" / "caption.txt").write_text("carousel", encoding="utf-8")
    (inbox / "desktop.ini").write_text("", encoding="utf-8")
    jobs = JobQueue("inbox", root=tmp_path).jobs()
    assert [j.id for j in jobs] == ["post2", "vid1"]
    vid = jobs[1]
    assert vid["caption"] == "my caption #fyp" and vid["schedule"] == "2026-01-01 18:00"
    assert jobs[0]["caption"] == "carousel" and len(jobs[0]["files"]) == 2


def test_xlsx_and_semicolon_csv(tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    wb = openpyxl.Workbook()
    wb.active.append(["id", "prompt"])
    wb.active.append(["X1", "a cat"])
    wb.save(tmp_path / "jobs.xlsx")
    assert JobQueue("jobs.xlsx", root=tmp_path).jobs()[0]["prompt"] == "a cat"
    (tmp_path / "s.csv").write_text("id;prompt\nS1;dog\n", encoding="utf-8")
    assert JobQueue("s.csv", root=tmp_path).jobs()[0]["prompt"] == "dog"


def test_run_lock_blocks_second_run(tmp_path):
    with run_lock(tmp_path):
        with pytest.raises(RuntimeError):
            with run_lock(tmp_path):
                pass
    with run_lock(tmp_path):  # released
        pass


def test_one_run_tries_a_failing_job_at_most_twice(tmp_path):
    write_csv(tmp_path / "jobs.csv", [("G1", "x")])
    calls = []
    q = JobQueue("jobs.csv", root=tmp_path, max_attempts=5)
    q.run(lambda j: calls.append(1) or (_ for _ in ()).throw(RuntimeError("down")))
    assert len(calls) == 2  # first try + one retry after the batch
    assert [j.id for j in JobQueue("jobs.csv", root=tmp_path, max_attempts=5).pending()] == ["G1"]


def test_stop_run_keeps_job_pending_quietly(tmp_path):
    from kenso_kit import StopRun
    write_csv(tmp_path / "jobs.csv", [("H1", "x"), ("H2", "y")])

    def process(job):
        raise StopRun("site quota reached")

    rep = JobQueue("jobs.csv", root=tmp_path).run(process)
    assert rep.exit_code == 0 and rep.stopped_reason == "site quota reached" and not rep.human_needed
    assert [j.id for j in JobQueue("jobs.csv", root=tmp_path).pending()] == ["H1", "H2"]


def test_subtitles_are_sidecars(tmp_path):
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    (inbox / "v.mp4").write_bytes(b"x")
    (inbox / "v.srt").write_text("1\n", encoding="utf-8")
    assert [j.id for j in JobQueue("inbox", root=tmp_path).jobs()] == ["v"]


def test_give_up_fails_without_retry(tmp_path):
    from kenso_kit import GiveUp
    write_csv(tmp_path / "jobs.csv", [("K1", "x")])
    calls = []
    q = JobQueue("jobs.csv", root=tmp_path, max_attempts=3)
    rep = q.run(lambda j: calls.append(1) or (_ for _ in ()).throw(GiveUp("refused")))
    assert len(calls) == 1 and rep.failed == ["K1"]
    assert JobQueue("jobs.csv", root=tmp_path).pending() == []
