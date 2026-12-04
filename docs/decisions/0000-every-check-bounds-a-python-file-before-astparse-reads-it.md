# 0000. Every check bounds a Python file before ast.parse reads it

Status: accepted. 2026-12-04, the Factory Builder; issue 1544. Extends record 1548, whose first limit it lifts.

## Decision

`parse` in `tools/walk.py` is also how `tools/check_writes.py`, `tools/check_authority.py`, `tools/check_release.py`, `tools/check_trials.py` and `tools/context_eval.py` read Python. Each reads a file past the bound as one it cannot read:

| Reader | A file past the bound |
|---|---|
| `check_writes` and `check_release` | Named as a problem: what it writes or imports cannot be told. |
| `check_authority` | Read as missing. A Role named to open pull requests waits on any adapter that cannot be read. |
| `check_trials` | Its grounding cannot be read, so the rules cannot be. |
| `context_eval` | The agent's file of mutants is put back, and the change recorded. It does the same where `ast.dump` raises `RecursionError`. |

Limits:
- `tools/check_decisions.py` keeps its own count before `ast.parse` (record 1534); `tools/verify.py` parses one fixed line.
- The tests still call `ast.parse` on the repo's own files. A crash there fails the run, so it fails closed.
- `check_writes` can still recurse too deep, or run for minutes, on a long chain of names or assignments. `check_trials` can raise `TypeError` on a crafted grounding (issue 1551).

## Why

A crafted file in a pull request could make `check_writes`, a protected check that reads every file outside `tests/`, crash with no verdict on Python 3.9.6, or raise `RecursionError` on 3.12. `check_release` did not catch even a plain `SyntaxError`. One bounded reader for every check was chosen over a bound in each.

## Boundaries

| Boundary | Check |
|---|---|
| The check of writes refuses a file too deep for `ast.parse` | `tests/test_tools.py::Writes.test_a_file_too_deep_for_ast_parse_cannot_be_read`, `tools/check_writes.py`, mutant: "a file the check of writes reads is handed to ast.parse unbounded" |
| The check of authority reads a file too deep for `ast.parse` as missing | `tests/test_tools.py::Authority.test_a_file_too_deep_for_ast_parse_is_read_as_one_that_cannot_be`, `tools/check_authority.py`, mutant: "a file the check of authority reads is handed to ast.parse unbounded" |
| A Role named to open pull requests waits on an adapter that cannot be read | `tests/test_tools.py::Authority.test_a_file_too_deep_for_ast_parse_is_read_as_one_that_cannot_be`, `tools/check_authority.py`, mutant: "an adapter that cannot be read opens nothing" |
| The check of the Release refuses a rule too deep for `ast.parse` | `tests/test_release.py::Points.test_a_rule_too_deep_for_ast_parse_cannot_be_read`, `tools/check_release.py`, mutant: "a rule is handed to ast.parse unbounded" |
| The check of the trials cannot read a grounding too deep for `ast.parse` | `tests/test_tools.py::Trials.test_a_grounding_too_deep_for_ast_parse_cannot_be_read`, `tools/check_trials.py`, mutant: "the grounding is handed to ast.parse unbounded" |
| The context's test puts back a file of mutants too deep to parse or dump | `tests/test_tools.py::ContextEval.test_a_file_of_mutants_too_deep_to_read_is_put_back`, `tools/context_eval.py`, mutant: "a file of mutants is handed to ast.parse unbounded" |
