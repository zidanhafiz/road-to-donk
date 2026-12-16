"""Phase 8 8.2: raw demo files are deleted once analyzed (rawfiles.py), never on failure.

Everything runs in temporary folders: demos/, data/parsed/, the archive folder and settings.json.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import polars as pl
import pytest

from road_to_donk import cli, config, importer, pipeline, rawfiles, settings, snapshots, store

FACEIT_A = "1-aaaaaaaa-1111-2222-3333-444444444444-1-1"  # demo_id aaaaaaaa
FACEIT_B = "1-bbbbbbbb-1111-2222-3333-444444444444-1-1"
ARCHIVE = "some-event-2026-a-vs-b-bo3-abc123.rar"
MEMBERS = ["a-vs-b-m1-mirage.dem", "a-vs-b-m2-nuke.dem"]


@pytest.fixture
def dirs(tmp_path, monkeypatch):
    demos, parsed = tmp_path / "demos", tmp_path / "data" / "parsed"
    demos.mkdir()
    monkeypatch.setattr(config, "DEMOS_DIR", demos)
    monkeypatch.setattr(store, "PARSED_DIR", parsed)
    monkeypatch.setattr(importer, "PRO_DIR", demos / "pro")
    monkeypatch.setattr(importer, "ARCHIVE_DIR", demos / "pro" / "archives")
    monkeypatch.setattr(config, "SETTINGS_PATH", tmp_path / "data" / "settings.json")
    monkeypatch.setattr(importer, "list_archive", lambda a: list(MEMBERS))
    return demos


def raw(path: Path, size: int = 100) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"x" * size)
    return path


def analyzed(demo_id: str, path: Path | None = None, players_done=("jkowi",), snapshot=True, **over) -> dict:
    """meta.json (+ snapshots.parquet) of a demo as a successful ingest leaves it."""
    meta = {"demo_id": demo_id, "path": str(path or demo_id), "source": "faceit", "map_name": "de_mirage",
            "targets": ["jkowi"], "players_done": list(players_done),
            "parse_version": config.PARSE_VERSION, "analysis_version": config.ANALYSIS_VERSION} | over
    store.write_meta(demo_id, meta)
    if snapshot:
        (store.demo_dir(demo_id) / snapshots.FILE).write_bytes(b"s")
    return meta


def pro_dem(member: str) -> Path:
    return importer.PRO_DIR / importer.pro_demo_name(ARCHIVE, member)


def pro_id(member: str) -> str:
    return rawfiles.demo_id_from_path(pro_dem(member))


# --- which files ----------------------------------------------------------------------------

def test_raw_index_finds_every_raw_file_of_a_demo(dirs):
    files = [raw(dirs / f"{FACEIT_A}.dem"), raw(dirs / f"{FACEIT_A}.dem.zst"),
             raw(dirs / f"{FACEIT_A}.dem.part"), raw(dirs / "pro" / "x.dem.zst.part")]
    raw(dirs / "pro" / "archives" / ARCHIVE)  # not a demo file
    raw(dirs / "pro" / ".extract-x" / "half.dem")  # importer's temporary folder
    raw(dirs / "notes.txt")
    index = rawfiles.raw_index()
    assert sorted(index) == ["aaaaaaaa", "x"]
    assert sorted(index["aaaaaaaa"]) == sorted(files[:3])
    assert index["x"] == [files[3]]


# --- when -----------------------------------------------------------------------------------

def test_can_release_needs_current_parse_and_analysis_every_player_and_snapshots(dirs):
    assert rawfiles.can_release(analyzed("a"))
    assert not rawfiles.can_release(None)
    assert not rawfiles.can_release(analyzed("b", players_done=()))
    assert not rawfiles.can_release(analyzed("c", snapshot=False))
    assert not rawfiles.can_release(analyzed("d", analysis_version=config.ANALYSIS_VERSION - 1))
    assert not rawfiles.can_release(analyzed("e", parse_version=config.PARSE_VERSION - 1))
    # written before the version split: pipeline_version covers both (store.normalize_meta)
    store.write_meta("f", {"demo_id": "f", "targets": [], "players_done": [],
                           "pipeline_version": config.ANALYSIS_VERSION})
    (store.demo_dir("f") / snapshots.FILE).write_bytes(b"s")
    assert rawfiles.can_release(store.read_meta("f"))


# --- release --------------------------------------------------------------------------------

def test_release_deletes_raw_files_and_records_origin(dirs):
    dem, zst = raw(dirs / f"{FACEIT_A}.dem", 300), raw(dirs / f"{FACEIT_A}.dem.zst", 200)
    analyzed("aaaaaaaa", path=dem)
    keep = raw(dirs / f"{FACEIT_B}.dem")
    analyzed("bbbbbbbb", path=keep, players_done=())  # not fully analyzed

    out = rawfiles.release(log=lambda s: None)

    assert out == [{"demo_id": "aaaaaaaa", "archive": None, "files": [dem.name, zst.name], "bytes": 500}]
    assert not dem.exists() and not zst.exists() and keep.exists()
    meta = store.read_meta("aaaaaaaa")
    assert meta["origin"] == {"kind": "faceit", "match_id": "1-aaaaaaaa-1111-2222-3333-444444444444"}
    assert meta["raw_bytes"] == 500 and meta["raw_deleted_at"]
    assert meta["path"] == str(dem)  # kept: FACEIT match ID and match order read it
    assert "raw_deleted_at" not in store.read_meta("bbbbbbbb")


def test_release_only_the_given_demos(dirs):
    a, b = raw(dirs / f"{FACEIT_A}.dem"), raw(dirs / f"{FACEIT_B}.dem")
    analyzed("aaaaaaaa", path=a)
    analyzed("bbbbbbbb", path=b)
    rawfiles.release(["bbbbbbbb"], log=lambda s: None)
    assert a.exists() and not b.exists()


def test_a_file_that_cannot_be_deleted_is_kept_and_retried(dirs, monkeypatch):
    dem, zst = raw(dirs / f"{FACEIT_A}.dem", 300), raw(dirs / f"{FACEIT_A}.dem.zst", 200)
    analyzed("aaaaaaaa", path=dem)
    real_unlink = Path.unlink

    def locked(self, *a, **k):
        if self.name == dem.name:
            raise PermissionError("in use")
        return real_unlink(self, *a, **k)

    monkeypatch.setattr(Path, "unlink", locked)
    logs = []
    rawfiles.release(log=logs.append)
    assert dem.exists() and not zst.exists()
    assert any("not deleted" in s for s in logs)
    meta = store.read_meta("aaaaaaaa")
    assert meta["raw_bytes"] == 500 and "raw_deleted_at" not in meta

    monkeypatch.setattr(Path, "unlink", real_unlink)
    rawfiles.release(log=lambda s: None)
    meta = store.read_meta("aaaaaaaa")
    assert not dem.exists() and meta["raw_deleted_at"] and meta["raw_bytes"] == 500  # not counted twice


def test_never_deletes_outside_demos(dirs, tmp_path, monkeypatch):
    outside = raw(tmp_path / "elsewhere" / f"{FACEIT_A}.dem")
    analyzed("aaaaaaaa", path=outside)
    monkeypatch.setattr(rawfiles, "raw_index", lambda: {"aaaaaaaa": [outside]})
    assert rawfiles.release(log=lambda s: None) == []
    assert outside.exists()


# --- archives -------------------------------------------------------------------------------

def test_archive_deleted_once_every_map_is_analyzed(dirs):
    rar = raw(importer.ARCHIVE_DIR / ARCHIVE, 1000)
    m1, m2 = raw(pro_dem(MEMBERS[0])), raw(pro_dem(MEMBERS[1]))
    analyzed(pro_id(MEMBERS[0]), path=m1, source="pro")

    rawfiles.release([pro_id(MEMBERS[0])], log=lambda s: None)
    assert not m1.exists() and m2.exists() and rar.exists()  # one map still to analyze
    assert store.read_meta(pro_id(MEMBERS[0]))["origin"] == {"kind": "hltv_archive", "archive": ARCHIVE}
    assert json.loads((importer.ARCHIVE_DIR / rawfiles.INDEX_FILE).read_text())[ARCHIVE]  # listed once

    analyzed(pro_id(MEMBERS[1]), path=m2, source="pro")
    out = rawfiles.release([pro_id(MEMBERS[1])], log=lambda s: None)
    assert not m2.exists() and not rar.exists()
    assert out[-1] == {"demo_id": None, "archive": ARCHIVE, "files": [ARCHIVE], "bytes": 1000}


def test_releasing_one_demo_leaves_other_archives(dirs):
    rar = raw(importer.ARCHIVE_DIR / ARCHIVE)
    for m in MEMBERS:
        analyzed(pro_id(m), path=pro_dem(m), source="pro")  # every map analyzed, files already gone
    dem = raw(dirs / f"{FACEIT_A}.dem")
    analyzed("aaaaaaaa", path=dem)
    rawfiles.release(["aaaaaaaa"], log=lambda s: None)
    assert rar.exists()  # not this demo's archive
    rawfiles.release(log=lambda s: None)
    assert not rar.exists()


def test_extract_skips_maps_already_analyzed(dirs, monkeypatch):
    rar = raw(dirs / ARCHIVE)
    analyzed(pro_id(MEMBERS[0]), source="pro")  # its .dem was deleted after analysis
    calls = []

    def fake_run(cmd, check):
        tmp = Path(cmd[cmd.index("-C") + 1])
        for m in cmd[cmd.index("-C") + 2:]:
            raw(tmp / m)
        calls.append(cmd)

    monkeypatch.setattr(importer, "_bsdtar", lambda: "tar")
    monkeypatch.setattr(importer.subprocess, "run", fake_run)
    created = importer.extract_archive(rar, dest=importer.PRO_DIR, log=lambda s: None)
    assert created == [pro_dem(MEMBERS[1])]
    assert calls[0][-1:] == [MEMBERS[1]]
    assert json.loads((importer.ARCHIVE_DIR / rawfiles.INDEX_FILE).read_text()) == {
        ARCHIVE: [pro_dem(m).name for m in MEMBERS]}


# --- the ingest hook ------------------------------------------------------------------------

def ingest_args(*paths: Path, keep_raw=False) -> argparse.Namespace:
    return argparse.Namespace(demos=[str(p) for p in paths], player=None, source=None, force=False,
                              keep_raw=keep_raw)


@pytest.fixture
def fake_pipeline(monkeypatch):
    """pipeline.ingest that succeeds (writes what a real one does) unless the file name says fail."""
    def ingest(path, players=None, source=None, force=False, log=print):
        if "fail" in path.name:
            raise RuntimeError("parse crashed")
        demo_id = rawfiles.demo_id_from_path(path)
        analyzed(demo_id, path=path)
        return f"{demo_id}: selesai"

    monkeypatch.setattr(pipeline, "ingest", ingest)
    monkeypatch.setattr(store, "rebuild_combined", lambda: (pl.DataFrame(), None))


def test_ingest_deletes_the_raw_files_on_success_only(dirs, fake_pipeline):
    ok_dem, ok_zst = raw(dirs / f"{FACEIT_A}.dem"), raw(dirs / f"{FACEIT_A}.dem.zst")
    bad = raw(dirs / "pro" / "fail-map.dem")
    assert cli._ingest(ingest_args(ok_zst, bad)) == 1  # one failed
    assert not ok_dem.exists() and not ok_zst.exists()
    assert bad.exists()
    assert store.read_meta("aaaaaaaa")["origin"]["kind"] == "faceit"


@pytest.mark.parametrize("how", ["flag", "setting"])
def test_ingest_keeps_the_raw_files_when_asked(dirs, fake_pipeline, how):
    dem = raw(dirs / f"{FACEIT_A}.dem")
    if how == "setting":
        settings.save_storage(settings.StorageSettings(delete_raw=False))
    cli._ingest(ingest_args(dem, keep_raw=how == "flag"))
    assert dem.exists() and "origin" not in store.read_meta("aaaaaaaa")


def test_ingest_leaves_demos_analyzed_before_this_run(dirs, fake_pipeline):
    """Releasing older demos is the Storage section's button, never a side effect of `ingest`."""
    dem = raw(dirs / f"{FACEIT_A}.dem")
    analyzed("aaaaaaaa", path=dem)
    cli._ingest(ingest_args(dem))
    assert dem.exists()


def test_settings_default_and_other_sections_kept(dirs):
    assert settings.load_storage().delete_raw is True
    settings.save_ai(settings.AiSettings())
    settings.save_storage(settings.StorageSettings(delete_raw=False))
    assert settings.load_storage().delete_raw is False
    assert set(json.loads(config.SETTINGS_PATH.read_text())) == {"ai", "storage"}
