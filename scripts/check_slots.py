"""Cek konsistensi slot: bit pemain X menyala di mask musuh (benar) vs mask rekan setim (salah)."""
from pathlib import Path
import polars as pl
from road_to_donk.parse import load

for d in sorted(Path("data/parsed").iterdir()):
    p = load(d)
    t = p["ticks"].filter(pl.col("health") > 0).select("tick", "steamid", "team_num", "spotted_mask")
    team = t.group_by("steamid").agg(pl.col("team_num").mode().first().alias("tm"))
    enemy = same = 0
    tot_bits = t.select(pl.col("spotted_mask").bitwise_count_ones().cast(pl.Int64).sum()).item()
    owner_team = dict(team.iter_rows())
    for sid, b in p["slots"].items():
        on = t.filter((pl.col("spotted_mask") // (1 << b)) % 2 == 1)
        # team per ronde bisa ganti side; pakai team_num pemilik di tick yang sama
        own = p["ticks"].filter(pl.col("steamid") == sid).select("tick", pl.col("team_num").alias("own_tm"))
        on = on.join(own, on="tick")
        enemy += on.filter(pl.col("team_num") != pl.col("own_tm")).height
        same += on.filter(pl.col("team_num") == pl.col("own_tm")).height
    print(f"{d.name:32s} bit-ticks: enemy={enemy:>7} teammate={same:>5} unmapped={tot_bits-enemy-same:>6}  slots={sorted(p['slots'].values())}")
