# 1559. A check refuses a chain of names too long to follow

Status: accepted. 2026-12-04, the Factory Builder; issue 1551. Extends record 1552, whose third limit it lifts.

## Decision

A crafted file within the bound of `tools/walk.py` no longer crashes or stalls a check:

| Check | The file |
|---|---|
| `check_writes` | A chain of names deeper than the stack, `class A1(A0)` and on, is named as a problem: what the repo writes cannot be read. |
| `check_writes` | A group of names that are one another, `S1 = S0` and on, is joined once, not one link a pass. |
| `check_trials` | A grounding whose literal holds a key no dict can hold is one whose rules cannot be read. |

Limits:
- `check_writes` still reads each name of such a group through all the group holds, so 3,000 names take about 13 seconds. A crafted file can make it slow, never pass.
- The problem does not name the file that holds the chain.

## Why

The reviews of issue 1544 found a chain of about 1,100 classes ends `check_writes` with `RecursionError`, and one of 1,000 assignments runs it for more than ten minutes. `ast.literal_eval` raises `TypeError` on `{[1]: 2}`, which `check_trials` did not catch. Each failed closed only by a crash or CI's timeout. A bound on each chain's length was rejected: the stack is that bound already.

## Boundaries

| Boundary | Check |
|---|---|
| The check of writes refuses a chain of classes too long to follow | `tests/test_tools.py::Writes.test_a_chain_of_classes_too_long_to_follow_cannot_be_read`, `tools/check_writes.py`, mutant: "a chain of names too deep to follow crashes the check" |
| A long chain of aliases is one container, read in one pass | `tests/test_tools.py::Writes.test_a_long_chain_of_aliases_is_one_container_read_in_one_pass`, `tools/check_writes.py`, mutant: "a chain of aliases is joined one link deep" |
| The check of the trials refuses a grounding with a key no dict can hold | `tests/test_tools.py::Trials.test_a_grounding_with_a_key_no_dict_can_hold_is_refused`, `tools/check_trials.py`, mutant: "an unhashable key in the grounding crashes the check" |
