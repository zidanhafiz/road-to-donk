import polars as pl

from road_to_donk.dashboard.replay import _px, render_html

MAP = {"pos_x": -3230.0, "pos_y": 1713.0, "scale": 5.0, "lower_max": None}
NUKE = {"pos_x": -3453.0, "pos_y": 2887.0, "scale": 7.0, "lower_max": -495.0}


def test_world_to_radar_pixels():
    df = _px(pl.DataFrame({"x": [-3230.0, -2730.0], "y": [1713.0, 1213.0], "z": [0.0, 0.0]}), MAP)
    assert df["px"].to_list() == [0.0, 100.0]
    assert df["py"].to_list() == [0.0, 100.0]  # y dunia turun -> piksel ke bawah
    assert df["lvl"].to_list() == [0, 0]


def test_lower_level_split():
    df = _px(pl.DataFrame({"x": [0.0, 0.0], "y": [0.0, 0.0], "z": [-400.0, -600.0]}), NUKE)
    assert df["lvl"].to_list() == [0, 1]


def test_player_names_cannot_close_script_tag():
    html = render_html({"players": [{"name": "</script><script>alert(1)</script>"}]})
    payload = html.split("const P = ", 1)[1].split(";\n", 1)[0]
    assert "</script>" not in payload and "<script>" not in payload
    assert "\\u003c/script>" in payload


def test_ghost_time_alignment():
    from road_to_donk.dashboard.replay import ghost_to_replay_tick

    # first-seen ghost jatuh tepat di first-seen pemain
    assert ghost_to_replay_tick(5000, 5000, 12852, 64, 64) == 12852
    # 1 detik setelah first-seen di demo ghost = 1 detik setelah first-seen di replay
    assert ghost_to_replay_tick(5064, 5000, 12852, 64, 64) == 12916
    # tick rate berbeda: 128 tick ghost = 1 detik = 64 tick replay
    assert ghost_to_replay_tick(5128, 5000, 12852, 64, 128) == 12916
