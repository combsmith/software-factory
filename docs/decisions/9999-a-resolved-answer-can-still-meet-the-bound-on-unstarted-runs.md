# 9999. A resolved answer can still meet the bound on unstarted Runs

Status: accepted. 2027-01-02, the Solution Architect; issue 2763. Amends 2776 on its simulator row and its last two Limits, and 0214's row on a last read in the stale second.

## Decision

The Kernel is unchanged. What those records say of it is corrected.

| What | Decided |
|---|---|
| `adjudicating` to `held` by `factory` at `max_environment_runs_per_item` | Reached, so it leaves `HOLDS_UNREACHED`. A Lens's second thread, opened after the fix, waits behind an accepted one. Once the queue App resolves the first, the second asks for a fix, which the bound forbids |
| A quiet world that waits for a ruling | It merges, holds or waits for its author once every thread that waits is resolved. 2776 said after one resolution. `test_a_quiet_world_merges_or_stops_on_a_ceiling` resolves them one at a time |
| A pass on a stale `mergeable` of true (0214) | It may admit a review Run or a fix Run, resolve a Lens's thread, or enqueue. It admits no ruling Run |
| A ruling Run's Result | It is refused as `not_admitted` only where nothing in `harness/apply.py` answers first. An item that is closed, moved, paused, or held by its facts answers with its own code. One held at a ceiling still ends `not_admitted` |

Limits:
- The explorer makes two changes from each base, so this Hold is found because a base is set beside it. Another Hold called unreached could be missed the same way.

## Why

The reads of the change that added record 2776 made the Hold it called unreached. In the simulator's 300 seeds, 30 wait for a ruling and 12 of those name two to four threads. The test resolved all of them in one pass, so it never showed what one resolution leaves. Resolved one at a time, all 30 merge.

Letting the fix past the bound was left out: an outage would then have no end on one item.

## Boundaries

| Boundary | Check |
|---|---|
| The Hold is reached, and declared with its bound | `tests/test_transitions.py::Transitions.test_a_hold_no_person_makes_names_what_bounds_it`, `lifecycle/pull_request.json`; mutant: "a Hold at the bound apart from adjudicating by factory is undeclared" |
