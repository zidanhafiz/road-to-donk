import polars as pl
from awpy import Demo
pl.Config.set_tbl_cols(30); pl.Config.set_tbl_width_chars(250); pl.Config.set_tbl_rows(30)
d = Demo("demos/1-f528b59c-7380-499e-a6de-078a92a54ec2-1-1.dem")
d.load("kills","shots")
s = d.snapshots(ticks=[20000])
print(s.columns)
print(s.select([c for c in s.columns if c in ("tick","steamid","name","entity_id","pawn_entity_id","controller_entity_id","player_slot","slot","user_id")]))
k = d.kills.select("tick","attacker_name","attacker_entity_id","victim_name","victim_entity_id").head(5); print(k)
print(d.shots.group_by("name").agg(pl.col("entity_id").unique()).head(12))
