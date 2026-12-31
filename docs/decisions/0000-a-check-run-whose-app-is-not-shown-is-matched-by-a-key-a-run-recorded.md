# 0000. A check run whose App is not shown is matched by a key a Run recorded

Status: accepted. 2026-12-31, the Solution Architect; issue 2705. Amends the Reconciliation row of decision 0181.

## Decision

A check run whose App is null leaves what was seen whole when its node id is a key a Run recorded. It is then that Run's write. The key is a Role's `create_check_run` Effect that landed, or an advisory Lens's `shown` or `token_not_revoked` key. Any other check run with a null App still leaves reconciliation short. It raises `reconciliation_unreadable`, never `write_unmatched`. Decision 0224's promise holds again: its key matches the Lens's check run.

`adapters/seen.py` hands such a run on as `unshown`, in the same window as a shown App's. A REST `"app": null` counts as null, but a missing App or one that is no object does not. `controller/reconcile.py` matches it. A Role named `unshown` leaves no identity known.

Limits:
- A check run's start is set by whoever posts it. One backdated before the window is not reconciled, whether its App is shown or not.
- A matched check run edited later keeps its key, and the edit is not reconciled, as with any write. Whoever holds a Factory App's key posts as the Factory.

## Why

The Factory's Apps are private, so the Controller sees the App of a Role's or a Lens's check run as null. Each open pull request with an advisory check run read short, so every pass was short, and no hand approval was judged (alert issue 2045). A node id is set by GitHub, so no other App can post one a Run recorded. The test of decision 0224 had hidden the conflict by telling the write as pr-review's.

## Boundaries

| Boundary | Check |
|---|---|
| A null-App check run is whole only by a key a Run recorded, in the window, over GraphQL or REST | `tests/test_reconcile.py::test_a_check_run_whose_app_is_not_shown_is_whole_only_by_a_key_a_run_recorded`, `adapters/seen.py`, mutant: "a check run whose App was not shown is handed on from before the window" |
| Only a Role's or a Lens's check run key matches it; any other leaves reconciliation short | `tests/test_reconcile.py::test_a_check_run_whose_app_is_not_shown_is_matched_only_by_a_key_a_run_recorded`, `controller/reconcile.py`, mutant: "a check run whose App was not shown is matched to any key recorded" |
| A Lens's check run whose App is null is matched to the key its Run recorded, and one under no recorded key is short | `tests/test_reconcile.py::test_an_advisory_lenss_check_run_is_matched_to_the_key_its_run_recorded`, `controller/reconcile.py`, mutant: "a check run whose App was not shown and no Run recorded leaves reconciliation whole" |
| A left item's REST App is null only when given as null | `tests/test_reconcile.py::test_an_item_that_left_the_open_list_has_its_timeline_read_here`, `adapters/seen.py`, mutant: "a left item's check run with no App is read as one not shown" |
| A Role named `unshown` leaves no identity known | `tests/test_reconcile.py::test_a_check_run_whose_app_is_not_shown_is_matched_only_by_a_key_a_run_recorded`, `controller/reconcile.py`, mutant: "a Role named as what reads an App not shown is told from one" |
