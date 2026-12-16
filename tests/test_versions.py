"""Phase 8 8.1: PARSE_VERSION and ANALYSIS_VERSION. The analysis is remade from the stored parse tables
alone, so a demo whose .dem is gone stays in every feature; parse changes stay additive."""

import json
import shutil
from pathlib import Path

import polars as pl
import pytest
from polars.testing import assert_frame_equal

from road_to_donk import config, pipeline, store

BASELINE = json.loads((Path(__file__).parent / "fixtures" / "parse_schema_v7.json").read_text(encoding="utf-8"))


def _meta(**kw):
    return {"demo_id": "abcdef12", "parse_version": config.PARSE_VERSION, "analysis_version": config.ANALYSIS_VERSION,
            "players_done": ["jkowi"], "targets": ["jkowi"]} | kw


# --- versions in meta.json ------------------------------------------------------------------------

def test_meta_from_before_the_split_is_read_as_both_versions(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "PARSED_DIR", tmp_path)
    (tmp_path / "abcdef12").mkdir()
    (tmp_path / "abcdef12" / "meta.json").write_text(json.dumps({"demo_id": "abcdef12", "pipeline_version": 7}))
    m = store.read_meta("abcdef12")
    assert m == {"demo_id": "abcdef12", "parse_version": 7, "analysis_version": 7}
    assert store.parse_version({"pipeline_version": 6}) == 6 and store.analysis_version({"pipeline_version": 6}) == 6


def test_current_means_the_analysis_version_only():
    assert store.is_current(_meta())
    assert store.is_current(_meta(parse_version=config.PARSE_VERSION - 1))  # .dem gone, older parse: still counts
    assert not store.is_current(_meta(analysis_version=config.ANALYSIS_VERSION - 1))
    assert not store.is_current(_meta(analysis_version=None))  # parsed, never analyzed
    assert not store.is_current(None) and not store.parse_current(None)
    assert store.parse_current(_meta()) and not store.parse_current(_meta(parse_version=config.PARSE_VERSION - 1))


def test_can_analyze_and_needs_analysis():
    assert store.can_analyze(_meta()) and store.can_analyze(_meta(parse_version=config.MIN_PARSE_VERSION))
    assert not store.can_analyze(_meta(parse_version=config.MIN_PARSE_VERSION - 1)) and not store.can_analyze(None)
    assert not store.needs_analysis(_meta()) and not store.needs_analysis(None)
    assert store.needs_analysis(_meta(analysis_version=config.ANALYSIS_VERSION - 1))
    assert store.needs_analysis(_meta(targets=["jkowi", "donk"]))  # a target player missing


def test_missing_parse_table_is_left_out(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "PARSED_DIR", tmp_path)
    store.write_demo_tables("abcdef12", {"rounds": pl.DataFrame({"round_num": [1]})})
    assert list(store.read_demo_tables("abcdef12")) == ["rounds"]  # e.g. a table added by a later parse


# --- pipeline.analyze, with the heavy steps faked --------------------------------------------------

@pytest.fixture
def fake_steps(tmp_path, monkeypatch):
    """A parsed demo in a temporary data/parsed/, no demo file anywhere; counts the visibility builds."""
    monkeypatch.setattr(store, "PARSED_DIR", tmp_path)
    calls = []
    frame = pl.DataFrame({"tick": [1], "engaged": [True]})
    monkeypatch.setattr(pipeline, "_checker", lambda map_name: None)
    monkeypatch.setattr(pipeline, "build_pairs", lambda ticks, sid, *a: calls.append(sid) or frame)
    monkeypatch.setattr(pipeline, "build_seen_by", lambda *a: frame)
    monkeypatch.setattr(pipeline, "build_engagements", lambda *a, **k: frame)
    monkeypatch.setattr(pipeline, "label", lambda eng, **k: eng)
    monkeypatch.setattr(pipeline, "engagement_metrics", lambda eng, tick_rate: frame)
    monkeypatch.setattr(pipeline.deaths_mod, "build_deaths", lambda **k: frame)
    monkeypatch.setattr(pipeline.deaths_mod, "label", lambda dth, **k: dth)
    sid = {p: config.PLAYERS[p].steamid for p in ("jkowi", "donk")}
    meta = _meta(analysis_version=config.ANALYSIS_VERSION - 1, players_done=["jkowi", "donk"],
                 targets=["jkowi", "donk"], map_name="de_mirage", source="faceit", tick_rate=64.0,
                 slots={str(s): i for i, s in enumerate(sid.values())}, roster={str(s): 2 for s in sid.values()})
    store.write_meta("abcdef12", meta)
    store.write_demo_tables("abcdef12", {t: pl.DataFrame({"tick": [1]}) for t in store.DEMO_TABLES})
    return calls


