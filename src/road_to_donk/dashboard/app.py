"""Entry point Streamlit: `uv run road-to-donk dashboard`."""

from __future__ import annotations

import streamlit as st

from road_to_donk.dashboard import (
    page_benchmark,
    page_ingest,
    page_match,
    page_matches,
    page_progress,
    page_replay,
)

st.set_page_config(page_title="Road to donk", page_icon="🎯", layout="wide")

pages = {
    "matches": st.Page(page_matches.render, title="Match", icon="📋", url_path="matches", default=True),
    "match": st.Page(page_match.render, title="Review match", icon="🔎", url_path="match"),
    "progress": st.Page(page_progress.render, title="Progres", icon="📈", url_path="progress"),
    "benchmark": st.Page(page_benchmark.render, title="Saya vs donk", icon="⚖️", url_path="vs-donk"),
    "replay": st.Page(page_replay.render, title="Radar replay", icon="🗺️", url_path="replay"),
    "ingest": st.Page(page_ingest.render, title="Ingest demo", icon="📥", url_path="ingest"),
}
st.session_state["_pages"] = pages
st.navigation(list(pages.values())).run()
