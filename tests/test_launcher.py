"""Phase 8.4: launcher (probe, replace an outdated server, browser lookup, shortcut), idle exit, ping."""

import json
import os
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from road_to_donk import appinfo, launcher
from road_to_donk.api.activity import Activity, watch_idle
from road_to_donk.api.app import create_app

# --- fakes ----------------------------------------------------------------------------------------

def _serve(handler_body, status=200):
    """A local HTTP server answering every request with handler_body (bytes); returns (port, server)."""
    class H(BaseHTTPRequestHandler):
        def _answer(self):
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(handler_body)

        do_GET = do_POST = _answer

        def log_message(self, *a):
            pass

    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv.server_address[1], srv


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


# --- probe ----------------------------------------------------------------------------------------

def test_probe_ours():
    port, srv = _serve(json.dumps({"status": "ok", "app": "road-to-donk", "code": "abc"}).encode())
    try:
        assert launcher.probe(port) == launcher.Probe("ours", "abc")
    finally:
        srv.shutdown()


@pytest.mark.parametrize("versions", [{"pipeline_version": 7}, {"parse_version": 7, "analysis_version": 7}])
def test_probe_server_from_before_the_launcher_counts_as_ours_with_unknown_code(versions):
    port, srv = _serve(json.dumps({"status": "ok", "version": "0.1", **versions, "has_data": True}).encode())
    try:
        assert launcher.probe(port) == launcher.Probe("ours", None)
    finally:
        srv.shutdown()


@pytest.mark.parametrize("body,status", [(b"<html>hello</html>", 200), (b'{"status": "ok"}', 200), (b"{}", 404)])
def test_probe_foreign(body, status):
    port, srv = _serve(body, status)
    try:
        assert launcher.probe(port).kind == "foreign"
    finally:
        srv.shutdown()


def test_probe_free_port():
    assert launcher.probe(_free_port()).kind == "none"


def test_probe_against_the_real_app():
    """The health answer of create_app is what the launcher recognizes, with this code's fingerprint."""
    body = TestClient(create_app(static_dir=Path("no-build")), base_url="http://127.0.0.1:8502").get("/api/health").json()
    assert body["app"] == appinfo.APP_NAME and body["code"] == appinfo.code_fingerprint()


# --- launch decisions -----------------------------------------------------------------------------

@pytest.fixture
def built(tmp_path, monkeypatch):
    index = tmp_path / "index.html"
    index.write_text("<!doctype html>")
    monkeypatch.setattr(launcher, "STATIC_INDEX", index)
    monkeypatch.setattr(launcher, "STOP_TIMEOUT_S", 0.5)
    monkeypatch.setattr(launcher, "START_TIMEOUT_S", 0.5)
    return index


def _launch(monkeypatch, probes, stop_ok=True):
    """Run launch() with scripted probe answers; returns (opened urls, started, stop calls)."""
    seq = list(probes)
    opened, started, stops = [], [], []
    monkeypatch.setattr(launcher, "probe", lambda port, timeout=3.0: seq.pop(0) if len(seq) > 1 else seq[0])
    monkeypatch.setattr(launcher, "stop_server", lambda port: stops.append(port) or stop_ok)

    class Proc:
        pid, returncode = 1, None

        def poll(self):
            return None

    monkeypatch.setattr(launcher, "start_server", lambda port, idle_s=300: started.append(port) or Proc())
    launcher.launch(port=8502, open_=opened.append)
    return opened, started, stops


def test_current_server_is_reused(built, monkeypatch):
    opened, started, stops = _launch(monkeypatch, [launcher.Probe("ours", appinfo.code_fingerprint())])
    assert opened == ["http://127.0.0.1:8502"] and started == [] and stops == []


def test_free_port_starts_the_server(built, monkeypatch):
    opened, started, _ = _launch(monkeypatch, [launcher.Probe("none"), launcher.Probe("ours", "x")])
    assert started == [8502] and opened == ["http://127.0.0.1:8502"]


def test_outdated_server_is_replaced(built, monkeypatch):
    seq = [launcher.Probe("ours", "old"), launcher.Probe("none"), launcher.Probe("ours", appinfo.code_fingerprint())]
    opened, started, stops = _launch(monkeypatch, seq)
    assert stops == [8502] and started == [8502] and opened


def test_outdated_server_with_a_job_is_kept(built, monkeypatch):
    opened, started, stops = _launch(monkeypatch, [launcher.Probe("ours", "old")], stop_ok=False)
    assert stops == [8502] and started == [] and opened  # the window opens on the old server


def test_foreign_port_is_an_error(built, monkeypatch):
    with pytest.raises(launcher.LaunchError, match="another program"):
        _launch(monkeypatch, [launcher.Probe("foreign")])


def test_server_that_never_answers_is_an_error(built, monkeypatch):
    with pytest.raises(launcher.LaunchError, match="did not start"):
        _launch(monkeypatch, [launcher.Probe("none")])


