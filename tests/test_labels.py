"""Death tag labels (Phase 7 G0): CSV round trip, upsert, validation, precision."""

from datetime import datetime, timezone

import polars as pl
import pytest

from road_to_donk import labels

DEMO = "demo_a"
T0 = datetime(2026, 12, 15, 8, 0, tzinfo=timezone.utc)
T1 = datetime(2026, 12, 15, 9, 30, tzinfo=timezone.utc)


def deaths_df(demo_id=DEMO, player="jkowi"):
    return pl.DataFrame({
        "demo_id": [demo_id] * 3, "player": [player] * 3, "round_num": [3, 7, 12],
        "death_tick": [5000, 20000, 41000],
        "tags": [["moving_shot", "not_traded"], ["crossfire"], []],
    }, schema_overrides={"round_num": pl.Int32, "death_tick": pl.Int32})


@pytest.fixture
def csv(tmp_path):
    return tmp_path / "labels" / "death_tags.csv"


def test_missing_file_reads_empty_and_is_created_lazily(csv):
    assert labels.read(csv).is_empty() and labels.read(csv).columns == list(labels.SCHEMA)
    labels.upsert(DEMO, [{"round_num": 3, "death_tick": 5000, "tag": "moving_shot", "verdict": None}], path=csv)
    assert not csv.exists()  # clearing nothing does not create the file


def test_round_trip_sorted_and_without_names(csv):
    labels.upsert(DEMO, [
        {"round_num": 7, "death_tick": 20000, "tag": "crossfire", "verdict": "wrong", "note": "only one\n saw me, "},
        {"round_num": 3, "death_tick": 5000, "tag": "not_traded", "verdict": "correct"},
        {"round_num": 3, "death_tick": 5000, "tag": "moving_shot", "verdict": "correct", "note": "  "},
    ], path=csv, now=T0)
    lines = csv.read_text(encoding="utf-8").splitlines()
    assert lines[0] == "demo_id,round_num,death_tick,tag,verdict,note,labeled_at"
    assert lines[1:] == [
        "demo_a,3,5000,moving_shot,correct,,2026-12-15T08:00:00+00:00",
        "demo_a,3,5000,not_traded,correct,,2026-12-15T08:00:00+00:00",
        'demo_a,7,20000,crossfire,wrong,"only one saw me,",2026-12-15T08:00:00+00:00',
    ]
    assert "\r" not in csv.read_bytes().decode()
    back = labels.for_demo(DEMO, csv)
    assert back[2] == {"round_num": 7, "death_tick": 20000, "tag": "crossfire", "verdict": "wrong",
                       "note": "only one saw me,", "labeled_at": "2026-12-15T08:00:00+00:00"}
    assert back[0]["note"] is None
    assert labels.for_demo("other", csv) == []


def test_upsert_replaces_clears_and_keeps_other_demos(csv):
    labels.upsert(DEMO, [{"round_num": 3, "death_tick": 5000, "tag": "moving_shot", "verdict": "correct"},
                         {"round_num": 7, "death_tick": 20000, "tag": "crossfire", "verdict": "correct"}],
                  path=csv, now=T0)
    labels.upsert("demo_b", [{"round_num": 1, "death_tick": 900, "tag": "flashed", "verdict": "wrong"}],
                  path=csv, now=T0)
    df = labels.upsert(DEMO, [
        {"round_num": 3, "death_tick": 5000, "tag": "moving_shot", "verdict": "wrong", "note": "was standing"},
        {"round_num": 7, "death_tick": 20000, "tag": "crossfire", "verdict": None},
    ], path=csv, now=T1)
    assert df.height == 2 and labels.read(csv).equals(df)
    mine = labels.for_demo(DEMO, csv)
    assert [(r["tag"], r["verdict"], r["note"], r["labeled_at"]) for r in mine] == [
        ("moving_shot", "wrong", "was standing", "2026-12-15T09:30:00+00:00")]
    assert labels.for_demo("demo_b", csv)[0]["verdict"] == "wrong"
    # A repeated key in one request: the last row wins
    labels.upsert(DEMO, [{"round_num": 3, "death_tick": 5000, "tag": "moving_shot", "verdict": "wrong"},
                         {"round_num": 3, "death_tick": 5000, "tag": "moving_shot", "verdict": "correct"}], path=csv)
    assert labels.for_demo(DEMO, csv)[0]["verdict"] == "correct"


