"""FACEIT Data API (opsional): tanggal & skor match, snapshot Elo, match yang demonya belum diunduh.

Butuh `FACEIT_API_KEY` (server-side key dari developers.faceit.com) di environment atau `.env`.
Tanpa key, semua fitur lain tetap jalan; urutan match memakai perkiraan dari file demo.

Catatan: Data API tidak menyediakan Elo per match. Elo dicatat sebagai snapshot setiap
`sync`, jadi grafik Elo terbentuk ke depan, bukan ke belakang.

Cache di data/faceit/:
  matches.json   {faceit_match_id: {started_at, finished_at, score, won, ...}}
  elo.json       [{at, elo, level}]
  history.json   match terbaru pemain dari FACEIT (untuk cek demo yang belum diunduh)
"""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from road_to_donk.config import DATA_DIR

API = "https://open.faceit.com/data/v4"
CACHE = DATA_DIR / "faceit"
NICKNAME = "jkowi"
_MATCH_ID = re.compile(r"^(\d+-[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})")


def faceit_match_id(demo_path: str | Path) -> str | None:
    """`1-<uuid>-1-1.dem(.zst)` -> `1-<uuid>` (ID match FACEIT)."""
    m = _MATCH_ID.match(Path(demo_path).name)
    return m.group(1) if m else None


def api_key(env_file: Path = Path(".env")) -> str | None:
    if os.environ.get("FACEIT_API_KEY"):
        return os.environ["FACEIT_API_KEY"].strip()
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            k, _, v = line.partition("=")
            if k.strip() == "FACEIT_API_KEY" and v.strip():
                return v.strip().strip('"').strip("'")
    return None


def _get(path: str, key: str) -> dict:
    req = urllib.request.Request(
        API + path, headers={"Authorization": f"Bearer {key}", "Accept": "application/json",
                             "User-Agent": "road-to-donk"}
    )
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode("utf-8"))


def _read(name: str, default):
    f = CACHE / name
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else default


def _write(name: str, obj) -> None:
    CACHE.mkdir(parents=True, exist_ok=True)
    (CACHE / name).write_text(json.dumps(obj, indent=1, ensure_ascii=False), encoding="utf-8")


def _iso(ts: int | None) -> str | None:
    return datetime.fromtimestamp(ts, timezone.utc).isoformat(timespec="seconds") if ts else None


def match_summary(raw: dict, nickname: str) -> dict:
    """Ringkas respons /matches/{id}: waktu, skor dari sisi pemain, menang/kalah."""
    teams = raw.get("teams", {})
    my_faction = next(
        (f for f, t in teams.items()
         if any(p.get("nickname", "").lower() == nickname.lower() for p in t.get("roster", []))),
        None,
    )
    res = raw.get("results", {}) or {}
    score = res.get("score", {}) or {}
    other = next((f for f in teams if f != my_faction), None)
    return {
        "started_at": _iso(raw.get("started_at")),
        "finished_at": _iso(raw.get("finished_at")),
        "map": ((raw.get("voting") or {}).get("map") or {}).get("pick", [None])[0],
        "my_score": score.get(my_faction) if my_faction else None,
        "their_score": score.get(other) if other else None,
        "won": (res.get("winner") == my_faction) if my_faction and res.get("winner") else None,
        "faceit_url": raw.get("faceit_url", "").replace("{lang}", "en"),
    }


def matches() -> dict:
    return _read("matches.json", {})


def elo_history() -> list[dict]:
    return _read("elo.json", [])


def history() -> list[dict]:
    return _read("history.json", [])


def sync(demo_paths: list[str], nickname: str = NICKNAME, key: str | None = None) -> str:
    """Ambil snapshot Elo, riwayat match terbaru, dan detail match untuk demo yang ada."""
    key = key or api_key()
    if not key:
        return "FACEIT_API_KEY belum ada di .env; sync dilewati"
    try:
        player = _get("/players?" + urllib.parse.urlencode({"nickname": nickname, "game": "cs2"}), key)
        cs2 = player.get("games", {}).get("cs2", {})
        elo = elo_history()
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        if not elo or elo[-1].get("elo") != cs2.get("faceit_elo"):
            elo.append({"at": now, "elo": cs2.get("faceit_elo"), "level": cs2.get("skill_level")})
            _write("elo.json", elo)

        hist = _get(f"/players/{player['player_id']}/history?game=cs2&limit=30", key).get("items", [])
        _write("history.json", [
            {"match_id": h["match_id"], "started_at": _iso(h.get("started_at")),
             "finished_at": _iso(h.get("finished_at")), "faceit_url": h.get("faceit_url", "").replace("{lang}", "en")}
            for h in hist
        ])

        cache = matches()
        new = 0
        for p in demo_paths:
            mid = faceit_match_id(p)
            if mid and mid not in cache:
                cache[mid] = match_summary(_get(f"/matches/{mid}", key), nickname)
                new += 1
        _write("matches.json", cache)
    except urllib.error.HTTPError as e:
        return f"FACEIT API error {e.code}: {e.reason}"
    except urllib.error.URLError as e:
        return f"FACEIT API tidak bisa dihubungi: {e.reason}"
    return f"Elo {cs2.get('faceit_elo')} (level {cs2.get('skill_level')}); {new} match baru; {len(hist)} match di riwayat"
