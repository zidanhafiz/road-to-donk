"""Start the app without a terminal (Phase 8.4, docs/plans/daily-app-plan.md section 4.4).

The desktop shortcut (`road-to-donk install-shortcut`) runs `pythonw -m road_to_donk.launcher`:

1. Ask GET /api/health on 127.0.0.1:8502 (`probe`).
   - road-to-donk answers with the code on disk: use it.
   - road-to-donk answers with older code: ask it to stop (POST /api/server/stop, refused while a job
     runs, then the old server is kept) and start a new one.
   - something else answers, or the port hangs: show an error.
   - nothing listens: start the server.
2. The server runs hidden: `python -m road_to_donk.cli dashboard --no-browser --idle-exit 300`, with
   CREATE_NO_WINDOW. Its console is hidden, and the console programs it starts (ingest children,
   bsdtar) inherit that hidden console, so no window flashes. Output goes to data/logs/server.log.
   It stops by itself once no page has pinged for 5 minutes and no job is active (api/activity.py).
3. Open the app window: Edge (else Chrome) with --app=<url>, else the default browser.

pythonw has no console: this module never prints. Its own log is data/logs/launcher.log; errors are
also shown in a Windows message box.
"""

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
import time
import traceback
import urllib.request
import webbrowser
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from road_to_donk import appinfo, config

IDLE_EXIT_S = 300
START_TIMEOUT_S = 30.0
STOP_TIMEOUT_S = 20.0
LOG_DIR = config.DATA_DIR / "logs"
SERVER_LOG = LOG_DIR / "server.log"
LAUNCHER_LOG = LOG_DIR / "launcher.log"
LOG_MAX_BYTES = 5 * 1024**2  # server.log is moved to server.log.1 past this size
STATIC_INDEX = appinfo.PACKAGE_DIR / "api" / "static" / "index.html"
ICON = config.ROOT / "assets" / "road-to-donk.ico"
SHORTCUT_NAME = "Road to Donk.lnk"
TITLE = "Road to Donk"

CREATE_NO_WINDOW = 0x08000000
CREATE_NEW_PROCESS_GROUP = 0x00000200


class LaunchError(Exception):
    """A problem the user has to fix; its message is shown in the message box."""


@dataclass(frozen=True)
class Probe:
    kind: str  # "ours": road-to-donk answered; "foreign": the port is taken by something else; "none": free
    code: str | None = None  # the server's code fingerprint (None: a server from before Phase 8.4)


def url(port: int) -> str:
    return f"http://127.0.0.1:{port}"


def listening(port: int, timeout: float = 5.0) -> bool:
    """Something accepts connections on the port. Windows takes ~2 s to refuse a connection to a closed
    local port (it retries the SYN), so this check gets its own, longer timeout than the HTTP answer."""
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=timeout):
            return True
    except OSError:  # refused, or nothing accepted in time
        return False


def probe(port: int, timeout: float = 3.0) -> Probe:
    """What listens on the port. A server that accepts but does not answer /api/health within timeout
    is "foreign": the launcher cannot use it."""
    if not listening(port):
        return Probe("none")
    try:
        with urllib.request.urlopen(f"{url(port)}/api/health", timeout=timeout) as r:
            body = json.loads(r.read().decode("utf-8"))
    except (OSError, ValueError):  # HTTP error status, timeout, reset, not JSON
        return Probe("foreign")
    if not isinstance(body, dict):
        return Probe("foreign")
    if body.get("app") == appinfo.APP_NAME:
        return Probe("ours", body.get("code"))
    # road-to-donk from before Phase 8.4: `pipeline_version` up to 8.1, then `analysis_version`
    if body.get("status") == "ok" and ("pipeline_version" in body or "analysis_version" in body):
        return Probe("ours", None)
    return Probe("foreign")


