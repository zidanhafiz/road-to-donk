"""Configuration: paths, target players, and definition constants (FOV, gap, thresholds).

Changing a constant here changes the data definitions. Record the change in the decision
log in `docs/roadmap.md` and bump ANALYSIS_VERSION (or PARSE_VERSION, see below) so older
demos are processed again.
"""

from __future__ import annotations

import math
import os
from dataclasses import dataclass
from pathlib import Path

# Two versions, by what remaking the data needs (Phase 8, docs/plans/daily-app-plan.md 4.1).
# Both were one PIPELINE_VERSION up to 7; meta.json files written then still say `pipeline_version`
# and are read as both (store.read_meta).
#
# PARSE_VERSION: what parse_demo writes (store.DEMO_TABLES + meta.json). Remaking it needs the .dem,
# which is deleted after ingest, so a parse change must be ADDITIVE: new columns or tables only, never
# a removed column or a changed meaning. Analysis code and readers treat a missing column or table
# as unknown, not as an error (a demo whose .dem is gone keeps its older parse tables).
# History: 5 economy and bomb tables; 6 carried grenades in ticks (ghost context); 7 = the split.
PARSE_VERSION = 7
# The oldest parse tables the analysis code still reads. Raise it only with a non-additive parse
# change (a decision of its own, see the plan): demos below it can only be refreshed from their .dem.
MIN_PARSE_VERSION = 7
# ANALYSIS_VERSION: per player pairs, seen_by, engagements, metrics, deaths (pipeline.analyze),
# remade from the parse tables alone. Bump on every engagement/metric/death definition change;
# `analyze` then redoes every demo, with or without its .dem.
# History: 7 duel facts (peek_type, saw_first, prefire), enemy speed in pairs.
ANALYSIS_VERSION = 7


def _project_root() -> Path:
    """The clone's root (holds pyproject.toml) for the usual editable install; else the working directory.

    Paths below are absolute, so `road-to-donk dashboard` and the CLI find data/ wherever they start.
    """
    root = Path(__file__).resolve().parents[2]  # src/road_to_donk/config.py -> repo root
    return root if (root / "pyproject.toml").exists() else Path.cwd()


ROOT = _project_root()
DEMOS_DIR = ROOT / "demos"
DATA_DIR = ROOT / "data"
PARSED_DIR = DATA_DIR / "parsed"
OUTPUT_DIR = ROOT / "output"
ENV_FILE = ROOT / ".env"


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


WEAPON_CLASS = {
    **dict.fromkeys(["ak47", "m4a1", "m4a1_silencer", "galilar", "famas", "aug", "sg556"], "rifle"),
    **dict.fromkeys(["awp", "ssg08", "g3sg1", "scar20"], "sniper"),
    **dict.fromkeys(["glock", "hkp2000", "usp_silencer", "p250", "fiveseven", "tec9", "cz75a", "elite",
                     "deagle", "revolver"], "pistol"),
    **dict.fromkeys(["mp9", "mac10", "mp7", "mp5sd", "ump45", "p90", "bizon"], "smg"),
    **dict.fromkeys(["nova", "xm1014", "mag7", "sawedoff", "m249", "negev"], "heavy"),
}

# --- Death review (lihat deaths.py untuk definisi tiap tag) ---
LAST_SHOT_SECONDS = 2.0  # moving_shot: tembakan terakhir dalam rentang ini sebelum mati
TRADE_SECONDS = 5.0  # not_traded: rekan membunuh pembunuh dalam rentang ini setelah mati
CROSSFIRE_SECONDS = 1.0  # crossfire: jendela sebelum mati untuk menghitung musuh yang melihat
CROSSFIRE_MIN_VIEWERS = 2
REWIND_SECONDS = 5.0  # demo_gototick = tick mati - ini (tidak sebelum freeze end)
# Bobot prioritas: kesalahan yang paling bisa diperbaiki sendiri di atas.
DEATH_TAG_WEIGHTS = {
    "lost_first_sight": 3,
    "moving_shot": 3,
    "seen_from_edge": 2,
    "crossfire": 1,
    "flashed": 1,
    "not_traded": 1,
}

