"""Needs a Postgres: docker run -d -e POSTGRES_USER=caregap -e POSTGRES_PASSWORD=test \
-e POSTGRES_DB=caregap -p 127.0.0.1:5433:5432 postgres:16-alpine"""
import json
import os
import uuid

os.environ.setdefault("MIGRATION_DATABASE_URL",
                      "postgresql+psycopg://caregap:test@localhost:5433/caregap")
os.environ.setdefault("APP_DB_PASSWORD", "app")
os.environ["PUBLIC_DEMO_TENANT"] = ""  # tests turn the demo on themselves

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.auth import hash_key
from app.main import app
from app.models import AppUser, Tenant


@pytest.fixture(scope="session")
def owner():
    command.upgrade(Config("alembic.ini"), "head")
    return create_engine(os.environ["MIGRATION_DATABASE_URL"])


@pytest.fixture
def make_tenant(owner):
    """A fresh tenant with one user per role, so tests never share data."""
    def make():
        tenant_id = f"t-{uuid.uuid4().hex[:10]}"
        keys = {role: uuid.uuid4().hex for role in ("care_manager", "admin", "agent")}
        with Session(owner) as session, session.begin():
            session.add(Tenant(id=tenant_id, name="Test tenant"))
            session.flush()
            for role, key in keys.items():
                session.add(AppUser(tenant_id=tenant_id, name=role, role=role,
                                    api_key_hash=hash_key(key)))
        return tenant_id, {role: {"X-API-Key": key} for role, key in keys.items()}
    return make


@pytest.fixture
def client(owner):
    return TestClient(app)


def member(mbr_id, **changes):
    return {"mbr_id": mbr_id, "first_name": "Test", "last_name": mbr_id, "sex": "F",
            "birth_year": 1965, "preferred_language": "en", "phone": "(000) 555-0100",
            "care_manager": "Manager A", "risk_tier": 2, "open_gaps": ["CBP"],
            "last_contact_at": None, "last_contact_outcome": None, "outreach_opt_out": "N",
            "deceased_date": None, **changes}


def claim(mbr_id, code="CBP", service_date="2026-12-11", note="closes_gap"):
    return {"mbr_id": mbr_id, "code": code, "service_date": service_date,
            "received_date": "2026-12-13", "note": note}


@pytest.fixture
def files(tmp_path):
    """files([[members of page 1], [page 2]], claims, snapshot) -> directory"""
    def write(pages, claims=(), snapshot="2026-12-09"):
        directory = tmp_path / uuid.uuid4().hex
        directory.mkdir()
        for number, data in enumerate(pages, 1):
            (directory / f"members_page_{number}.json").write_text(json.dumps(
                {"snapshot_date": snapshot, "page": number, "total_pages": len(pages), "data": data}))
        (directory / "recent_claims.json").write_text(json.dumps({"data": list(claims)}))
        return str(directory)
    return write
