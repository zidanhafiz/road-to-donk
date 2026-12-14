from pathlib import Path
import polars as pl
from road_to_donk.parse import load
from road_to_donk.metrics import NON_GUN
pl.Config.set_tbl_cols(20); pl.Config.set_tbl_width_chars(220)
M = pl.read_parquet("data/metrics_all.parquet")
miss = M.filter(pl.col("first_shot").is_null() & pl.col("first_dmg_given").is_not_null())
print(miss.group_by("player").len())
rows = []
for d in sorted(Path("data/parsed").iterdir()):
    p = load(d); pairs = pl.read_parquet(d / "pairs.parquet")
    mm = miss.filter(pl.col("player") == p["target_name"], pl.col("map") == p["map_name"][3:])
    gun = p["shots"].filter(~pl.col("weapon").str.contains(NON_GUN)).select("tick", "weapon")
    dmg = p["damages"].select("tick", pl.col("victim_steamid").alias("enemy"), "weapon", "attacker_steamid").filter(pl.col("attacker_steamid") == p["target_steamid"])
    for r in mm.iter_rows(named=True):
        dw = dmg.filter((pl.col("tick") == r["first_dmg_given"]) & (pl.col("enemy") == r["enemy"]))["weapon"].to_list()
        s = gun.filter((pl.col("tick") <= r["first_dmg_given"]) & (pl.col("tick") >= r["first_dmg_given"] - 64))
        st = s["tick"].max() if s.height else None
        vis = pairs.filter((pl.col("tick") == st) & (pl.col("enemy") == r["enemy"])).select("ray_vis", "los", "in_fov").to_dicts() if st else None
        rows.append(dict(player=p["target_name"], dmg_weapon=dw[0] if dw else None,
                         shot_before_ray=(st is not None and st < r["first_ray"]),
                         has_shot=st is not None, vis_at_shot=str(vis)))
D = pl.DataFrame(rows)
print(D.group_by("player", "dmg_weapon").len().sort("player", "len", descending=[False, True]))
print(D.group_by("player", "has_shot", "shot_before_ray", "vis_at_shot").len().sort("len", descending=True).head(12))
