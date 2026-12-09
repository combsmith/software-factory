# 1762. A pass that is its own re-run reads the records before it as unread

Status: accepted. 2026-12-08, the Solution Architect; issue 1750. Extends records 0043 and 1446.

## Decision

A pass whose attempt is not exactly the whole number 1 reads the pass records before it as unread (None). A bool, a float or an attempt that cannot be read counts as a re-run. The entry decides this once, right after it reads what started the pass. So the wait, the reads and the pass all see the same unread records.

Unread records already mean the whole read gap and an hour of advisory doubt. A re-run therefore waits three minutes and tells no advisory yes.

`records_before` in `controller/pass_.py` holds the exact form; `one_pass` in `controller/__main__.py` calls it.

Limits:
- A re-run of an older pass may list at its old place, so the next pass skips its record. That is not confirmed, and waits on its own trial.
- The port in `adapters/passes.py` does not make this pass's own re-run read as unread; the entry does.
- `started_by` still reads an attempt of 1.0 as a first attempt.

## Why

Trial P-83 found that while a re-run's attempt 2 runs, GitHub lists none of attempt 1's artifacts. Attempt 1 may have read, told advisory yeses and written, so its record is an unread fact. Before this, attempt 2 read the passes before attempt 1 and could read inside attempt 1's gap, against 0043's bound on every pass. Holding the limit in the port alone was rejected: the port reports what GitHub lists, and the Controller decides what that means. The cost is one read gap and an hour without an advisory yes, on a re-run only a person starts.

## Boundaries

| Boundary | Check |
|---|---|
| A re-run, a bool or float attempt, or one unread, reads the records before it as unread, even none; a first attempt keeps them | `tests/test_controller.py::Chain.test_a_pass_reads_no_sooner_than_three_minutes_after_the_last_pass_began_to_read`, `controller/pass_.py`, mutant: "a re-run's pass reads the records before it" |
| Through the entry, a re-run or a bool attempt waits the whole gap and tells no advisory yes; its first attempt with the same records does both | `tests/test_controller.py::Chain.test_a_pass_reads_no_sooner_than_three_minutes_after_the_last_pass_began_to_read`, `controller/__main__.py`, mutant: "the entry gives a re-run the records before it" |
