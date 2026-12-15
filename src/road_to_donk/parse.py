"""Demo -> tabel mentah tingkat demo (semua pemain), tanpa analisis.

Hasil (lihat store.py untuk lokasi file):
  rounds   ronde dari awpy
  kills    semua kill
  damages  semua damage
  shots    semua tembakan
  smokes   smoke (untuk cek LOS)
  blinds   pemain terkena flash: tick, pelempar, korban, durasi (detik)
  ticks    SEMUA pemain, hanya tick live ronde (freeze_end..end), kolom round_num.
           util_he/util_flash/util_smoke/util_fire = granat yang sedang dibawa
  economy  per ronde x pemain: team_num dan nilai equipment saat freeze end (equip_freeze, $)
  bomb     bom selesai ditanam: tick, round_num, bombsite, steamid penanam, posisi
           (awpy 3.7 tidak memberi event defuse/meledak; ronde berakhir di end_tick)
  meta     map, tick rate, sumber (faceit/pro), slot spotted_mask per steamid, pemain target,
           build_num dan waktu file (perkiraan urutan match; demo tidak menyimpan tanggal)
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from dataclasses import dataclass, field
from pathlib import Path

import polars as pl
from awpy import Demo

from road_to_donk.config import PLAYERS

# Nama field mentah yang terbukti terisi (alias awpy seperti "pitch"/"spotted" kosong
# di ticks(), lihat scripts/archive/probe2.py dan probe3.py).
TICK_PROPS = {
    "X": "x",
    "Y": "y",
    "Z": "z",
    "velocity_x": "vx",
    "velocity_y": "vy",
    "velocity_z": "vz",
    "health": "health",
    "team_num": "team_num",
    "m_angEyeAngles": "eye_angles",
    "m_vecViewOffset.m_vecZ": "view_z",
    "m_pMovementServices.m_bDucked": "ducked",
    "m_bIsScoped": "scoped",
    "m_flFlashDuration": "flash_duration",
    "m_entitySpottedState.m_bSpotted": "spotted",
    "m_entitySpottedState.m_bSpottedByMask.0000": "spotted_mask",
    # Konstan sepanjang ronde; dipindah ke tabel economy dan dibuang dari ticks
    "m_unFreezetimeEndEquipmentValue": "equip_freeze",
    # Jumlah granat yang dibawa (array ammo). Slot dicek terhadap event lempar di demo FACEIT
    # dan pro (15 Des 2026): slot itu turun 1 saat granat jenis itu dilempar. Slot 17 = decoy (tidak dipakai).
    "m_pWeaponServices.m_iAmmo.0013": "util_he",
    "m_pWeaponServices.m_iAmmo.0014": "util_flash",
    "m_pWeaponServices.m_iAmmo.0015": "util_smoke",
    "m_pWeaponServices.m_iAmmo.0016": "util_fire",  # molotov / incendiary
}
UTIL_COLS = ("util_he", "util_flash", "util_smoke", "util_fire")

_NUM = r"(-?[\d.]+(?:e-?\d+)?)"
_QANGLE = rf"QAngle\({_NUM},\s*{_NUM},\s*{_NUM}\)"
_FACEIT_NAME = re.compile(r"^\d+-([0-9a-f]{8})-[0-9a-f-]+$")


def demo_id_from_path(path: Path) -> str:
    """ID stabil dari nama file: 8 hex pertama UUID match FACEIT, atau nama file (slug)."""
    stem = path.name.removesuffix(".zst").removesuffix(".dem")
    m = _FACEIT_NAME.match(stem)
    if m:
        return m.group(1)
    return re.sub(r"[^a-z0-9]+", "-", stem.lower()).strip("-")


def detect_source(header: dict) -> str:
    """Server FACEIT menamai dirinya "FACEIT.com ..."; selain itu dianggap demo turnamen."""
    return "faceit" if "faceit" in str(header.get("server_name", "")).lower() else "pro"


@dataclass
class ParsedDemo:
    demo_id: str
    path: str
    source: str
    map_name: str
    tick_rate: float
    server_name: str
    build_num: int
    file_time: str  # mtime file demo asli (ISO, UTC): perkiraan waktu unduh
    slots: dict[int, int]  # steamid -> bit di spotted_mask (= index controller - 1)
    roster: dict[int, str]  # steamid -> nama in-game (bot tidak termasuk)
    targets: list[str]  # key pemain di config.PLAYERS yang ada di demo ini
    tables: dict[str, pl.DataFrame] = field(default_factory=dict)

    def meta(self) -> dict:
        return {
            "demo_id": self.demo_id,
            "path": self.path,
            "source": self.source,
            "map_name": self.map_name,
            "tick_rate": self.tick_rate,
            "server_name": self.server_name,
            "build_num": self.build_num,
            "file_time": self.file_time,
            "slots": {str(k): v for k, v in self.slots.items()},
            "roster": {str(k): v for k, v in self.roster.items()},
            "targets": self.targets,
        }


def live_ticks(ticks: pl.DataFrame, rounds: pl.DataFrame) -> pl.DataFrame:
    """Simpan hanya tick antara freeze_end dan end tiap ronde, beri kolom round_num."""
    live = rounds.filter(~pl.col("is_knife_round")).select(
        "round_num", pl.col("freeze_end_tick").alias("_s"), pl.col("end_tick").alias("_e")
    )
    out = ticks.sort("tick").join_asof(live.sort("_s"), left_on="tick", right_on="_s", strategy="backward")
    return out.filter(pl.col("tick") <= pl.col("_e")).drop("_s", "_e")


def controller_slots(demo: Demo) -> dict[int, int]:
    """Bit spotted_mask tiap pemain = entity index CCSPlayerController - 1.

    Dicek terhadap tebakan empiris spike (modus bit di mask korban saat kill): cocok 60/60
    pemain di 6 demo spike. Bot (steamid 0) tidak dipetakan.
    """
    ents = demo.ticks(["m_steamID"], players_only=False)
    ctrl = (
        ents.filter((pl.col("class_name") == "CCSPlayerController") & (pl.col("m_steamID") > 0))
        .group_by("m_steamID")
        .agg(pl.col("entity_id").mode().first().alias("ent"), pl.col("entity_id").n_unique().alias("n"))
    )
    del ents
    multi = ctrl.filter(pl.col("n") > 1)
    if not multi.is_empty():
        print(f"  peringatan: {multi.height} pemain punya >1 controller; dipakai yang paling sering")
    return {int(s): int(e) - 1 for s, e in ctrl.select("m_steamID", "ent").iter_rows()}


def parse_demo(path: Path, source: str | None = None, file_time: str | None = None) -> ParsedDemo:
    demo = Demo(path)
    demo.load("rounds", "kills", "damages", "shots", "players", "smokes", "blinds", "bomb")
    header = demo.header

    roster = {
        int(s): n for s, n in demo.players.select("steamid", "name").iter_rows() if s and int(s) > 0
    }
    targets = [p.key for p in PLAYERS.values() if p.steamid in roster]

    raw = demo.ticks(list(TICK_PROPS))
    ticks = raw.rename(TICK_PROPS).with_columns(
        pl.col("eye_angles").str.extract(_QANGLE, 1).cast(pl.Float64).alias("pitch"),
        pl.col("eye_angles").str.extract(_QANGLE, 2).cast(pl.Float64).alias("yaw"),
        pl.col("spotted_mask").cast(pl.UInt64),
        pl.col("steamid").cast(pl.UInt64),
        *(pl.col(c).cast(pl.Int8) for c in UTIL_COLS),
    ).drop("eye_angles")
    ticks = live_ticks(ticks, demo.rounds)
    economy = (
        ticks.filter(pl.col("team_num").is_in([2, 3]) & (pl.col("steamid") > 0))
        .sort("tick").group_by("round_num", "steamid", maintain_order=True)
        .agg(pl.col("team_num").first(), pl.col("equip_freeze").first().cast(pl.Int32))
        .sort("round_num", "steamid")
    )
    ticks = ticks.drop("equip_freeze")
    bomb = live_ticks(
        demo.bomb.filter(pl.col("event") == "finish_plant")
        .select("tick", "bombsite", pl.col("steamid").cast(pl.UInt64), "x", "y", "z"),
        demo.rounds,
    )

    return ParsedDemo(
        demo_id=demo_id_from_path(path),
        path=str(path),
        source=source or detect_source(header),
        map_name=header.get("map_name", "?"),
        tick_rate=float(demo.tick_rate),
        server_name=str(header.get("server_name", "")),
        build_num=int(header.get("build_num") or 0),
        file_time=file_time or datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat(timespec="seconds"),
        slots=controller_slots(demo),
        roster=roster,
        targets=targets,
        tables={
            "rounds": demo.rounds,
            "kills": demo.kills,
            "damages": demo.damages,
            "shots": demo.shots,
            "smokes": demo.smokes,
            "blinds": demo.blinds,
            "economy": economy,
            "bomb": bomb,
            "ticks": ticks,
        },
    )
