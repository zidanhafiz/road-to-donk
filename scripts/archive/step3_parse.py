"""Langkah 3: parse semua demo di demos/ untuk target masing-masing, simpan parquet, cetak ringkasan."""
import time
from pathlib import Path
import polars as pl
from awpy import Demo
from road_to_donk.parse import parse_demo, save

TARGETS = ["jkowi", "donk666"]
rows = []
for path in sorted(Path("demos").glob("*.dem")):
    names = {n.lower() for n in Demo(path).players["name"].to_list() if n}
    target = next(t for t in TARGETS if t in names)
    t0 = time.time()
    p = parse_demo(path, target)
    out = save(p)
    sid = p.target_steamid
    me = p.ticks.filter(pl.col("steamid") == sid)
    # Validasi sudut: eye angles dari ticks vs pitch/yaw di event shots pada tick yang sama
    chk = p.shots.select("tick", pl.col("pitch").alias("sp"), pl.col("yaw").alias("sy")).join(
        me.select("tick", "pitch", "yaw"), on="tick")
    dyaw = ((chk["sy"] - chk["yaw"] + 180) % 360 - 180).abs()
    dpitch = (chk["sp"] - chk["pitch"]).abs()
    rows.append(dict(
        target=target, map=p.map_name.replace("de_", ""), rounds=p.rounds.height,
        K=p.kills.filter(pl.col("attacker_steamid") == sid).height,
        D=p.kills.filter(pl.col("victim_steamid") == sid).height,
        dmg_given=p.damages.filter(pl.col("attacker_steamid") == sid)["dmg_health"].sum(),
        shots=p.shots.filter(~pl.col("weapon").str.contains("knife|grenade|flash|smoke|molotov|incgrenade|decoy|c4")).height,
        tick_rows=p.ticks.height, tgt_ticks=me.height,
        slot_ok=round(p.slot_agreement * 100, 1), n_slots=len(p.slots),
        ang_dyaw_p50=round(dyaw.median(), 3), ang_dpitch_p50=round(dpitch.median(), 3),
        secs=round(time.time() - t0, 1),
    ))
    print(f"saved {out}")
pl.Config.set_tbl_cols(20); pl.Config.set_tbl_width_chars(220)
print(pl.DataFrame(rows))
