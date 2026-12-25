"""The tenant always comes from the API key, never from the request."""
import hashlib
from dataclasses import dataclass

from fastapi import Depends, HTTPException, Request
from fastapi.security import APIKeyHeader
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import config
from app.db import engine
from app.models import AppUser

key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


@dataclass(frozen=True)
class User:
    tenant_id: str
    name: str
    role: str
    demo: bool = False


def hash_key(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def current_user(request: Request, key: str | None = Depends(key_header)) -> User:
    if key:
        with Session(engine) as session:
            row = session.scalar(select(AppUser).where(AppUser.api_key_hash == hash_key(key)))
        if row is None:
            raise HTTPException(401, "Invalid API key")
        user = User(row.tenant_id, row.name, row.role)
    elif config.PUBLIC_DEMO_TENANT:
        # Open demo on synthetic data only: no sign-in, care manager rights, one tenant.
        user = User(config.PUBLIC_DEMO_TENANT, "Demo user", "care_manager", demo=True)
    else:
        raise HTTPException(401, "API key required")
    request.state.tenant_id = user.tenant_id
    return user


def require(*roles: str):
    def check(user: User = Depends(current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(403, "Not allowed for this role")
        return user
    return check
