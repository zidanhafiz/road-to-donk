"""Delete a demo's raw files once it is analyzed (Phase 8 8.2, docs/plans/daily-app-plan.md 4.2).

After ingest only the parse tables, the analysis and meta.json under data/parsed/<demo_id>/ are read;
the raw files (170-450 MB per match) are not. So once a demo is fully analyzed they are deleted:

WHEN (can_release)
  meta.json says the parse and the analysis are current (store.parse_current, store.is_current),
  every target player is in players_done, and snapshots.parquet exists. A failed, timed-out or
  stopped ingest leaves at least one of these unmet, so nothing is deleted.
WHAT (raw_files)
  every file under config.DEMOS_DIR with that demo_id: .dem, .dem.zst, and leftovers .dem.part
  (decompress) and .dem.zst.part (upload). Found by scanning demos/, never by following meta["path"].
  A .rar in demos/pro/archives/ goes once every member map's demo passes can_release
  (archive_members, kept in demos/pro/archives/index.json).
HOW
  Permanently (the Recycle Bin frees no disk). meta.json first gets `origin` (where the demo can be
  had again) and `raw_bytes`; `raw_deleted_at` is written once the files are gone. A file that cannot
  be deleted (e.g. open in CS2) is logged and kept; the next release tries again.
SETTING
  settings.load_storage().delete_raw (default on). The CLI `ingest` releases after each demo unless
  --keep-raw; the Storage section of the Ingest page releases on demand (release(demo_ids)).
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from road_to_donk import config, faceit, importer, snapshots, store
from road_to_donk.parse import demo_id_from_path

RAW_SUFFIXES = (".dem", ".dem.zst")
PART_SUFFIX = ".part"
INDEX_FILE = "index.json"  # in importer.ARCHIVE_DIR: archive name -> its member demo file names


# --- which files --------------------------------------------------------------------------

def raw_demo_id(p: Path) -> str | None:
    """The demo_id of a raw file (a leftover .part included), None for any other file."""
    name = p.name.removesuffix(PART_SUFFIX)
    if not name.lower().endswith(RAW_SUFFIXES) or name.startswith("."):
        return None
    return demo_id_from_path(p.with_name(name))


def raw_index() -> dict[str, list[Path]]:
    """Every raw file under demos/, by demo_id, in one scan. Folders starting with "." (the importer's
    half-extracted maps) are left out."""
    out: dict[str, list[Path]] = {}
    root = config.DEMOS_DIR
    if not root.exists():
        return out
    for p in sorted(root.rglob("*")):
        if not p.is_file() or any(part.startswith(".") for part in p.relative_to(root).parts[:-1]):
            continue
        if (demo_id := raw_demo_id(p)) is not None:
            out.setdefault(demo_id, []).append(p)
    return out


def raw_files(demo_id: str) -> list[Path]:
    return raw_index().get(demo_id, [])


# --- when -----------------------------------------------------------------------------------

def can_release(meta: dict | None) -> bool:
    """Fully analyzed from a current parse (module docstring): its raw files are no longer needed."""
    if not (store.parse_current(meta) and store.is_current(meta)):
        return False
    if set(meta.get("targets", [])) - set(meta.get("players_done", [])):
        return False
    return (store.demo_dir(meta["demo_id"]) / snapshots.FILE).exists()


def already_analyzed(demo_id: str) -> bool:
    """An upload of this demo would change nothing: it is rejected and its file never saved."""
    return can_release(store.read_meta(demo_id))


# --- archives -------------------------------------------------------------------------------

def _index_path() -> Path:
    return importer.ARCHIVE_DIR / INDEX_FILE


def _read_index() -> dict[str, list[str]]:
    try:
        data = json.loads(_index_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _write_index(index: dict[str, list[str]]) -> None:
    f = _index_path()
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(index, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(f)


def remember_archive(archive_name: str, members: list[str]) -> None:
    """Record an archive's member maps as their demo file names (importer.pro_demo_name)."""
    index = _read_index()
    index[archive_name] = [importer.pro_demo_name(archive_name, m) for m in members]
    _write_index(index)


def archive_members(log=print) -> dict[str, list[str]]:
    """Every .rar in demos/pro/archives/ -> the demo_ids of its maps. Archives missing from index.json
    are listed once (importer.list_archive) and added to it; entries of deleted archives are kept, so
    `origin` can still be found for a map extracted from one."""
    index = _read_index()
    changed = False
    archives = sorted(importer.ARCHIVE_DIR.glob("*.rar")) if importer.ARCHIVE_DIR.exists() else []
    for a in archives:
        if a.name not in index:
            try:
                members = importer.list_archive(a)
            except Exception as e:  # unreadable archive: never deleted, retried next time
                log(f"{a.name}: cannot list ({type(e).__name__}: {e})")
                continue
            index[a.name] = [importer.pro_demo_name(a.name, m) for m in members]
            changed = True
    if changed:
        _write_index(index)
    return {a.name: [demo_id_from_path(Path(n)) for n in index[a.name]] for a in archives if a.name in index}