# --- Ghost donk (lihat ghost.py untuk definisi konteks dan jarak) ---
# Naikkan bila fitur konteks atau cara hitungnya berubah: cache context_<player>.parquet dibuat ulang.
GHOST_CONTEXT_VERSION = 3  # 2: + equipment tim dan status bom; 3: + granat yang dibawa
# Skala jarak: selisih sebesar skala = 1 satuan jarak.
GHOST_POS_SCALE = 300.0  # Hammer units, posisi pemain dan posisi musuh (3D)
GHOST_Z_WEIGHT = 2.0  # selisih tinggi dikali ini (lantai berbeda di Nuke)
GHOST_TIME_SCALE = 20.0  # detik jam ronde
GHOST_ALIVE_SCALE = 1.5  # jumlah pemain hidup (per tim)
GHOST_WEAPON_PENALTY = 1.0  # ditambahkan (dikuadratkan) bila kelas senjata berbeda
GHOST_PISTOL_PENALTY = 2.0  # menggantikan di atas bila salah satunya pistol (ronde pistol/eco vs ronde beli)
GHOST_EQUIP_SCALE = 1500.0  # $, rata-rata equipment tim sendiri saat freeze end
GHOST_UTIL_SCALE = 0.75  # granat: jarak Euclid vektor (HE, flash, smoke, molotov) yang dibawa; 1 granat beda = 1,33
GHOST_K = 3  # jumlah engagement donk yang ditampilkan per engagement
# Di atas jarak ini ghost diberi catatan "kurang mirip": ±persentil 85 jarak ke yang paling mirip
# (konteks v3: median 2,9, p85 3,7). Kalibrasi ulang bila suku jarak berubah.
GHOST_LOOSE_DISTANCE = 3.75

# --- AI coach (lihat coach.py) ---
# Sonnet 5.5: review lebih jujur soal bukti dan latihan lebih konkret daripada Haiku 5.5
# (perbandingan 15 Des 2026, ±$0,03 vs ±$0,003 per match). Haiku tetap bisa dipakai via --model.
COACH_MODEL = "claude-sonnet-5-5"
COACH_EFFORT = "medium"  # low | medium | high | xhigh | max
# Model yang mendukung server-side fallback bila model menolak (refusal). Haiku 5.5 tidak.
COACH_FALLBACK_MODELS = ("claude-sonnet-5-5", "claude-opus-5-5")
COACH_COST_HINT = {"claude-sonnet-5-5": "±$0,03", "claude-haiku-5-5": "±$0,003"}  # per match, untuk label tombol
COACH_KEY_ENV = "LLM_API_KEY"  # nama variabel API key Anthropic di .env
COACH_DIR = DATA_DIR / "coach"  # cache review JSON (berbayar, jangan dibuat ulang tanpa --force)
COACH_OUTPUT_DIR = OUTPUT_DIR / "coach"


def env_value(name: str, env_file: Path = ENV_FILE) -> str | None:
    """A variable from the environment, or from a `NAME=value` line in .env."""
    if os.environ.get(name, "").strip():
        return os.environ[name].strip()
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            k, _, v = line.partition("=")
            if k.strip() == name and v.strip():
                return v.strip().strip('"').strip("'")
    return None


def player_by_steamid(steamid: int) -> Player | None:
    return next((p for p in PLAYERS.values() if p.steamid == steamid), None)


# --- Phase 7 G4: duel facts ---
# See engagement.py for the definitions. Speeds are horizontal, in u/s.
# peek_type window: mean speed of player and enemy over [first_seen - window, first_seen].
# 0.5 s covers a swing plus counter-strafe (a peek ends slow, so the speed exactly at
# first_seen would miss it) without reaching back into an earlier rotation.
PEEK_WINDOW_SECONDS = 0.5
# Mean speed <= this = still (holding). CS2 reference: full accuracy <= 34% of max speed
# (73-77 u/s for rifles), crouch-walk ~34%, shift-walk 52% (112-125 u/s), run 215-250.
# 100 sits between accurate/crouch movement and a shift-walk peek, so micro-adjustments
# while holding stay "still" and any deliberate walk or run into the angle counts as moving.
HOLD_MAX_SPEED = 100.0
# prefire: a gun shot in [first_seen - PREFIRE_SECONDS, first_seen) aimed within
# PREFIRE_MAX_DEG of the (still hidden) enemy's chest. 0.5 s = the shot is part of the peek,
# not earlier spam. 5 deg ~ the width of a player model (~32 u) at ~370 u; at typical duel
# distances (500-1500 u) it accepts shots aimed within ~1-3 body widths of the chest.
PREFIRE_SECONDS = 0.5
PREFIRE_MAX_DEG = 5.0