def stop_server(port: int, timeout: float = 3.0) -> bool:
    """Ask a road-to-donk server to stop. False when it refuses (a job is active) or cannot."""
    req = urllib.request.Request(f"{url(port)}/api/server/stop", data=b"{}", method="POST",
                                 headers={"Content-Type": "application/json", "X-Requested-With": "road-to-donk"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status == 202
    except (OSError, ValueError):
        return False


def wait_until(cond: Callable[[], bool], timeout: float, step: float = 0.25,
               clock: Callable[[], float] = time.monotonic, sleep: Callable[[float], None] = time.sleep) -> bool:
    end = clock() + timeout
    while True:
        if cond():
            return True
        if clock() >= end:
            return False
        sleep(step)


def console_python() -> Path:
    """python.exe of this environment (the launcher itself runs under pythonw.exe)."""
    exe = Path(sys.executable)
    candidate = exe.with_name("python.exe")
    return candidate if exe.name.lower() == "pythonw.exe" and candidate.exists() else exe


def windowless_python() -> Path:
    """pythonw.exe of this environment, for the shortcut."""
    exe = Path(sys.executable)
    candidate = exe.with_name("pythonw.exe")
    return candidate if candidate.exists() else exe


def server_command(port: int, idle_s: int) -> list[str]:
    return [str(console_python()), "-m", "road_to_donk.cli", "dashboard", "--no-browser",
            "--port", str(port), "--idle-exit", str(idle_s)]


def _rotate(log: Path) -> None:
    if log.exists() and log.stat().st_size > LOG_MAX_BYTES:
        log.replace(log.with_name(log.name + ".1"))


def start_server(port: int, idle_s: int = IDLE_EXIT_S) -> subprocess.Popen:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    _rotate(SERVER_LOG)
    with SERVER_LOG.open("a", encoding="utf-8") as out:
        out.write(f"\n--- {time.strftime('%Y-%m-%d %H:%M:%S')} started by the launcher\n")
        out.flush()
        return subprocess.Popen(
            server_command(port, idle_s), cwd=config.ROOT, stdin=subprocess.DEVNULL, stdout=out,
            stderr=subprocess.STDOUT, env=os.environ | {"PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"},
            creationflags=(CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP) if os.name == "nt" else 0,
        )


# --- browser window -------------------------------------------------------------------------------

def _app_paths(exe: str) -> list[Path]:
    """Where Windows registers a browser (App Paths), then its usual install folders."""
    found: list[Path] = []
    if os.name == "nt":
        import winreg

        for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            try:
                with winreg.OpenKey(hive, rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{exe}") as k:
                    found.append(Path(winreg.QueryValue(k, None)))
            except OSError:
                pass
    sub = {"msedge.exe": r"Microsoft\Edge\Application", "chrome.exe": r"Google\Chrome\Application"}[exe]
    for env in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
        if base := os.environ.get(env):
            found.append(Path(base) / sub / exe)
    if on_path := shutil.which(exe):
        found.append(Path(on_path))
    return found


def find_app_browser(paths: Callable[[str], list[Path]] = _app_paths) -> Path | None:
    """Edge, else Chrome: both open a page as an app window (--app)."""
    for exe in ("msedge.exe", "chrome.exe"):
        for p in paths(exe):
            if p.is_file():
                return p
    return None


def open_window(page: str) -> None:
    browser = find_app_browser()
    if browser is None:
        webbrowser.open(page)
        return
    subprocess.Popen([str(browser), f"--app={page}"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, close_fds=True)


# --- launch ---------------------------------------------------------------------------------------

def launch(port: int = appinfo.DEFAULT_PORT, log: Callable[[str], None] = lambda s: None,
           open_: Callable[[str], None] = open_window) -> None:
    if not STATIC_INDEX.exists():
        raise LaunchError("The app's frontend is not built yet.\n\nRun this once in the web folder:\n"
                          "npm install\nnpm run build")
    p = probe(port)
    log(f"probe: {p}")
    if p.kind == "ours" and p.code != appinfo.code_fingerprint():
        if stop_server(port) and wait_until(lambda: probe(port).kind == "none", STOP_TIMEOUT_S):
            log("server with older code stopped")
            p = Probe("none")
        else:
            log("server with older code kept: it refused to stop (a job is running) or did not stop in time")
    if p.kind == "foreign":
        raise LaunchError(f"Port {port} is used by another program, or a server there is not answering.\n\n"
                          "Close that program (Task Manager), then click the icon again.")
    if p.kind == "none":
        proc = start_server(port)
        log(f"server started (pid {proc.pid})")
        if not wait_until(lambda: proc.poll() is not None or probe(port, timeout=1.0).kind == "ours",
                          START_TIMEOUT_S):
            raise LaunchError(f"The server did not start within {START_TIMEOUT_S:.0f} s.\n\nLog: {SERVER_LOG}")
        if proc.poll() is not None:
            raise LaunchError(f"The server stopped while starting (exit code {proc.returncode}).\n\nLog: {SERVER_LOG}")
    open_(url(port))
    log("window opened")


def _message_box(text: str) -> None:
    if os.name == "nt":
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, text, TITLE, 0x10)  # MB_ICONERROR


def main() -> int:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    _rotate(LAUNCHER_LOG)
    with LAUNCHER_LOG.open("a", encoding="utf-8") as f:
        def log(s: str) -> None:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {s}\n")
            f.flush()

        try:
            launch(log=log)
            return 0
        except LaunchError as e:
            log(f"error: {e}")
            _message_box(str(e))
        except Exception:  # noqa: BLE001 -- no console: every failure must reach the log and a message box
            log(traceback.format_exc())
            _message_box(f"The launcher failed unexpectedly.\n\nLog: {LAUNCHER_LOG}")
        return 1


# --- shortcut -------------------------------------------------------------------------------------

_SHORTCUT_PS = r"""
$ErrorActionPreference = 'Stop'
$dirs = if ($env:RTD_DIRS) { $env:RTD_DIRS -split '\|' } else {
  @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs')) }
$shell = New-Object -ComObject WScript.Shell
foreach ($d in $dirs) {
  New-Item -ItemType Directory -Force -Path $d | Out-Null
  $p = Join-Path $d $env:RTD_NAME
  $l = $shell.CreateShortcut($p)
  $l.TargetPath = $env:RTD_TARGET
  $l.Arguments = $env:RTD_ARGS
  $l.WorkingDirectory = $env:RTD_WORKDIR
  $l.IconLocation = "$($env:RTD_ICON),0"
  $l.Description = 'Road to Donk: CS2 demo review'
  $l.Save()
  Write-Output $p
}
"""


def install_shortcuts(dirs: list[Path] | None = None) -> list[Path]:
    """Create (or overwrite) the shortcut in dirs; default: the Desktop and the Start Menu programs.

    Through PowerShell and the WScript.Shell COM object (no pywin32). Values travel as environment
    variables, so paths with spaces or quotes need no escaping.
    """
    if os.name != "nt":
        raise LaunchError("install-shortcut works on Windows only")
    env = os.environ | {
        "RTD_DIRS": "|".join(str(d) for d in dirs or []),
        "RTD_NAME": SHORTCUT_NAME,
        "RTD_TARGET": str(windowless_python()),
        "RTD_ARGS": "-m road_to_donk.launcher",
        "RTD_WORKDIR": str(config.ROOT),
        "RTD_ICON": str(ICON),
    }
    out = subprocess.run(["powershell", "-NoProfile", "-NonInteractive",
                          "-Command", _SHORTCUT_PS], env=env, capture_output=True, text=True,
                         check=False, creationflags=CREATE_NO_WINDOW)
    if out.returncode != 0:
        raise LaunchError(f"creating the shortcut failed:\n{out.stderr.strip()}")
    return [Path(line.strip()) for line in out.stdout.splitlines() if line.strip()]


if __name__ == "__main__":
    sys.exit(main())
