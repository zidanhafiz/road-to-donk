"""Background jobs for the API: ingest and analyze (one child process per demo), .rar import, FACEIT sync.

One worker thread runs the jobs one at a time, in the order they were submitted:
- ingests never overlap: a parse peaks at 3-6 GB RAM, inside the child process, and that memory
  goes back to the OS when the child exits;
- nothing else rewrites the combined tables (data/*.parquet) while an ingest does.
State lives in memory only; a server restart forgets finished jobs (the data itself is on disk).

PENDING DEMOS (pending_demos, Phase 8 8.1)
  parse:   a demo file under demos/ whose demo is not parsed with config.PARSE_VERSION -> `ingest` job;
  analyze: a parsed demo whose analysis is older than config.ANALYSIS_VERSION or misses a target
           player -> `analyze` job, from the stored tables: works without the demo file.
  A parsed demo older than config.MIN_PARSE_VERSION whose file is gone is in neither list.

REFERENCES PREBUILD (Phase 7 G9b/G10c, optional: `prebuild`)
  After an ingest or analyze job succeeds and no other one is queued, the references cache of EVERY match of a
  target player (other than donk) whose cache is stale is built in one child process (`road-to-donk
  references`, prebuild_command), so no review or replay page has to wait for it. Every match, not only
  the new demos: every ingest rebuilds the win probability table, which makes every references cache
  stale. Waiting for the queue to drain builds once per batch. Its output and the time it took go to
  the ingest job's log; a failure or timeout is logged and never fails the ingest.
"""

from __future__ import annotations

import itertools
import os
import queue
import subprocess
import sys
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from road_to_donk import config, faceit, importer, pipeline, store
from road_to_donk.parse import demo_id_from_path

LOG_LINES = 200  # kept per job
INGEST_TIMEOUT_S = 30 * 60
ACTIVE = ("queued", "running")
DEMO_KINDS = ("ingest", "analyze")  # jobs that process one demo, one child process each


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class JobFailed(Exception):
    pass


@dataclass
class Job:
    id: str
    kind: str  # ingest | analyze | import | faceit_sync
    label: str  # demo file name, or what the job does
    run: Callable[[Job], str | None] = field(repr=False)
    key: str | None = None  # an active job with the same key is not submitted twice
    demo_id: str | None = None  # ingest and analyze jobs: the demo being processed
    status: str = "queued"  # queued | running | done | failed
    created_at: str = field(default_factory=now)
    started_at: str | None = None
    finished_at: str | None = None
    message: str | None = None  # short result, or why it failed
    log: deque = field(default_factory=lambda: deque(maxlen=LOG_LINES))

    def public(self, log_lines: int = 50) -> dict:
        return {"id": self.id, "kind": self.kind, "label": self.label, "demo_id": self.demo_id, "status": self.status,
                "created_at": self.created_at, "started_at": self.started_at, "finished_at": self.finished_at,
                "message": self.message, "log": list(self.log)[-log_lines:]}


def ingest_command(path: Path) -> list[str]:
    return [sys.executable, "-m", "road_to_donk.cli", "ingest", str(path)]


def analyze_command(demo_id: str) -> list[str]:
    return [sys.executable, "-m", "road_to_donk.cli", "analyze", "--demo", demo_id]


def demo_key(demo_id: str) -> str:
    """One active ingest or analyze job per demo."""
    return f"demo:{demo_id}"


def references_command(demo_ids: list[str] | None = None) -> list[str]:
    """Child process that builds the references cache of these demos, or (None) of every target-player
    match whose cache is stale."""
    return [sys.executable, "-m", "road_to_donk.cli", "references", *[a for d in demo_ids or [] for a in ("--demo", d)]]


def prebuild_command(new_demo_ids: list[str]) -> list[str]:
    """The references prebuild after ingests (module docstring): every stale match, whatever was new."""
    return references_command(None)


