# 1577. A pass reads the outcomes of at most a hundred failed Runs

Status: accepted. 2026-12-04, the Solution Architect; issue 1492. Extends records 0039, 0049 and 1497.

## Decision

One read of the records reads at most `OUTCOMES`, 100, failed Runs' outcomes, the newest first by their start. An outcome kept from the pass records before is not read and does not count. `runs` in `adapters/records.py` holds the cap.

A failed Run past the cap has a null outcome, no mark, and leaves the list not whole, so the pass defers its acts.

A failed Run whose null outcome was read whole, or kept as none, is marked `outcome_read` (`schemas/run-record.schema.json`). `known` keeps a none once two records in a row hold it, each whole or marking it. A record from before the mark is read by the whole list alone, as before.

Limits:
- A pass with no carry defers for about N/100 passes, N its failed Runs, and twice that for Runs that left none.
- The cap is a constant, not configuration.

## Why

Without a carry, `runs` read every failed Run's outcome. On the poller's run 47441102951 that was 319 Runs and about 640 requests, with no bound; jobs and costs were capped at 50 already. A cap alone would never work off: `known` kept a none only from a whole list, and a capped list is never whole. Scoping the cap to open pull requests was rejected: "whole" must keep meaning every counted Run's outcome was read.

## Boundaries

| Boundary | Check |
|---|---|
| At most the cap is read, newest first; one older is unread and the list not whole | `tests/test_adapters.py::Records.test_at_most_a_hundred_failed_runs_outcomes_are_read_newest_first`, `adapters/records.py`, mutant: "the oldest failed Runs' outcomes are read first" |
| A kept outcome does not count toward the cap | `tests/test_adapters.py::Records.test_at_most_a_hundred_failed_runs_outcomes_are_read_newest_first`, `adapters/records.py`, mutant: "a kept outcome counts toward the most read" |
| A none is kept from two records that each mark it, not one | `tests/test_adapters.py::Records.test_at_most_a_hundred_failed_runs_outcomes_are_read_newest_first`, `tests/test_adapters.py::Records.test_an_outcome_is_read_once_and_kept_by_its_run_and_attempt`, `adapters/records.py`, mutant: "none read short is kept" |
| A run record marks a none only as true | `tests/test_adapters.py::Records.test_at_most_a_hundred_failed_runs_outcomes_are_read_newest_first`, `schemas/run-record.schema.json`, mutant: "a run record may say its outcome was not read" |
