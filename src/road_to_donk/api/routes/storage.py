"""Storage section of the Ingest page (Phase 8 8.3): how much disk the raw demos take, releasing the ones
already analyzed, and the delete_raw setting. The deleting itself, and its conditions, are rawfiles.py.

Raw files are .dem / .dem.zst / leftover .part under demos/, plus the HLTV .rar archives in
demos/pro/archives/. A demo's raw files are "releasable" once rawfiles.can_release(meta) holds (parse and
analysis current, every target player done, snapshots built); anything else is "kept" and never deleted.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException, Request

from road_to_donk import config, faceit, importer, rawfiles, settings, store
from road_to_donk.api.schemas import ReleaseRequest, ReleaseResult, StorageSettingsBody, StorageState
from road_to_donk.jobs import ACTIVE

router = APIRouter(prefix="/api", tags=["storage"])

# A release waits for these: an ingest may be about to delete or still need its files, an import is
# extracting maps, and nothing should write a meta.json while release() does.
BLOCKING_KINDS = ("ingest", "analyze", "import")


@router.get("/storage", response_model=StorageState)
def storage():
    """Disk use of raw demos (releasable vs kept), archives and data/parsed/, and the demos that would
    need their demo file again for newer parse details."""
    return storage_state()


@router.post("/storage/release", response_model=ReleaseResult)
def release(body: ReleaseRequest, request: Request):
    """Delete the raw files of analyzed demos (all, or demo_ids), and every archive whose maps are all
    analyzed. Permanent (not the Recycle Bin). Refused while an ingest, analyze or import job is queued
    or running."""
    if not body.confirm:
        raise HTTPException(status_code=400, detail="confirm must be true: deleting demo files cannot be undone")
    busy = [j for j in request.app.state.jobs.list(limit=10_000) if j.kind in BLOCKING_KINDS and j.status in ACTIVE]
    if busy:
        raise HTTPException(status_code=409, detail=f"wait for the running jobs to finish ({len(busy)} active)")
    released = rawfiles.release(body.demo_ids, log=lambda _line: None)
    return {"released": released, "bytes": sum(r["bytes"] for r in released), "storage": storage_state()}


@router.put("/settings/storage", response_model=StorageState)
def put_storage_settings(body: StorageSettingsBody):
    """Turn deleting raw demos after analysis on or off (data/settings.json). Deletes nothing by itself."""
    s = settings.load_storage()
    settings.save_storage(s.model_copy(update={"delete_raw": body.delete_raw}))
    return storage_state()


def storage_state() -> dict:
    metas = {m["demo_id"]: m for m in store.all_metas()}
    raw = rawfiles.raw_index()

    releasable, kept = [], []
    for demo_id, files in raw.items():
        meta = metas.get(demo_id)
        size = sum(_size(p) for p in files)
        biggest = max(files, key=_size)
        row = {"demo_id": demo_id, "name": biggest.name, "bytes": size,
               "source": (meta or {}).get("source") or _source_of(biggest)}
        (releasable if rawfiles.can_release(meta) else kept).append(row)
    releasable.sort(key=lambda r: -r["bytes"])

    archives = []
    members = rawfiles.archive_members(log=lambda _line: None)  # lists archives not in index.json yet
    archive_dir = importer.ARCHIVE_DIR
    for a in sorted(archive_dir.glob("*.rar")) if archive_dir.exists() else []:
        ids = members.get(a.name, [])
        archives.append({"name": a.name, "bytes": _size(a), "members": len(ids),
                         "releasable": bool(ids) and all(rawfiles.can_release(metas.get(i)) for i in ids)})

    needs_demo = [_needs_demo_row(m) for i, m in sorted(metas.items())
                  if i not in raw and not store.parse_current(m)]

    return {
        "delete_raw": settings.load_storage().delete_raw,
        "releasable": _group(releasable), "releasable_demos": releasable, "kept": _group(kept),
        "archives": archives,
        "release_bytes": sum(r["bytes"] for r in releasable) + sum(a["bytes"] for a in archives if a["releasable"]),
        "parsed_bytes": _tree_bytes(store.PARSED_DIR),
        "needs_demo": needs_demo,
    }


def _needs_demo_row(m: dict) -> dict:
    origin = m.get("origin")
    if origin is None and (match_id := faceit.faceit_match_id(m.get("path", ""))):
        origin = {"kind": "faceit", "match_id": match_id}  # deleted before 8.2 wrote origins: the name says it
    return {"demo_id": m["demo_id"], "name": Path(m.get("path", m["demo_id"])).name, "source": m.get("source", "faceit"),
            "map": m.get("map_name", "").removeprefix("de_"), "parse_version": store.parse_version(m),
            "usable": store.can_analyze(m), "origin": origin, "raw_deleted_at": m.get("raw_deleted_at")}


def _group(rows: list[dict]) -> dict:
    return {"count": len(rows), "bytes": sum(r["bytes"] for r in rows)}


def _source_of(p: Path) -> str:
    return "pro" if p.is_relative_to(config.DEMOS_DIR / "pro") else "faceit"


def _size(p: Path) -> int:
    try:
        return p.stat().st_size
    except OSError:  # deleted meanwhile (an ingest finishing)
        return 0


def _tree_bytes(root: Path) -> int:
    return sum(_size(p) for p in root.rglob("*") if p.is_file()) if root.exists() else 0