@dataclass(frozen=True)
class Pending:
    demo_id: str
    step: Literal["parse", "analyze"]
    path: Path | None = None  # parse: the demo file
    meta: dict | None = field(default=None, compare=False)  # analyze: the demo's meta.json


def pending_demos() -> list[Pending]:
    """What `ingest`/`analyze` would do now (module docstring): files to parse first, then analyses."""
    metas = {m["demo_id"]: m for m in store.all_metas()}
    out, files = [], set()
    for p in pipeline.discover(config.DEMOS_DIR):
        demo_id = demo_id_from_path(p)
        files.add(demo_id)
        if not store.parse_current(metas.get(demo_id)):
            out.append(Pending(demo_id, "parse", path=p))
    parsed = {x.demo_id for x in out}
    out += [Pending(i, "analyze", meta=m) for i, m in metas.items()
            if i not in parsed and store.needs_analysis(m) and store.can_analyze(m)]
    return out


class JobQueue:
    def __init__(self, command: Callable[[Path], list[str]] = ingest_command, timeout_s: float = INGEST_TIMEOUT_S,
                 prebuild: Callable[[list[str]], list[str]] | None = None,
                 prebuild_timeout_s: float = config.REF_PREBUILD_TIMEOUT_S,
                 analyze: Callable[[str], list[str]] = analyze_command):
        self._command = command
        self._analyze_command = analyze
        self._timeout_s = timeout_s
        self._prebuild = prebuild  # None: no references prebuild (tests); the app passes prebuild_command
        self._prebuild_timeout_s = prebuild_timeout_s
        self._prebuild_ids: list[str] = []  # ingested since the last prebuild
        self._jobs: dict[str, Job] = {}
        self._queue: queue.Queue[Job | None] = queue.Queue()
        self._lock = threading.Lock()
        self._ids = itertools.count(1)
        self._thread: threading.Thread | None = None
        self._proc: subprocess.Popen | None = None
        self._stopping = False

    # --- submit -------------------------------------------------------------------------

    def submit(self, kind: str, label: str, run: Callable[[Job], str | None], key: str | None = None,
               demo_id: str | None = None) -> Job:
        with self._lock:
            if key is not None:
                for j in self._jobs.values():
                    if j.key == key and j.status in ACTIVE:
                        return j
            job = Job(id=str(next(self._ids)), kind=kind, label=label, run=run, key=key, demo_id=demo_id)
            self._jobs[job.id] = job
            if self._thread is None:  # started on first use (tests need no server lifespan)
                self._thread = threading.Thread(target=self._worker, name="road-to-donk-jobs", daemon=True)
                self._thread.start()
        self._queue.put(job)
        return job

    def ingest(self, path: Path) -> Job:
        demo_id = demo_id_from_path(path)

        def run(job: Job) -> str | None:
            last = self._run_process(job, self._command(path))
            # pipeline.ingest prefixes its lines with "<demo_id>: "; the last one is the result
            # ("selesai", "dilewati", ...), not the CLI's closing hint lines
            result = next((ln for ln in reversed(job.log) if ln.startswith(f"{demo_id}: ")), last)
            self._after_ingest(job, demo_id)
            return result

        return self.submit("ingest", path.name, run, key=demo_key(demo_id), demo_id=demo_id)

    def analyze(self, demo_id: str) -> Job:
        def run(job: Job) -> str | None:
            last = self._run_process(job, self._analyze_command(demo_id))
            result = next((ln for ln in reversed(job.log) if ln.startswith(f"{demo_id}: ")), last)
            self._after_ingest(job, demo_id)
            return result

        return self.submit("analyze", demo_id, run, key=demo_key(demo_id), demo_id=demo_id)

    def process(self, item: Pending) -> Job:
        return self.ingest(item.path) if item.step == "parse" else self.analyze(item.demo_id)

    def import_archives(self) -> Job:
        def run(job: Job) -> str:
            created = importer.import_new(config.DEMOS_DIR, log=job.log.append)
            queued = [self.process(p) for p in pending_demos()]
            return f"{len(created)} demos extracted, {len(queued)} ingest jobs queued"
        return self.submit("import", "import .rar archives", run, key="import")

    def faceit_sync(self) -> Job:
        def run(job: Job) -> str:
            msg = faceit.sync([m.get("path", "") for m in store.all_metas()])
            job.log.append(msg)
            store.rebuild_combined()
            return msg
        return self.submit("faceit_sync", "FACEIT sync", run, key="faceit_sync")

    def _after_ingest(self, job: Job, demo_id: str) -> None:
        """References prebuild (module docstring): once the queue holds no other ingest or analyze job."""
        if self._prebuild is None:
            return
        if demo_id not in self._prebuild_ids:
            self._prebuild_ids.append(demo_id)
        with self._lock:
            more = any(j.kind in DEMO_KINDS and j.status == "queued" for j in self._jobs.values())
        if more or self._stopping:
            return
        ids, self._prebuild_ids = self._prebuild_ids, []
        job.log.append(f"references: building every stale match cache (new: {', '.join(ids)})")
        t0 = time.perf_counter()
        try:
            self._run_process(job, self._prebuild(ids), timeout_s=self._prebuild_timeout_s)
            job.log.append(f"references: prebuild done in {time.perf_counter() - t0:.1f} s")
        except Exception as e:  # never fails the ingest: the first request builds instead (slower)
            job.log.append(f"references: prebuild failed ({e}) after {time.perf_counter() - t0:.1f} s; "
                           "built on the first request instead")

    # --- read ----------------------------------------------------------------------------

    def get(self, job_id: str) -> Job | None:
        return self._jobs.get(job_id)

    def list(self, limit: int = 50) -> list[Job]:
        return list(reversed(self._jobs.values()))[:limit]

    def active_keys(self) -> set[str]:
        return {j.key for j in self._jobs.values() if j.key and j.status in ACTIVE}

    # --- run -----------------------------------------------------------------------------

    def _worker(self) -> None:
        while True:
            job = self._queue.get()
            if job is None or self._stopping:
                return
            job.status, job.started_at = "running", now()
            try:
                job.message = job.run(job)
                job.status = "done"
            except Exception as e:  # report on the job, keep the worker alive for the next one
                job.status, job.message = "failed", str(e) if isinstance(e, JobFailed) else f"{type(e).__name__}: {e}"
            finally:
                job.finished_at = now()

    def _run_process(self, job: Job, cmd: list[str], timeout_s: float | None = None) -> str | None:
        """Run a child, keeping both output streams in the job log. On failure the message is the
        last stderr line (the error, or an exception's last traceback line), whatever stdout printed after."""
        env = os.environ | {"PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"}
        errors: list[str] = []
        with subprocess.Popen(cmd, cwd=config.ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              text=True, encoding="utf-8", errors="replace") as proc:
            self._proc = proc

            def read_stderr() -> None:
                for line in proc.stderr:
                    if line.strip():
                        errors.append(line.rstrip())
                        job.log.append(line.rstrip())

            err_reader = threading.Thread(target=read_stderr, daemon=True)
            err_reader.start()
            timer = threading.Timer(self._timeout_s if timeout_s is None else timeout_s, proc.kill)
            timer.start()
            try:
                for line in proc.stdout:
                    if line.strip():
                        job.log.append(line.rstrip())
                code = proc.wait()
                err_reader.join(timeout=5)
            finally:
                timer.cancel()
                self._proc = None
        if self._stopping:
            raise JobFailed("server stopped")
        if code != 0:
            raise JobFailed(errors[-1] if errors else f"exit code {code}")
        return job.log[-1] if job.log else None

    def stop(self) -> None:
        """Server shutdown: stop after the current job and end a running child process."""
        self._stopping = True
        if self._proc is not None:
            self._proc.kill()
        self._queue.put(None)
        if self._thread is not None:
            self._thread.join(timeout=10)
