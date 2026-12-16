"""Job queue: one job at a time, child process per ingest, failures and timeouts reported, dedupe, stop."""

import sys
import threading
import time
from pathlib import Path

import pytest

from road_to_donk import config, jobs, store
from road_to_donk.jobs import JobQueue


def py(code: str):
    return lambda path: [sys.executable, "-c", code]


def wait(job, timeout=20):
    end = time.monotonic() + timeout
    while job.status in ("queued", "running"):
        assert time.monotonic() < end, f"job {job.id} still {job.status}"
        time.sleep(0.02)
    return job


@pytest.fixture
def stopper():
    queues = []
    yield queues.append
    for q in queues:
        q.stop()


def test_ingest_runs_child_and_keeps_output(stopper):
    out = ["abcdef12: parse x.dem", "abcdef12: selesai (jkowi)", "data/engagements.parquet: 10 engagement",
           "review match terbaru: ..."]
    q = JobQueue(command=py("; ".join(f"print({line!r})" for line in out)))
    stopper(q)
    job = wait(q.ingest(Path("demos/1-abcdef12-0000-0000-0000-000000000000-1-1.dem")))
    assert job.status == "done" and job.message == "abcdef12: selesai (jkowi)"  # the demo's result line
    assert list(job.log) == out and job.started_at and job.finished_at
    assert job.public()["kind"] == "ingest" and job.label.endswith(".dem") and job.public()["demo_id"] == "abcdef12"


def test_failed_child_reports_the_error_line(stopper):
    # Like the real CLI: the error goes to stderr, then a summary still goes to stdout
    q = JobQueue(command=py("import sys; print('parsing'); print('GAGAL x.dem: boom', file=sys.stderr); "
                            "print('data/engagements.parquet: 0 engagement'); sys.exit(1)"))
    stopper(q)
    job = wait(q.ingest(Path("x.dem")))
    assert job.status == "failed" and job.message == "GAGAL x.dem: boom"
    # both streams are kept; their interleaving across the two pipes is not guaranteed
    assert sorted(job.log) == sorted(["parsing", "GAGAL x.dem: boom", "data/engagements.parquet: 0 engagement"])


def test_crash_reports_exception_line(stopper):
    q = JobQueue(command=py("raise MemoryError('parse ran out of memory')"))
    stopper(q)
    job = wait(q.ingest(Path("x.dem")))
    assert job.status == "failed" and job.message == "MemoryError: parse ran out of memory"


def test_same_demo_is_not_queued_twice(stopper):
    q = JobQueue(command=py("import time; time.sleep(0.5)"))
    stopper(q)
    a = q.ingest(Path("demos/a.dem"))
    assert q.ingest(Path("demos/a.dem")) is a  # queued or running: same job
    assert q.ingest(Path("demos/pro/a.dem.zst")) is a  # same demo_id
    wait(a)
    assert q.ingest(Path("demos/a.dem")) is not a  # finished: may run again


def test_one_job_at_a_time_and_worker_survives_errors(stopper):
    q = JobQueue()
    stopper(q)
    running, peak, lock = [0], [0], threading.Lock()

    def work(job):
        with lock:
            running[0] += 1
            peak[0] = max(peak[0], running[0])
        time.sleep(0.05)
        with lock:
            running[0] -= 1
        return "ok"

    def broken(job):
        raise ValueError("bad archive")

    js = [q.submit("ingest", f"d{i}", work) for i in range(3)]
    bad = q.submit("import", "x", broken)
    js.append(q.submit("ingest", "after", work))
    for j in js + [bad]:
        wait(j)
    assert peak[0] == 1
    assert bad.status == "failed" and bad.message == "ValueError: bad archive"
    assert all(j.status == "done" for j in js)
    assert [j.label for j in q.list()][:2] == ["after", "x"]  # newest first


def test_timeout_kills_child(stopper):
    q = JobQueue(command=py("import time; time.sleep(30)"), timeout_s=0.5)
    stopper(q)
    t = time.monotonic()
    job = wait(q.ingest(Path("slow.dem")))
    assert job.status == "failed" and time.monotonic() - t < 10


