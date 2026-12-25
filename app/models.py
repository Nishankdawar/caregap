import uuid

from sqlalchemy import (BigInteger, Boolean, Column, Date, DateTime, ForeignKey, Index, Integer,
                        String, UniqueConstraint, func)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


def tenant_col(**kw):
    return Column(String, ForeignKey("tenant.id"), nullable=False, **kw)


def now_col():
    return Column(DateTime(timezone=True), nullable=False, server_default=func.clock_timestamp())


class Tenant(Base):
    __tablename__ = "tenant"
    id = Column(String, primary_key=True)
    name = Column(String, nullable=False)


class AppUser(Base):
    """Looked up by key hash before the tenant is known, so it has no RLS."""
    __tablename__ = "app_user"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = tenant_col()
    name = Column(String, nullable=False)
    role = Column(String, nullable=False)  # care_manager | admin | agent
    api_key_hash = Column(String, nullable=False, unique=True)
    __table_args__ = (UniqueConstraint("tenant_id", "name"),)


class MemberSource(Base):
    """Vendor records exactly as sent. Never updated; a changed record is a new row."""
    __tablename__ = "member_source"
    id = Column(BigInteger, primary_key=True)
    tenant_id = tenant_col()
    snapshot_date = Column(Date, nullable=False)
    page = Column(Integer, nullable=False)
    mbr_id = Column(String, nullable=False)
    payload = Column(JSONB, nullable=False)
    content_hash = Column(String, nullable=False)
    ingested_at = now_col()
    __table_args__ = (
        UniqueConstraint("tenant_id", "mbr_id", "snapshot_date", "page", "content_hash"),)


class Claim(Base):
    __tablename__ = "claim"
    id = Column(BigInteger, primary_key=True)
    tenant_id = tenant_col()
    mbr_id = Column(String, nullable=False)
    code = Column(String, nullable=False)
    service_date = Column(Date, nullable=False)
    received_date = Column(Date, nullable=False)
    note = Column(String, nullable=False)
    content_hash = Column(String, nullable=False)
    ingested_at = now_col()
    __table_args__ = (
        UniqueConstraint("tenant_id", "mbr_id", "code", "service_date", "content_hash"),)


class OutreachOutcome(Base):
    __tablename__ = "outreach_outcome"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = tenant_col()
    mbr_id = Column(String, nullable=False)
    outcome = Column(String, nullable=False)
    contacted_at = Column(DateTime(timezone=True), nullable=False)
    recorded_by = Column(String, nullable=False)
    idempotency_key = Column(String)
    created_at = now_col()
    __table_args__ = (UniqueConstraint("tenant_id", "idempotency_key"),
                      Index("ix_outcome_member", "tenant_id", "mbr_id"))


class GoldenMember(Base):
    __tablename__ = "golden_member"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = tenant_col()
    mbr_id = Column(String, nullable=False)
    first_name = Column(String)
    last_name = Column(String)
    sex = Column(String)
    birth_year = Column(Integer)
    preferred_language = Column(String)
    phone = Column(String)
    care_manager = Column(String)
    risk_tier = Column(Integer, nullable=False, default=0)
    col_e_status = Column(String)  # OPEN | CLOSED | NULL (never listed)
    col_e_source = Column(String)  # claim | vendor
    cbp_status = Column(String)
    cbp_source = Column(String)
    open_gap_count = Column(Integer, nullable=False)
    consent = Column(String, nullable=False)  # allowed | blocked | unknown
    consent_reason = Column(String)
    deceased_date = Column(Date)
    last_contact_at = Column(DateTime(timezone=True))
    last_contact_outcome = Column(String)
    last_reached_at = Column(DateTime(timezone=True))
    phone_warning = Column(Boolean, nullable=False, default=False)
    in_worklist = Column(Boolean, nullable=False)
    snapshot_date = Column(Date, nullable=False)
    updated_at = now_col()
    __table_args__ = (
        UniqueConstraint("tenant_id", "mbr_id"),
        Index("ix_worklist", "tenant_id", "care_manager", "in_worklist", "risk_tier"),
        Index("ix_worklist_all", "tenant_id", "in_worklist", "risk_tier"),
    )


class IngestRun(Base):
    __tablename__ = "ingest_run"
    id = Column(BigInteger, primary_key=True)
    tenant_id = tenant_col()
    status = Column(String, nullable=False)  # running | done | failed | stopped
    snapshot_date = Column(Date)
    started_at = now_col()
    finished_at = Column(DateTime(timezone=True))
    stats = Column(JSONB, nullable=False, default=dict)
    error_type = Column(String)


class IngestCheckpoint(Base):
    __tablename__ = "ingest_checkpoint"
    run_id = Column(BigInteger, ForeignKey("ingest_run.id", ondelete="CASCADE"), primary_key=True)
    source = Column(String, primary_key=True)
    page = Column(Integer, primary_key=True)
    tenant_id = tenant_col()


class IngestReject(Base):
    """Dead letter for records that fail validation."""
    __tablename__ = "ingest_reject"
    id = Column(BigInteger, primary_key=True)
    tenant_id = tenant_col()
    source = Column(String, nullable=False)
    reason = Column(String, nullable=False)
    content_hash = Column(String, nullable=False)
    payload = Column(JSONB, nullable=False)
    created_at = now_col()
    __table_args__ = (UniqueConstraint("tenant_id", "source", "content_hash"),)


RLS_TABLES = ["member_source", "claim", "outreach_outcome", "golden_member",
              "ingest_run", "ingest_checkpoint", "ingest_reject"]
