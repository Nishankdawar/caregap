# caregap

A backend that merges member exports and a claims feed into one record per member, and serves a consent-aware call list.

**Live:** https://caregap.3-7-232-173.sslip.io (open demo, no sign-in, synthetic data). Try `/health`, `/ready`, `/admin/status`, or the API pages at `/docs`.

The demo shows one tenant and can record call results. Loading data and the second tenant need an API key.

**Screen:** the live address opens the call list, member search, member page with call results, and a status view. Source is in `ui/` (Next.js, TypeScript, Tailwind, shadcn/ui), built to static files and served by the API.

**Design diagram:** [`system-design.html`](system-design.html) shows the whole system and each flow (download it and open it in a browser).

## How to run

```bash
cp .env.example .env                 # set the two passwords
mkdir -p data                        # copy members_page_*.json and recent_claims.json here
docker compose up -d --build
docker compose exec app python -m app.cli add-tenant lake-country "Lake Country"
docker compose exec app python -m app.cli add-user lake-country Admin admin   # prints the API key
docker compose exec app python -m app.cli ingest lake-country
curl -X POST localhost:4287/worklist -H "X-API-Key: <key>" -H "Content-Type: application/json" -d '{}'
```

Set `PUBLIC_DEMO_TENANT=lake-country` in `.env` to open that tenant without a key. Use it with synthetic data only.

Tests need a local Postgres:

```bash
docker run -d -e POSTGRES_USER=caregap -e POSTGRES_PASSWORD=test -e POSTGRES_DB=caregap -p 127.0.0.1:5433:5432 postgres:16-alpine
pip install -r requirements-dev.txt && python -m pytest
```

## Automatic loading

A separate `worker` container loads data at start and then every hour (`INGEST_TENANTS`, `INGEST_INTERVAL_MINUTES`). Each step (claims, then each member page) saves its rows, golden records and checkpoint in one transaction. If the worker dies, Docker restarts it and the unfinished run continues from the first step without a checkpoint. The screen shows the result, time and record counts of recent loads.

## Admin view

The **Admin view** tab shows every table, read-only, for your own tenant (`GET /admin/tables`, `GET /admin/tables/{name}`). Key hashes are never shown. It is meant for **admins only**. In the public demo it is deliberately open without sign-in; with the demo switch off, it needs an admin key. It shows raw vendor rows, including phone numbers of members who must not be called.

## API

**Swagger page:** https://caregap.3-7-232-173.sslip.io/docs (try the calls in the browser). The same spec is saved in [`docs/openapi.json`](docs/openapi.json); refresh it with `python -m app.export_openapi`.

| Call | Does | Who |
|---|---|---|
| `GET /health`, `GET /ready` | is it up, can it reach the database | anyone |
| `GET /members/{id}` | one member with claims and call results | all roles |
| `POST /members/search` | by name, member ID, care manager, gap, risk tier | all roles |
| `POST /worklist` | call list, optionally per care manager or searched by name or ID | care manager, admin |
| `POST /members/{id}/outcomes` | record a call result (`Idempotency-Key` header supported) | care manager, admin |
| `POST /admin/ingest`, `GET /admin/status` | load data, see counts and runs | admin (status: also care manager) |

`{id}` is an internal random ID, so URLs carry no member details.

## Measured speed

1000 requests per row against the deployed service on a shared 2-CPU server, with the load tool on the same server (`tests/load.py`).

| Call | Requests at once | p95 |
|---|---|---|
| Member lookup | 1 | 25 ms |
| Member lookup | 10 (about 100/s) | 155 ms |
| Member lookup | 25 | **411 ms, misses the 200 ms target** |
| Call list | 10 | 184 ms |
| Call list | 25 | **541 ms, misses the target** |

The target holds up to about 100 requests per second here. Beyond that it needs more CPU or more app copies.

## Data issues found

- `outreach_opt_out` is written seven ways (`Y`, `yes`, `1`, `N`, `no`, `0`, blank). 23 of 112 are blank.
- `last_contact_at` mixes UTC and local offsets. 15 members have never been contacted. 2 contacts are dated after the snapshot.
- 23 last outcomes are `wrong_number`. 5 phone values are unusable (all zeros, cut off, 7 digits, `N/A`, blank) and are flagged. Several members share numbers.
- No blood pressure readings or procedure codes, so measures cannot be calculated from clinical values.
- All 4 `closes_gap` claims are dated after the snapshot, so the member list still shows those gaps open.
- No deceased members in these files (the rule is tested with made-up records).

## Scaling to 5M members per tenant

*Design only; today one job loads everything.*

**Limit:** at 25 members per page and 3 requests a second, one full member read takes 200,000 pages, about 18.5 hours.

- **Two jobs:** claims every hour; member pages continuously. They share one rate limiter, claims first.
- **Save first:** each raw page is stored in PostgreSQL as `PENDING`.
- **Queue:** that table is the queue. Worker pods take pages with row locks (`FOR UPDATE SKIP LOCKED`), rebuild golden records and mark `SUCCESS` in one transaction.
- **Backpressure:** a fixed number of workers; fetching pauses when too many pages wait.
- **Pod dies:** its lock is released and the page stays `PENDING` for another worker. Fetching resumes from the last checkpoint. Repeating work changes nothing. After 5 attempts a page becomes `FAILED` and raises an alert.
- **Consent:** members who are opted out or deceased are blocked as soon as a page is saved.
- **Move to SQS** if work arrives much faster, such as a bulk file.
- **Reads:** indexes and read replicas; Redis for member lookups only if measurements need it, cleared on every change.
- **Dashboards:** waiting and failed pages, oldest page age, last successful load, errors, p95 latency.

