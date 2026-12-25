import httpx
import pytest
from sqlalchemy import text

from app import config, worker
from app.db import tenant_session
from app.ingest import pipeline
from app.ingest.sources import FileSource, HttpSource
from conftest import claim, member


def dump(tenant_id):
    with tenant_session(tenant_id) as session:
        golden = session.execute(text(
            "select mbr_id, cbp_status, in_worklist, updated_at from golden_member order by mbr_id")).all()
        counts = [session.execute(text(f"select count(*) from {t}")).scalar()
                  for t in ("member_source", "claim", "golden_member")]
    return golden, counts


def test_reingest_changes_nothing(make_tenant, files):
    tenant_id, _ = make_tenant()
    directory = files([[member("M1")], [member("M2")]], [claim("M1"), claim("M1")])
    pipeline.run(tenant_id, FileSource(directory))
    first = dump(tenant_id)
    pipeline.run(tenant_id, FileSource(directory))
    assert dump(tenant_id) == first
    assert first[1] == [2, 1, 2]
    assert first[0][0].cbp_status == "CLOSED"


def test_older_file_loaded_last_does_not_win(make_tenant, files):
    tenant_id, _ = make_tenant()
    pipeline.run(tenant_id, FileSource(files([[member("M1", open_gaps=[])]], snapshot="2026-12-19")))
    pipeline.run(tenant_id, FileSource(files([[member("M1")]])))
    assert dump(tenant_id)[0][0].in_worklist is False


def test_resumes_at_the_failed_page(make_tenant, files):
    tenant_id, _ = make_tenant()
    directory = files([[member("M1")], [member("M2")], [member("M3")]], [claim("M3")])
    read = []

    class Source(FileSource):
        fail = True

        def members_page(self, page):
            if page == 3 and self.fail:
                raise RuntimeError("pod died")
            read.append(page)
            return super().members_page(page)

    source = Source(directory)
    with pytest.raises(RuntimeError):
        pipeline.run(tenant_id, source)
    assert dump(tenant_id)[1][2] == 2
    read.clear()
    source.fail = False
    pipeline.run(tenant_id, source)
    assert read == [1, 3]  # page 1 is read again only for the date and page count
    assert dump(tenant_id)[1] == [3, 1, 3]


def test_snapshot_change_mid_read_stops(make_tenant, files):
    tenant_id, _ = make_tenant()

    class Source(FileSource):
        def members_page(self, page):
            body = super().members_page(page)
            return body if page == 1 else {**body, "snapshot_date": "2026-12-19"}

    with pytest.raises(pipeline.SnapshotChanged):
        pipeline.run(tenant_id, Source(files([[member("M1")], [member("M2")]])))


def test_bad_record_is_set_aside(make_tenant, files):
    tenant_id, _ = make_tenant()
    pipeline.run(tenant_id, FileSource(files([[member("M1"), {"mbr_id": "M2"}]])))
    with tenant_session(tenant_id) as session:
        assert session.execute(text("select reason from ingest_reject")).scalar() == "open_gaps"
    assert dump(tenant_id)[1][2] == 1


def test_http_source_waits_on_429():
    answers = [httpx.Response(429, headers={"Retry-After": "7"}), httpx.Response(200, json={"data": []})]
    waits = []
    client = httpx.Client(base_url="http://vendor/v1/",
                          transport=httpx.MockTransport(lambda request: answers.pop(0)))
    assert HttpSource("", "", client=client, sleep=waits.append, min_interval=0).claims() == {"data": []}
    assert 7.0 in waits


def test_worker_loads_each_tenant_and_survives_one_failure(make_tenant, files, monkeypatch):
    tenant_id, _ = make_tenant()
    monkeypatch.setattr(config, "DATA_DIR", files([[member("M1")]]))
    assert worker.run_once(["no-such-tenant", tenant_id]) is False
    assert dump(tenant_id)[1][2] == 1


def test_run_left_running_by_a_killed_worker_is_resumed(make_tenant, files):
    tenant_id, _ = make_tenant()
    directory = files([[member("M1")], [member("M2")]])

    class Killed(BaseException):  # like a killed process: no clean-up runs
        pass

    class Source(FileSource):
        def members_page(self, page):
            if page == 2:
                raise Killed
            return super().members_page(page)

    with pytest.raises(Killed):
        pipeline.run(tenant_id, Source(directory))
    pipeline.run(tenant_id, FileSource(directory))
    with tenant_session(tenant_id) as session:
        assert session.execute(text("select status from ingest_run")).scalars().all() == ["done"]
    assert dump(tenant_id)[1][2] == 2
