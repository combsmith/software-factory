# 1451. The mutant shards are dealt by what each mutant's tests weigh

Status: accepted. 2026-12-02, the Solution Architect; issue 1314. Extends record 0182: how its shards are dealt.

## Decision

`tools/mutants.py` deals the mutants among the shards by weight, not by count. A mutant weighs a run's start, `RUN_WEIGHT`, plus each test it names. `tools/mutants_of/weights.json` gives each test that took more than two seconds its measured tenths of a second. Any other test weighs `WEIGHT_FLOOR`.

The heaviest mutant is dealt first, to the lightest shard so far; ties go to the first. So the heaviest shard outweighs the lightest by no more than the heaviest mutant. Each shard keeps the mutants' order. No clock is read to deal.

`weight`, `deal` and `shard` in `tools/mutants.py` hold the exact form.

Limits:
- This balances the work, not the runners, which make most of the spread: two merge groups' shard times correlated at 0.39. It bounds no leg's time; the header's rule for a runner three times slower in `.github/workflows/verify.yml` stays the guard.
- The weights were measured once, at a desk. A new slow test weighs the floor. A stale weight can only unbalance the shards; a row no mutant names fails the weights' test.
- A test under two seconds weighs the floor, whatever it takes.
- A killed mutant stops at its first failing test, so a class named whole weighs more than it costs.
- The baseline's share is still dealt by count.

## Why

The first merge groups on 56 shards ran from 4.3 to 11.8 minutes a shard. The shards held equal counts, but a few mutants name tests of up to 67 seconds. Each named test was timed once in one process at a desk, and those over two seconds kept, rounded to tenths. Dealing by weight removes the shards' fixed imbalance, not the runners' noise. A clock read at deal time was rejected: every leg must deal alike. Re-measuring stays a desk script until a second re-measure is needed.

## Boundaries

| Boundary | Check |
|---|---|
| A mutant weighs its run's start and its named tests, by the weights or the floor | `tests/test_tools.py::Mutants.test_the_shards_are_dealt_by_the_weight_of_what_each_mutant_names`, `tools/mutants.py`, mutant: "a test the weights do not list weighs nothing" |
| The heaviest mutant is dealt first | `tests/test_tools.py::Mutants.test_the_shards_are_dealt_by_the_weight_of_what_each_mutant_names`, `tools/mutants.py`, mutant: "the shards are dealt in the mutants' order, not by weight" |
| The heaviest mutant goes to the lightest shard, never another | `tests/test_tools.py::Mutants.test_the_shards_are_dealt_by_the_weight_of_what_each_mutant_names`, `tools/mutants.py`, mutant: "a mutant is dealt to the heaviest shard" |
| Each shard keeps the mutants' order | `tests/test_tools.py::Mutants.test_the_shards_are_dealt_by_the_weight_of_what_each_mutant_names`, `tools/mutants.py`, mutant: "a shard loses the mutants' order" |
