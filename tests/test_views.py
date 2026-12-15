from road_to_donk import views


def test_cached_recomputes_only_when_data_version_changes(monkeypatch):
    version = [(1.0,)]
    monkeypatch.setattr(views, "data_version", lambda: version[0])
    calls = []

    @views.cached
    def f(demo_id: str, player: str = "jkowi"):
        calls.append((demo_id, player))
        return len(calls)

    assert f("a") == 1
    assert f("a") == 1  # same version: served from cache
    assert f("a", "jkowi") == 1  # default filled in: same key as f("a")
    assert f("a", player="jkowi") == 1
    assert f("b") == 2  # other arguments: own entry
    version[0] = (2.0,)  # an ingest rewrote the combined files
    assert f("a") == 3
    assert f("a") == 3
    f.cache_clear()
    assert f("a") == 4
