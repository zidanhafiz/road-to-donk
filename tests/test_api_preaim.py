"""GET /api/preaim/{map} (Phase 7 G6) on a synthetic cell summary, plus a smoke test on real data."""

import polars as pl
import pytest
from fastapi.testclient import TestClient

from road_to_donk import preaim, views
from road_to_donk.api.app import create_app
from road_to_donk.config import PREAIM_MIN_SAMPLES


def _counts(rows):
    """rows: (map, side, cx, demo_id, source, bin, count) on layer 0, cy 0."""
    return pl.DataFrame(
        [{"map": m, "side": s, "layer": 0, "cx": cx, "cy": 0, "demo_id": d, "source": src, "bin": b, "count": n}
         for m, s, cx, d, src, b, n in rows],
        schema={**preaim.CELL_SCHEMA, "demo_id": pl.String, "source": pl.String, "bin": pl.Int16, "count": pl.Int32},
    )


@pytest.fixture
def client(monkeypatch):
    n = PREAIM_MIN_SAMPLES
    cells = preaim.cell_summary(_counts([
        ("mirage", "CT", 3, "a", "pro", 18, n), ("mirage", "CT", 3, "b", "faceit", 18, n),  # enough: 2 demos
        ("mirage", "CT", 4, "a", "pro", 0, 5 * n),  # one demo only: left out
        ("mirage", "T", 3, "a", "pro", 36, n), ("mirage", "T", 3, "c", "pro", 36, n),
    ]))
    monkeypatch.setattr(preaim, "load_cells", lambda *a, **k: cells)
    return TestClient(create_app(), base_url="http://127.0.0.1:8502")


def test_cells_of_one_map_and_side(client):
    r = client.get("/api/preaim/mirage?side=CT")
    assert r.status_code == 200
    j = r.json()
    assert j["map"] == "mirage" and j["side"] == "CT" and j["source"] == "all"
    assert j["cell_units"] > 0 and j["window_deg"] == 30 and j["scale"] > 0 and j["lower_max"] is None
    assert [(c["cx"], c["cy"], c["layer"], c["n"], c["demos"]) for c in j["cells"]] == [(3, 0, 0, 2 * PREAIM_MIN_SAMPLES, 2)]
    assert j["cells"][0]["angles"] == [[90.0, 1.0]]  # bin 18 (90-95 deg): window [75, 105), centred on it
    t = client.get("/api/preaim/de_mirage?side=T").json()
    assert t["map"] == "mirage" and t["cells"][0]["angles"][0][1] == 1.0


def test_source_filter_and_empty_maps(client):
    assert client.get("/api/preaim/mirage?side=CT&source=pro").json()["cells"] == []  # one pro demo only
    assert client.get("/api/preaim/mirage?side=T&source=pro").json()["cells"][0]["demos"] == 2
    assert client.get("/api/preaim/inferno?side=CT").json()["cells"] == []  # no donk data
    nuke = client.get("/api/preaim/nuke?side=CT").json()
    assert nuke["lower_max"] is not None and nuke["cells"] == []


def test_bad_requests(client):
    assert client.get("/api/preaim/not_a_map?side=CT").status_code == 404
    assert client.get("/api/preaim/mirage?side=ct").status_code == 422
    assert client.get("/api/preaim/mirage").status_code == 422
    assert client.get("/api/preaim/mirage?side=CT&source=hltv").status_code == 422


@pytest.mark.skipif(not views.has_data(), reason="no processed data in data/")
def test_real_data_smoke():
    c = TestClient(create_app(), base_url="http://127.0.0.1:8502")
    j = c.get("/api/preaim/mirage?side=CT").json()
    assert j["cells"] and all(c["n"] >= j["min_samples"] and c["demos"] >= j["min_demos"] for c in j["cells"])
    assert all(1 <= len(c["angles"]) <= 4 and all(s >= j["min_share"] for _, s in c["angles"]) for c in j["cells"])
