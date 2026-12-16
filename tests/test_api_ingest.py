"""Write endpoints: pending demos, ingest queue, upload, FACEIT sync, and the paid coach review (faked)."""

import sys
import time

import pytest
from fastapi.testclient import TestClient

from road_to_donk import coach, config, faceit, store
from road_to_donk.api.app import create_app
from road_to_donk.api.routes import matches as matches_route
from road_to_donk.jobs import JobQueue

FACEIT_DEMO = "1-abcdef12-0000-0000-0000-000000000000-1-1.dem"
UPLOAD = {"x-requested-with": "road-to-donk"}


@pytest.fixture
def demos(tmp_path, monkeypatch):
    d = tmp_path / "demos"
    d.mkdir()
    monkeypatch.setattr(config, "DEMOS_DIR", d)
    monkeypatch.setattr(config, "ROOT", tmp_path)
    monkeypatch.setattr(store, "all_metas", lambda: [])
    return d


@pytest.fixture
def client(tmp_path):
    jobs = JobQueue(command=lambda path: [sys.executable, "-c", f"print('ingested {path.name}')"])
    app = create_app(static_dir=tmp_path / "no-build", jobs=jobs)
    yield TestClient(app, base_url="http://127.0.0.1:8502")
    jobs.stop()


def wait_done(client, job_id, timeout=20):
    end = time.monotonic() + timeout
    while (j := client.get(f"/api/jobs/{job_id}").json())["status"] in ("queued", "running"):
        assert time.monotonic() < end
        time.sleep(0.05)
    return j


def test_pending_and_ingest(client, demos):
    (demos / FACEIT_DEMO).write_bytes(b"x" * 10)
    p = client.get("/api/demos/pending").json()
    assert p == [{"demo_id": "abcdef12", "step": "parse", "name": FACEIT_DEMO, "path": f"demos/{FACEIT_DEMO}",
                  "size_bytes": 10, "source": "faceit", "map": None, "queued": False}]
    jobs = client.post("/api/ingest", json={"demo_ids": ["abcdef12"]}).json()
    assert len(jobs) == 1 and jobs[0]["kind"] == "ingest" and jobs[0]["label"] == FACEIT_DEMO
    assert jobs[0]["demo_id"] == "abcdef12"
    j = wait_done(client, jobs[0]["id"])
    assert j["status"] == "done" and j["message"] == f"ingested {FACEIT_DEMO}"
    assert client.get("/api/jobs").json()[0]["id"] == jobs[0]["id"]
    assert client.post("/api/ingest", json={"demo_ids": ["nope"]}).status_code == 400
    assert client.post("/api/ingest", json={}).status_code == 200  # null = all pending
    assert client.get("/api/jobs/999").status_code == 404


def test_pending_analysis_without_a_file(tmp_path, demos, monkeypatch):
    """A parsed demo with an old analysis is listed (no file needed) and queued as an analyze job."""
    (demos / "pro").mkdir()
    (demos / "pro" / "x-vs-y-m1-nuke.dem").write_bytes(b"x" * 3)
    monkeypatch.setattr(store, "all_metas", lambda: [{
        "demo_id": "abcdef12", "parse_version": config.PARSE_VERSION, "analysis_version": config.ANALYSIS_VERSION - 1,
        "players_done": ["jkowi"], "targets": ["jkowi"], "source": "faceit", "map_name": "de_mirage",
        "path": f"demos\\{FACEIT_DEMO}.zst"}])
    jobs = JobQueue(command=lambda path: [sys.executable, "-c", f"print('ingested {path.name}')"],
                    analyze=lambda demo_id: [sys.executable, "-c", f"print('{demo_id}: selesai (jkowi)')"])
    with TestClient(create_app(static_dir=tmp_path / "no-build", jobs=jobs), base_url="http://127.0.0.1:8502") as c:
        p = c.get("/api/demos/pending").json()
        assert p == [
            {"demo_id": "x-vs-y-m1-nuke", "step": "parse", "name": "x-vs-y-m1-nuke.dem",
             "path": "demos/pro/x-vs-y-m1-nuke.dem", "size_bytes": 3, "source": "pro", "map": None, "queued": False},
            {"demo_id": "abcdef12", "step": "analyze", "name": f"{FACEIT_DEMO}.zst", "path": None,
             "size_bytes": None, "source": "faceit", "map": "mirage", "queued": False}]
        queued = c.post("/api/ingest", json={"demo_ids": ["abcdef12"]}).json()
        assert [(j["kind"], j["label"], j["demo_id"]) for j in queued] == [("analyze", "abcdef12", "abcdef12")]
        assert wait_done(c, queued[0]["id"])["message"] == "abcdef12: selesai (jkowi)"


def test_upload_saves_safely_and_queues(client, demos):
    (demos / "already.dem").write_bytes(b"old")
    files = [("files", ("..\\..\\escape.dem", b"a")), ("files", ("notes.txt", b"b")),
             ("files", ("already.dem", b"new")), ("files", ("team-a-vs-b-m1-mirage.dem.zst", b"c")),
             ("files", (".hidden.dem", b"d"))]
    r = client.post("/api/demos/upload", files=files, headers=UPLOAD)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["saved"] == ["escape.dem", "team-a-vs-b-m1-mirage.dem.zst"]
    assert {(s["name"], s["reason"]) for s in body["skipped"]} == {
        ("notes.txt", "bad_name"), ("already.dem", "exists"), (".hidden.dem", "bad_name")}
    assert (demos / "escape.dem").read_bytes() == b"a"  # inside demos/, not two folders up
    assert not (demos.parent.parent / "escape.dem").exists()
    assert (demos / "already.dem").read_bytes() == b"old"  # never overwritten
    assert not list(demos.glob("*.part"))
    assert len(body["jobs"]) == 2


