"""Load a member's source rows, rebuild the golden record and save it if it changed."""
from sqlalchemy import func, select, text

from app import config, golden
from app.models import Claim, GoldenMember, MemberSource, OutreachOutcome


def lock_member(session, tenant_id: str, mbr_id: str) -> None:
    """Stops ingestion and an outcome call from rebuilding the same member at once."""
    session.execute(text("select pg_advisory_xact_lock(hashtextextended(:k, 0))"),
                    {"k": f"{tenant_id}:{mbr_id}"})


def _rows(session, model, tenant_id, mbr_id):
    query = select(model.__table__).where(model.tenant_id == tenant_id, model.mbr_id == mbr_id)
    return [dict(r) for r in session.execute(query).mappings()]


def rebuild(session, tenant_id: str, mbr_id: str) -> None:
    lock_member(session, tenant_id, mbr_id)
    source = _rows(session, MemberSource, tenant_id, mbr_id)
    if not source:
        return  # A claim for a member not received yet; applied when they arrive.
    record = golden.build(source, _rows(session, Claim, tenant_id, mbr_id),
                          _rows(session, OutreachOutcome, tenant_id, mbr_id), config.MEASURE_YEAR)
    existing = session.scalar(select(GoldenMember).where(
        GoldenMember.tenant_id == tenant_id, GoldenMember.mbr_id == mbr_id))
    if existing is None:
        session.add(GoldenMember(tenant_id=tenant_id, mbr_id=mbr_id, **record))
    elif any(getattr(existing, k) != v for k, v in record.items()):
        for key, value in record.items():
            setattr(existing, key, value)
        existing.updated_at = func.clock_timestamp()
    session.flush()