**Store: PostgreSQL**, partitioned by tenant. It keeps transactions and Row-Level Security. **It gives up** easy write scaling (one primary) and fast large reports; replicas can lag.

**Assumptions:** data is wanted hourly; with today's API only claims can meet this. The claims feed covers at least 24 hours. Member data changes at most daily.

## AI-usage note

**Tools:** Claude Code (Claude Sonnet 5.6) inspected the data, proposed designs, wrote code, tests and documents, and deployed.

**Output I rejected:** its scaling plan relied on a bulk file and "changed since" feed. The brief gives only two endpoints, so the design was redone.

**A design choice I changed:** it suggested a new history table. The source tables already keep past data, so history can be derived from them.

**What I did myself:** inspected the JSON files with AI help; decided the raw-data tables, checkpoints, golden member table, outcome updates and background jobs; set consent, permission, call and refresh rules; chose database-first ingestion with PostgreSQL as the queue; provided the server and repository; reviewed the screen and diagrams.

## Assumptions

- **Blank `outreach_opt_out` means do not contact.** The data notes do not say what blank means, so consent is treated as unknown and the member is left off the worklist. This affects 23 of the 112 members in the provided files. They are kept in the system and counted for consent review.
- **`risk_tier` 4 is the highest risk.** The data notes call it a "risk stratification level" (values 1 to 4) without giving a direction. Members with a higher tier are listed first in the worklist.
- **History comes from the source rows.** `member_source` and `claim` rows are never overwritten and carry `ingested_at`. The same record arriving with different content is stored as a new version. There is no separate history table for golden records.

### Health checks

A "claim" is a record of a visit or test that a doctor or clinic sends to the health plan.

- A check is **pending** when the vendor's member list says so. It is **done** if a 2026 claim says `closes_gap`. We do not work it out from test readings, because the files have none.
- If the claim and the member list disagree, we trust the claim. The list may not be updated yet.
- If a check was pending and is missing from a newer list, we treat it as done. If it comes back on a later list, it is pending again.
- If we never saw a check on the list, we show `–`, not "done". The person may never have needed it.
- A claim marked `informational` changes nothing.

### Whom to call first

- Higher risk first. Then the person with more pending checks. Then the person we have not spoken to for the longest (never contacted comes first).
- A wrong number last time does not remove the person. They stay on the list with a warning.

### Loading the data

- The vendor's data does not change while we are reading it. If `snapshot_date` (the date of the data) differs between pages, we stop loading.
- If the same person appears twice in one load: if either copy says "do not call", we do not call. If either says a check is pending, it is pending. For other details, we use the copy with the most recent contact.
- If the same record is sent again with changes and the same date, we treat it as a correction and use the newest one received. We keep the old one too.

### Safety and files

- Each user has a secret key, like a password. It tells us which organisation they belong to and what they are allowed to do.
- The vendor's web address is not real, so we load the data from the provided files.

## Contact rules

A member appears on the worklist only if contact is `allowed` and they have at least one open gap.

Rules are checked in this order, and the first match wins:

| Situation | Contact | Reason |
|---|---|---|
| `deceased_date` has a value | blocked | deceased |
| The person asked us not to call (recorded after a call) | blocked | opted out |
| `outreach_opt_out` is `Y`, `yes` or `1` | blocked | opted out |
| `outreach_opt_out` is blank | unknown | consent not recorded, so we do not call until someone confirms |
| `outreach_opt_out` is `N`, `no` or `0` | allowed | none |

Any other `outreach_opt_out` value is treated like blank.

## Login and permission rules

- A **tenant** is an organisation (a health plan). Each care manager and each member belongs to one tenant.
- Each care manager has **their own login**, linked to their tenant.
- A care manager can see **all members in their own tenant**.
- A care manager can record a call result for **any member in their own tenant**, so colleagues can cover for each other. We save who recorded it.
- Nobody can see or change another tenant's data.

## Call result rules

- A care manager can record: **reached**, **voicemail**, **no answer**, **wrong number** or **asked not to be called**.
- **Asked not to be called:** the person is removed from the call list at once. A newer vendor list saying they can be called does not undo this.
- **Reached:** the person stays on the list while a check is pending, but moves below the others for 7 days, so they are not called again right away. **The 7 days is our own assumption.**
- The call list can show all, only recently called, or hide them (`recently_called`).

## Today's 20 and closing windows

- **Today's 20** (`POST /worklist/today`) is up to 20 people from one care manager's call list. 20 is a cap, not a quota.
- `app/rules/measure_windows.csv` gives the last date each check can be closed. A pending check ending in **under 30 days** counts as 2 instead of 1 in the "more pending checks" step. Risk and the recent-contact rule keep their places. The existing call list is **unchanged**, so both views can be compared.
- **Assumption:** after its last date a check can no longer be closed, so it is not urgent and counts as 1. It is **not** removed from the list.
- The order is worked out on every read and never stored, so saved records need no rebuild.
- Settings: `URGENT_WINDOW_DAYS` (default 30) and `TODAY` (default: the real date in UTC).

## Screen (UI)

We built the main service (backend) first, then a basic screen. The task says a call-list screen is not needed, so this is extra.

## What we cut

- **Not built:** `/metrics`, a merge audit trail, API key expiry, rate limiting on our API, and a way to confirm consent for blank records.
- **Live vendor API:** the address is fictional, so the deployed service loads files. The HTTP client is tested against a mock only.
- **A full audit table for golden records.** History is derived from the source rows, so it cannot show exactly what a care manager saw on a given day if our rules change later.
- **A history endpoint.** Source rows keep the history; a member's page shows claims and call results.
