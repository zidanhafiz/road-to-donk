"""AI coach: ringkasan match (hasil kode) -> review oleh Claude.

Langkah 1 (file ini sekarang): `coach_input()` membentuk JSON yang akan dikirim ke model.
Isinya hanya angka dari `match_report.match_summary()` plus definisi metrik dan tag, supaya
model tidak perlu menebak arti kolom. Nama pemain lain (pembunuh) tidak dikirim: tidak perlu
untuk coaching dan bukan data milik Zidan.
"""

from __future__ import annotations

import json

from road_to_donk.config import DEATH_TAG_WEIGHTS
from road_to_donk.match_report import TAG_LABEL, match_summary

# Naikkan bila bentuk/isi input berubah, supaya review lama bisa dibedakan.
COACH_INPUT_VERSION = 1

METRICS = {
    "engaged": "jumlah engagement di mana pemain menembak ke musuh itu atau memberi damage",
    "xh_med_deg": "median crosshair error (derajat) saat musuh pertama terlihat, hanya musuh yang muncul "
                  "dekat crosshair (appear crosshair); makin kecil makin baik",
    "ttd_med_ms": "median time-to-damage (ms): dari musuh pertama terlihat sampai damage pertama; makin kecil "
                  "makin baik. Perkiraan dari sudut pandang server, bukan reaction time",
    "tts_med_ms": "median time-to-first-shot (ms): dari musuh pertama terlihat sampai tembakan pertama",
    "pct_acc_speed": "% tembakan pertama yang dilepas di kecepatan akurat (counter-strafe berhasil); makin besar "
                     "makin baik",
    "pct_edge": "% musuh yang pertama terlihat di tepi layar (|dyaw| > 30 derajat), bukan di depan crosshair",
    "pct_duel_win": "% engagement yang dimenangkan",
}

TAG_DEFS = {
    "lost_first_sight": "pemain melihat pembunuh lebih dulu tapi tetap kalah duel",
    "moving_shot": "tembakan terakhir sebelum mati dilepas saat bergerak (di atas kecepatan akurat senjata)",
    "seen_from_edge": "pembunuh tidak pernah terlihat, atau pertama terlihat di tepi layar",
    "crossfire": ">= 2 musuh melihat pemain dalam 1 detik sebelum mati",
    "flashed": "pemain sedang terkena flash saat mati",
    "not_traded": "tidak ada rekan yang membunuh pembunuh dalam 5 detik, padahal masih ada rekan hidup",
}


def coach_input(demo_id: str, player: str = "jkowi") -> dict:
    s = match_summary(demo_id, player)
    deaths = [{k: v for k, v in d.items() if k != "killer"} for d in s["death_list"]]
    return {
        "version": COACH_INPUT_VERSION,
        "match": {
            "demo_id": s["demo_id"], "map": s["map"], "source": s["source"],
            "match_no": s["match_no"], "score": f"{s['rounds_won']}-{s['rounds_lost']}",
            "kills": s["kills"], "deaths": s["deaths"],
        },
        "definitions": {
            "metrics": METRICS,
            "mechanics_rows": "baris 'Match ini' = match ini; 'Kamu, semua match lain' = gabungan semua "
                              "engagement pemain di match lain (bukan rata-rata per match); 'donk FACEIT' = donk di semua demo FACEIT-nya; baris terakhir = donk "
                              "di map yang sama",
            "death_tags": {t: {"meaning": TAG_DEFS[t], "label": TAG_LABEL[t], "weight": w}
                           for t, w in DEATH_TAG_WEIGHTS.items()},
            "death_tag_columns": "match_ini = jumlah kematian bertag / total kematian oleh musuh; pct_* = persen",
            "priority": "jumlah bobot tag; makin tinggi makin layak ditonton ulang",
            "time": "menit:detik sejak freeze time selesai",
            "goto_tick": "tick 5 detik sebelum mati, untuk perintah console demo_gototick",
        },
        "mechanics": s["mechanics"],
        "death_tags": s["death_tags"],
        "deaths": deaths,
    }


def coach_input_json(demo_id: str, player: str = "jkowi") -> str:
    # allow_nan=False: NaN bukan JSON yang valid dan tidak boleh sampai ke model
    return json.dumps(coach_input(demo_id, player), ensure_ascii=False, indent=1, allow_nan=False)
