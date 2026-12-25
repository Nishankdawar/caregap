from datetime import date, datetime, timezone

from app import golden
from conftest import claim, member

T0 = datetime(2026, 12, 20, tzinfo=timezone.utc)


def row(day="2026-12-09", page=1, received=T0, **changes):
    return {"snapshot_date": date.fromisoformat(day), "page": page, "ingested_at": received,
            "payload": member("M1", **changes)}


def closing(service_date="2026-12-11", note="closes_gap"):
    return {**claim("M1", note=note), "service_date": date.fromisoformat(service_date),
            "ingested_at": T0}


def build(rows, claims=(), outcomes=()):
    return golden.build(rows, list(claims), list(outcomes), 2026)


def test_newer_snapshot_wins_whatever_the_load_order():
    old, new = row(phone="1"), row("2026-12-19", phone="2", open_gaps=[])
    assert build([old, new]) == build([new, old])
    assert build([new, old])["phone"] == "2"
    assert build([new, old])["cbp_status"] == "CLOSED"


def test_closing_claim_beats_a_newer_snapshot():
    result = build([row("2026-12-19")], [closing()])
    assert (result["cbp_status"], result["cbp_source"], result["in_worklist"]) == ("CLOSED", "claim", False)


def test_claim_from_another_year_or_informational_changes_nothing():
    assert build([row()], [closing("2025-12-11")])["cbp_status"] == "OPEN"
    assert build([row()], [closing(note="informational")])["cbp_status"] == "OPEN"


def test_gap_relisted_after_vendor_closure_is_open_and_never_listed_is_blank():
    result = build([row(), row("2026-12-19", open_gaps=[]), row("2026-12-29")])
    assert result["cbp_status"] == "OPEN" and result["col_e_status"] is None


def test_two_copies_in_one_snapshot_take_the_stricter_answer():
    a, b = row(page=1, open_gaps=["CBP"]), row(page=4, outreach_opt_out="Y", open_gaps=["COL-E"])
    result = build([a, b])
    assert result == build([b, a])
    assert result["consent"] == "blocked" and result["open_gap_count"] == 2


def test_death_is_not_undone_by_a_later_snapshot():
    result = build([row(deceased_date="2026-11-01"), row("2026-12-19")])
    assert (result["consent"], result["consent_reason"], result["in_worklist"]) == ("blocked", "deceased", False)


def test_opt_out_spellings_and_blank():
    for value, expected in [("N", "allowed"), ("no", "allowed"), ("0", "allowed"), ("Y", "blocked"),
                            ("yes", "blocked"), ("1", "blocked"), ("", "unknown"), ("maybe", "unknown")]:
        assert build([row(outreach_opt_out=value)])["consent"] == expected, value


def test_latest_contact_compares_instants_across_offsets():
    result = build([row(last_contact_at="2026-10-02T15:48:00-05:00", last_contact_outcome="reached")],
                   outcomes=[{"contacted_at": datetime(2026, 10, 2, 20, 0, tzinfo=timezone.utc),
                              "outcome": "voicemail"}])
    assert result["last_contact_outcome"] == "reached"


def test_unusable_phone_numbers_are_flagged():
    for phone in ["", "N/A", "5550100", "(816) 555-01", "000-000-0000", None]:
        assert build([row(phone=phone)])["phone_warning"], phone
    assert not build([row(phone="(816) 555-0100")])["phone_warning"]
