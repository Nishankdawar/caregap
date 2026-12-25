"""Writes docs/openapi.json: python -m app.export_openapi"""
import json
from pathlib import Path

from app.main import app

target = Path(__file__).resolve().parent.parent / "docs" / "openapi.json"
target.parent.mkdir(exist_ok=True)
target.write_text(json.dumps(app.openapi(), indent=2) + "\n")
