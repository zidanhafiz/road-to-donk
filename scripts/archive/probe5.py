import time, numpy as np, polars as pl
from awpy import Demo, VisibilityChecker
d = Demo("demos/1-f528b59c-7380-499e-a6de-078a92a54ec2-1-1.dem"); d.load("smokes")
print(d.smokes.columns); print(d.smokes.head(3))
for m in ("de_mirage","de_ancient","de_inferno","de_dust2"):
    t=time.time(); vc = VisibilityChecker(m); print(m, vc.triangle_count, f"{time.time()-t:.1f}s")
rng = np.random.default_rng(0)
a = rng.uniform(-2000,2000,(1_000_000,3)); b = rng.uniform(-2000,2000,(1_000_000,3))
t=time.time(); v = vc.is_visible_many(a,b); print("1M rays", f"{time.time()-t:.2f}s", v.mean())
