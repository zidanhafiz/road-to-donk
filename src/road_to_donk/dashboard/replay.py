"""Streamlit-only part of the radar replay: inline the payload into the canvas HTML player.

The payload itself is built by `road_to_donk.replay`. Removed with the Streamlit dashboard (Phase 6.7).
"""

from __future__ import annotations

import json
from pathlib import Path

HTML = Path(__file__).with_name("replay_player.html")


def render_html(payload: dict) -> str:
    # Player names come from the demo (other people's input): escape "<" so a name cannot close <script>
    data = json.dumps(payload, separators=(",", ":")).replace("<", "\\u003c")
    return HTML.read_text(encoding="utf-8").replace("__PAYLOAD__", data)
