# 9999. The Runs cache reads the records behind a failed pass

Status: accepted. 2026-12-03, the Solution Architect and the Factory Builder; issue 1491, part 2. Extends records 1453 and 1493.

## Decision

When the last two pass records are unread, a pass reads the newest records behind them a second way, for its Runs cache alone. `behind` in `adapters/passes.py` reads the same page of runs and passes over any pass that lists no record, whatever its conclusion. It keeps two records at most. What it cannot read ends the reading and keeps what came before.

`read` in `controller/__main__.py` keeps the newest of them that are `pass/1` and earlier than the pass, dropping an older one that is not. It hands them to `records.known`, `records.begun` and `records.engines` only. `records` still returns None. The read gap, `passes_since`, the advisory yeses, the held doubts and the advisory costs are still told from the records alone, so a failed pass's yeses stay lost as record 1453 says.

The cache keys each Run by its id and when its attempt started. An outcome, a beginning and an engine's word are written once per attempt, so an older record only means fewer hits. A re-run starts at another time and is read fresh.

Limits:
- The pass still waits the whole read gap, 180 s.
- With no readable record behind, every Run is read fresh, as before.
- The second read costs one more listing and up to a hundred artifact reads.
- A newest record that is not a `pass/1`, or not earlier than the pass, empties the cache: it is read fresh.

## Why

On 2026-12-03 three timed-out passes sat in front of the records. Each pass behind them read about 1,232 Runs fresh, in 323 s against 28 s, timed out and recorded nothing, so the next pass did the same. Record 1453 is right to unread the chain there, but the cache needs no chain: its entries hold for their attempt whatever pass read them. Passing over the failed pass in `records` itself was rejected, since it would carry no yes the failed pass told.

## Boundaries

| Boundary | Check |
|---|---|
| The records behind a pass that lists none are read, two at most, and what cannot be read ends the reading | `tests/test_adapters.py::PassRecords.test_the_records_behind_a_pass_that_lists_none_are_read_for_the_cache`, `adapters/passes.py`, mutant: "the records behind a pass that lists none are not read" |
| They fill the Runs cache when the records are unread | `tests/test_controller.py::Entry.test_the_entry_gathers_what_reconciliation_reads`, `controller/__main__.py`, mutant: "the Runs cache keeps nothing behind a failed pass" |
| The advisory costs, the read gap, the chain and the yeses never read them | `tests/test_controller.py::Entry.test_the_entry_gathers_what_reconciliation_reads`, `controller/__main__.py`, mutant: "the advisory costs are read from the records behind a failed pass" |
