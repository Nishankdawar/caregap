"""Build one member's golden record from every source row we hold.

Pure functions: the result depends only on the rows, not on the order they arrived in.
"""
import json
import re
from datetime import date, datetime, timezone

from app.rules import cbp, col_e
from app.rules.contact import ALLOWED, BLOCKED, UNKNOWN, consent, opt_out_state

ASKED_NOT_TO_CALL = "asked_not_to_call"
STRICTNESS = {ALLOWED: 0, UNKNOWN: 1, BLOCKED: 2}


def parse_time(value: str | None) -> datetime | None:
    if not value:
        return None
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def bad_phone(phone: str | None) -> bool:
    digits = re.sub(r"\D", "", phone or "")
    return len(digits) not in (10, 11) or set(digits) == {"0"}


def _merge_snapshot(rows: list[dict]) -> dict:
    """Merge the copies of one member inside one snapshot."""
    # A re-sent record for the same page is a correction: the latest received wins.
    per_page = {}
    for row in sorted(rows, key=lambda r: r["ingested_at"]):
        per_page[row["page"]] = row["payload"]
    copies = sorted(
        per_page.values(),
        key=lambda p: (parse_time(p.get("last_contact_at")) or datetime.min.replace(tzinfo=timezone.utc),
                       json.dumps(p, sort_keys=True)))
    merged = dict(copies[-1])
    merged["open_gaps"] = sorted({g for c in copies for g in c.get("open_gaps") or []})
    merged["opt_out_state"] = max((opt_out_state(c.get("outreach_opt_out")) for c in copies),
                                  key=STRICTNESS.__getitem__)
    merged["deceased_date"] = min((c["deceased_date"] for c in copies if c.get("deceased_date")),
                                  default=None)
    return merged


def build(source_rows: list[dict], claims: list[dict], outcomes: list[dict],
          measure_year: int) -> dict:
    by_date: dict[date, list[dict]] = {}
    for row in source_rows:
        by_date.setdefault(row["snapshot_date"], []).append(row)
    snapshots = [(day, _merge_snapshot(by_date[day])) for day in sorted(by_date)]
    snapshot_date, latest = snapshots[-1]

    # For the same claim sent again with changes, keep the latest version.
    current_claims = {}
    for claim in sorted(claims, key=lambda c: c["ingested_at"]):
        current_claims[(claim["code"], claim["service_date"])] = claim
    gaps = [(day, set(s["open_gaps"])) for day, s in snapshots]
    col_status, col_source = col_e.evaluate(gaps, list(current_claims.values()), measure_year)
    cbp_status, cbp_source = cbp.evaluate(gaps, list(current_claims.values()), measure_year)

    contacts = [(parse_time(s.get("last_contact_at")), s.get("last_contact_outcome"))
                for _, s in snapshots]
    contacts += [(o["contacted_at"], o["outcome"]) for o in outcomes]
    contacts = sorted(((t, o or "") for t, o in contacts if t), key=lambda c: c)
    last_at, last_outcome = contacts[-1] if contacts else (None, None)
    reached = max((t for t, o in contacts if o == "reached"), default=None)

    # A reported death is never undone by a later snapshot that omits it.
    deceased = min((s["deceased_date"] for _, s in snapshots if s["deceased_date"]), default=None)
    state, reason = consent(
        deceased is not None,
        any(o["outcome"] == ASKED_NOT_TO_CALL for o in outcomes),
        latest["opt_out_state"])
    open_count = [col_status, cbp_status].count("OPEN")
    phone = latest.get("phone")

    return {
        "first_name": latest.get("first_name"), "last_name": latest.get("last_name"),
        "sex": latest.get("sex"), "birth_year": latest.get("birth_year"),
        "preferred_language": latest.get("preferred_language"), "phone": phone,
        "care_manager": latest.get("care_manager"), "risk_tier": latest.get("risk_tier") or 0,
        "col_e_status": col_status, "col_e_source": col_source,
        "cbp_status": cbp_status, "cbp_source": cbp_source,
        "open_gap_count": open_count, "consent": state, "consent_reason": reason,
        "deceased_date": date.fromisoformat(deceased) if deceased else None,
        "last_contact_at": last_at, "last_contact_outcome": last_outcome or None,
        "last_reached_at": reached,
        "phone_warning": bad_phone(phone) or last_outcome == "wrong_number",
        "in_worklist": state == ALLOWED and open_count > 0,
        "snapshot_date": snapshot_date,
    }
