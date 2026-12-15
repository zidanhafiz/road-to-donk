"""Ringkas tiap demo: map, tick rate, durasi, dan apakah jkowi / donk666 ada."""
import time
from pathlib import Path
import polars as pl
from awpy import Demo

TARGETS = {"jkowi", "donk666"}
for p in sorted(Path("demos").glob("*.dem")):
    t = time.time()
    d = Demo(p)
    d.load("players", "rounds")
    pl_df = d.players
    names = pl_df["name"].to_list() if "name" in pl_df.columns else []
    hit = [n for n in names if n and n.lower() in TARGETS]
    print(f"{p.name[:12]} map={d.header.get('map_name')} tick={d.tick_rate:.0f} "
          f"rounds={d.rounds.height} targets={hit} ({time.time()-t:.1f}s)")
    print("   players:", names)
print("\ncolumns players:", pl_df.columns)
print("columns rounds:", d.rounds.columns)
