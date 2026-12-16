"""What identifies a running road-to-donk server: its name, port and a fingerprint of its Python code.

Kept free of heavy imports (no FastAPI, Polars, awpy): the launcher imports it and should start fast.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

APP_NAME = "road-to-donk"
DEFAULT_PORT = 8502  # next to Streamlit's old 8501
PACKAGE_DIR = Path(__file__).resolve().parent


def code_fingerprint(package_dir: Path = PACKAGE_DIR) -> str:
    """A short hash of every .py file of the package (relative path, size, mtime).

    The server reports the value it started with (/api/health); the launcher computes it again from
    the files on disk. A difference means the code changed after that server started.
    """
    h = hashlib.sha256()
    for f in sorted(package_dir.rglob("*.py")):
        st = f.stat()
        h.update(f"{f.relative_to(package_dir).as_posix()}:{st.st_size}:{st.st_mtime_ns}\n".encode())
    return h.hexdigest()[:16]
