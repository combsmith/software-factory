# 1794. A one-item read stops the run list at its own item's creation

Status: accepted. 2026-12-08, the Solution Architect's ruling on issue 1742, part 2. Amends decision 1786's Limit on `harness/`'s one-item reads.

## Decision

| What | Decided |
|---|---|
| The floor | The read again (`harness/reread.py`) and the reader (`harness/read.py`) hand `records.runs` the earlier of their own item's creation and now less `BEHIND`, as 1786 derives it. |
| No floor | A creation unread or not a time: the whole list, as 1741 reads it. |
| Its read | The read again's creation read is its own stage, `pull`; GitHub not answering gives no floor, any other fault stops the act. The reader reads its head again after the snapshot. |

Limits: an act's floor can sit above its pass's, so its `runs_unnamed` and `runs_never_started` can count fewer than the pass did. An opening Run falls below the floor as in 1786, issue 1792.

## Why

Each Run read the whole list twice, in the reader and at the act, past 9,991 within months. One item's own Runs are all made after its creation, and `BEHIND` keeps the context's reads over other items' Runs.

## Boundaries

| Boundary | Check |
|---|---|
| The read again hands its own item's creation, now less `BEHIND` if earlier, or no floor where it is unread | `tests/test_steps.py::Reread.test_the_read_again_hands_its_own_items_creation_as_the_floor`, `harness/reread.py`; mutant: "the read again hands the run list no floor" |
| The reader hands its own item's creation as the floor | `tests/test_steps.py::Reader.test_the_reader_writes_the_tasks_inputs`, `harness/read.py`; mutant: "the reader hands the run list no floor" |