def origin_of(demo_id: str, path: str | Path | None) -> dict:
    """Where the demo can be had again once its raw files are gone."""
    if path and (match_id := faceit.faceit_match_id(path)):
        return {"kind": "faceit", "match_id": match_id}
    for archive, names in _read_index().items():
        if any(demo_id_from_path(Path(n)) == demo_id for n in names):
            return {"kind": "hltv_archive", "archive": archive}
    return {"kind": "file", "name": Path(path).name if path else demo_id}


# --- release --------------------------------------------------------------------------------

def _delete(files: list[Path], log) -> tuple[list[Path], int]:
    """Unlink each file inside demos/ (permanently); returns what was deleted and its size."""
    root = config.DEMOS_DIR.resolve()
    gone, size = [], 0
    for f in files:
        if not f.resolve().is_relative_to(root):  # never outside demos/
            log(f"{f}: not under {root}, kept")
            continue
        try:
            n = f.stat().st_size
            f.unlink()
        except FileNotFoundError:
            continue
        except OSError as e:  # e.g. the .dem is open in CS2: kept, released next time
            log(f"{f.name}: not deleted ({type(e).__name__}: {e})")
            continue
        gone.append(f)
        size += n
    return gone, size


def _release_demo(demo_id: str, files: list[Path], log) -> dict | None:
    meta = store.read_meta(demo_id)
    if not files or not can_release(meta):
        return None
    # raw_bytes: the size before the first release (a later retry of a kept file does not add it twice)
    meta = {**meta, "origin": meta.get("origin") or origin_of(demo_id, meta.get("path")),
            "raw_bytes": meta.get("raw_bytes") or sum(f.stat().st_size for f in files if f.exists())}
    store.write_meta(demo_id, meta)  # origin first: never a deleted demo without it
    gone, size = _delete(files, log)
    if len(gone) == len(files):
        meta["raw_deleted_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        store.write_meta(demo_id, meta)
    if not gone:
        return None
    # not "<demo_id>: ...": jobs.py takes the last such line as the ingest job's result
    log(f"raw files of {demo_id} deleted ({size / 1024**2:.0f} MB): {', '.join(f.name for f in gone)}")
    return {"demo_id": demo_id, "archive": None, "files": [f.name for f in gone], "bytes": size}


def _release_archives(members: dict[str, list[str]], log) -> list[dict]:
    out = []
    released = {}
    for archive, demo_ids in members.items():
        if not demo_ids:
            continue
        for d in demo_ids:
            if d not in released:
                released[d] = can_release(store.read_meta(d))
        if not all(released[d] for d in demo_ids):
            continue
        gone, size = _delete([importer.ARCHIVE_DIR / archive], log)
        if gone:
            log(f"{archive}: archive deleted ({size / 1024**2:.0f} MB), every map analyzed")
            out.append({"demo_id": None, "archive": archive, "files": [archive], "bytes": size})
    return out


def release(demo_ids: list[str] | None = None, log=print) -> list[dict]:
    """Delete the raw files of these analyzed demos (None: every demo that passes can_release), then
    each archive whose maps all pass it: with demo_ids, only archives holding one of them (an ingest
    never deletes older archives on the side). Ignores the delete_raw setting: callers check it.

    Returns one entry per demo or archive whose files were deleted:
    {"demo_id": str | None, "archive": str | None, "files": [names], "bytes": int}.
    """
    members = archive_members(log=log)  # first: fills index.json, which origin_of reads
    index = raw_index()
    ids = list(index) if demo_ids is None else demo_ids
    out = [r for d in ids if (r := _release_demo(d, index.get(d, []), log))]
    if demo_ids is not None:
        members = {a: ids_ for a, ids_ in members.items() if set(ids_) & set(demo_ids)}
    return out + _release_archives(members, log)


def after_ingest(demo_id: str, keep_raw: bool = False, log=print) -> list[dict]:
    """The CLI `ingest` hook (also the API's ingest jobs, which run it): release this demo and any
    archive it completes, when storage.delete_raw is on. Never raises: a failure only keeps files."""
    from road_to_donk import settings

    if keep_raw or not settings.load_storage().delete_raw:
        return []
    try:
        return release([demo_id], log=log)
    except Exception as e:  # the ingest itself succeeded; the files stay until the next release
        log(f"raw files of {demo_id} kept: {type(e).__name__}: {e}")
        return []
