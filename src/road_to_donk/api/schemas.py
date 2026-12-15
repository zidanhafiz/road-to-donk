"""Pydantic response models. The frontend's TypeScript types are generated from these (OpenAPI).

Keys and values are stable English identifiers; the frontend translates them for display.
"""

from __future__ import annotations

from pydantic import BaseModel


class Health(BaseModel):
    status: str
    version: str
    pipeline_version: int
    has_data: bool
