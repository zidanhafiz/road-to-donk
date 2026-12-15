"""Streamlit-only part of the radar replay: inline the payload into the canvas HTML player.

The payload itself is built by `road_to_donk.replay`. Removed with the Streamlit dashboard (Phase 6.7).
"""

from __future__ import annotations

import json
from pathlib import Path

from road_to_donk.replay import GHOST_FIELDS

HTML = Path(__file__).with_name("replay_player.html")


def _with_ghost_info(payload: dict) -> dict:
    """The HTML player shows one Indonesian line about the ghost; build it from the structured fields."""
    g = payload.get("ghost")
    if not g:
        return payload
    info = f"donk ({g['source']}) {g['demo_id']} R{g['round']}: {g['outcome']}, jarak {g['distance']:.2f}"
    return payload | {"ghost": {k: v for k, v in g.items() if k not in GHOST_FIELDS} | {"info": info}}


def render_html(payload: dict) -> str:
    # Player names come from the demo (other people's input): escape "<" so a name cannot close <script>
    data = json.dumps(_with_ghost_info(payload), separators=(",", ":")).replace("<", "\\u003c")
    return HTML.read_text(encoding="utf-8").replace("__PAYLOAD__", data)
