"""AI coach: ringkasan match (hasil kode) -> review oleh Claude.

ALUR
  coach_input()  JSON yang dikirim ke model: angka dari `match_report.match_summary()` plus
                 definisi metrik dan tag, supaya model tidak menebak arti kolom. Nama pemain lain
                 (pembunuh) tidak dikirim: tidak perlu untuk coaching dan bukan data milik Zidan.
  review()       Panggil Claude (structured output `CoachReview`), lalu `check_review()`.
                 Bila ada masalah, satu kali ulang dengan daftar masalahnya. Hasil disimpan di
                 data/coach/<demo_id>.json dan dipakai lagi (tidak dibayar dua kali) kecuali force.

ATURAN ANGKA
  Semua angka di teks review harus muncul di JSON input (roadmap: LLM tidak boleh mengarang
  angka). Pengecualian: `Drill.how` (durasi/repetisi latihan). Momen tonton ulang harus menunjuk
  kematian yang ada, dengan round dan goto_tick yang sama persis.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone

from pydantic import BaseModel, Field

from road_to_donk.config import (
    COACH_DIR,
    COACH_EFFORT,
    COACH_FALLBACK_MODELS,
    COACH_KEY_ENV,
    COACH_MODEL,
    COACH_OUTPUT_DIR,
    DEATH_TAG_WEIGHTS,
    env_value,
)
from road_to_donk.match_report import TAG_LABEL, match_summary, summary_text

# Naikkan bila bentuk/isi input berubah, supaya review lama bisa dibedakan.
COACH_INPUT_VERSION = 3

METRICS = {
    "engaged": "jumlah engagement di mana pemain menembak ke musuh itu atau memberi damage",
    "xh_med_deg": "median crosshair error (derajat) saat musuh pertama terlihat: sudut total antara arah "
                  "pandang dan musuh (kiri-kanan dan atas-bawah, bukan hanya tinggi), hanya musuh yang muncul "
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
    "not_traded": "tidak ada rekan yang membunuh pembunuh dalam 5 detik, padahal masih ada rekan hidup. "
                  "Bergantung terutama pada posisi rekan, dan sekitar 70% di semua kelompok termasuk donk, "
                  "jadi lemah sebagai tanda kesalahan pemain",
}


def coach_input(demo_id: str, player: str = "jkowi") -> dict:
    s = summary_text(match_summary(demo_id, player))  # Indonesian shape, unchanged since COACH_INPUT_VERSION 3
    deaths = [{k: v for k, v in d.items() if k != "killer"} for d in s["death_list"]]
    return {
        "version": COACH_INPUT_VERSION,
        "match": {
            "demo_id": s["demo_id"], "map": s["map"], "source": s["source"],
            "match_no": s["match_no"],
            "result": ("menang" if s["rounds_won"] > s["rounds_lost"]
                       else "kalah" if s["rounds_won"] < s["rounds_lost"] else "seri"),
            "rounds_won": s["rounds_won"], "rounds_lost": s["rounds_lost"],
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


# --- Review oleh Claude ---

# Naikkan bila SYSTEM_PROMPT atau skema CoachReview berubah.
COACH_PROMPT_VERSION = 2
MAX_ATTEMPTS = 2

SYSTEM_PROMPT = """Kamu pelatih CS2 untuk jkowi, pemain FACEIT level rendah yang sedang mengejar level 10 dan \
membandingkan mekaniknya dengan donk (Team Spirit). Kamu menerima ringkasan satu match dalam JSON. Semua angka \
di JSON dihitung oleh kode dari demo; tugasmu menerjemahkannya jadi review yang bisa langsung dipraktikkan.

Aturan angka (paling penting):
- Setiap angka yang kamu tulis harus muncul persis di JSON input. Jangan menghitung angka baru: jangan menulis \
selisih, rasio, jumlah, atau persen hasil hitunganmu sendiri. Bandingkan dengan kata ("lebih lambat dari donk") \
sambil mengutip angka aslinya dari JSON.
- Tulis tick tanpa pemisah ribuan (83909, bukan 83.909). Desimal pakai titik seperti di JSON.
- Angka milidetik adalah perkiraan dari sudut pandang server, bukan reaction time. Jangan menyebutnya reaction time.
- Hanya kolom `how` di latihan yang boleh berisi angka baru (durasi atau jumlah repetisi latihan).

