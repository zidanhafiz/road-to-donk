"""FastAPI app: JSON under /api, the built React frontend (api/static/) under /.

Local only: `road-to-donk dashboard` listens on 127.0.0.1. Any web page open in the same browser
can still send requests to 127.0.0.1, so the app also guards itself (docs/plans/migration-plan.md,
section 2):
- a Host header other than 127.0.0.1/localhost is refused (stops DNS rebinding);
- unsafe methods (POST, PUT, PATCH, DELETE) are accepted only in a form a browser sends
  cross-site just after a CORS preflight, which this app never grants: Content-Type
  application/json, or the X-Requested-With header (for multipart uploads). A plain form post
  or no-cors fetch from another site is refused;
- unsafe requests whose Origin is not on localhost are refused.
There is no CORS middleware: in development the Vite dev server proxies /api, so the browser
sees a single origin.

Launcher support (Phase 8.4, docs/plans/daily-app-plan.md section 4.4): /api/health names the app
and its code fingerprint; every /api request counts as activity for `dashboard --idle-exit`
(api/activity.py); POST /api/ping is the open pages' heartbeat; POST /api/server/stop lets the
launcher replace a server running older code, refused while a job is queued or running.
"""

from __future__ import annotations

import mimetypes
from collections.abc import Callable
from contextlib import asynccontextmanager
from importlib.metadata import version
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from road_to_donk import appinfo, config, views
from road_to_donk.api.activity import Activity
from road_to_donk.api.routes import ai, ingest, labels, matches, preaim, references, replay, review, stats, storage
from road_to_donk.api.schemas import Health, ServerStop
from road_to_donk.jobs import ACTIVE, JobQueue, prebuild_command

LOCAL_HOSTS = ("127.0.0.1", "localhost")
DEFAULT_PORT = appinfo.DEFAULT_PORT
STATIC_DIR = Path(__file__).with_name("static")
UNSAFE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
mimetypes.add_type("application/manifest+json", ".webmanifest")  # PWA manifest (web/public/)

NO_FRONTEND = """<!doctype html><meta charset="utf-8"><title>road-to-donk</title>
<p>The road-to-donk API is running. The frontend is not built yet (<code>web/</code>, Phase 6.2).
<p><a href="/api/docs">API docs</a>"""


def preflighted(request: Request) -> bool:
    """True if a browser could only have sent this cross-site after a CORS preflight."""
    ctype = request.headers.get("content-type", "").split(";")[0].strip().lower()
    return ctype == "application/json" or "x-requested-with" in request.headers


def local_origin(origin: str | None) -> bool:
    """No Origin (curl, scripts, tests) or an Origin on this machine. "null" (sandboxed pages) is not local."""
    return origin is None or urlsplit(origin).hostname in LOCAL_HOSTS


def jobs_busy(jobs: JobQueue) -> bool:
    """A job is queued or running (the idle exit and server/stop wait for it)."""
    return any(j.status in ACTIVE for j in jobs.list(limit=10**9))


def create_app(static_dir: Path = STATIC_DIR, jobs: JobQueue | None = None,
               request_exit: Callable[[], None] | None = None) -> FastAPI:
    """request_exit: asks the running server to stop (`dashboard` passes uvicorn's should_exit);
    None (tests, other hosts): POST /api/server/stop answers 501."""
    jobs = jobs or JobQueue(prebuild=prebuild_command)  # stale references caches built after ingests

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        yield
        jobs.stop()  # end a running ingest child process with the server

    app = FastAPI(title="road-to-donk", version=version("road-to-donk"), lifespan=lifespan,
                  docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url=None)
    app.state.jobs = jobs
    app.state.activity = activity = Activity()
    app.state.request_exit = request_exit
    code = appinfo.code_fingerprint()  # the code this server runs, read once at start

    @app.middleware("http")
    async def track_activity(request: Request, call_next):
        if not request.url.path.startswith("/api/"):
            return await call_next(request)
        activity.begin()
        try:
            return await call_next(request)
        finally:
            activity.end()

    @app.middleware("http")
    async def guard_unsafe_methods(request: Request, call_next):
        if request.method in UNSAFE_METHODS:
            if not local_origin(request.headers.get("origin")):
                return JSONResponse({"detail": "cross-site request refused"}, status_code=403)
            if not preflighted(request):
                return JSONResponse({"detail": "send Content-Type: application/json (or X-Requested-With for uploads)"},
                                    status_code=415)
        return await call_next(request)

    # Added last, so it runs first: an unknown Host never reaches the routes
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=list(LOCAL_HOSTS))

    @app.get("/api/health", response_model=Health)
    def health() -> Health:
        return Health(status="ok", app=appinfo.APP_NAME, version=app.version, code=code,
                      parse_version=config.PARSE_VERSION,
                      analysis_version=config.ANALYSIS_VERSION, has_data=views.has_data())

    @app.post("/api/ping", status_code=204, response_class=Response)
    def ping() -> Response:
        """Heartbeat of an open page (every 30 s): keeps a launcher-started server alive."""
        return Response(status_code=204)

    @app.post("/api/server/stop", response_model=ServerStop, status_code=202)
    def server_stop() -> ServerStop:
        """Stop this server (the launcher replaces one running older code). Refused while a job is active."""
        if app.state.request_exit is None:
            raise HTTPException(status_code=501, detail="this server cannot be stopped over HTTP")
        if jobs_busy(jobs):
            raise HTTPException(status_code=409, detail="a job is queued or running")
        app.state.request_exit()
        return ServerStop(stopping=True)

    for module in (matches, labels, replay, review, references, ai, stats, ingest, preaim, storage):
        app.include_router(module.router)

    # The frontend catch-all must stay the last route
    _mount_frontend(app, static_dir)
    return app


def _mount_frontend(app: FastAPI, static_dir: Path) -> None:
    """Serve the React build; unknown non-API paths get index.html so client routes (/obs/...) work."""
    root = static_dir.resolve()
    index = root / "index.html"

    @app.get("/{path:path}", include_in_schema=False)
    def frontend(path: str):
        if path == "api" or path.startswith("api/"):
            raise HTTPException(status_code=404)
        if not index.exists():
            return HTMLResponse(NO_FRONTEND)
        f = (root / path).resolve()
        if path and f.is_file() and f.is_relative_to(root):
            return FileResponse(f)
        return FileResponse(index)
