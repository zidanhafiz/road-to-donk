"""Ingest page: pending demos, upload, .rar import, FACEIT sync, and the job queue that runs them."""

from __future__ import annotations

import re
from pathlib import Path, PureWindowsPath
from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile

from road_to_donk import config, faceit
from road_to_donk.api.deps import not_found
from road_to_donk.api.schemas import IngestRequest, JobInfo, PendingDemo, UploadResult
from road_to_donk.jobs import JobQueue, pending_demos
from road_to_donk.parse import demo_id_from_path

router = APIRouter(prefix="/api", tags=["ingest"])

MAX_UPLOAD_BYTES = 2 * 1024**3
DEMO_NAME = re.compile(r"^[\w .()+\-]+\.dem(\.zst)?$")  # no separators, no "..": stays inside demos/


def jobs(request: Request) -> JobQueue:
    return request.app.state.jobs


@router.get("/demos/pending", response_model=list[PendingDemo])
def pending(request: Request):
    queued = jobs(request).active_keys()
    out = []
    for p in pending_demos():
        demo_id = demo_id_from_path(p)
        out.append({"demo_id": demo_id, "name": p.name, "path": _shown(p),
                    "size_bytes": p.stat().st_size, "queued": f"ingest:{demo_id}" in queued})
    return out


def _shown(p: Path) -> str:
    return p.relative_to(config.ROOT).as_posix() if p.is_relative_to(config.ROOT) else p.name


@router.post("/ingest", response_model=list[JobInfo])
def ingest(body: IngestRequest, request: Request):
    """Queue pending demos for ingest, one child process per demo, one at a time."""
    by_id = {demo_id_from_path(p): p for p in pending_demos()}
    ids = list(by_id) if body.demo_ids is None else body.demo_ids
    if unknown := [i for i in ids if i not in by_id]:
        raise HTTPException(status_code=400, detail=f"not pending: {unknown}")
    return [jobs(request).ingest(by_id[i]).public() for i in ids]


@router.post("/demos/upload", response_model=UploadResult)
def upload(request: Request, files: Annotated[list[UploadFile], File()], pro: Annotated[bool, Form()] = False):
    """Save .dem / .dem.zst files to demos/ (tournament demos: demos/pro/) and queue their ingest.

    Multipart, so the request needs the X-Requested-With header (see app.py). Existing files are
    never overwritten.
    """
    target = config.DEMOS_DIR / "pro" if pro else config.DEMOS_DIR
    target.mkdir(parents=True, exist_ok=True)
    saved, skipped, queued = [], [], []
    for f in files:
        name = PureWindowsPath(f.filename or "").name  # drops any folder part, / or \
        if not DEMO_NAME.match(name) or name.startswith("."):
            skipped.append({"name": name or "?", "reason": "bad_name"})
            continue
        dst = target / name
        if dst.exists():
            skipped.append({"name": name, "reason": "exists"})
            continue
        if not _save(f, dst):
            skipped.append({"name": name, "reason": "too_large"})
            continue
        saved.append(name)
        queued.append(jobs(request).ingest(dst).public())
    return {"saved": saved, "skipped": skipped, "jobs": queued}


def _save(f: UploadFile, dst: Path) -> bool:
    """Copy to <name>.part, then rename: a half-written file is never seen as a demo."""
    part = dst.with_name(dst.name + ".part")
    written = 0
    try:
        with part.open("wb") as out:
            while chunk := f.file.read(1024 * 1024):
                written += len(chunk)
                if written > MAX_UPLOAD_BYTES:
                    return False
                out.write(chunk)
        part.replace(dst)
        return True
    finally:
        part.unlink(missing_ok=True)


@router.post("/import", response_model=JobInfo)
def import_archives(request: Request):
    """Extract tournament .rar archives in demos/ to demos/pro/, then queue the new demos."""
    return jobs(request).import_archives().public()


@router.post("/faceit/sync", response_model=JobInfo)
def faceit_sync(request: Request):
    if not faceit.api_key():
        raise HTTPException(status_code=409, detail="FACEIT_API_KEY is not set in .env")
    return jobs(request).faceit_sync().public()


@router.get("/jobs", response_model=list[JobInfo])
def job_list(request: Request):
    return [j.public() for j in jobs(request).list()]


@router.get("/jobs/{job_id}", response_model=JobInfo)
def job(job_id: str, request: Request):
    j = jobs(request).get(job_id)
    if j is None:
        raise not_found(f"job {job_id!r}")
    return j.public()

