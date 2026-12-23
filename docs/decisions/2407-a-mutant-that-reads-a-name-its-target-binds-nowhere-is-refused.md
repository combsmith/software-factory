# 2407. A mutant that reads a name its target binds nowhere is refused

Status: accepted. 2026-12-22, the Solution Architect; issue 2404. Extends decision 0027, which stands as it is.

## Decision

A mutant of a Python target is refused on the pull request when its mutated text does not parse, or reads a name its target binds nowhere. A name is bound at the module's top, by a global statement, in an enclosing scope, or as a builtin of `python3 -S`, as CI runs. `misnaming` in `tools/mutants.py` holds the exact form, read with `ast` and `symtable`, never compiled. What counts as a kill does not change.

Limits:
- Unseen: a missing attribute, a wrong arity, a name bound by `exec`, `globals()` or a star import, and errors only the compiler's last pass raises, such as a misplaced `return`.
- Unseen: a local read before it is bound. `del x` or a bare `x: int` binds `x`. From Python 3.12 a top-level comprehension's variable binds (PEP 709). A builtin newer than 3.9 passes on a newer Python.
- Refused though harmless: a read in code that never runs, a name only in an annotation never evaluated (a local's, or under `from __future__ import annotations`), a class body's implicit `__qualname__` or `__module__`, and code on a trailing indented comment line.
- The site half of the builtins row is held by the planted `exit` case alone, which fails only without `-S`.

## Why

A mutant that names a global its target lacks dies by NameError. `verdict` counts that as a kill, and decision 0027 confirms it, so its Boundary row holds no guard. Three such mutants in pull request 2403 were caught only by hand. At first run the check refused two of 14,913 mutants: one died by NameError, and one read a name only in dead code. Both were rewritten, so no list of exceptions is kept. Changing what counts as a kill was rejected: a NameError may be the rule's own failure.

## Boundaries

| Boundary | Check |
|---|---|
| A mutant that reads a name its target binds nowhere is refused | `tools/mutants.py`, `tests/test_tools.py::Mutants.test_a_mutant_that_reads_a_name_its_target_binds_nowhere_or_does_not_parse_is_refused`; mutant: "a mutant that reads a name its target binds nowhere is let through" |
| A mutant whose text does not parse is refused | `tools/mutants.py`, `tests/test_tools.py::Mutants.test_a_mutant_that_reads_a_name_its_target_binds_nowhere_or_does_not_parse_is_refused`; mutant: "a mutant that does not parse is let through" |
| A builtin a mutant reads is bound, but one site adds | `tools/mutants.py`, `tests/test_tools.py::Mutants.test_a_mutant_that_reads_a_name_its_target_binds_nowhere_or_does_not_parse_is_refused`; mutant: "a builtin a mutant reads is taken for a name its target lacks" |
| A name every module is given is bound | `tools/mutants.py`, `tests/test_tools.py::Mutants.test_a_mutant_that_reads_a_name_its_target_binds_nowhere_or_does_not_parse_is_refused`; mutant: "a name every module is given is taken for one its target lacks" |
| A target's lines are counted as ast counts them | `tools/mutants.py`, `tests/test_tools.py::Mutants.test_a_mutant_that_reads_a_name_its_target_binds_nowhere_or_does_not_parse_is_refused`; mutant: "the lines of a target are split as splitlines splits them" |
| `__annotations__` is not a name every module is given, on any Python, since 3.14 gives it to none (issue 2410) | `tools/mutants.py`, `tests/test_tools.py::Mutants.test_a_mutant_that_reads_a_name_its_target_binds_nowhere_or_does_not_parse_is_refused`; mutant: "__annotations__ is taken for a name every module is given" |
| A mutant whose statements read a name its target binds nowhere is refused, though the target read it there already (issue 2410) | `tools/mutants.py`, `tests/test_tools.py::Mutants.test_a_mutant_that_reads_a_name_its_target_binds_nowhere_or_does_not_parse_is_refused`; mutant: "a name the target already reads unbound hides a new read of it" |
| A mutant that reads only names its target binds is not refused (issue 2410) | `tools/mutants.py`, `tests/test_tools.py::Mutants.test_a_mutant_that_reads_a_name_its_target_binds_nowhere_or_does_not_parse_is_refused`; mutant: "a name the mutant reads is taken for one bound nowhere" |
