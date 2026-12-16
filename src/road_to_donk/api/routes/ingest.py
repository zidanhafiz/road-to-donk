"""Ingest page: pending demos, upload (demos and .rar archives), .rar import, FACEIT sync, and the job queue
that runs them."""

from __future__ import annotations

import re
from pathlib import Path, PureWindowsPath
from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile

from road_to_donk import config, faceit, importer, rawfiles
from road_to_donk.api.deps import not_found
from road_to_donk.api.schemas import IngestRequest, JobInfo, PendingDemo, UploadResult
from road_to_donk.jobs import JobQueue, Pending, demo_key, pending_demos
from road_to_donk.parse import demo_id_from_path

router = APIRouter(prefix="/api", tags=["ingest"])

MAX_UPLOAD_BYTES = 2 * 1024**3
DEMO_NAME = re.compile(r"^[\w .()+\-]+\.(dem(\.zst)?|rar)$")  # no separators, no "..": stays inside demos/


def jobs(request: Request) -> JobQueue:
    return request.app.state.jobs


@router.get("/demos/pending", response_model=list[PendingDemo])
def pending(request: Request):
    """Demo files to parse, then parsed demos to analyze again (no file needed): see jobs.pending_demos."""
    queued = jobs(request).active_keys()
    return [_pending_row(x) | {"queued": demo_key(x.demo_id) in queued} for x in pending_demos()]


def _pending_row(x: Pending) -> dict:
    if x.step == "parse":
        return {"demo_id": x.demo_id, "step": x.step, "name": x.path.name, "path": _shown(x.path),
                "size_bytes": x.path.stat().st_size, "source": _source_of(x.path)}
    m = x.meta or {}
    return {"demo_id": x.demo_id, "step": x.step, "name": Path(m.get("path", x.demo_id)).name, "path": None,
            "size_bytes": None, "source": m.get("source", "faceit"), "map": m.get("map_name", "").removeprefix("de_")}


def _source_of(p: Path) -> str:
    """Before parsing: tournament demos live in demos/pro/ (the upload and import put them there)."""
    return "pro" if p.is_relative_to(config.DEMOS_DIR / "pro") else "faceit"


def _shown(p: Path) -> str:
    return p.relative_to(config.ROOT).as_posix() if p.is_relative_to(config.ROOT) else p.name


@router.post("/ingest", response_model=list[JobInfo])
def ingest(body: IngestRequest, request: Request):
    """Queue pending demos (parse + analyze, or analyze only), one child process per demo, one at a time."""
    by_id = {x.demo_id: x for x in pending_demos()}
    ids = list(by_id) if body.demo_ids is None else body.demo_ids
    if unknown := [i for i in ids if i not in by_id]:
        raise HTTPException(status_code=400, detail=f"not pending: {unknown}")
    return [jobs(request).process(by_id[i]).public() for i in ids]


@router.post("/demos/upload", response_model=UploadResult)
def upload(request: Request, files: Annotated[list[UploadFile], File()], pro: Annotated[bool, Form()] = False):
    """Save .dem / .dem.zst files to demos/ (tournament demos: demos/pro/) and queue their ingest; save HLTV
    .rar archives to demos/ and queue one import job for them (it extracts them into demos/pro/).

    Multipart, so the request needs the X-Requested-With header (see app.py). Existing files are
    never overwritten. A demo that is already analyzed (rawfiles.already_analyzed) is not saved; an archive
    whose maps all are is saved only to be read, then removed. Their raw files were deleted on purpose (Phase 8 8.2).
    """
    target = config.DEMOS_DIR / "pro" if pro else config.DEMOS_DIR
    target.mkdir(parents=True, exist_ok=True)
    saved, skipped, queued, archives = [], [], [], 0
    for f in files:
        name = PureWindowsPath(f.filename or "").name  # drops any folder part, / or \
        if not DEMO_NAME.match(name) or name.startswith("."):
            skipped.append({"name": name or "?", "reason": "bad_name"})
            continue
        is_archive = name.lower().endswith(".rar")
        if not is_archive and rawfiles.already_analyzed(demo_id_from_path(Path(name))):
            skipped.append({"name": name, "reason": "already_analyzed"})
            continue
        # archives go to the import inbox (demos/, not recursive) whatever `pro` says
        dst = config.DEMOS_DIR / name if is_archive else target / name
        if dst.exists() or (is_archive and (importer.ARCHIVE_DIR / name).exists()):
            skipped.append({"name": name, "reason": "exists"})
            continue
        if not _save(f, dst):
            skipped.append({"name": name, "reason": "too_large"})
            continue
        if is_archive and _archive_analyzed(dst):
            dst.unlink()
            skipped.append({"name": name, "reason": "already_analyzed"})
            continue
        saved.append(name)
        if is_archive:
            archives += 1
        else:
            queued.append(jobs(request).ingest(dst).public())
    if archives:  # one import for all of them; it queues the new maps' ingests itself
        queued.append(jobs(request).import_archives().public())
    return {"saved": saved, "skipped": skipped, "jobs": queued}


def _archive_analyzed(archive: Path) -> bool:
    """Every map of this .rar is analyzed. Read from the saved archive itself, not index.json: an archive
    deleted after its analysis (the usual case of a second upload) is no longer listed there. An archive
    that cannot be listed counts as new; the import reports the error."""
    try:
        members = importer.list_archive(archive)
    except Exception:
        return False
    ids = [demo_id_from_path(Path(importer.pro_demo_name(archive.name, m))) for m in members]
    return bool(ids) and all(rawfiles.already_analyzed(i) for i in ids)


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

