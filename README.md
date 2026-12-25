# caregap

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
- The screen will have a dropdown to view members who were recently called.

## Screen (UI)

We build the main service (backend) first, then a basic screen. The task says a call-list screen is not needed, so this is extra.

## What we cut

- **A full audit table for golden records.** History is derived from the source rows, so it cannot show exactly what a care manager saw on a given day if our rules change later.
- **`GET /members/{internal_id}/history`** is built only if time allows.
