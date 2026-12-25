import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app import config

Measure = Literal["COL-E", "CBP"]
Outcome = Literal["reached", "voicemail", "no_answer", "wrong_number", "asked_not_to_call"]


class Page(BaseModel):
    model_config = ConfigDict(extra="forbid")  # a tenant_id in the body is an error
    limit: int = Field(25, ge=1, le=100)
    offset: int = Field(0, ge=0, le=1_000_000)


class SearchIn(Page):
    text: str | None = Field(None, max_length=100, description="member ID or name")
    care_manager: str | None = Field(None, max_length=100)
    gap: Measure | None = None
    risk_tier: int | None = None


class WorklistIn(Page):
    text: str | None = Field(None, max_length=100, description="member ID or name")
    care_manager: str | None = Field(None, max_length=100)
    gap: Measure | None = None
    recently_called: Literal["all", "only", "exclude"] = "all"


class OutcomeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    outcome: Outcome
    contacted_at: datetime | None = None


class MemberOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    mbr_id: str
    first_name: str | None
    last_name: str | None
    sex: str | None
    birth_year: int | None
    preferred_language: str | None
    phone: str | None
    care_manager: str | None
    risk_tier: int
    col_e_status: str | None
    col_e_source: str | None
    cbp_status: str | None
    cbp_source: str | None
    consent: str
    consent_reason: str | None
    deceased_date: date | None
    last_contact_at: datetime | None
    last_contact_outcome: str | None
    last_reached_at: datetime | None
    phone_warning: bool
    in_worklist: bool
    snapshot_date: date
    recently_called: bool = False


def recent_cutoff() -> datetime:
    return datetime.now(timezone.utc) - timedelta(days=config.RECENT_CALL_DAYS)


def member_out(row) -> MemberOut:
    out = MemberOut.model_validate(row)
    out.recently_called = bool(row.last_reached_at and row.last_reached_at > recent_cutoff())
    # Without consent, do not hand out the number to call.
    if out.consent != "allowed":
        out.phone = None
    return out


class MemberList(BaseModel):
    total: int
    items: list[MemberOut]


class ClaimOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    code: str
    service_date: date
    received_date: date
    note: str


class OutcomeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    outcome: str
    contacted_at: datetime
    recorded_by: str


class MemberDetail(MemberOut):
    claims: list[ClaimOut]
    outcomes: list[OutcomeOut]