def test_stop_ends_running_child():
    q = JobQueue(command=py("import time; time.sleep(30)"))
    job = q.ingest(Path("slow.dem"))
    while job.status != "running":
        time.sleep(0.02)
    time.sleep(0.3)  # child started
    t = time.monotonic()
    q.stop()
    assert job.status == "failed" and job.message == "server stopped" and time.monotonic() - t < 10


def _meta(demo_id, parse=None, analysis=None, done=("jkowi",), targets=("jkowi",)):
    return {"demo_id": demo_id, "parse_version": config.PARSE_VERSION if parse is None else parse,
            "analysis_version": config.ANALYSIS_VERSION if analysis is None else analysis,
            "players_done": list(done), "targets": list(targets)}


def test_pending_demos_parse_then_analyze(tmp_path, monkeypatch):
    (tmp_path / "pro").mkdir()
    for name in ["1-aaaaaaaa-0000-0000-0000-000000000000-1-1.dem", "1-bbbbbbbb-0000-0000-0000-000000000000-1-1.dem",
                 "1-cccccccc-0000-0000-0000-000000000000-1-1.dem.zst", "pro/team-a-vs-team-b-m1-mirage.dem.zst"]:
        (tmp_path / name).write_bytes(b"x")
    monkeypatch.setattr(config, "DEMOS_DIR", tmp_path)
    monkeypatch.setattr(store, "all_metas", lambda: [
        _meta("aaaaaaaa"),  # current: nothing to do
        _meta("bbbbbbbb", parse=config.PARSE_VERSION - 1),  # old parse, file here: parse again
        _meta("cccccccc", analysis=config.ANALYSIS_VERSION - 1),  # file here, but parse is current: analyze only
        _meta("dddddddd", analysis=config.ANALYSIS_VERSION - 1),  # file gone: analyze from the stored tables
        _meta("eeeeeeee", done=()),  # current version, target player missing
        _meta("ffffffff", done=("jkowi",), targets=("jkowi", "donk")),
        _meta("gggggggg", parse=config.MIN_PARSE_VERSION - 1, analysis=config.ANALYSIS_VERSION - 1),  # too old, no file
        # meta.json files from before the split: `pipeline_version` is both versions
        {"demo_id": "hhhhhhhh", "pipeline_version": config.MIN_PARSE_VERSION,
         "players_done": ["jkowi"], "targets": ["jkowi", "donk"]},
        {"demo_id": "iiiiiiii", "pipeline_version": config.MIN_PARSE_VERSION - 1,  # parse too old, no file
         "players_done": ["jkowi"], "targets": ["jkowi"]},
    ])
    got = {(p.demo_id, p.step, p.path.name if p.path else None) for p in jobs.pending_demos()}
    assert got == {
        ("bbbbbbbb", "parse", "1-bbbbbbbb-0000-0000-0000-000000000000-1-1.dem"),
        ("team-a-vs-team-b-m1-mirage", "parse", "team-a-vs-team-b-m1-mirage.dem.zst"),  # never parsed
        ("cccccccc", "analyze", None), ("dddddddd", "analyze", None), ("eeeeeeee", "analyze", None),
        ("ffffffff", "analyze", None), ("hhhhhhhh", "analyze", None),
    }


def test_analyze_job_runs_child_and_shares_the_demo_key(stopper):
    seen = []
    q = JobQueue(command=py("import time; time.sleep(0.5)"),
                 analyze=lambda demo_id: seen.append(demo_id) or [sys.executable, "-c", f"print('{demo_id}: selesai (jkowi)')"])
    stopper(q)
    a = q.analyze("abcdef12")
    assert q.analyze("abcdef12") is a  # one active job per demo
    job = wait(a)
    assert job.status == "done" and job.message == "abcdef12: selesai (jkowi)" and seen == ["abcdef12"]
    assert job.public()["kind"] == "analyze" and job.label == "abcdef12" and job.demo_id == "abcdef12"
    b = q.ingest(Path("demos/1-bbbbbbbb-0000-0000-0000-000000000000-1-1.dem"))
    assert q.analyze("bbbbbbbb") is b  # an ingest of the same demo is already queued or running
    wait(b)
