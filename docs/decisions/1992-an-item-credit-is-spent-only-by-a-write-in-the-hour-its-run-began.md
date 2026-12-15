# 1992. An item credit is spent only by a write in the hour its Run began

Status: accepted. 2026-12-15, the Solution Architect ruled; issue 1982. Amends decision 0112's row "Read once" and decision 1966's row "An enqueue or a dequeue".

## Decision

| What | Decided |
|---|---|
| A credit | An enqueue's or a dequeue's credit on its item is stamped with when its Run began and carried in `reconciled` for `LATE`, an hour, past that, as before. |
| What spends it | A write of its act on its item made from that start to `LATE` after it. Each credit is spent once. Taken in order of time, each write spends the oldest credit it fits. |
| A time that cannot be read | A write whose time, or a credit whose Run's start, is not a time in the one format spends nothing, so the write is unmatched; such a credit is not carried. |
| `pass/1` | Unchanged. The credits of one Run share a stamp, and `count` says how many there are. |
| The queue App's account | `accounts.queue` stays unset until this change, issue 711's trial, and the trial of which account GitHub names on `removed_from_merge_queue` have all landed. |

The rule is in `controller/reconcile.py`, `_spent`.

Limits: the bound trusts the time GitHub gives an event. A second write of the same act on the same item, inside the hour of a credit, even one an earlier pass saw spent by a write now outside the window, is still matched to it. A Run's start is its making, so a wait in its lane counts against the hour: a false alarm, not a missed one.

## Why

A credit was kept for an hour after its Run began, but nothing bounded which write could spend it. Once the event it paid for left the window, a second event on the same item, seen in a later window, could spend it with no record of its own. That is one record standing behind two writes, which decision 0061 does not allow. Rejected: recording which credits were spent, which changes `pass/1`.

## Boundaries

| Boundary | Check |
|---|---|
| An item credit is spent only by a write on its item in the hour from when its Run began, and by none with no time | `tests/test_reconcile.py::Carried.test_an_item_credit_is_spent_only_by_a_write_in_the_hour_from_when_its_run_began`, `controller/reconcile.py`; mutant: "an item credit matches a write past its hour" |
| Each write, in order of time, spends the oldest credit it fits | `tests/test_reconcile.py::Carried.test_an_item_credit_is_spent_only_by_a_write_in_the_hour_from_when_its_run_began`, `controller/reconcile.py`; mutant: "a write is matched by its item in the order it was seen" |
| A credit whose Run's start is no time, or a carried stamp that names no day, is not kept | `tests/test_reconcile.py::Carried.test_an_item_credit_is_spent_only_by_a_write_in_the_hour_from_when_its_run_began`, `controller/reconcile.py`; mutant: "a credit whose Run began at no time is carried as begun now" |
