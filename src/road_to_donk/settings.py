"""Local app settings: one small JSON file (config.SETTINGS_PATH, under data/, not committed).

The file holds one object per section:
  {"ai": {"mode": "off", "model": "claude-sonnet-5-5"},   Phase 7 G8, review_ai.py
   "storage": {"delete_raw": true}}                         Phase 8 8.2, rawfiles.py
A missing file, a missing section or an unreadable value gives the defaults, so a fresh clone
starts with the AI off ($0) and raw demos deleted after analysis. Writing a section keeps the
other sections of the file as they are.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ValidationError

from road_to_donk import config
from road_to_donk.config import AI_DEFAULT_MODE, AI_DEFAULT_MODEL, AI_MODES, AI_MODELS

AiMode = Literal[AI_MODES]  # type: ignore[valid-type]
AiModel = Literal[AI_MODELS]  # type: ignore[valid-type]


class AiSettings(BaseModel):
    mode: AiMode = AI_DEFAULT_MODE  # type: ignore[assignment]
    model: AiModel = AI_DEFAULT_MODEL  # type: ignore[assignment]


class StorageSettings(BaseModel):
    delete_raw: bool = True  # delete a demo's raw files (.dem, .dem.zst, .rar) once it is analyzed


def _path() -> Path:
    return config.SETTINGS_PATH  # read at call time, so tests can point it at a temporary file


def _read() -> dict:
    p = _path()
    if not p.exists():
        return {}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def load_ai() -> AiSettings:
    """The AI settings; the defaults (mode off) when nothing valid is stored."""
    try:
        return AiSettings.model_validate(_read().get("ai") or {})
    except ValidationError:
        return AiSettings()


def save_ai(s: AiSettings) -> AiSettings:
    _write_section("ai", s)
    return s


def load_storage() -> StorageSettings:
    """The storage settings; the defaults (delete_raw on) when nothing valid is stored."""
    try:
        return StorageSettings.model_validate(_read().get("storage") or {})
    except ValidationError:
        return StorageSettings()


def save_storage(s: StorageSettings) -> StorageSettings:
    _write_section("storage", s)
    return s


def _write_section(name: str, value: BaseModel) -> None:
    data = _read() | {name: value.model_dump()}
    p = _path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(p)  # never a half-written settings file


def level(mode: str) -> int:
    """0 off, 1 match_summary, 2 round_on_demand: each level allows everything below it."""
    return AI_MODES.index(mode)


def allows(mode: str, feature: Literal["match_summary", "round_on_demand"]) -> bool:
    return level(mode) >= level(feature)
