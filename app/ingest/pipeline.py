"""Claims first, then member pages. Each step commits its rows, golden records and
checkpoint together, so a crash resumes at the first unfinished step."""
import hashlib
import json
from datetime import date

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert

from app import store
from app.db import engine, tenant_session
from app.golden import parse_time
from app.logs import log
from app.models import Claim, IngestCheckpoint, IngestReject, IngestRun, MemberSource


class MemberIn(BaseModel):
    model_config = ConfigDict(extra="allow")
    mbr_id: str = Field(min_length=1)
    open_gaps: list[str]
    risk_tier: int | None = None
    birth_year: int | None = None
    deceased_date: date | None = None
    last_contact_at: str | None = None


class ClaimIn(BaseModel):
    mbr_id: str = Field(min_length=1)
    code: str
    service_date: date
    received_date: date
    note: str


class SnapshotChanged(Exception):
    pass


class AlreadyRunning(Exception):
    pass


def content_hash(record) -> str:
    return hashlib.sha256(json.dumps(record, sort_keys=True).encode()).hexdigest()


def _reject(session, tenant_id, source, raw, error: Exception) -> None:
    # Keep only the failing field names as the reason; values may be PHI.
    fields = (",".join(sorted({str(e["loc"][0]) for e in error.errors() if e["loc"]}))
              if isinstance(error, ValidationError) else "")
    session.execute(insert(IngestReject).values(
        tenant_id=tenant_id, source=source, reason=fields or "invalid_record",
        content_hash=content_hash(raw), payload=raw).on_conflict_do_nothing())


def _save_claims(session, tenant_id, records) -> dict:
    changed, rejected = set(), 0
    for raw in records:
        try:
            claim = ClaimIn.model_validate(raw)
        except ValidationError as exc:
            _reject(session, tenant_id, "claims", raw, exc)
            rejected += 1
            continue
        inserted = session.execute(insert(Claim).values(
            tenant_id=tenant_id, content_hash=content_hash(raw), **claim.model_dump()
        ).on_conflict_do_nothing().returning(Claim.id)).first()
        if inserted:
            changed.add(claim.mbr_id)
    return {"changed": changed, "rows": len(records), "rejected": rejected}


def _save_members(session, tenant_id, body, page) -> dict:
    changed, rejected = set(), 0
    for raw in body["data"]:
        try:
            member = MemberIn.model_validate(raw)
            parse_time(member.last_contact_at)
        except (ValidationError, ValueError) as exc:
            _reject(session, tenant_id, "members", raw, exc)
            rejected += 1
            continue
        inserted = session.execute(insert(MemberSource).values(
            tenant_id=tenant_id, snapshot_date=date.fromisoformat(body["snapshot_date"]),
            page=page, mbr_id=member.mbr_id, payload=raw, content_hash=content_hash(raw)
        ).on_conflict_do_nothing().returning(MemberSource.id)).first()
        if inserted:
            changed.add(member.mbr_id)
    return {"changed": changed, "rows": len(body["data"]), "rejected": rejected}


def _open_run(tenant_id) -> tuple[int, date | None, set]:
    """Resume the last unfinished run, or start a new one."""
    with tenant_session(tenant_id) as session:
        last = session.scalar(select(IngestRun).order_by(IngestRun.id.desc()).limit(1))
        if last is None or last.status in ("done", "stopped"):
            last = IngestRun(tenant_id=tenant_id, status="running", stats={})
            session.add(last)
            session.flush()
        last.status, last.error_type, last.finished_at = "running", None, None
        done = set(session.execute(select(IngestCheckpoint.source, IngestCheckpoint.page)
                                   .where(IngestCheckpoint.run_id == last.id)).tuples())
        return last.id, last.snapshot_date, done


def _finish_step(session, run_id, tenant_id, source, page, result) -> None:
    for mbr_id in sorted(result["changed"]):
        store.rebuild(session, tenant_id, mbr_id)
    session.add(IngestCheckpoint(run_id=run_id, tenant_id=tenant_id, source=source, page=page))
    run = session.get(IngestRun, run_id)
    stats = dict(run.stats)
    for key, value in (("rows", result["rows"]), ("new_rows", len(result["changed"])),
                       ("rejected", result["rejected"])):
        stats[f"{source}_{key}"] = stats.get(f"{source}_{key}", 0) + value
    run.stats = stats
    log.info("ingest_step", extra={"run_id": run_id, "tenant_id": tenant_id, "source": source,
                                   "page": page, "rows": result["rows"],
                                   "rejected": result["rejected"]})


def _end_run(tenant_id, run_id, status, error_type=None) -> None:
    with tenant_session(tenant_id) as session:
        run = session.get(IngestRun, run_id)
        run.status, run.error_type, run.finished_at = status, error_type, func.now()


def _ingest(tenant_id, source) -> int:
    run_id, snapshot, done = _open_run(tenant_id)
    try:
        if ("claims", 1) not in done:
            records = source.claims()["data"]
            with tenant_session(tenant_id) as session:
                _finish_step(session, run_id, tenant_id, "claims", 1,
                             _save_claims(session, tenant_id, records))
        # Always read page 1: it tells us the snapshot date and the number of pages.
        body = source.members_page(1)
        total, page = body["total_pages"], 1
        if snapshot and body["snapshot_date"] != snapshot.isoformat():
            raise SnapshotChanged
        snapshot = date.fromisoformat(body["snapshot_date"])
        while page <= total:
            if ("members", page) not in done:
                body = body if page == 1 else source.members_page(page)
                if body["snapshot_date"] != snapshot.isoformat():
                    raise SnapshotChanged
                with tenant_session(tenant_id) as session:
                    session.get(IngestRun, run_id).snapshot_date = snapshot
                    _finish_step(session, run_id, tenant_id, "members", page,
                                 _save_members(session, tenant_id, body, page))
            page += 1
    except SnapshotChanged:
        _end_run(tenant_id, run_id, "stopped", "SnapshotChanged")
        raise
    except Exception as exc:
        _end_run(tenant_id, run_id, "failed", type(exc).__name__)
        log.error("ingest_failed", extra={"run_id": run_id, "tenant_id": tenant_id,
                                          "error_type": type(exc).__name__})
        raise
    _end_run(tenant_id, run_id, "done")
    return run_id


def run(tenant_id: str, source) -> int:
    """One ingestion per tenant at a time."""
    with engine.connect() as lock:
        key = {"k": f"ingest:{tenant_id}"}
        got = lock.execute(text("select pg_try_advisory_lock(hashtextextended(:k, 0))"), key).scalar()
        lock.commit()
        if not got:
            raise AlreadyRunning
        try:
            return _ingest(tenant_id, source)
        finally:
            lock.execute(text("select pg_advisory_unlock(hashtextextended(:k, 0))"), key)
            lock.commit()