Cara menilai:
- Kesalahan = pola yang didukung data match ini: metrik baris 'Match ini' yang lebih buruk dari baris \
'Kamu, semua match lain' atau jauh dari donk, dan tag kematian yang lebih sering dari biasanya dan dari donk. \
Tag yang sama seringnya pada donk bukan prioritas.
- `not_traded` bukan kesalahan pemain (lihat definisinya): jangan jadikan salah satu dari 3 kesalahan.
- Tulis tepat 3 kesalahan, urut dari yang paling bisa diperbaiki sendiri dan paling berdampak. Untuk tiap \
kesalahan isi `evidence_metrics` (kolom metrik yang mendukung) dan `evidence_tags` (tag kematian yang mendukung). \
`death_ranks` hanya boleh berisi kematian yang punya minimal satu tag dari `evidence_tags`; bila kesalahan hanya \
dari metrik, `evidence_tags` dan `death_ranks` kosong.
- Jangan menyimpulkan penyebab kematian di luar tag dan catatan (`note`) kematian itu. Kematian tanpa tag \
artinya penyebabnya belum diketahui: boleh disarankan untuk ditonton, tapi jangan tebak penyebabnya.
- Momen tonton ulang: 3 sampai 5 kematian dari `deaths`. Salin `death_rank`, `round`, dan `goto_tick` persis. \
Pilih yang prioritasnya tinggi atau yang jadi contoh kesalahan di atas. Jelaskan apa yang harus diperhatikan \
saat menonton (crosshair, gerakan sebelum menembak, dari mana musuh datang), berdasarkan tag dan note kematian itu.
- Latihan minggu ini: 2 atau 3 latihan konkret yang bisa dilakukan sendiri (map workshop seperti aim/prefire/\
counter-strafe, deathmatch, atau review demo dengan satu fokus), masing-masing untuk satu kesalahan di atas. \
Deathmatch tidak punya rekan setim, jadi jangan latih hal tim di sana.
- Data hanya berisi yang ada di JSON. Jangan mengarang posisi, callout, atau utility yang tidak disebut.

