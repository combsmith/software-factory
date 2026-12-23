# 2407. A mutant that reads a name its target binds nowhere is refused

Status: accepted. 2026-12-22, the Solution Architect; issue 2404. Extends decision 0027, which stands as it is.

## Decision

A mutant of a Python target is refused on the pull request when its mutated text does not parse, or reads a name its target binds nowhere. A name is bound at the module's top, by a global statement, in an enclosing scope, or as a builtin. The builtins are those of `python3 -S`, as CI runs: site's names are dropped. `misnaming` in `tools/mutants.py` holds the exact form, read with `ast` and `symtable`, never compiled. What counts as a kill does not change.

Limits: a missing attribute, a call of the wrong arity, and a name bound by `exec`, `globals()` or a star import go unseen. So do errors only the compiler's last pass raises, such as a `return`, `break` or `continue` out of place. A local read before it is bound goes unseen too, `del x` counts as binding `x`, and a builtin newer than Python 3.9, such as `anext`, passes on a newer Python.

Some mutants are refused though they cannot fail: a read in code that never runs, a name only in an annotation, a class body's implicit `__qualname__` or `__module__`, and code put on a trailing indented comment line.

## Why

A mutant that names a global its target lacks dies by NameError. `verdict` counts that as a kill, and decision 0027's confirmation passes it, so its Boundary row holds no guard. Three such mutants in the first part of pull request 2403 were caught only by hand. When the check was first run, it refused two of the 14,913 mutants of Python targets. One died by NameError. The other read a name only in code that never runs, and was rewritten to suit the check. No list of exceptions is kept. Changing what counts as a kill was rejected: a NameError may be the rule's own failure.

## Boundaries

| Boundary | Check |
|---|---|
| A mutant that reads a name its target binds nowhere is refused | `tools/mutants.py`, `tests/test_tools.py::Mutants.test_a_mutant_that_reads_a_name_its_target_binds_nowhere_or_does_not_parse_is_refused`; mutant: "a mutant that reads a name its target binds nowhere is let through" |
| A mutant whose text does not parse is refused | `tools/mutants.py`, `tests/test_tools.py::Mutants.test_a_mutant_that_reads_a_name_its_target_binds_nowhere_or_does_not_parse_is_refused`; mutant: "a mutant that does not parse is let through" |
| A builtin a mutant reads is bound, but one site adds | `tools/mutants.py`, `tests/test_tools.py::Mutants.test_a_mutant_that_reads_a_name_its_target_binds_nowhere_or_does_not_parse_is_refused`; mutant: "a builtin a mutant reads is taken for a name its target lacks" |
| A name every module is given is bound | `tools/mutants.py`, `tests/test_tools.py::Mutants.test_a_mutant_that_reads_a_name_its_target_binds_nowhere_or_does_not_parse_is_refused`; mutant: "a name every module is given is taken for one its target lacks" |
| A target's lines are counted as ast counts them | `tools/mutants.py`, `tests/test_tools.py::Mutants.test_a_mutant_that_reads_a_name_its_target_binds_nowhere_or_does_not_parse_is_refused`; mutant: "the lines of a target are split as splitlines splits them" |
