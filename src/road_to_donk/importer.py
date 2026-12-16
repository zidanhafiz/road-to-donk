"""Bawa demo baru ke demos/: ekstrak arsip HLTV (.rar) ke demos/pro/ dengan nama unik.

Demo FACEIT (.dem.zst) tidak perlu diubah: nama filenya sudah memuat match ID dan
`ingest` mendekompresinya sendiri. Arsip HLTV berisi satu .dem per map dengan nama
seperti `spirit-vs-furia-m3-mirage.dem`, yang bisa sama persis antar event. Karena
demo_id pro diambil dari nama file, nama event dari nama arsip ditambahkan di depan:
`pgl-masters-bucharest-2026_spirit-vs-furia-m3-mirage.dem`.

Ekstraksi memakai tar bawaan Windows (bsdtar/libarchive, bisa membaca RAR5); tar GNU
dari Git Bash tidak bisa membaca RAR.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

from road_to_donk.config import DEMOS_DIR
from road_to_donk.parse import demo_id_from_path

PRO_DIR = DEMOS_DIR / "pro"
ARCHIVE_DIR = PRO_DIR / "archives"  # extracted archives move here; deleted once every map is analyzed (rawfiles.py)

_MAP_SUFFIX = re.compile(r"^(?P<matchup>.+)-m\d+-[a-z0-9_]+$")


def pro_demo_name(archive_name: str, member_name: str) -> str:
    """Nama file tujuan untuk satu map di arsip HLTV: `<event>_<nama map asli>.dem`.

    Nama arsip HLTV: `<event>-<tim-a>-vs-<tim-b>-bo3-<hash>.rar`; nama map di dalamnya:
    `<tim-a>-vs-<tim-b>-m1-<map>.dem`. Bila pola tidak cocok, akhiran `-boN-<hash>`
    saja yang dibuang dan sisa nama arsip dipakai sebagai prefix.
    """
    stem = Path(archive_name).name.removesuffix(".rar")
    member = Path(member_name).name
    m = _MAP_SUFFIX.match(member.removesuffix(".dem"))
    event = None
    if m:
        hit = re.match(rf"^(?P<event>.+?)-{re.escape(m['matchup'])}-bo\d+-", stem)
        event = hit["event"] if hit else None
    if event is None:
        event = re.sub(r"-bo\d+-[^-]+$", "", stem)
    return f"{event}_{member}"


def _bsdtar() -> str:
    """tar yang bisa membaca RAR: tar Windows (System32) atau bsdtar."""
    win = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "tar.exe"
    if win.exists():
        return str(win)
    found = shutil.which("bsdtar")
    if found:
        return found
    raise RuntimeError("tidak menemukan tar yang bisa membaca RAR (tar.exe Windows atau bsdtar)")


def list_archive(archive: Path) -> list[str]:
    out = subprocess.run([_bsdtar(), "-tf", str(archive)], capture_output=True, text=True, check=True)
    return [line.strip() for line in out.stdout.splitlines() if line.strip().lower().endswith(".dem")]


def extract_archive(archive: Path, dest: Path = PRO_DIR, log=print) -> list[Path]:
    """Extract every .dem in the archive to dest under a unique name. A map is skipped when its file
    exists, or when its demo is already analyzed (its file may be deleted, see rawfiles.py).

    Extracted into a temporary folder and then renamed, so a half-written file is never seen as a
    demo. Returns the paths of the demos created. The member list is kept in
    demos/pro/archives/index.json (rawfiles.remember_archive).
    """
    from road_to_donk import rawfiles

    members = list_archive(archive)
    if not members:
        raise ValueError(f"{archive.name}: tidak ada file .dem di dalamnya")
    rawfiles.remember_archive(archive.name, members)
    dest.mkdir(parents=True, exist_ok=True)
    targets = {m: dest / pro_demo_name(archive.name, m) for m in members}
    todo = []
    for m, t in targets.items():
        if t.exists():
            log(f"  {t.name}: sudah ada, dilewati")
        elif rawfiles.already_analyzed(demo_id_from_path(t)):
            log(f"  {t.name}: sudah dianalisis, dilewati")
        else:
            todo.append(m)
    created: list[Path] = []
    if todo:
        tmp = dest / f".extract-{archive.stem[:40]}"
        tmp.mkdir(exist_ok=True)
        try:
            subprocess.run([_bsdtar(), "-xf", str(archive), "-C", str(tmp), *todo], check=True)
            for m in todo:
                (tmp / m).replace(targets[m])
                created.append(targets[m])
                log(f"  {targets[m].name}")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    return created


def import_new(inbox: Path = DEMOS_DIR, log=print) -> list[Path]:
    """Ekstrak setiap .rar di inbox (tidak rekursif), lalu pindahkan arsipnya ke demos/pro/archives/.

    Demo FACEIT di inbox dibiarkan di tempatnya; `ingest` menemukannya lewat discover().
    """
    created: list[Path] = []
    for archive in sorted(inbox.glob("*.rar")):
        log(f"{archive.name}:")
        created += extract_archive(archive, log=log)
        ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)
        archive.replace(ARCHIVE_DIR / archive.name)
    return created
