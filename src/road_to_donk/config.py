"""Konfigurasi: path, pemain target, dan konstanta definisi (FOV, gap, ambang).

Mengubah konstanta di sini mengubah definisi data. Catat di log keputusan
`claude/roadmap.md` dan naikkan PIPELINE_VERSION supaya demo lama di-ingest ulang.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

# Naikkan setiap kali definisi parse/engagement/metrik berubah.
# Demo dengan versi lebih lama di data/ diproses ulang oleh `ingest`.
PIPELINE_VERSION = 3

DEMOS_DIR = Path("demos")
DATA_DIR = Path("data")
PARSED_DIR = DATA_DIR / "parsed"
OUTPUT_DIR = Path("output")


@dataclass(frozen=True)
class Player:
    key: str  # nama kanonik di semua tabel
    steamid: int  # identitas utama; nama in-game berbeda antar server
    label: str  # label di grafik/report


# Pemain dikenali lewat steamid, bukan nama: donk bernama "donk666" di FACEIT
# dan "donk" di demo turnamen.
PLAYERS: dict[str, Player] = {
    "jkowi": Player("jkowi", 76561199446025596, "jkowi (saya)"),
    "donk": Player("donk", 76561198386265483, "donk"),
}

# Sumber demo. FACEIT dan turnamen tidak dicampur di perbandingan utama karena
# server, tekanan, dan lawannya berbeda.
SOURCES = ("faceit", "pro")

# --- Visibility ---
# FOV CS2 90 pada 4:3 -> horizontal +-45 deg, vertikal +-36.87 deg (tan = 0.75).
# Di 16:9 horizontal melebar ke +-53.13 deg (Hor+). 4:3 dipakai untuk semua pemain
# (lebih konservatif; aspek asli pemain tidak ada di demo).
HFOV_HALF_DEG = 45.0
VFOV_HALF_DEG = math.degrees(math.atan(0.75))
SMOKE_RADIUS = 144.0  # kira-kira jari-jari volume smoke CS2, Hammer units
SMOKE_Z_OFFSET = 64.0  # pusat bola di atas titik ledak
VIEW_Z_FALLBACK = 64.0  # view offset berdiri; dipakai bila view_z < 20 (frame transisi)
CHEST_FRAC = 0.65  # titik dada = kaki + 0.65 * view offset

# --- Engagement ---
GAP_SECONDS = 1.0  # jeda kontak > ini memutus engagement
APPEAR_EDGE_DEG = 30.0  # |d_yaw| saat first-seen > ini -> appear_type "edge"

# --- Metrik ---
ACCURATE_SPEED_FRAC = 0.34  # "akurat" ~ kecepatan <= 34% kecepatan maks senjata (aproksimasi)

UTILITY_WEAPONS = (
    "hegrenade", "inferno", "molotov", "incgrenade", "flashbang", "smokegrenade", "decoy", "world",
)
NON_GUN = "knife|bayonet|grenade|flashbang|smoke|molotov|incgrenade|decoy|c4|taser|healthshot"
# Kecepatan maksimum (u/s) senjata umum CS2.
MAX_SPEED = {
    "ak47": 215, "m4a1": 225, "m4a1_silencer": 225, "galilar": 215, "famas": 220, "aug": 220,
    "sg556": 210, "awp": 200, "ssg08": 230, "deagle": 230, "glock": 240, "hkp2000": 240,
    "usp_silencer": 240, "p250": 240, "fiveseven": 240, "tec9": 240, "cz75a": 240,
    "elite": 240, "revolver": 220, "mp9": 240, "mac10": 240, "mp7": 220, "mp5sd": 235,
    "ump45": 230, "p90": 230, "bizon": 240, "nova": 220, "xm1014": 215, "mag7": 225,
    "sawedoff": 210, "m249": 195, "negev": 150, "g3sg1": 215, "scar20": 215,
}


def player_by_steamid(steamid: int) -> Player | None:
    return next((p for p in PLAYERS.values() if p.steamid == steamid), None)
