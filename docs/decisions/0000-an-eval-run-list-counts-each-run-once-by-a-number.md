# 0000. An eval run list counts each run once, by a number

Status: accepted. 2026-12-31; issue 2678, part of issue 2654. Extends decision 2676: its guard reads a run list whole only by a number and each run once, and its "a commit is evaluated once" holds only as far as the guard sees.

## Decision

`runs_beside` in `adapters/candidate.py` reads the eval runs on a commit whole only where `total_count` is an int equal to the list's length and no run id is listed twice. Any other list stops a scheduled plan, `runs_unreadable`, before any credential, as a list read in part does.

Limits:
- A dispatch on the same commit that starts after a scheduled plan read the run list is not seen by it, so that commit is evaluated twice. The guard spares only the spend it can see; the second run costs, and its result stands beside the first.

## Why

A `true` count equals a list of one, and a list naming its own run twice counts none beside it, so either read as whole would admit a commit already evaluated.

## Boundaries

| Boundary | Check |
|---|---|
| A run list whose count is no int stops the plan | `tests/test_evals.py::EvalJob.test_a_scheduled_run_names_the_next_patch_and_stops_on_a_commit_released_or_evaluated`, `adapters/candidate.py`; mutant: "a list of eval runs whose count is no number is read" |
| A run list naming one run twice stops the plan | `tests/test_evals.py::EvalJob.test_a_scheduled_run_names_the_next_patch_and_stops_on_a_commit_released_or_evaluated`, `adapters/candidate.py`; mutant: "a list of eval runs naming one twice is read" |
