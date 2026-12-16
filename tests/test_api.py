"""API skeleton: health, request guards (Host, Origin, preflight-only unsafe methods), frontend fallback."""

import pytest
from fastapi.testclient import TestClient

from road_to_donk.api.app import create_app


@pytest.fixture
def client(tmp_path):
    app = create_app(static_dir=tmp_path / "no-build")
    # A POST route for the guard tests (the frontend catch-all only answers GET)
    app.add_api_route("/api/_echo", lambda: {"ok": True}, methods=["POST"])
    return TestClient(app, base_url="http://127.0.0.1:8502")


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok" and isinstance(body["parse_version"], int) and isinstance(body["analysis_version"], int) and "has_data" in body
    assert body["app"] == "road-to-donk" and len(body["code"]) == 16  # the launcher's checks (Phase 8.4)


@pytest.mark.parametrize("host", ["127.0.0.1:8502", "localhost:8502", "localhost"])
def test_local_hosts_allowed(client, host):
    assert client.get("/api/health", headers={"host": host}).status_code == 200


@pytest.mark.parametrize("host", ["evil.example", "192.168.1.5:8502", "127.0.0.1.evil.example"])
def test_foreign_host_refused(client, host):
    # DNS rebinding: a foreign name that resolves to 127.0.0.1 still carries its own Host header
    assert client.get("/api/health", headers={"host": host}).status_code == 400


def test_post_json_allowed(client):
    assert client.post("/api/_echo", json={}).json() == {"ok": True}


@pytest.mark.parametrize("headers", [
    {},  # no body type
    {"content-type": "text/plain"},  # what a no-cors fetch can send
    {"content-type": "application/x-www-form-urlencoded"},  # what a plain HTML form sends
    {"content-type": "multipart/form-data; boundary=x"},
])
def test_post_without_preflight_refused(client, headers):
    assert client.post("/api/_echo", content=b"x", headers=headers).status_code == 415


def test_upload_style_post_allowed_with_custom_header(client):
    r = client.post("/api/_echo", files={"f": ("a.dem", b"x")}, headers={"x-requested-with": "road-to-donk"})
    assert r.status_code == 200


@pytest.mark.parametrize("origin", ["https://evil.example", "null", "http://127.0.0.1.evil.example"])
def test_cross_site_origin_refused_even_with_json(client, origin):
    assert client.post("/api/_echo", json={}, headers={"origin": origin}).status_code == 403


@pytest.mark.parametrize("origin", ["http://127.0.0.1:8502", "http://localhost:5173"])  # app itself, Vite dev
def test_local_origin_allowed(client, origin):
    assert client.post("/api/_echo", json={}, headers={"origin": origin}).status_code == 200


def test_get_is_not_guarded(client):
    # Reads stay simple GETs (OBS browser source, links); the Host check still applies to them
    assert client.get("/api/health", headers={"origin": "https://evil.example"}).status_code == 200


def test_without_frontend_build_root_explains(client):
    r = client.get("/")
    assert r.status_code == 200 and "/api/docs" in r.text


def test_frontend_routes_fall_back_to_index(tmp_path):
    static = tmp_path / "static"
    (static / "assets").mkdir(parents=True)
    (static / "index.html").write_text("<div id=root>", encoding="utf-8")
    (static / "assets" / "app.js").write_text("console.log(1)", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("nope", encoding="utf-8")
    c = TestClient(create_app(static_dir=static), base_url="http://127.0.0.1:8502")
    assert c.get("/").text == "<div id=root>"
    assert c.get("/obs/progress").text == "<div id=root>"  # client-side route
    assert c.get("/assets/app.js").text == "console.log(1)"
    assert "nope" not in c.get("/../secret.txt").text and "nope" not in c.get("/%2e%2e/secret.txt").text
    assert c.get("/api/nope").status_code == 404  # unknown API path is a 404, not the app shell
    assert c.get("/api/health").status_code == 200


def test_fresh_clone_without_data(client, monkeypatch):
    from road_to_donk import views

    monkeypatch.setattr(views, "has_data", lambda: False)
    assert client.get("/api/health").json()["has_data"] is False
    assert client.get("/api/players").json() == []
    assert client.get("/api/matches").json() == {"player": "jkowi", "matches": [], "recent": None}
    assert client.get("/api/progress").json() == {"player": "jkowi", "matches": [], "donk": None}
    assert client.get("/api/benchmark").json() == {"maps": [], "mechanics": [], "death_rates": []}
    assert client.get("/api/faceit").json()["missing_demos"] == []
    for url in ["/api/matches/abc", "/api/matches/abc/coach", "/api/matches/abc/ghosts", "/api/replay/abc/1"]:
        assert client.get(url).status_code == 404, url
