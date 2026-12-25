"""Gap status for one measure.

The files hold no clinical values, so status comes from the vendor's open_gaps list and
claims that say closes_gap. Each measure has its own module so real HEDIS logic can
replace it without touching the other.
"""
from datetime import date

OPEN, CLOSED = "OPEN", "CLOSED"


def evaluate_from_sources(code: str, snapshots: list[tuple[date, set[str]]], claims: list[dict],
                          measure_year: int) -> tuple[str | None, str | None]:
    """snapshots are (date, open codes) oldest first. Returns (status, what decided it)."""
    for claim in claims:
        if (claim["code"] == code and claim["note"] == "closes_gap"
                and claim["service_date"].year == measure_year):
            return CLOSED, "claim"
    if snapshots and code in snapshots[-1][1]:
        return OPEN, "vendor"
    if any(code in gaps for _, gaps in snapshots):
        return CLOSED, "vendor"
    return None, None
