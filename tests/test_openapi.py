"""The committed OpenAPI spec (web/src/api/openapi.json) matches the API, so the generated
TypeScript types do too."""

from road_to_donk.api.openapi import SPEC_FILE, spec_text


def test_committed_spec_is_up_to_date():
    assert SPEC_FILE.exists(), "run: uv run python -m road_to_donk.api.openapi"
    assert SPEC_FILE.read_text(encoding="utf-8") == spec_text(), (
        "the API changed: run `uv run python -m road_to_donk.api.openapi`, then `npm run gen:api` in web/"
    )