# --- Phase 7 G0: labels ---
# Hand labels cannot be rebuilt from the demos, so they live outside data/ and are committed
# (no player nicknames in them). See labels.py.
LABELS_DIR = ROOT / "labels"
# A death tag whose labelled precision (correct / labelled) is below this is flagged for fixing.
TAG_PRECISION_MIN = 0.70

# --- Phase 7 G2: win probability ---
# See winprob.py for the state key, backoff, and edge-case rules.
# Bump when the state key, buckets, thresholds, or counting rules change: data/models/winprob.parquet
# is rebuilt on the next load.
WINPROB_VERSION = 1
WINPROB_PATH = DATA_DIR / "models" / "winprob.parquet"
WP_TEAM_SIZE = 5  # alive at freeze end for both teams (empty slots are bot-filled; coaches excluded)
# Buy class from the team's mean equipment value at freeze end ($, players with equipment > 0, so
# coaches with 0 are left out). Pistol round (~$800) and saves are eco; AK + helmet + pistol = $3,900,
# M4 + helmet + pistol = $4,100, so a team mean >= $3,500 is a full buy even with one weaker loadout.
WP_BUY_ECO_MAX = 1500.0  # mean < this -> eco
WP_BUY_FULL_MIN = 3500.0  # mean >= this -> full; in between -> force
# Time bucket edges (seconds). Before a plant: since freeze end (round timer 115 s): early / mid / late.
# After a plant: since the plant (bomb timer 40 s); >= 30 s means < 10 s left, too late to defuse without a kit.
WP_TIME_BUCKETS = {"pre_plant": (35.0, 80.0), "post_plant": (15.0, 30.0)}
WP_MIN_CELL = 30  # state points needed in a cell for plain backoff (WP_SMOOTHING = 0)
# Hierarchical smoothing: a cell is shrunk toward its parent level with this pseudo-count (0 = plain backoff).
WP_SMOOTHING = 15.0
# Non-terminal win probability is clipped to [WP_CLIP, 1 - WP_CLIP]: an open state is never shown as certain.
WP_CLIP = 0.01

# --- Phase 7 G1: snapshots ---
# State of every player at a fixed rate (see snapshots.py for the column definitions).
# Bump when a column or how it is computed changes: snapshots.parquet is rebuilt from ticks.
SNAPSHOT_VERSION = 2  # 2: RADAR_MEMORY_SECONDS 5 -> 10
SNAPSHOT_HZ = 2  # samples per second, from freeze end to round end
# An enemy stays "known" this long after the team's radar last spotted it: the radar's last-known
# marker plus teammates' callouts. 10 s (was 5): at 5 s no enemy was known in 92% of safe pro
# snapshots, so the feature hardly told situations apart (G5 spike).
RADAR_MEMORY_SECONDS = 10.0
MATE_NEAR_UNITS = 800.0  # Hammer units (3D): an alive teammate this close counts in mates_near
SNAPSHOT_KNOWN_SCALE = 1.0  # NN demo distance: difference in enemies_known / mates_near counted as 1 unit

# --- Phase 7 G9a: death summary ---
# See death_cost.py. Deaths are ordered by win probability lost (wp_lost), not by DEATH_TAG_WEIGHTS.
DEATH_SUMMARY_TOP = 3  # costliest deaths listed in the match summary
WP_DISPLAY_STEP = 5  # win probability is shown rounded to this many percentage points (plan G2)

