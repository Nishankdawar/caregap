"""Routes only: rules live in golden.py and rules/."""
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy import case, func, or_, select

from app import config, store
from app.auth import User, current_user, require
from app.db import tenant_session
from app.ingest import pipeline
from app.ingest.sources import configured_source
from app.rules import urgency
from app.models import (Claim, GoldenMember as G, IngestReject, IngestRun, OutreachOutcome)
from app.schemas import (ClaimOut, MemberDetail, MemberList, OutcomeIn, OutcomeOut, SearchIn,
                         TodayIn, TodayList, WorklistIn, member_out, recent_cutoff, today_out)

router = APIRouter()
staff = require("care_manager", "admin")
GAP_COLUMN = {"COL-E": G.col_e_status, "CBP": G.cbp_status}


def _member(session, user: User, member_id: uuid.UUID) -> G:
    row = session.scalar(select(G).where(G.id == member_id, G.tenant_id == user.tenant_id))
    if row is None:  # same answer for "another tenant's" and "does not exist"
        raise HTTPException(404, "Member not found")
    return row


def _matches(text: str):
    term = text.strip()
    return or_(G.mbr_id == term.upper(),
               func.concat(G.first_name, " ", G.last_name).icontains(term, autoescape=True))


def _page(session, filters, order, body) -> MemberList:
    total = session.scalar(select(func.count()).select_from(G).where(*filters))
    rows = session.scalars(select(G).where(*filters).order_by(*order)
                           .limit(body.limit).offset(body.offset))
    return MemberList(total=total, items=[member_out(r) for r in rows])


def _todays_order():
    """The call list's order, except a gap closing soon counts as 2. The call list itself is unchanged."""
    weights = urgency.weights()
    gap_score = sum(case((column == "OPEN", weights.get(code, 1)), else_=0)
                    for code, column in GAP_COLUMN.items())
    recent = func.coalesce(G.last_reached_at > recent_cutoff(), False)
    return [case((recent, 1), else_=0), G.risk_tier.desc(), gap_score.desc(),
            G.last_contact_at.asc().nulls_first(), G.mbr_id]


@router.get("/me",
              tags=["Login"], summary="Who am I",
              description="Returns your name and role. With the public demo on, no key is needed.")
def me(user: User = Depends(current_user)):
    return {"name": user.name, "role": user.role, "demo": user.demo}


@router.get("/care-managers",
              tags=["Members"], summary="List care managers",
              description="Names used to filter the call list and search.")
def care_managers(user: User = Depends(staff)) -> list[str]:
    with tenant_session(user.tenant_id) as session:
        return list(session.scalars(select(G.care_manager).where(
            G.tenant_id == user.tenant_id, G.care_manager.is_not(None))
            .distinct().order_by(G.care_manager)))


@router.post("/members/search", response_model=MemberList,
              tags=["Members"], summary="Search members",
              description="Everyone in your organisation, sorted by name. Search by name or member ID, and filter by care manager, pending check or risk tier. POST keeps personal details out of web addresses.")
def search(body: SearchIn, user: User = Depends(current_user)):
    """POST so that names and member IDs never appear in a URL."""
    filters = [G.tenant_id == user.tenant_id]
    if body.text:
        filters.append(_matches(body.text))
    if body.care_manager:
        filters.append(G.care_manager == body.care_manager)
    if body.gap:
        filters.append(GAP_COLUMN[body.gap] == "OPEN")
    if body.risk_tier is not None:
        filters.append(G.risk_tier == body.risk_tier)
    with tenant_session(user.tenant_id) as session:
        return _page(session, filters, [G.last_name, G.first_name, G.mbr_id], body)


@router.post("/worklist", response_model=MemberList,
              tags=["Call list"], summary="Who to call next",
              description="Only members we may contact with a check pending. Order: not recently reached, then higher risk, more pending checks, longest since last contact.")
def worklist(body: WorklistIn, user: User = Depends(staff)):
    recent = func.coalesce(G.last_reached_at > recent_cutoff(), False)
    filters = [G.tenant_id == user.tenant_id, G.in_worklist.is_(True)]
    if body.text:
        filters.append(_matches(body.text))
    if body.care_manager:
        filters.append(G.care_manager == body.care_manager)
    if body.gap:
        filters.append(GAP_COLUMN[body.gap] == "OPEN")
    if body.recently_called != "all":
        filters.append(recent.is_(body.recently_called == "only"))
    order = [case((recent, 1), else_=0), G.risk_tier.desc(), G.open_gap_count.desc(),
             G.last_contact_at.asc().nulls_first(), G.mbr_id]
    with tenant_session(user.tenant_id) as session:
        return _page(session, filters, order, body)


@router.post("/worklist/today", response_model=TodayList,
              tags=["Call list"], summary="Today's 20 for one care manager",
              description="Up to 20 members from that care manager's call list. Same rules and order, except a pending check closing soon counts as 2.")
def todays_list(body: TodayIn, user: User = Depends(staff)):
    query = (select(G).where(G.tenant_id == user.tenant_id, G.in_worklist.is_(True),
                             G.care_manager == body.care_manager)
             .order_by(*_todays_order()).limit(config.TODAY_LIST_SIZE))
    with tenant_session(user.tenant_id) as session:
        items = [today_out(row) for row in session.scalars(query)]
    return TodayList(total=len(items), items=items)


