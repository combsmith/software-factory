# 9999. The simulator carries a deferral's start and count as the pass does

Status: accepted. 2026-12-02, the Factory Builder; issue 1457. Narrows a limit of records 1454 and 1461.

## Decision

Both simulated worlds now write `deferred_since` and `deferred_passes` on every pass, as `deferral` in `controller/pass_.py` does. A pass carries them, one pass more, while the last pass deferred on facts read short and the head is the same. Otherwise they start at that pass's time, at one. An issue has no head, so only a pass that did not defer starts its count again.

On one seed in thirteen, under faults, a list stays read short for 60 minutes and no tick is lost in that span. An invariant holds on every pass of every seed: a deferral on facts read short calls a person exactly when it has lasted past both Lifecycle bounds.

`deferral`, `recorded` and `has_lasted` in `sim/world.py`, and their twins in `sim/issues.py`, hold the exact form.

Limits:
- A lost tick restarts the chain of passes, so outside the seeded span a short read almost never lasts.
- The world tells a pull request's head by its content and last push, not by a commit.

## Why

The simulator wrote neither fact, so no simulated run reached `facts_incomplete_lasting`, and the invariants under faults said nothing about it. Random short reads alone never last 30 minutes, since lost ticks restart the chain. A seeded span gives the rule a fixed case without moving any other seed's draws.

## Boundaries

| Boundary | Check |
|---|---|
| A short read that lasts past both bounds calls a person in each world, on seeds 9 and 22; with no faults, never | `tests/test_simulator.py::Simulation.test_a_short_read_that_lasts_calls_a_person_in_each_world`, `sim/world.py`, mutant: "the pull request world carries no deferral" |
| On every pass, the call comes exactly when the world's own count says the deferral lasted | `tests/test_simulator.py::Simulation.test_a_short_read_that_lasts_calls_a_person_in_each_world`, `sim/world.py`, mutant: "the world's count of a lasting deferral takes a minute more" |
| An issue's deferral is carried while each pass defers on facts read short | `tests/test_simulator.py::Simulation.test_a_short_read_that_lasts_calls_a_person_in_each_world`, `sim/issues.py`, mutant: "the issue world carries no deferral" |
