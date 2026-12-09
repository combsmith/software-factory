# 9999. A run list's floor stands a Run's life behind each item's creation

Status: accepted. 2026-12-09, the Solution Architect ruled; issue 1792. Amends the opening-Run Limit of decisions 1786 and 1794.

## Decision

| What | Decided |
|---|---|
| The floor | The earlier of now less `BEHIND` and the oldest creation handed, less `LIFE`. It holds for every creation, whatever Role opens pull requests. |
| `LIFE` | 32 days: GitHub's 30 days of re-runs, which keep a Run's creation, then one attempt's 24 h in the queue and its jobs. |
| Where | `records.floor`, so the pass and 1794's one-item reads in `harness/read.py` and `harness/reread.py` all take it. |
| Struck | The Limit in 1786 and in 1794 that an opening Run falls below the floor. 1786's "No floor" row stands. |

`adapters/records.py::floor` holds the exact form. The Solution Architect ruled 31 days. The Run workflows' job timeouts sum to 73 minutes, so 31 days fails his own test, and the Factory Builder ruled 32.

Limits: the 30 days and the 24 h are GitHub's documented limits, not yet trialled. A Run pending longer falls below the floor. Its pull request is then one no Run names: under 0097 its branch binds it until the writer lands, and after that it is not whole, so the Kernel defers. The read again's unnamed Runs also stand `LIFE` behind. `harness/reread.py`'s `floor` docstring is stale until the next hand pull request there. A record is never edited (`tools/check_decisions.py`), so 1786 and 1794 keep their text and this record amends them.

## Why

An opening Run is dispatched on its issue before its pull request exists. When the issue went unlisted, the floor came from the pull request, the Run fell below it, and the pull request lost its binding unseen. Handing no floor while an opener is set was rejected: it brings back issue 1742's unbounded read for good. A fixed span behind each creation costs at most 32 more days of runs.

## Boundaries

| Boundary | Check |
|---|---|
| An opening Run made `LIFE` before its pull request is at the floor; one whose issue is unlisted is read and binds it | `tests/test_controller.py::Floor.test_an_opening_run_made_its_life_before_its_pull_request_is_at_the_floor`, `tests/test_adapters.py::Records.test_an_opening_run_made_before_its_pull_request_is_read_and_binds_it`, `adapters/records.py`; mutant: "the floor stands no Run's life behind the oldest creation" |
| `LIFE` spans 30 days, a day's queue and every Run job's timeout | `tests/test_controller.py::Floor.test_a_runs_life_spans_its_re_runs_and_one_attempt`, `adapters/records.py`; mutant: "a Run's life is a day short" |
