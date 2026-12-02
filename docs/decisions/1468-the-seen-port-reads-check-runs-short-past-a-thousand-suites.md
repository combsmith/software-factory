# 1468. The seen port reads check runs short past a thousand suites

Status: accepted. 2026-12-02, the Factory Builder; issue 1464. Extends record 1465 and narrows a limit of record 1444.

## Decision

After it lists the check runs on a left pull request's head, the seen port counts the head's check suites. The read is whole only where that count can be read, is at most 1,000, and is at least one beside a listed run. Any other count leaves the read short. What was listed is still seen.

The count is read after the runs. A commit gains suites, and loses one only where a run is deleted, so a count of 1,000 or fewer then held when the runs were listed.

`_check_runs` and `SUITES` in `adapters/seen.py` hold the exact form.

Limits:
- A head past 1,000 suites always reads short, so its reconciliation calls a person; no older suite's runs are read.
- A suite deleted between the two reads can hide an older suite's runs; that takes write access to the repo's Actions.
- No trial yet shows that GitHub's count of a commit's suites is not itself capped at 1,000.
- The two reads share no snapshot: a count served from a view older than the runs' list is trusted.

## Why

GitHub lists the runs of a commit's latest 1,000 suites alone, and its count then matches what it listed, so the read looked whole. A Factory App's suite is often among the oldest, so its write could go unseen in silence. Reading each Factory App's suites by its id, as GitHub's docs suggest, was rejected: it takes a request for each App and each suite, where one count tells the read is short.

## Boundaries

| Boundary | Check |
|---|---|
| A head of 1,000 check suites reads whole; one of 1,001 reads short, with runs on one page, two or none | `tests/test_reconcile.py::SeenPort.test_a_left_items_check_runs_are_short_past_a_thousand_suites`, `adapters/seen.py`, mutant: "a left item's check runs are whole past a thousand suites" |
| A suite count not answered or refused leaves the read short | `tests/test_reconcile.py::SeenPort.test_a_left_items_check_runs_are_short_past_a_thousand_suites`, `adapters/seen.py`, mutant: "a left item's suites refused are counted" |
| A count of no suite beside a listed run, below 0, or not a number leaves the read short | `tests/test_reconcile.py::SeenPort.test_a_left_items_check_runs_are_short_past_a_thousand_suites`, `adapters/seen.py`, mutant: "a left item's listed run beside no suite counts" |
