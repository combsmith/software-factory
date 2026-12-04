# 1559. A check refuses a chain of names too long to follow

Status: accepted. 2026-12-04, the Factory Builder; issue 1551. Extends record 1552, whose third limit it lifts.

## Decision

A crafted file within the bound of `tools/walk.py` no longer crashes or stalls a check:

| Check | The file |
|---|---|
| `check_writes` | A chain of names deeper than the stack, `class A1(A0)` and on, or an import of an import, is a problem. It names the file the read began in. |
| `check_writes` | A group of names that are one another, `S1 = S0` and on, is joined once, not one link a pass. What the group sends is read once, not once for each name. |
| `check_trials` | A grounding whose literal holds a key no dict can hold, or a sum no float can hold, is one whose rules cannot be read. |

Limits:
- `check_writes` still walks a group's nodes once for each of its N names: N aliases filled by M lines cost about N·(N+M). 800 of each, 35 KB, take about 12 seconds. A crafted file can make it slow, never pass.
- `_changed` in `check_writes` follows `alias = req` one link a pass: 2,000 links take about 3 seconds.
- A chain of imports among the mutants' data files makes `_inert` recurse inside `_texting`, outside every file's read, so that problem names no file.
- The file named is the one whose read ran out of stack. It may only import the chain, so the chain to shorten may be in another file.

## Why

The reviews of issue 1544 found a chain of about 1,100 classes ends `check_writes` with `RecursionError`, and one of 1,000 assignments runs it for more than ten minutes. `ast.literal_eval` raises `TypeError` on `{[1]: 2}`, which `check_trials` did not catch. Each failed closed only by a crash or CI's timeout. A bound on each chain's length was rejected: the stack is that bound already.

## Boundaries

| Boundary | Check |
|---|---|
| The check of writes refuses a chain of classes too long to follow | `tests/test_tools.py::Writes.test_a_chain_of_classes_too_long_to_follow_cannot_be_read`, `tools/check_writes.py`, mutant: "a chain of names too deep to follow crashes the check" |
| The problem names the file the read began in | `tests/test_tools.py::Writes.test_a_chain_of_imports_too_long_to_follow_names_the_file_it_began_in`, `tools/check_writes.py`, mutant: "a chain of imports met in checking a file names no file" |
| A long chain of aliases is one container, read in one pass | `tests/test_tools.py::Writes.test_a_long_chain_of_aliases_is_one_container_read_in_one_pass`, `tools/check_writes.py`, mutant: "a chain of aliases is joined one link deep" |
| What a group of aliases sends is read once | `tests/test_tools.py::Writes.test_what_a_group_of_aliases_sends_is_read_once`, `tools/check_writes.py`, mutant: "what a group of aliases sends is read once a name" |
| The check of the trials refuses a grounding with a key no dict can hold | `tests/test_tools.py::Trials.test_a_grounding_with_a_key_no_dict_can_hold_is_refused`, `tools/check_trials.py`, mutant: "an unhashable key in the grounding crashes the check" |
