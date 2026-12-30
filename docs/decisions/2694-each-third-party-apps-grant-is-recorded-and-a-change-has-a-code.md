# 2694. Each third-party App's grant is recorded, and a change has a code

Status: accepted. 2026-12-30, the Solution Architect; issue 401, part 4. Extends decisions 2622 and 2639: it records the grants 2622's Limits left unrecorded.

## Decision

| What | Decided |
|---|---|
| The record | `GRANTS` in `controller/consumers.py` holds each App outside the Factory's own, by slug, with its permissions and their levels, as trial P-39 read the organisation's installations (`trials/P-39.grants.json`, 2026-12-22). A desk read on 2026-12-30, not kept, found them unchanged. |
| Where it lives | In reviewed code, never in state carried from one pass to the next (decision 0002). |
| The code | `reviewer_grant_changed`: an installed App outside `own` whose permissions differ from its record. A permission added, removed, raised or lowered counts, and so does an App with no record. |
| The Factory's own | Every `combsmith-sf-` App, the trial author's included, is never held to the record. A caller passes them all as `own`. |
| Unread | Apps not read give `apps_unread` alone; no new unread code. |

Limits: an App recorded but no longer installed has no code here. The record is the organisation's grants of one day, so a Consumer in another organisation is held to them too. A slug is matched by its exact spelling. Each real change of a grant needs a pull request to clear the code. A non-reviewer App, such as a code scanner, is held to the record too. A recorded grant that writes security events still gives `app_writes_security_events`.

## Why

The design says the readiness check records what each third-party reviewer was granted and reports any change, since several can write to branches. Nothing recorded it. The comparison cannot tell a reviewer App from any other, so every App outside the Factory's own is held to the record, erring toward a code as 2639 does. A data file was rejected: it would need its own schema and example for one constant.

## Boundaries

| Boundary | Check |
|---|---|
| The record is the installations P-39 read, outside the Factory's Apps | `tests/test_consumers.py::Grants.test_the_recorded_grants_are_the_installations_p39_read_outside_the_factorys_apps`, `controller/consumers.py`; mutant: "a recorded level is raised" |
| An App with its recorded grant adds no code | `tests/test_consumers.py::Grants.test_an_app_with_its_recorded_grant_adds_no_code`, `controller/consumers.py`; mutant: "every App outside the Factory's own has changed its grant" |
| A permission added, removed, raised or lowered changes the grant | `tests/test_consumers.py::Grants.test_a_permission_added_removed_raised_or_lowered_changes_the_grant`, `controller/consumers.py`; mutant: "a grant is held by its permissions' names alone" |
| An App with no recorded grant changes it | `tests/test_consumers.py::Grants.test_an_app_with_no_recorded_grant_changes_it`, `controller/consumers.py`; mutant: "an App with no recorded grant is ready" |
| The Factory's own Apps are never held to the record | `tests/test_consumers.py::Grants.test_the_factorys_own_apps_are_never_held_to_the_record`, `controller/consumers.py`; mutant: "the Factory's own App is held to the recorded grants" |
