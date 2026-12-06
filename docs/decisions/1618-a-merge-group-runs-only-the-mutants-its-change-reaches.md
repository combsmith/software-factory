# 1618. A merge group runs only the mutants its change reaches

Status: accepted. 2026-12-05, the Maintainer, on the Solution Architect's two rulings of that day; issue 1583. Amends record 0182's merge-group row.

## Decision

On a merge group each shard still deals every mutant, then runs only those it holds that `tools/reached.py` selects from the group's base and head. Its baseline is then the tests its own mutants name, so a shard that runs nothing leaves no test unchecked. A shard that holds none of them passes. Any fault in the selection, of the payload, the clone, the diff or the tree, or any exception, runs every mutant of the shard. A daily run on main still runs every mutant. `tools/mutants.py` holds the form.

Limits:
- The head computes its own selection, as it runs its own runner (record 0023). A change to the selection or the runner reaches every mutant, but that guards an honest change only. A forged one is held as `tools/mutants.py` is now: both are reported paths, and the Lenses read the diff.
- A test module's own imports are not followed. The daily full run catches what this misses, after the merge.
- A shard whose selection fails runs every mutant it holds, and its share of the baseline of every mutant. If another shard's selection succeeds, a test may then go unchecked before its mutant runs. The tests legs still run every test.

## Why

Every merge group ran every mutant, about 13,600, and the shards grew by one every two weeks. Most of them break code the change never reached. A selection computed from the base was rejected: the head's runner can ignore what it is handed.

## Boundaries

| Boundary | Check |
|---|---|
| A shard runs only what the change reaches, passes when that is none, and runs every mutant on a fault | `tests/test_tools.py::MutantSelection.test_a_merge_group_runs_only_what_its_change_reaches_and_every_mutant_on_a_fault`, `tools/mutants.py`, mutant: "a fault in the selection runs no mutant" |
| The selection's own reads that fail run every mutant | `tests/test_tools.py::MutantSelection.test_the_change_is_read_from_the_merge_group_or_every_mutant_runs`, `tools/reached.py`, mutant: "a change the selection reads is not applied" |
