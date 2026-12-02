# 1451. The mutant shards are dealt by what each mutant's tests weigh

Status: accepted. 2026-12-02, the Solution Architect; issue 1314. Extends record 0182: how its shards are dealt.

## Decision

`tools/mutants.py` deals the mutants among the shards by weight, not by count. A mutant weighs a run's start, `RUN_WEIGHT`, plus each test it names. `tools/mutants_of/weights.json` gives each test that took more than two seconds its measured tenths of a second. Any other test weighs `WEIGHT_FLOOR`.

The heaviest mutant is dealt first, to the lightest shard so far; ties go to the first. So the heaviest shard outweighs the lightest by no more than the heaviest mutant. Each shard keeps the mutants' order. No clock is read to deal.

`weight`, `deal` and `shard` in `tools/mutants.py` hold the exact form.

Limits:
- The weights were measured once, at a desk, by hand. A new slow test weighs the floor until they are measured again.
- A test under two seconds weighs the floor, a fifth of a second, whatever it takes.
- A killed mutant stops at its first failing test, so a class named whole weighs more than it costs.
- Runner speed varies from leg to leg. Two merge groups' shard times correlated at 0.39, and dealing cannot fix that part.
- The baseline's share is still dealt by count.

## Why

The first merge groups on 56 shards ran from 4.3 to 11.8 minutes a shard. The shards held equal counts, but a few mutants name tests of up to 67 seconds. Modelled from every named test's measured time and a second per run, the shards range from 911 to 929 seconds dealt by weight, against 807 to 1,064 by count. A clock read at deal time was rejected: the deal must be the same on every leg.

## Boundaries

| Boundary | Check |
|---|---|
| A mutant weighs its run's start and its named tests, by the weights or the floor | `tests/test_tools.py::Mutants.test_the_shards_are_dealt_by_the_weight_of_what_each_mutant_names`, `tools/mutants.py`, mutant: "a test the weights do not list weighs nothing" |
| The heaviest mutant is dealt first | `tests/test_tools.py::Mutants.test_the_shards_are_dealt_by_the_weight_of_what_each_mutant_names`, `tools/mutants.py`, mutant: "the shards are dealt in the mutants' order, not by weight" |
| The heaviest mutant goes to the lightest shard, never another | `tests/test_tools.py::Mutants.test_the_shards_are_dealt_by_the_weight_of_what_each_mutant_names`, `tools/mutants.py`, mutant: "a mutant is dealt to the heaviest shard" |
| Each shard keeps the mutants' order | `tests/test_tools.py::Mutants.test_the_shards_are_dealt_by_the_weight_of_what_each_mutant_names`, `tools/mutants.py`, mutant: "a shard loses the mutants' order" |
