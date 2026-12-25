import logging
from datetime import date, datetime, timezone

from sqlalchemy import text

from app import config, logs
from app.db import tenant_session
from app.ingest import pipeline
from app.ingest.sources import FileSource
from conftest import claim, member


def load(make_tenant, files, members, claims=()):
    tenant_id, keys = make_tenant()
    pipeline.run(tenant_id, FileSource(files([members], claims)))
    return tenant_id, keys


def worklist(client, keys, **body):
    response = client.post("/worklist", json=body, headers=keys["care_manager"])
    assert response.status_code == 200, response.text
    return response.json()["items"]


def ids(items):
    return [i["mbr_id"] for i in items]


def test_priority_order_and_consent(client, make_tenant, files):
    _, keys = load(make_tenant, files, [
        member("LOW", risk_tier=1),
        member("HIGH-NEW", risk_tier=4, last_contact_at="2026-11-01T00:00:00Z"),
        member("HIGH-NEVER", risk_tier=4),
        member("HIGH-TWO", risk_tier=4, open_gaps=["CBP", "COL-E"]),
        member("OPTOUT", risk_tier=4, outreach_opt_out="yes"),
        member("BLANK", risk_tier=4, outreach_opt_out=""),
        member("DEAD", risk_tier=4, deceased_date="2026-01-01"),
        member("DONE", risk_tier=4)], [claim("DONE")])
    assert ids(worklist(client, keys)) == ["HIGH-TWO", "HIGH-NEVER", "HIGH-NEW", "LOW"]


def test_outcomes_change_the_worklist_and_persist(client, make_tenant, files):
    _, keys = load(make_tenant, files, [member("A", risk_tier=4), member("B", risk_tier=1)])
    first = worklist(client, keys)[0]
    url = f"/members/{first['id']}/outcomes"
    headers = {**keys["care_manager"], "Idempotency-Key": "call-1"}
    for _ in range(2):
        assert client.post(url, json={"outcome": "reached"}, headers=headers).status_code == 201
    assert ids(worklist(client, keys)) == ["B", "A"]
    assert ids(worklist(client, keys, recently_called="only")) == ["A"]
    detail = client.get(f"/members/{first['id']}", headers=keys["care_manager"]).json()
    assert [o["recorded_by"] for o in detail["outcomes"]] == ["care_manager"]

    client.post(url, json={"outcome": "asked_not_to_call"}, headers=keys["care_manager"])
    assert ids(worklist(client, keys)) == ["B"]
    detail = client.get(f"/members/{first['id']}", headers=keys["care_manager"]).json()
    assert detail["consent"] == "blocked" and detail["phone"] is None


def test_newer_vendor_file_cannot_undo_asked_not_to_call(client, make_tenant, files):
    tenant_id, keys = load(make_tenant, files, [member("A")])
    member_id = worklist(client, keys)[0]["id"]
    client.post(f"/members/{member_id}/outcomes", json={"outcome": "asked_not_to_call",
                "contacted_at": datetime.now(timezone.utc).isoformat()}, headers=keys["care_manager"])
    pipeline.run(tenant_id, FileSource(files([[member("A")]], snapshot="2026-12-19")))
    assert worklist(client, keys) == []


def test_one_tenant_cannot_reach_another(client, make_tenant, files):
    tenant_a, a = load(make_tenant, files, [member("SHARED-ID", first_name="Alpha")])
    tenant_b, b = load(make_tenant, files, [member("B-ONLY", first_name="Bravo")])
    a_id = worklist(client, a)[0]["id"]
    headers = b["care_manager"]
    assert client.get(f"/members/{a_id}", headers=headers).status_code == 404
    assert client.post(f"/members/{a_id}/outcomes", json={"outcome": "reached"},
                       headers=headers).status_code == 404
    found = client.post("/members/search", json={"text": "SHARED-ID"}, headers=headers).json()
    assert found["total"] == 0
    assert client.post("/members/search", json={"tenant_id": tenant_a},
                       headers=headers).status_code == 422
    # Row-Level Security: a query that forgets the tenant filter still sees only its own rows.
    with tenant_session(tenant_b) as session:
        for table in ("golden_member", "member_source"):
            assert set(session.execute(text(f"select tenant_id from {table}")).scalars()) == {tenant_b}


def test_roles(client, make_tenant, files):
    _, keys = load(make_tenant, files, [member("A")])
    assert client.post("/worklist", json={}).status_code == 401
    assert client.post("/worklist", json={}, headers={"X-API-Key": "wrong"}).status_code == 401
    assert client.post("/worklist", json={}, headers=keys["agent"]).status_code == 403
    assert client.post("/admin/ingest", headers=keys["care_manager"]).status_code == 403
    assert client.post("/members/search", json={}, headers=keys["agent"]).status_code == 200


