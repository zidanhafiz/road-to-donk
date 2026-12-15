"""Ekstrak demos/*.dem.zst -> demos/*.dem (skip yang sudah ada)."""
import sys
from pathlib import Path
import zstandard as zstd

root = Path(sys.argv[1] if len(sys.argv) > 1 else "demos")
for src in sorted(root.glob("*.dem.zst")):
    dst = src.with_suffix("")  # strip .zst
    if dst.exists() and dst.stat().st_size > 0:
        print(f"skip {dst.name}")
        continue
    tmp = dst.with_suffix(".dem.part")
    with src.open("rb") as fi, tmp.open("wb") as fo:
        zstd.ZstdDecompressor().copy_stream(fi, fo, read_size=1 << 22, write_size=1 << 22)
    tmp.replace(dst)
    print(f"{dst.name}: {dst.stat().st_size/1e6:.0f} MB")