def test_old_analysis_is_redone_for_every_player_from_the_stored_tables(fake_steps):
    out = pipeline.analyze("abcdef12")
    assert out == "abcdef12: selesai (jkowi, donk)" and len(fake_steps) == 2
    m = store.read_meta("abcdef12")
    assert m["analysis_version"] == config.ANALYSIS_VERSION and m["players_done"] == ["donk", "jkowi"]
    assert (store.demo_dir("abcdef12") / "engagements_donk.parquet").exists()
    assert pipeline.analyze("abcdef12") == "abcdef12: dilewati (sudah diproses: jkowi, donk)" and len(fake_steps) == 2
    pipeline.analyze("abcdef12", players=["donk"], force=True)
    assert len(fake_steps) == 3


def test_ingest_does_not_parse_again_when_the_parse_is_current(fake_steps, monkeypatch):
    def no_parse(*a):
        raise AssertionError("parsed again")

    monkeypatch.setattr(pipeline, "_parse", no_parse)
    assert pipeline.ingest(Path("demos/1-abcdef12-0000-0000-0000-000000000000-1-1.dem.zst")).endswith("selesai (jkowi, donk)")


def test_analyze_refuses_what_it_cannot_do(fake_steps):
    with pytest.raises(ValueError, match="meta.json"):
        pipeline.analyze("nope1234")
    store.write_meta("abcdef12", store.read_meta("abcdef12") | {"parse_version": config.MIN_PARSE_VERSION - 1})
    with pytest.raises(ValueError, match="MIN_PARSE_VERSION"):
        pipeline.analyze("abcdef12")
    assert fake_steps == []


# --- real data (skipped without ingested demos) ----------------------------------------------------

def _parsed_demos() -> list[dict]:
    return [m for m in store.all_metas() if store.parse_current(m)] if store.PARSED_DIR.exists() else []


@pytest.mark.skipif(not _parsed_demos(), reason="no ingested demo in data/")
def test_parse_tables_keep_the_baseline_schema():
    """Parse changes are additive (config.PARSE_VERSION): every column of the PARSE_VERSION 7 tables is still
    written, with the same type. A failure here means a parse change removed or retyped a column."""
    for m in _parsed_demos():
        d = store.demo_dir(m["demo_id"])
        for table, cols in BASELINE["tables"].items():
            got = {c: str(t) for c, t in pl.read_parquet_schema(d / f"{table}.parquet").items()}
            assert {c: got.get(c) for c in cols} == cols, f"{m['demo_id']} {table}"
        assert set(BASELINE["meta_keys"]) <= set(m), m["demo_id"]


def _smallest_jkowi_demo() -> dict | None:
    ms = [m for m in _parsed_demos() if m["targets"] == ["jkowi"] and store.is_current(m)
          and m.get("players_done") == ["jkowi"]]
    return min(ms, key=lambda m: (store.demo_dir(m["demo_id"]) / "ticks.parquet").stat().st_size, default=None)


@pytest.mark.skipif(_smallest_jkowi_demo() is None, reason="no ingested jkowi demo in data/")
def test_reanalysis_from_baseline_tables_without_the_demo_file(tmp_path, monkeypatch):
    """A demo with an old analysis, its parse tables cut to the PARSE_VERSION 7 columns and no .dem
    anywhere, is analyzed again from Parquet alone: same engagements and deaths as stored, back in the
    combined tables."""
    m = _smallest_jkowi_demo()
    src = store.demo_dir(m["demo_id"])
    parsed = tmp_path / "parsed"
    dst = parsed / m["demo_id"]
    dst.mkdir(parents=True)
    for table, cols in BASELINE["tables"].items():
        pl.read_parquet(src / f"{table}.parquet", columns=list(cols)).write_parquet(dst / f"{table}.parquet")
    monkeypatch.setattr(store, "PARSED_DIR", parsed)
    monkeypatch.setattr(store, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "DEMOS_DIR", tmp_path / "demos")  # empty: the demo file is gone
    store.write_meta(m["demo_id"], {**m, "analysis_version": config.ANALYSIS_VERSION - 1})

    from road_to_donk import jobs
    assert [(p.demo_id, p.step) for p in jobs.pending_demos()] == [(m["demo_id"], "analyze")]
    assert pipeline.analyze(m["demo_id"], log=lambda *a: None) == f"{m['demo_id']}: selesai (jkowi)"

    assert store.is_current(store.read_meta(m["demo_id"])) and jobs.pending_demos() == []
    for name in ("engagements_jkowi", "deaths_jkowi"):
        assert_frame_equal(pl.read_parquet(dst / f"{name}.parquet"), pl.read_parquet(src / f"{name}.parquet"))
    E, _ = store.rebuild_combined()
    assert E["demo_id"].unique().to_list() == [m["demo_id"]]