def test_missing_frontend_build_is_an_error(tmp_path, monkeypatch):
    monkeypatch.setattr(launcher, "STATIC_INDEX", tmp_path / "missing.html")
    with pytest.raises(launcher.LaunchError, match="npm run build"):
        launcher.launch(open_=lambda u: None)


def test_server_command_is_hidden_dashboard_with_idle_exit():
    cmd = launcher.server_command(8502, 300)
    assert cmd[1:] == ["-m", "road_to_donk.cli", "dashboard", "--no-browser", "--port", "8502", "--idle-exit", "300"]
    assert Path(cmd[0]).name.lower() != "pythonw.exe"  # console python, run with CREATE_NO_WINDOW (module docstring)


def test_find_app_browser_prefers_edge_then_chrome(tmp_path):
    edge, chrome = tmp_path / "msedge.exe", tmp_path / "chrome.exe"
    chrome.write_text("")
    paths = {"msedge.exe": [edge], "chrome.exe": [chrome]}
    assert launcher.find_app_browser(lambda exe: paths[exe]) == chrome
    edge.write_text("")
    assert launcher.find_app_browser(lambda exe: paths[exe]) == edge
    assert launcher.find_app_browser(lambda exe: []) is None


def test_wait_until_times_out():
    clock = Clock()

    def sleep(s):
        clock.t += s

    assert launcher.wait_until(lambda: False, 1.0, step=0.25, clock=clock, sleep=sleep) is False
    assert launcher.wait_until(lambda: clock.t >= 0.5, 1.0, step=0.25, clock=clock, sleep=sleep) is True


# --- shortcut -------------------------------------------------------------------------------------

@pytest.mark.skipif(os.name != "nt", reason="Windows shortcut")
def test_install_shortcut_in_a_folder(tmp_path):
    (lnk,) = launcher.install_shortcuts([tmp_path / "with space"])
    assert lnk == tmp_path / "with space" / launcher.SHORTCUT_NAME and lnk.stat().st_size > 0
    again = launcher.install_shortcuts([tmp_path / "with space"])  # running it again overwrites
    assert again == [lnk]


def test_icon_is_committed():
    assert launcher.ICON.exists()


# --- idle exit ------------------------------------------------------------------------------------

def test_activity_idle_time():
    clock = Clock()
    a = Activity(clock)
    clock.t = 10
    assert a.idle_for() == 10
    a.begin()
    clock.t = 400
    assert a.idle_for() == 0  # a request in flight (a long AI review) is never idle
    a.end()
    clock.t = 405
    assert a.idle_for() == 5


def test_watch_idle_waits_for_jobs_then_exits():
    clock = Clock()
    a = Activity(clock)
    busy = [True]
    exits = []

    class Stop:
        """Advances the fake clock on every poll; stops the loop after 20 polls."""
        n = 0

        def wait(self, s):
            self.n += 1
            clock.t += s
            if self.n == 8:
                busy[0] = False  # the job ends at t=40
            return self.n > 20

    watch_idle(a, idle_s=30, busy=lambda: busy[0], exit_=lambda: exits.append(clock.t), stop=Stop(), poll_s=5)
    assert exits == [65]  # 30 s after the last poll that saw the job (t=35), not after the last request


def test_api_requests_count_as_activity(tmp_path):
    app = create_app(static_dir=tmp_path)
    c = TestClient(app, base_url="http://127.0.0.1:8502")
    act = app.state.activity
    before = act._last
    r = c.post("/api/ping", headers={"X-Requested-With": "road-to-donk"})
    assert r.status_code == 204 and act._last >= before


def test_server_stop(tmp_path):
    exits = []
    app = create_app(static_dir=tmp_path, request_exit=lambda: exits.append(1))
    c = TestClient(app, base_url="http://127.0.0.1:8502")
    h = {"Content-Type": "application/json"}
    assert c.post("/api/server/stop", headers=h, json={}).status_code == 202 and exits == [1]
    app.state.jobs.submit("ingest", "x", lambda job: threading.Event().wait(2), key="busy")
    assert c.post("/api/server/stop", headers=h, json={}).status_code == 409 and exits == [1]


def test_server_stop_without_a_way_to_exit(tmp_path):
    c = TestClient(create_app(static_dir=tmp_path), base_url="http://127.0.0.1:8502")
    assert c.post("/api/server/stop", headers={"Content-Type": "application/json"}, json={}).status_code == 501


def test_server_stop_refuses_cross_site(tmp_path):
    exits = []
    c = TestClient(create_app(static_dir=tmp_path, request_exit=lambda: exits.append(1)), base_url="http://127.0.0.1:8502")
    r = c.post("/api/server/stop", headers={"Origin": "https://evil.example", "Content-Type": "application/json"}, json={})
    assert r.status_code == 403 and exits == []
    assert c.post("/api/server/stop").status_code == 415 and exits == []  # no preflight-only header
