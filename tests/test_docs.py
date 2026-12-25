import json
from pathlib import Path

from app.main import app


def test_saved_api_spec_is_current():
    saved = json.loads((Path(__file__).parent.parent / "docs" / "openapi.json").read_text())
    assert saved == app.openapi(), "run: python -m app.export_openapi"
