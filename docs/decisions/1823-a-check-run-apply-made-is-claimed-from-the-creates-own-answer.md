# 1823. A check run Apply made is claimed from the create's own answer

Status: accepted. 2026-12-09, the Solution Architect's ruling on issue 1754. Adds to record 0054, changing its row "What is claimed" for a Role's check run; record 0118 is the precedent.

## Decision

`_check` in `adapters/effects.py` holds the check run it made to GitHub's 201 answer to the create.

| What | Decided | Because |
|---|---|---|
| The read-back of a check run made here | The create's 201 answer, held to an id that is a whole number, `external_id`, name, `completed`, conclusion, head, the App's slug, as many annotations as were asked, and a node id. The key and each surface come from that answer | P-73: the 201 holds each field; L-41: a claim is GitHub's word, never the request's |
| The read by id | Not sent after a create. Still sent for a check run recovered from the list | P-91 and P-93: it answered 404 for a run GitHub took; nothing was just made on the recovered path |
| An answer that does not hold | `sent`, recorded `failed`, `not_read_back`; the Run ends `environment`, `effect_failed`, as before | Nothing is claimed that GitHub did not say |
| What is not changed | The list, `checked_twice`, one create a Run with no retry, the review, the comment, the status | No trial asks for more |

Limits: P-73, P-91 and P-93 were posted by `github-actions`, not the Factory's App. P-93 kept its 201 trimmed; P-73 kept it whole. No trial rules out a 201 whose body differs from what GitHub kept. Only Findings that do not gate ride on it, and reconciliation matches the check run by its node id.

## Why

A read by id right after the create could answer 404 for a check run GitHub had taken, so the Run failed and its annotations stayed on the head unclaimed. A later Run then posted them again. The 201 holds every field the read by id was held to, and `write_status` already takes its write's own answer as the read-back (0118). A retry or a wait was rejected: no trial bounds the lag.

## Boundaries

| Boundary | Check |
|---|---|
| A check run made here is claimed from the 201, with no read by id | `tests/test_apply.py::test_a_check_run_is_made_once_a_run_keyed_by_the_run`, `tests/test_apply.py::test_a_check_run_made_is_claimed_from_the_creates_answer_when_its_read_by_id_would_be_404`, `adapters/effects.py`; mutant: "a check run made here is read by its id again" |
| A 201 that does not hold every field claims nothing; a recovered run read by id as 404 claims nothing | `tests/test_apply.py::test_a_check_run_made_is_claimed_from_the_creates_answer_when_its_read_by_id_would_be_404`, `adapters/effects.py`; mutant: "a check run made here is claimed with no read-back" |
| Each of these rules has a mutant that a test kills; a recovered run is still read by its id | `tests/test_apply.py::test_a_check_run_made_is_claimed_from_the_creates_answer_when_its_read_by_id_would_be_404`, `adapters/effects.py`; mutant: "a check run recovered from the list is claimed unread" |