# --- Phase 7 G3: moments ---
# Moments per round and their labels (see moments.py for every definition and the rule order).
# Bump when a moment, fact, reason or label rule changes: moments_<player>.parquet is rebuilt.
REVIEW_VERSION = 1
# Label thresholds on the player's team win probability (G2), as fractions.
MOMENT_GREAT_WP_ADDED = 0.20  # great: kill/plant adds >= this with clean execution
MOMENT_MISTAKE_WP_LOST = 0.10  # mistake: a death costs >= this with an avoidable cause
MOMENT_BLUNDER_WP_LOST = 0.25  # blunder: a death costs >= this with an avoidable cause
# slow_first_shot: first shot this long after first-seen, for an enemy that appeared near the crosshair
# (appear_type crosshair). ~donk's 90th percentile (crosshair appearances, ANALYSIS_VERSION 7 data).
MOMENT_SLOW_FIRST_SHOT_MS = 600.0
# saw_first / lost_first_sight count only with a lead of at least this many ticks: ~83% of duels start
# on the same tick and +-1 tick is mostly head-vs-chest sampling noise (G4 data).
SAW_FIRST_MIN_LEAD_TICKS = 2
# A grenade ammo drop is a throw only when the player's weapon_fire event of the same grenade type is
# at most this long before it (otherwise the grenade was dropped or given away).
GRENADE_THROW_MATCH_SECONDS = 0.5

# --- Phase 7 G5: references ---
# See references.py for the definitions. Spike values (Mirage), calibrated in output/g5_spike.md.
# Decision point: the last snapshot within DECISION_LOOKBACK_SECONDS before contact where the player
# moves slower than HOLD_MAX_SPEED; if none, the snapshot at contact - DECISION_FALLBACK_SECONDS.
DECISION_LOOKBACK_SECONDS = 4.0
DECISION_FALLBACK_SECONDS = 2.0
# The still snapshot must be at least this long before contact: a peek ends with a counter-strafe, so a
# slow sample in the last second is usually the stop at the end of the peek, not the decision (spike).
DECISION_MIN_LEAD_SECONDS = 1.0
# Candidate filter ("safe and not committed"): speed < HOLD_MAX_SPEED and no own contact this long before.
REF_NO_CONTACT_SECONDS = 1.5
CHOICE_HORIZON_SECONDS = 4.0  # the choice is read from what the player does in this window
OUTCOME_HORIZON_SECONDS = 10.0  # win probability change, survival, kills and damage over this window
REF_K = 60  # nearest candidates WITH contact kept per decision point (one per demo, round and player)
# The per-choice table compares only candidates that had a contact in the choice window, like the
# player's own cases (deaths). Only ~19% of safe pro moments have one, so the REF_K are taken from a
# larger pool: the REF_POOL_K nearest safe candidates within REF_MAX_DISTANCE (one per demo, round
# and player). The whole pool also feeds the avoidance line (share of similar moments without contact).
REF_POOL_K = 500
REF_MAX_DISTANCE = 2.5  # L1: candidates farther than this (weighted distance) are not similar
REF_L2_POS_FACTOR = 2.0  # L2: position scale times this (wider position radius), same max distance
REF_MIN_CASES = 15  # fewer similar cases with contact than this: "not enough similar cases", no suggestion
REF_MIN_PER_CHOICE = 5  # a choice needs this many cases to be suggested
REF_BOOTSTRAP = 2000  # bootstrap resamples for the mean win probability change
REF_CI = 0.90  # two-sided interval; "clearly better" = interval of the difference entirely above 0
REF_SAMPLE_STEP = 4  # ticks between samples when reading choices (16 Hz at 64 tick)
HOLD_RADIUS = 150.0  # horizontal units: moving less than this in the horizon is a hold
FALL_BACK_UNITS = 300.0  # horizontal units farther from the reference point = fall back
# A move (>= HOLD_RADIUS, no peek, no fall back) is "advance" when the horizontal distance to the
# reference point shrank by at least this much, else "rotate". The spike's single "reposition" bucket
# held ~30% of safe pro moments and was not actionable as a suggestion; toward vs not toward the
# fight is. Same size as HOLD_RADIUS: at least a hold radius worth of the move went toward the point.
ADVANCE_UNITS = 150.0
# "Moving at contact": mean speed over this window before the (spotted-flag) contact > HOLD_MAX_SPEED.
# PEEK_WINDOW_SECONDS (0.5) plus the typical lag of the flag behind ray-cast (median 0.22 s on the spike
# cases); with 0.5 s the window often held only the stop after the peek.
REF_MOVING_WINDOW_SECONDS = 0.75
REF_TRADE_UNITS = 600.0  # a teammate this close (3D) at contact makes a peek a team peek
REF_MATE_CONTACT_SECONDS = 1.0  # ... as does a teammate's own contact within this many seconds
REF_HINDSIGHT_UNITS = 1000.0  # hindsight line: enemies not on radar within this (3D) of the contact point
# Module (references_match.py). The reference player's demos (FACEIT and pro) and every demo of
# REF_SOURCES feed the candidates; his own deaths are never cases (he is the yardstick, not the
# student). Every other target player in PLAYERS gets cases. Read from here so 6.8 can add players.
REF_PLAYER = "donk"
REF_SOURCES = ("pro",)  # all ten players of these demos are references (plan G5: pros, not only donk)
# Bump when a definition above or the result shape changes: references_<player>.json (per match) and
# references_pool.parquet (per reference demo) are rebuilt.
REFERENCES_VERSION = 1
# Examples of the suggested choice that went well, for the replay ghost: 2-3 per plan G5; 3 when there
# are that many (donk first), so the replay has a choice without a long list.
REF_EXAMPLES = 3


