# 1822. An unnamed Run's own creation is a floor as it is

Status: accepted. 2026-12-09, the Solution Architect ruled; issue 1819. Amends decisions 1813 and 1794: a Run's life stands behind an item's creation only.

## Decision

| What | Decided |
|---|---|
| The floor | The earliest of now less `BEHIND`, each item's creation less `LIFE`, and each Run's creation as it is. Any of them not a time gives no floor. |
| The act's floor | The read again (`harness/reread.py`) hands its pull request's creation as the item and its pass's unnamed Runs' creations as Runs. |

`adapters/records.py::floor` holds the exact form. The floor comments in `harness/read.py` and `harness/reread.py` now say what the code does.

Limits: the 35 days of `LIFE` is counted from a run's creation. A run re-run late is not covered if GitHub counts it per attempt; it falls below the floor as 1813's Limit says. Issue 1818 asks a canary trial which way GitHub counts.

## Why

`LIFE` stands behind an item's creation so the read reaches the item's opening Run, made before it. An unnamed Run's creation is itself what the read must reach, so 35 days behind it buy nothing. Since 1813 they lengthened every read again: the test's floor moved from June 1 to April 27, and at the `SLICES` cap the act would refuse a Task its pass admitted.

## Boundaries

| Boundary | Check |
|---|---|
| A Run's own creation is the floor as it is, and one not a time gives none | `tests/test_controller.py::Floor.test_a_runs_own_creation_is_the_floor_as_it_is`, `adapters/records.py`; mutant: "a Run's own creation stands a Run's life behind" |
| The read again hands its unnamed Runs as Runs, not as items | `tests/test_steps.py::Reread.test_the_read_again_reads_down_to_the_unnamed_runs_its_pass_counted`, `harness/reread.py`; mutant: "the read again hands its unnamed Runs as items" |
