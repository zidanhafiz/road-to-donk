"""Phase 8 8.3: the storage endpoints (sizes, release, delete_raw setting) and the upload rules that come
with deleting raw demos (.rar upload, already_analyzed)."""

import json
import sys
import time

import pytest
from fastapi.testclient import TestClient

from road_to_donk import config, importer, store
from road_to_donk.api.app import create_app
from road_to_donk.jobs import Job, JobQueue

UPLOAD = {"x-requested-with": "road-to-donk"}
FACEIT_STEM = "1-abcdef12-0000-0000-0000-000000000000-1-1"
OLD_STEM = "1-0ddba11a-0000-0000-0000-000000000000-1-1"


@pytest.fixture
def env(tmp_path, monkeypatch):
    demos, parsed = tmp_path / "demos", tmp_path / "data" / "parsed"
    demos.mkdir()
    monkeypatch.setattr(config, "DEMOS_DIR", demos)
    monkeypatch.setattr(config, "ROOT", tmp_path)
    monkeypatch.setattr(config, "SETTINGS_PATH", tmp_path / "data" / "settings.json")
    monkeypatch.setattr(store, "PARSED_DIR", parsed)
    monkeypatch.setattr(importer, "ARCHIVE_DIR", demos / "pro" / "archives")
    return demos


@pytest.fixture
def client(tmp_path):
    jobs = JobQueue(command=lambda path: [sys.executable, "-c", f"print('ingested {path.name}')"])
    app = create_app(static_dir=tmp_path / "no-build", jobs=jobs)
    yield TestClient(app, base_url="http://127.0.0.1:8502")
    jobs.stop()


def parsed_demo(demo_id, path, *, parse=None, analysis=None, done=("jkowi",), snapshots=True, source="faceit"):
    """A meta.json (+ snapshots.parquet) like the pipeline writes; current versions by default."""
    meta = {"demo_id": demo_id, "path": str(path), "source": source, "map_name": "de_mirage", "targets": ["jkowi"],
            "players_done": list(done), "parse_version": parse or config.PARSE_VERSION,
            "analysis_version": analysis or config.ANALYSIS_VERSION}
    store.write_meta(demo_id, meta)
    if snapshots:
        (store.demo_dir(demo_id) / "snapshots.parquet").write_bytes(b"s" * 100)
    return meta


def write(p, n):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"x" * n)
    return p


def archive(demos, name, members, n=500):
    """An archive in demos/pro/archives/ and its index.json entry (member demo file names, as rawfiles writes)."""
    d = demos / "pro" / "archives"
    write(d / name, n)
    (d / "index.json").write_text(json.dumps({name: [f"{m}.dem" for m in members]}), encoding="utf-8")


def test_storage_sizes(client, env, monkeypatch):
    monkeypatch.setattr(config, "PARSE_VERSION", config.MIN_PARSE_VERSION + 1)  # a newer parse exists
    dem = write(env / f"{FACEIT_STEM}.dem", 300)
    write(env / f"{FACEIT_STEM}.dem.zst", 100)
    parsed_demo("abcdef12", dem)
    write(env / "pro" / "ev_a-vs-b-m1-mirage.dem", 50)  # not parsed yet: kept
    parsed_demo("0ddba11a", env / f"{OLD_STEM}.dem", parse=config.MIN_PARSE_VERSION)  # file gone, old parse
    parsed_demo("0ddba11b", env / "gone.dem", parse=config.MIN_PARSE_VERSION - 1)  # too old to analyze
    parsed_demo("ev-c-vs-d-m1-nuke", env / "pro" / "ev_c-vs-d-m1-nuke.dem", source="pro")
    archive(env, "ev-c-vs-d-bo1-x.rar", ["ev-c-vs-d-m1-nuke"])

    s = client.get("/api/storage").json()
    assert s["delete_raw"] is True
    assert s["releasable"] == {"count": 1, "bytes": 400}
    assert s["releasable_demos"] == [{"demo_id": "abcdef12", "name": f"{FACEIT_STEM}.dem", "source": "faceit", "bytes": 400}]
    assert s["kept"] == {"count": 1, "bytes": 50}
    assert s["archives"] == [{"name": "ev-c-vs-d-bo1-x.rar", "bytes": 500, "members": 1, "releasable": True}]
    assert s["release_bytes"] == 900
    assert s["parsed_bytes"] > 0
    nd, gone = s["needs_demo"]
    assert nd["demo_id"] == "0ddba11a" and nd["parse_version"] == config.MIN_PARSE_VERSION and nd["usable"] is True
    assert gone["demo_id"] == "0ddba11b" and gone["usable"] is False and gone["origin"] is None
    # deleted before origins were recorded: the FACEIT file name still gives the match room
    assert nd["origin"] == {"kind": "faceit", "match_id": f"1-0ddba11a-0000-0000-0000-000000000000",
                            "archive": None, "name": None}