# --- Phase 7 G6: pre-aim ---
# donk's view directions per map cell while not in contact (see preaim.py for every definition).
# A derived cache with its own version: bump when a constant below or a rule in preaim.py changes;
# data/models/preaim*.parquet and every preaim_<player>.parquet are rebuilt on the next load.
PREAIM_VERSION = 1
PREAIM_PATH = DATA_DIR / "models" / "preaim.parquet"  # per-demo yaw-bin counts (leave-own-demo-out)
PREAIM_CELLS_PATH = DATA_DIR / "models" / "preaim_cells.parquet"  # per-cell summary (API, figure)
PREAIM_PLAYER = "donk"  # whose eyes the map shows
PREAIM_SAMPLE_HZ = 8  # samples per second of donk's view (time-weighted: every sample = 1/8 s)
# No own contact (donk sees an enemy or an enemy sees donk, ray-cast + FOV) this long before a sample.
# Same as the G5 candidate filter (REF_NO_CONTACT_SECONDS): aiming at an enemy just seen is a duel, not a pre-aim.
PREAIM_NO_CONTACT_SECONDS = 1.5
# Square cell size (Hammer units). ~6 player widths: small enough that the angles from the cell's far
# sides to a common spot 1000+ u away differ by under ~10 deg (less than the angle window), large enough
# that most cells jkowi fights in hold PREAIM_MIN_SAMPLES of donk time (see output/preaim.md).
PREAIM_CELL_UNITS = 192.0
PREAIM_BIN_DEG = 5.0  # yaw histogram bin
# An "angle" is a window of +-PREAIM_MATCH_DEG around a direction (PREAIM_WINDOW_BINS bins). 15 deg is
# half the appear_type edge threshold (APPEAR_EDGE_DEG): an enemy inside it is near the crosshair.
PREAIM_MATCH_DEG = 15.0
PREAIM_MIN_SAMPLES = 40  # donk samples in a cell (5 s of his time) needed for donk_cover; else null
PREAIM_MIN_DEMOS = 2  # ... from at least this many demos (one long hold in one round is not a habit)
# Commonly held: donk looks within the angle window this share of his time in the cell. A uniform
# spread puts 30/360 = 8% in any window; 25% is three times that.
PREAIM_COMMON_FRAC = 0.25
# missed_common_angle: the crosshair at first sight (metrics xh_err_deg, to the enemy's head) was
# farther than this from the enemy: outside the angle window.
PREAIM_MISS_DEG = PREAIM_MATCH_DEG
PREAIM_TOP_ANGLES = 4  # common angles kept per cell (greedy, non-overlapping windows)
PREAIM_DRAW_MIN_SHARE = 0.10  # an angle below this share of the cell's time is not drawn or listed