def test_upload_to_pro_folder(client, demos):
    r = client.post("/api/demos/upload", files=[("files", ("x-vs-y-m1-nuke.dem", b"a"))], data={"pro": "true"},
                    headers=UPLOAD)
    assert r.json()["saved"] == ["x-vs-y-m1-nuke.dem"] and (demos / "pro" / "x-vs-y-m1-nuke.dem").exists()


def test_upload_needs_the_custom_header(client, demos):
    r = client.post("/api/demos/upload", files=[("files", ("a.dem", b"a"))])
    assert r.status_code == 415 and not (demos / "a.dem").exists()


def test_faceit_sync_needs_key(client, monkeypatch):
    monkeypatch.setattr(faceit, "api_key", lambda *a: None)
    assert client.post("/api/faceit/sync", json={}).status_code == 409


# --- paid AI coach review, with coach.review faked -------------------------------------------------

REVIEW = {"summary": "s", "mistakes": [], "moments": [], "drills": []}


def fake_out(model="claude-sonnet-5-5"):
    return {"model": model, "passed": True, "created_at": "2026-12-15T00:00:00+00:00", "review": REVIEW,
            "input_version": coach.COACH_INPUT_VERSION, "prompt_version": coach.COACH_PROMPT_VERSION,
            "attempts": [{"served_by": model, "problems": [], "input_tokens": 10, "output_tokens": 5}]}


@pytest.fixture
def paid(monkeypatch):
    calls, cache = [], {}
    monkeypatch.setattr(matches_route, "match_row", lambda demo_id, player: {})
    monkeypatch.setattr(coach, "has_key", lambda: True)
    monkeypatch.setattr(coach, "load_cached", lambda demo_id, model=None, lang="id": cache.get((demo_id, lang)))
    monkeypatch.setattr(coach, "write_md", lambda out: None)

    def review(demo_id, player="jkowi", force=False, lang="id"):
        calls.append((demo_id, force) if lang == "en" else (demo_id, force, lang))
        cache[(demo_id, lang)] = fake_out() | {"lang": lang}
        return cache[(demo_id, lang)]

    monkeypatch.setattr(coach, "review", review)
    return calls


def test_coach_needs_confirmation(client, paid):
    r = client.post("/api/matches/abc/coach", json={"confirm": False})
    assert r.status_code == 400 and paid == []
    assert client.post("/api/matches/abc/coach", json={}).status_code == 422 and paid == []


def test_coach_needs_key(client, paid, monkeypatch):
    monkeypatch.setattr(coach, "has_key", lambda: False)
    assert client.post("/api/matches/abc/coach", json={"confirm": True}).status_code == 409 and paid == []


def test_coach_pays_once_unless_forced(client, paid):
    r = client.post("/api/matches/abc/coach", json={"confirm": True})
    assert r.status_code == 200 and r.json()["result"]["review"]["summary"] == "s"
    client.post("/api/matches/abc/coach", json={"confirm": True})  # cached: no second call
    assert paid == [("abc", False)]
    client.post("/api/matches/abc/coach", json={"confirm": True, "force": True})
    assert paid == [("abc", False), ("abc", True)]


def test_coach_languages_are_separate_reviews(client, paid):
    en = client.post("/api/matches/abc/coach", json={"confirm": True})  # UI default: English
    assert en.json()["result"]["lang"] == "en"
    assert client.get("/api/matches/abc/coach?lang=id").json()["result"] is None  # no Indonesian one yet
    idr = client.post("/api/matches/abc/coach?lang=id", json={"confirm": True})
    assert idr.json()["result"]["lang"] == "id" and paid == [("abc", False), ("abc", False, "id")]
    assert client.get("/api/matches/abc/coach?lang=en").json()["result"]["lang"] == "en"
    assert client.get("/api/matches/abc/coach?lang=fr").status_code == 422


def test_coach_one_at_a_time(client, paid):
    assert matches_route._coach_lock.acquire(blocking=False)
    try:
        assert client.post("/api/matches/abc/coach", json={"confirm": True}).status_code == 409 and paid == []
    finally:
        matches_route._coach_lock.release()


def test_coach_api_error_is_reported(client, paid, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("overloaded")

    monkeypatch.setattr(coach, "review", boom)
    r = client.post("/api/matches/abc/coach", json={"confirm": True})
    assert r.status_code == 502 and "overloaded" in r.json()["detail"]
    assert not matches_route._coach_lock.locked()


def test_coach_post_is_guarded_cross_site(client, paid):
    r = client.post("/api/matches/abc/coach", json={"confirm": True}, headers={"origin": "https://evil.example"})
    assert r.status_code == 403 and paid == []
    r = client.post("/api/matches/abc/coach", content=b'{"confirm": true}', headers={"content-type": "text/plain"})
    assert r.status_code == 415 and paid == []


def test_server_shutdown_ends_running_ingest(tmp_path, demos):
    (demos / FACEIT_DEMO).write_bytes(b"x")
    jobs = JobQueue(command=lambda path: [sys.executable, "-c", "import time; time.sleep(30)"])
    with TestClient(create_app(static_dir=tmp_path / "no-build", jobs=jobs), base_url="http://127.0.0.1:8502") as c:
        job_id = c.post("/api/ingest", json={}).json()[0]["id"]
        while jobs.get(job_id).status != "running":
            time.sleep(0.02)
        time.sleep(0.3)
        t = time.monotonic()
    # leaving the block runs the app's shutdown (lifespan)
    assert jobs.get(job_id).status == "failed" and jobs.get(job_id).message == "server stopped"
    assert time.monotonic() - t < 10