@router.get("/members/{member_id}", response_model=MemberDetail,
              tags=["Members"], summary="Member by ID",
              description="One member with claims and call results. member_id is the internal id returned by search or the call list.")
def member_detail(member_id: uuid.UUID, user: User = Depends(current_user)):
    with tenant_session(user.tenant_id) as session:
        row = _member(session, user, member_id)
        claims = session.scalars(select(Claim).where(
            Claim.tenant_id == user.tenant_id, Claim.mbr_id == row.mbr_id)
            .order_by(Claim.service_date.desc(), Claim.id))
        outcomes = session.scalars(select(OutreachOutcome).where(
            OutreachOutcome.tenant_id == user.tenant_id, OutreachOutcome.mbr_id == row.mbr_id)
            .order_by(OutreachOutcome.contacted_at.desc()))
        return MemberDetail(**member_out(row).model_dump(),
                            claims=[ClaimOut.model_validate(c) for c in claims],
                            outcomes=[OutcomeOut.model_validate(o) for o in outcomes])


@router.post("/members/{member_id}/outcomes", status_code=201, response_model=OutcomeOut,
              tags=["Call list"], summary="Record a call result",
              description="Saved permanently and applied at once. asked_not_to_call removes the member from the call list for good. Send an Idempotency-Key header so a retry is not saved twice.")
def record_outcome(member_id: uuid.UUID, body: OutcomeIn, user: User = Depends(staff),
                   idempotency_key: str | None = Header(None, max_length=100)):
    now = datetime.now(timezone.utc)
    when = body.contacted_at or now
    if when.tzinfo is None or when > now + timedelta(minutes=5):
        raise HTTPException(422, "contacted_at needs a time zone and cannot be in the future")
    with tenant_session(user.tenant_id) as session:
        row = _member(session, user, member_id)
        store.lock_member(session, user.tenant_id, row.mbr_id)
        if idempotency_key:
            seen = session.scalar(select(OutreachOutcome).where(
                OutreachOutcome.tenant_id == user.tenant_id,
                OutreachOutcome.idempotency_key == idempotency_key))
            if seen:
                if (seen.mbr_id, seen.outcome) != (row.mbr_id, body.outcome):
                    raise HTTPException(409, "Idempotency-Key already used for another request")
                return OutcomeOut.model_validate(seen)
        outcome = OutreachOutcome(
            tenant_id=user.tenant_id, mbr_id=row.mbr_id, outcome=body.outcome,
            contacted_at=when, recorded_by=user.name, idempotency_key=idempotency_key)
        session.add(outcome)
        session.flush()
        store.rebuild(session, user.tenant_id, row.mbr_id)
        return OutcomeOut.model_validate(outcome)


@router.post("/admin/ingest",
              tags=["Admin"], summary="Load data now",
              description="Admin key only. Loading also runs automatically every hour. Loading the same data again changes nothing.")
def ingest(user: User = Depends(require("admin"))):
    try:
        run_id = pipeline.run(user.tenant_id, configured_source())
    except pipeline.AlreadyRunning:
        raise HTTPException(409, "Ingestion is already running")
    except pipeline.SnapshotChanged:
        raise HTTPException(409, "Snapshot date changed while reading. Run again.")
    except Exception as exc:
        raise HTTPException(500, f"Ingestion failed ({type(exc).__name__}). Run again to resume.")
    return {"run_id": run_id, "status": "done"}


@router.get("/admin/status",
              tags=["Admin"], summary="Status",
              description="Counts and recent data loads. No member details.")
def status(user: User = Depends(staff)):
    """Counts only, no member details."""
    mine = G.tenant_id == user.tenant_id
    with tenant_session(user.tenant_id) as session:
        def count(*where):
            return session.scalar(select(func.count()).select_from(G).where(mine, *where))
        runs = session.scalars(select(IngestRun).where(IngestRun.tenant_id == user.tenant_id)
                               .order_by(IngestRun.id.desc()).limit(5))
        return {
            "load_every_minutes": (config.INGEST_INTERVAL_MINUTES
                                   if user.tenant_id in config.INGEST_TENANTS else None),
            "members": count(), "in_worklist": count(G.in_worklist.is_(True)),
            "consent_needs_review": count(G.consent == "unknown"),
            "contact_blocked": count(G.consent == "blocked"),
            "col_e_open": count(G.col_e_status == "OPEN"), "cbp_open": count(G.cbp_status == "OPEN"),
            "claims": session.scalar(select(func.count()).select_from(Claim)
                                     .where(Claim.tenant_id == user.tenant_id)),
            "rejected_records": session.scalar(select(func.count()).select_from(IngestReject)
                                               .where(IngestReject.tenant_id == user.tenant_id)),
            "recent_runs": [{"id": r.id, "status": r.status, "snapshot_date": r.snapshot_date,
                             "started_at": r.started_at, "finished_at": r.finished_at,
                             "stats": r.stats, "error_type": r.error_type} for r in runs],
        }
