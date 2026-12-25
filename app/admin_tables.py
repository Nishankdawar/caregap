"""Read-only look at the tables, limited to the caller's tenant.

In the public demo it is open without a key; otherwise only the admin role may use it.
"""
import json

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select

from app.auth import User, current_user
from app.db import tenant_session
from app.models import (AppUser, Claim, GoldenMember, IngestCheckpoint, IngestReject, IngestRun,
                        MemberSource, OutreachOutcome, Tenant)

router = APIRouter(prefix="/admin/tables")

# name -> (model, newest-first or natural order, hidden columns)
TABLES = {
    "golden_member": (GoldenMember, [GoldenMember.mbr_id], set()),
    "member_source": (MemberSource, [MemberSource.id.desc()], set()),
    "claim": (Claim, [Claim.id.desc()], set()),
    "outreach_outcome": (OutreachOutcome, [OutreachOutcome.created_at.desc()], set()),
    "ingest_run": (IngestRun, [IngestRun.id.desc()], set()),
    "ingest_checkpoint": (IngestCheckpoint, [IngestCheckpoint.run_id.desc(),
                          IngestCheckpoint.source, IngestCheckpoint.page], set()),
    "ingest_reject": (IngestReject, [IngestReject.id.desc()], set()),
    "app_user": (AppUser, [AppUser.name], {"api_key_hash"}),  # secrets are never shown
    "tenant": (Tenant, [Tenant.id], set()),
}


def viewer(user: User = Depends(current_user)) -> User:
    if user.role != "admin" and not user.demo:
        raise HTTPException(403, "Admins only")
    return user


@router.get("",
              tags=["Admin"], summary="List tables",
              description="Admin key, or open in the public demo.")
def names(user: User = Depends(viewer)) -> list[str]:
    return list(TABLES)


@router.get("/{name}",
              tags=["Admin"], summary="View one table",
              description="Read-only rows of one table for your organisation. Secret key hashes are never returned.")
def rows(name: str, limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0),
         user: User = Depends(viewer)):
    if name not in TABLES:
        raise HTTPException(404, "Unknown table")
    model, order, hidden = TABLES[name]
    columns = [c for c in model.__table__.columns if c.name not in hidden]
    # Filtered here as well as by Row-Level Security; tenant and app_user have no RLS.
    mine = (model.id if model is Tenant else model.tenant_id) == user.tenant_id
    with tenant_session(user.tenant_id) as session:
        total = session.scalar(select(func.count()).select_from(model).where(mine))
        found = session.execute(select(*columns).where(mine).order_by(*order)
                                .limit(limit).offset(offset)).all()
    cell = lambda v: None if v is None else json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else str(v)
    return {"columns": [c.name for c in columns], "total": total,
            "rows": [[cell(v) for v in row] for row in found]}