def test_not_releasable_until_fully_analyzed(client, env):
    write(env / "a.dem", 10)
    parsed_demo("a", env / "a.dem", done=())  # a target player is missing
    write(env / "b.dem", 10)
    parsed_demo("b", env / "b.dem", snapshots=False)
    write(env / "c.dem", 10)
    parsed_demo("c", env / "c.dem", analysis=config.ANALYSIS_VERSION - 1)
    s = client.get("/api/storage").json()
    assert s["releasable"]["count"] == 0 and s["kept"] == {"count": 3, "bytes": 30}


def test_release(client, env):
    dem = write(env / f"{FACEIT_STEM}.dem", 300)
    write(env / f"{FACEIT_STEM}.dem.zst", 100)
    parsed_demo("abcdef12", dem)
    keep = write(env / "new.dem", 50)
    assert client.post("/api/storage/release", json={"confirm": False}).status_code == 400

    r = client.post("/api/storage/release", json={"confirm": True}).json()
    assert r["bytes"] == 400 and [x["demo_id"] for x in r["released"]] == ["abcdef12"]
    assert not dem.exists() and keep.exists()
    assert r["storage"]["releasable"] == {"count": 0, "bytes": 0} and r["storage"]["kept"]["count"] == 1
    meta = store.read_meta("abcdef12")
    assert meta["raw_bytes"] == 400 and meta["raw_deleted_at"] and meta["origin"]
    # the analysis stays: the demo is no longer pending and not in needs_demo (its parse is current)
    assert r["storage"]["needs_demo"] == []


def test_release_waits_for_jobs(client, env, monkeypatch):
    running = Job(id="1", kind="ingest", label="x.dem", run=lambda j: None, status="running")
    monkeypatch.setattr(client.app.state.jobs, "list", lambda limit=50: [running])
    assert client.post("/api/storage/release", json={"confirm": True}).status_code == 409
    running.status = "done"
    assert client.post("/api/storage/release", json={"confirm": True}).status_code == 200


def test_delete_raw_setting(client, env):
    assert client.put("/api/settings/storage", json={"delete_raw": False}).json()["delete_raw"] is False
    assert client.get("/api/storage").json()["delete_raw"] is False
    saved = json.loads(config.SETTINGS_PATH.read_text(encoding="utf-8"))
    assert saved["storage"] == {"delete_raw": False}
    assert client.put("/api/settings/storage", json={"delete_raw": True}).json()["delete_raw"] is True


def test_upload_refuses_analyzed_demos(client, env):
    parsed_demo("abcdef12", env / f"{FACEIT_STEM}.dem")  # analyzed, file deleted
    r = client.post("/api/demos/upload", headers=UPLOAD,
                    files=[("files", (f"{FACEIT_STEM}.dem.zst", b"zz"))]).json()
    assert r["saved"] == [] and r["skipped"] == [{"name": f"{FACEIT_STEM}.dem.zst", "reason": "already_analyzed"}]
    assert not (env / f"{FACEIT_STEM}.dem.zst").exists()


def test_upload_rar(client, env, monkeypatch):
    calls = []
    monkeypatch.setattr(importer, "import_new", lambda inbox, log=print: calls.append(inbox) or [])
    r = client.post("/api/demos/upload", headers=UPLOAD, data={"pro": "true"},
                    files=[("files", ("ev-a-vs-b-bo3-x.rar", b"rar")), ("files", ("ev-e-vs-f-bo1-y.rar", b"rar"))]).json()
    assert r["saved"] == ["ev-a-vs-b-bo3-x.rar", "ev-e-vs-f-bo1-y.rar"]
    assert (env / "ev-a-vs-b-bo3-x.rar").exists()  # the import inbox, not demos/pro/
    [job] = r["jobs"]  # one import for both archives
    assert job["kind"] == "import"
    end = time.monotonic() + 10
    while client.get(f"/api/jobs/{job['id']}").json()["status"] in ("queued", "running"):
        assert time.monotonic() < end
        time.sleep(0.05)
    assert calls == [env]

    # every map analyzed (the archive itself deleted after the analysis), or already imported: refused
    parsed_demo("ev-c-vs-d-m1-nuke", env / "pro" / "ev-c-vs-d-m1-nuke.dem", source="pro")
    monkeypatch.setattr(importer, "list_archive", lambda a: ["c-vs-d-m1-nuke.dem"] if a.name.startswith("ev-c") else [])
    assert importer.pro_demo_name("ev-c-vs-d-bo1-z.rar", "c-vs-d-m1-nuke.dem") == "ev_c-vs-d-m1-nuke.dem"
    write(env / "pro" / "archives" / "old.rar", 5)
    r = client.post("/api/demos/upload", headers=UPLOAD,
                    files=[("files", ("ev-c-vs-d-bo1-z.rar", b"rar")), ("files", ("old.rar", b"rar"))]).json()
    assert r["saved"] == [] and r["jobs"] == []
    assert r["skipped"] == [{"name": "ev-c-vs-d-bo1-z.rar", "reason": "already_analyzed"},
                            {"name": "old.rar", "reason": "exists"}]
    assert not (env / "ev-c-vs-d-bo1-z.rar").exists()  # saved to be read, then removed