def test_note_is_one_short_line():
    assert labels.clean_note(" a\tb \n c ") == "a b c"
    assert labels.clean_note("") is None and labels.clean_note(None) is None
    assert len(labels.clean_note("x" * 500)) == labels.NOTE_MAX


def test_check_needs_a_death_of_the_match_and_one_of_its_tags():
    D = deaths_df()
    labels.check([{"round_num": 3, "death_tick": 5000, "tag": "not_traded", "verdict": "correct"}], D)
    labels.check([{"round_num": 99, "death_tick": 1, "tag": "flashed", "verdict": None}], D)  # clearing is free
    with pytest.raises(labels.LabelError, match="no death in round 3 at tick 5001"):
        labels.check([{"round_num": 3, "death_tick": 5001, "tag": "moving_shot", "verdict": "correct"}], D)
    with pytest.raises(labels.LabelError, match="round 7 .* tick 20000"):
        labels.check([{"round_num": 7, "death_tick": 20000, "tag": "flashed", "verdict": "wrong"}], D)
    with pytest.raises(labels.LabelError, match="does not carry"):
        labels.check([{"round_num": 12, "death_tick": 41000, "tag": "crossfire", "verdict": "wrong"}], D)
    with pytest.raises(labels.LabelError, match="verdict"):
        labels.check([{"round_num": 3, "death_tick": 5000, "tag": "moving_shot", "verdict": "unsure"}], D)


def _labels(rows):
    return pl.DataFrame([dict(zip(["demo_id", "round_num", "death_tick", "tag", "verdict"], r),
                              note=None, labeled_at="x") for r in rows], schema=labels.SCHEMA)


def test_precision_per_tag_flags_low_tags_and_skips_stale_labels():
    L = _labels([
        (DEMO, 3, 5000, "moving_shot", "correct"), (DEMO, 3, 5000, "not_traded", "wrong"),
        (DEMO, 7, 20000, "crossfire", "correct"),
        ("demo_b", 1, 900, "crossfire", "wrong"), ("demo_b", 2, 1900, "crossfire", "correct"),
        ("demo_b", 3, 2900, "moving_shot", "correct"),
    ])
    p = labels.precision(L)
    assert p.columns == ["tag", "n_labeled", "n_correct", "precision", "below_min"]
    assert p["tag"].to_list() == ["moving_shot", "crossfire", "not_traded"]  # DEATH_TAG_WEIGHTS order
    assert p.row(1) == ("crossfire", 3, 2, pytest.approx(2 / 3), True)
    assert p.row(0)[1:] == (2, 2, 1.0, False)

    D = pl.concat([deaths_df(), pl.DataFrame({
        "demo_id": ["demo_b"] * 2, "player": ["jkowi"] * 2, "round_num": [1, 2], "death_tick": [900, 1900],
        "tags": [["crossfire"], ["crossfire"]]}, schema_overrides={"round_num": pl.Int32, "death_tick": pl.Int32})])
    # demo_b round 3 is gone from the data: its label is stale
    assert labels.stale_labels(L, D) == 1
    assert labels.precision(L, D).filter(pl.col("tag") == "moving_shot")["n_labeled"].item() == 1


def test_precision_md_only_with_labels():
    assert labels.precision_md(_labels([])) is None
    md = labels.precision_md(_labels([(DEMO, 3, 5000, "moving_shot", "wrong"), (DEMO, 3, 5000, "not_traded", "correct")]),
                             deaths_df())
    assert md.startswith("## Validasi tag kematian")
    assert "2 label di 1 kematian" in md and "< 70%" in md
    assert "| moving_shot | 1 | 0 | 0 | perbaiki |" in md
    assert "| not_traded | 1 | 1 | 100 |  |" in md
