import polars as pl
pl.Config.set_tbl_cols(20); pl.Config.set_tbl_width_chars(200)
E = pl.read_parquet("data/engagements_all.parquet")
g = E.filter(pl.col("first_dmg_given").is_not_null())
print(g.group_by("player").agg(
    pl.len().alias("eng_with_dmg_given"),
    (pl.col("first_spot").is_null() | (pl.col("first_dmg_given") < pl.col("first_spot"))).mean().mul(100).round(1).alias("dmg_before_spot_pct"),
    (pl.col("first_ray").is_null() | (pl.col("first_dmg_given") < pl.col("first_ray"))).mean().mul(100).round(1).alias("dmg_before_ray_pct"),
    ((pl.col("first_dmg_given") - pl.col("first_ray")) * 1000 / 64).median().alias("ttd_ray_med_ms"),
    ((pl.col("first_dmg_given") - pl.col("first_spot")) * 1000 / 64).median().alias("ttd_spot_med_ms"),
).sort("player"))
# Kenapa only_ray? lihat durasi kontak & jarak
o = E.filter(pl.col("first_spot").is_null())
print("only_ray contact_ticks quantiles:", [o["contact_ticks"].quantile(q) for q in (0.25, 0.5, 0.75)],
      " with dmg given:", o["first_dmg_given"].is_not_null().sum(), " with dmg taken:", o["first_dmg_taken"].is_not_null().sum())