Gaya: Bahasa Indonesia santai yang wajar dan benar tata bahasanya, sapa dengan "kamu", langsung ke poin. \
Istilah CS2 (crosshair, peek, trade, counter-strafe, prefire) boleh tetap bahasa Inggris. Tulis metrik dengan \
kata biasa, bukan nama kolom (mis. "akurasi tembakan pertama", bukan "pct_acc_speed"). `summary` paling banyak \
3 kalimat."""


class Mistake(BaseModel):
    title: str = Field(description="judul singkat kesalahan")
    explanation: str = Field(description="kenapa ini kesalahan, dengan angka yang dikutip dari input")
    evidence_metrics: list[str] = Field(description="nama kolom metrik pendukung, mis. pct_acc_speed")
    evidence_tags: list[str] = Field(description="tag kematian pendukung, mis. moving_shot")
    death_ranks: list[int] = Field(description="rank kematian contoh; masing-masing harus punya tag dari evidence_tags")


class Moment(BaseModel):
    death_rank: int
    round: int
    goto_tick: int
    what_to_watch: str = Field(description="apa yang harus diperhatikan saat menonton ulang")


class Drill(BaseModel):
    name: str
    how: str = Field(description="cara latihan, boleh berisi durasi/repetisi")
    for_mistake: str = Field(description="judul kesalahan yang dilatih")


class CoachReview(BaseModel):
    summary: str
    mistakes: list[Mistake]
    moments: list[Moment]
    drills: list[Drill]


_NUM = re.compile(r"\d+(?:[.,]\d+)?")


def _numbers(text: str) -> set[float]:
    return {float(n.replace(",", ".")) for n in _NUM.findall(text)}


def check_review(r: CoachReview, inp: dict) -> list[str]:
    """Masalah di review (kosong = lolos). Lihat ATURAN ANGKA di docstring modul."""
    problems = []
    deaths = {d["rank"]: d for d in inp["deaths"]}
    if len(r.mistakes) != 3:
        problems.append(f"harus tepat 3 kesalahan, ada {len(r.mistakes)}")
    if not 2 <= len(r.drills) <= 3:
        problems.append(f"harus 2-3 latihan, ada {len(r.drills)}")
    if deaths and not 1 <= len(r.moments) <= 5:
        problems.append(f"harus 1-5 momen tonton ulang, ada {len(r.moments)}")
    for m in r.mistakes:
        bad = [k for k in m.death_ranks if k not in deaths]
        if bad:
            problems.append(f"kesalahan '{m.title}' menunjuk rank kematian yang tidak ada: {bad}")
        if unknown := [t for t in m.evidence_tags if t not in TAG_DEFS]:
            problems.append(f"kesalahan '{m.title}': tag tidak dikenal {unknown}")
        if unknown := [c for c in m.evidence_metrics if c not in METRICS]:
            problems.append(f"kesalahan '{m.title}': metrik tidak dikenal {unknown}")
        if "not_traded" in m.evidence_tags:
            problems.append(f"kesalahan '{m.title}': not_traded tidak boleh jadi dasar kesalahan")
        if not m.evidence_tags and not m.evidence_metrics:
            problems.append(f"kesalahan '{m.title}' tanpa bukti (evidence_metrics dan evidence_tags kosong)")
        untagged = [k for k in m.death_ranks if k in deaths and not set(deaths[k]["tags"]) & set(m.evidence_tags)]
        if untagged:
            problems.append(f"kesalahan '{m.title}': kematian {untagged} tidak punya tag {m.evidence_tags}")
    for m in r.moments:
        d = deaths.get(m.death_rank)
        if d is None:
            problems.append(f"momen menunjuk rank kematian yang tidak ada: {m.death_rank}")
        elif (m.round, m.goto_tick) != (d["round"], d["goto_tick"]):
            problems.append(f"momen rank {m.death_rank}: round/goto_tick harus {d['round']}/{d['goto_tick']}, "
                            f"tertulis {m.round}/{m.goto_tick}")

    allowed = _numbers(json.dumps(inp, ensure_ascii=False))
    texts = [("summary", r.summary)]
    texts += [(f"kesalahan '{m.title}'", f"{m.title} {m.explanation}") for m in r.mistakes]
    texts += [(f"momen rank {m.death_rank}", m.what_to_watch) for m in r.moments]
    texts += [(f"latihan '{d.name}'", f"{d.name} {d.for_mistake}") for d in r.drills]
    for where, text in texts:
        bad = sorted(n for n in _numbers(text) if n not in allowed)
        if bad:
            problems.append(f"{where}: angka tidak ada di input: {', '.join(f'{n:g}' for n in bad)}")
    return problems


def _client():
    import anthropic

    key = env_value(COACH_KEY_ENV)
    if not key:
        raise RuntimeError(f"{COACH_KEY_ENV} belum ada di .env")
    return anthropic.Anthropic(api_key=key)


def _ask(client, inp_json: str, feedback: list[str], model: str, effort: str):
    content = f"Ringkasan match (JSON):\n{inp_json}"
    if feedback:
        content += ("\n\nReview sebelumnya ditolak karena:\n- " + "\n- ".join(feedback)
                    + "\nTulis ulang review dengan memperbaiki semua masalah di atas.")
    kw = dict(model=model, max_tokens=16000, system=SYSTEM_PROMPT, output_config={"effort": effort},
              messages=[{"role": "user", "content": content}], output_format=CoachReview)
    if model in COACH_FALLBACK_MODELS:
        # Bila model menolak (refusal), server mengulang request di model cadangan pilihan Anthropic.
        resp = client.beta.messages.parse(**kw, betas=["server-side-fallback-2026-07-01"], fallbacks="default")
    else:
        resp = client.messages.parse(**kw)
    if resp.stop_reason == "refusal":
        cat = resp.stop_details.category if resp.stop_details else None
        raise RuntimeError(f"model menolak (kategori {cat}, request {resp._request_id})")
    if resp.stop_reason == "max_tokens":
        raise RuntimeError(f"jawaban terpotong di max_tokens (request {resp._request_id})")
    if resp.parsed_output is None:
        raise RuntimeError(f"output tidak sesuai skema (request {resp._request_id})")
    return resp


def cache_path(demo_id: str, model: str = COACH_MODEL):
    return COACH_DIR / f"{demo_id}.{model}.json"


def load_cached(demo_id: str, model: str = COACH_MODEL) -> dict | None:
    """Review tersimpan untuk demo_id lengkap, atau None."""
    path = cache_path(demo_id, model)
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8")) | {"cached": True}


def is_stale(out: dict) -> bool:
    """Review dibuat dengan input atau prompt versi lama."""
    return out["input_version"] < COACH_INPUT_VERSION or out["prompt_version"] < COACH_PROMPT_VERSION


def has_key() -> bool:
    return bool(env_value(COACH_KEY_ENV))


def review(demo_id: str, player: str = "jkowi", *, force: bool = False,
           model: str = COACH_MODEL, effort: str = COACH_EFFORT) -> dict:
    """Review match oleh Claude. Dari cache bila sudah ada (kecuali force)."""
    inp = coach_input(demo_id, player)
    demo_id = inp["match"]["demo_id"]
    path = cache_path(demo_id, model)
    if not force and (cached := load_cached(demo_id, model)):
        return cached

    inp_json = json.dumps(inp, ensure_ascii=False, allow_nan=False)
    client = _client()
    attempts, feedback = [], []
    for _ in range(MAX_ATTEMPTS):
        resp = _ask(client, inp_json, feedback, model, effort)
        r = resp.parsed_output
        feedback = check_review(r, inp)
        attempts.append({"request_id": resp._request_id, "served_by": resp.model, "problems": feedback,
                         "input_tokens": resp.usage.input_tokens, "output_tokens": resp.usage.output_tokens})
        if not feedback:
            break

    out = {
        "demo_id": demo_id, "player": player, "model": model, "effort": effort,
        "input_version": COACH_INPUT_VERSION, "prompt_version": COACH_PROMPT_VERSION,
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "passed": not feedback, "attempts": attempts,
        "review": r.model_dump(), "input": inp,
    }
    # Review yang gagal cek tetap disimpan (sudah dibayar) tapi ditandai passed=false.
    COACH_DIR.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    return out | {"cached": False}


def render_md(out: dict) -> str:
    r, m = out["review"], out["input"]["match"]
    deaths = {d["rank"]: d for d in out["input"]["deaths"]}
    lines = [f"# Review AI coach: {m['demo_id']} ({m['map']}, {m['result']} {m['rounds_won']}-{m['rounds_lost']}, "
             f"K/D {m['kills']}/{m['deaths']})", ""]
    if not out["passed"]:
        lines += ["> **Peringatan:** review ini tidak lolos cek angka/rujukan. Masalah:", ">"]
        lines += [f"> - {p}" for p in out["attempts"][-1]["problems"]] + [""]
    lines += [r["summary"], "", "## 3 kesalahan terbesar", ""]
    for i, k in enumerate(r["mistakes"], 1):
        ref = ", ".join(f"#{n}" for n in k["death_ranks"])
        lines += [f"{i}. **{k['title']}**{f' (kematian {ref})' if ref else ''}. {k['explanation']}"]
    lines += ["", "## Tonton ulang", "", "| kematian | ronde | waktu | perintah | perhatikan |", "|---|---|---|---|---|"]
    for k in r["moments"]:
        t = deaths.get(k["death_rank"], {}).get("time", "?")
        lines += [f"| #{k['death_rank']} | {k['round']} | {t} | `demo_gototick {k['goto_tick']}` | "
                  f"{k['what_to_watch'].replace('|', '/')} |"]
    lines += ["", "## Latihan minggu ini", ""]
    for d in r["drills"]:
        lines += [f"- **{d['name']}** (untuk: {d['for_mistake']}). {d['how']}"]
    tok_in = sum(a["input_tokens"] for a in out["attempts"])
    tok_out = sum(a["output_tokens"] for a in out["attempts"])
    lines += ["", f"_{out['model']} (effort {out['effort']}), {len(out['attempts'])} percobaan, "
              f"{tok_in} token input / {tok_out} token output, {out['created_at']}. "
              "Angka di review dicek otomatis terhadap data match; angka ms adalah perkiraan sisi server._", ""]
    return "\n".join(lines)


def write_md(out: dict):
    COACH_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    # model default -> <demo_id>.md; model lain (perbandingan) -> <demo_id>.<model>.md
    suffix = "" if out["model"] == COACH_MODEL else f".{out['model']}"
    path = COACH_OUTPUT_DIR / f"{out['demo_id']}{suffix}.md"
    path.write_text(render_md(out), encoding="utf-8")
    return path
