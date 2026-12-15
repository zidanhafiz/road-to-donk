"""Langkah 4: first-seen per engagement, flag spotted vs ray-cast+FOV, lalu bandingkan."""
import time
from pathlib import Path
import polars as pl
from awpy import Demo, VisibilityChecker
from road_to_donk.parse import load
from road_to_donk.visibility import build_pairs, engagements

pl.Config.set_tbl_cols(30); pl.Config.set_tbl_width_chars(240)
checkers, rows, all_eng = {}, [], []
for d in sorted(Path("data/parsed").iterdir()):
    t0 = time.time()
    p = load(d)
    demo = Demo(next(Path("demos").glob(f"*{p['demo_id']}*.dem"))); demo.load("smokes")
    vc = checkers.setdefault(p["map_name"], VisibilityChecker(p["map_name"]))
    pairs = build_pairs(p, vc, demo.smokes)
    eng = engagements(pairs, p)
    pairs.write_parquet(d / "pairs.parquet"); eng.write_parquet(d / "engagements.parquet")
    all_eng.append(eng.with_columns(pl.lit(p["target_name"]).alias("player"), pl.lit(p["map_name"][3:]).alias("map")))

    # Kesepakatan per tick (pasangan hidup)
    s, r, l = pairs["spotted"], pairs["ray_vis"], pairs["los"]
    rows.append(dict(
        player=p["target_name"], map=p["map_name"][3:], pair_ticks=pairs.height,
        spot_pct=round(s.mean()*100, 2), ray_pct=round(r.mean()*100, 2), los_pct=round(l.mean()*100, 2),
        spot_and_not_los=(s & ~l).sum(), spot_and_not_fov=(s & l & ~pairs["in_fov"]).sum(),
        ray_and_not_spot=(r & ~s).sum(), secs=round(time.time()-t0, 1)))
    print("done", d.name)

print("\n== Per tick ==")
print(pl.DataFrame(rows))

E = pl.concat(all_eng)
def summ(df, label):
    both = df.filter(pl.col("first_ray").is_not_null() & pl.col("first_spot").is_not_null())
    x = both["spot_minus_ray_ms"]; y = both["spot_minus_los_ms"].drop_nulls()
    return dict(set=label, n=df.height, both=both.height,
        only_ray=df.filter(pl.col("first_spot").is_null()).height,
        only_spot=df.filter(pl.col("first_ray").is_null()).height,
        p25=x.quantile(0.25), med=x.median(), p75=x.quantile(0.75), mean=round(x.mean(), 1),
        spot_later_pct=round((x > 0).mean()*100, 1), spot_earlier_pct=round((x < 0).mean()*100, 1),
        med_vs_los=y.median())
print("\n== Engagement: spotted - ray (ms), positif = flag spotted lebih telat ==")
out = []
for (pl_name,), g in E.group_by("player", maintain_order=True):
    out.append(summ(g, f"{pl_name} all")); out.append(summ(g.filter("duel"), f"{pl_name} duel"))
out.append(summ(E, "ALL all")); out.append(summ(E.filter("duel"), "ALL duel"))
print(pl.DataFrame(out))
E.write_parquet("data/engagements_all.parquet")
