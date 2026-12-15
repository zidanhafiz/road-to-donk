"""Write the API's OpenAPI spec to web/src/api/openapi.json, the source of the frontend's types.

    uv run python -m road_to_donk.api.openapi

Run it after changing a route or a schema, then `npm run gen:api` in web/. tests/test_openapi.py
fails while the committed file differs from the app, so the two cannot drift apart silently.
"""

from __future__ import annotations

import json

from road_to_donk.api.app import create_app
from road_to_donk.config import ROOT

SPEC_FILE = ROOT / "web" / "src" / "api" / "openapi.json"


def spec_text() -> str:
    return json.dumps(create_app().openapi(), indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def main() -> None:
    SPEC_FILE.parent.mkdir(parents=True, exist_ok=True)
    SPEC_FILE.write_text(spec_text(), encoding="utf-8", newline="\n")
    print(f"{SPEC_FILE.relative_to(ROOT).as_posix()} written")


if __name__ == "__main__":
    main()