def test_public_demo_sees_only_the_demo_tenant(client, make_tenant, files, monkeypatch):
    demo, _ = load(make_tenant, files, [member("DEMO")])
    load(make_tenant, files, [member("PRIVATE")])
    monkeypatch.setattr(config, "PUBLIC_DEMO_TENANT", demo)
    assert ids(client.post("/worklist", json={}).json()["items"]) == ["DEMO"]
    assert client.post("/admin/ingest").status_code == 403


def test_logs_and_errors_carry_no_phi(client, make_tenant, files, capsys):
    _, keys = load(make_tenant, files, [member("SECRET-ID", first_name="Zelda")])
    lines = []
    handler = logging.Handler()
    handler.emit = lambda record: lines.append(logs.JsonFormatter().format(record))
    logs.log.addHandler(handler)
    item = client.post("/members/search", json={"text": "Zelda"}, headers=keys["agent"]).json()["items"][0]
    client.get(f"/members/{item['id']}", headers=keys["agent"])
    bad = client.post("/members/search", json={"risk_tier": "Zelda"}, headers=keys["agent"])
    logs.log.removeHandler(handler)
    joined = "\n".join(lines)
    assert lines and "Zelda" not in joined and "SECRET-ID" not in joined and item["id"] not in joined
    assert "Zelda" not in bad.text


def test_table_view_is_admin_or_demo_only_and_tenant_scoped(client, make_tenant, files, monkeypatch):
    demo, keys = load(make_tenant, files, [member("MINE")])
    load(make_tenant, files, [member("THEIRS")])
    assert client.get("/admin/tables/claim").status_code == 401
    for role, status in (("care_manager", 403), ("agent", 403), ("admin", 200)):
        assert client.get("/admin/tables/golden_member", headers=keys[role]).status_code == status
    monkeypatch.setattr(config, "PUBLIC_DEMO_TENANT", demo)
    for name in client.get("/admin/tables").json():
        body = client.get(f"/admin/tables/{name}").text
        assert "THEIRS" not in body and "api_key_hash" not in body, name
    assert client.get("/admin/tables/tenant").json()["total"] == 1
    assert client.get("/admin/tables/pg_user").status_code == 404
    assert client.post("/admin/tables/claim").status_code == 405


def test_search_inside_the_worklist_keeps_consent(client, make_tenant, files):
    _, keys = load(make_tenant, files, [member("A", first_name="Zed"),
                                        member("B", first_name="Zed", outreach_opt_out="Y")])
    assert ids(worklist(client, keys, text="zed")) == ["A"]


def test_gap_closing_soon_counts_double(client, make_tenant, files, monkeypatch):
    # From 26 Dec 2026, COL-E (12 Jan) is under 30 days away and CBP (2 Feb) is not.
    monkeypatch.setattr(config, "TODAY", date(2026, 12, 26))
    _, keys = load(make_tenant, files, [
        member("A-CBP", open_gaps=["CBP"]),
        member("B-COL", open_gaps=["COL-E"]),                      # score 2
        member("C-BOTH", open_gaps=["CBP", "COL-E"]),              # score 3
        member("D-RISK", open_gaps=["CBP"], risk_tier=3),          # risk still comes first
        member("E-OTHER", open_gaps=["COL-E"], care_manager="Manager B")])
    # The existing call list is unchanged: B-COL still ties with A-CBP.
    assert ids(worklist(client, keys, care_manager="Manager A")) == ["D-RISK", "C-BOTH", "A-CBP", "B-COL"]
    assert "urgent_gaps" not in worklist(client, keys)[0]

    def todays():
        response = client.post("/worklist/today", json={"care_manager": "Manager A"},
                               headers=keys["care_manager"])
        assert response.status_code == 200, response.text
        return response.json()["items"]

    assert ids(todays()) == ["D-RISK", "C-BOTH", "B-COL", "A-CBP"]
    assert todays()[2]["urgent_gaps"] == ["COL-E"]
    monkeypatch.setattr(config, "TODAY_LIST_SIZE", 2)
    assert ids(todays()) == ["D-RISK", "C-BOTH"]
    monkeypatch.setattr(config, "TODAY_LIST_SIZE", 20)
    # After the last date it counts once again, so B-COL ties with A-CBP on score.
    monkeypatch.setattr(config, "TODAY", date(2027, 1, 13))
    assert ids(todays()) == ["D-RISK", "C-BOTH", "A-CBP", "B-COL"]