# --- Phase 7 G8: optional AI ---
# See review_ai.py and settings.py. Paid Claude calls on top of the Game Review; off by default ($0).
# Modes are cumulative levels: match_summary allows the match summary, round_on_demand also allows
# "explain this round" (one call per click).
AI_MODES = ("off", "match_summary", "round_on_demand")
AI_DEFAULT_MODE = "off"
# Models the setting may pick. The default follows the AI coach (decision log: Sonnet 5.5 wrote the
# more honest reviews); Haiku 5.5 is the cheap option from the plan's estimate. Server-side fallback
# on a refusal only for COACH_FALLBACK_MODELS, as in coach.py.
AI_MODELS = ("claude-sonnet-5-5", "claude-haiku-5-5")
AI_DEFAULT_MODEL = COACH_MODEL
AI_EFFORT = COACH_EFFORT
AI_DIR = DATA_DIR / "ai_review"  # cached results (paid; never made again without force)
SETTINGS_PATH = DATA_DIR / "settings.json"  # local app settings (the `ai` section)
# Cost estimate shown before the confirmation: USD per million tokens (input, output, cache write
# 5 min, cache read), first-party API prices of 2026-11 (Haiku 5.5: prompts up to 100K tokens).
AI_PRICES = {
    "claude-sonnet-5-5": (2.00, 10.00, 2.50, 0.10),
    "claude-haiku-5-5": (0.10, 0.50, 0.125, 0.01),
}
# Input tokens ~ characters / this (no API call). Measured 17 Dec 2026 over the 8 saved AI results: 2.0-2.5
# characters per token (compact JSON, many digits); 2.1 errs on the high side of the cost.
AI_CHARS_PER_TOKEN = 2.1
# Output tokens assumed by the estimate, adaptive thinking included (before Phase 9 the AI coach at effort
# medium wrote ~1,500-2,700 output tokens and the match summary ~1,300-1,700).
AI_EST_OUTPUT_TOKENS = {"match": 1000, "round": 1200}  # Phase 9: the first merged review wrote 792 (0ac8e2e3)
AI_BATCH_DISCOUNT = 0.5  # Message Batches API: half price, results within 24 h (usually < 1 h)

# --- Phase 7 G9b/G10c: references in review ---
# Death summary (G9b): deaths with these G3 labels are "avoidable"; the match summary adds their win
# probability lost next to the total.
AVOIDABLE_LABELS = ("mistake", "blunder")
# Reference examples as a replay ghost (G10c): the example player's track is shifted so its decision
# tick lands on the case's decision tick, and shown from this long before it until this long after it
# (the outcome horizon plus a little, within the example's round).
REF_GHOST_PRE_SECONDS = 5.0
REF_GHOST_POST_SECONDS = 12.0
# After an ingest job (when no other ingest is queued) the references cache of the new target-player
# demos is built in a child process, so the first request is not slow. Longer than this: given up.
REF_PREBUILD_TIMEOUT_S = 15 * 60
# Links into the app from the Markdown report: its address (the `dashboard` default) and where a
# replay link to a decision point starts, this long before it (web/src/review/model.ts JUMP_BEFORE_S:
# every jump in the replay).
APP_URL = "http://127.0.0.1:8502"
JUMP_BEFORE_SECONDS = 3.0

# --- Phase 7 wiring ---
# Pre-aim line of a moment (review_text.preaim_items): the enemy came from an angle donk "rarely"
# watches from the player's cell when donk_cover is below this share of his time there (a uniform
# spread is 2 * PREAIM_MATCH_DEG / 360 = 8% per window). Between this and PREAIM_COMMON_FRAC the
# angle is neither common nor rare: no line.
PREAIM_RARE_FRAC = 0.10

# --- Phase 9: match stats (match_stats.py; definitions in docs/plans/review-tabs-plan.md, 4.2) ---
# A shot starts a new spray (first-bullet accuracy) when the player fired no gun for longer than this.
SPRAY_GAP_MS = 400.0
# A flash counts as flashing a player when it blinds them at least this long (shorter blinds barely
# change a duel).
FLASH_MIN_BLIND_S = 1.0
# Below this many attempts a won/attempts stat (clutches, opening duels, trade chances) is not coloured
# against donk in the UI: too few to compare.
STATS_MIN_N = 5
# donk FACEIT on this map colours the table only from this many rounds; below it, donk on all maps.
STATS_MIN_MAP_ROUNDS = 100
# The merged AI review (review_ai.py, kind "match") and "explain this round" are short on purpose: these are the
# longest each text may be, in characters. Checked by code like the number rule (a longer answer is a problem and
# is retried once), and stated in the prompt.
AI_MAX_CHARS = {
    "verdict": 280, "title": 60, "detail": 220, "how": 160, "look_for": 100, "hindsight": 160,
    "round_summary": 300, "note": 160, "takeaway": 160,
}
# Indonesian needs more letters than English for the same sentence: its limits are AI_MAX_CHARS times this
# (17 Dec 2026: the first Indonesian review went 1 character over a 100-character limit, which cost a retry).
AI_LANG_LENGTH = {"en": 1.0, "id": 1.15}
