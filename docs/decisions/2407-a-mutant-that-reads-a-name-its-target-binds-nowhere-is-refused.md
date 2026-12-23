# 2407. A mutant that reads a name its target binds nowhere is refused

Status: accepted. 2026-12-22, the Solution Architect; issue 2404. Extends decision 0027, which stands as it is.

## Decision

A mutant of a Python target is refused on the pull request when its mutated text does not parse, or reads a name the target left bound. A name is bound at the module's top, by a global statement, in an enclosing scope, or as a builtin. `misnaming` in `tools/mutants.py` holds the exact form. It reads with `ast` and `symtable` and never compiles. What counts as a kill does not change.

Limits: a missing attribute, a call of the wrong arity, and a name bound by `exec`, `globals()` or a star import go unseen. So do errors only the compiler's last pass raises, such as a `return`, `break` or `continue` out of place. A local read before it is bound goes unseen too.

## Why

A mutant that names a global its target lacks dies by NameError. `verdict` counts that as a kill, and decision 0027's confirmation passes it, so its Boundary row holds no guard. Three such mutants in the first part of pull request 2403 were caught only by hand. When the check was first run, it refused two of the 14,913 mutants of Python targets, and both were rewritten, so no list of exceptions is kept. Changing what counts as a kill was rejected: a NameError can also be the rule's own failure.

## Boundaries

| Boundary | Check |
|---|---|
| A mutant that reads a name its target binds nowhere is refused | `tools/mutants.py`, `tests/test_tools.py::Mutants.test_a_mutant_that_reads_a_name_its_target_binds_nowhere_or_does_not_parse_is_refused`; mutant: "a mutant that reads a name its target binds nowhere is let through" |
| A mutant whose text does not parse is refused | `tools/mutants.py`, `tests/test_tools.py::Mutants.test_a_mutant_that_reads_a_name_its_target_binds_nowhere_or_does_not_parse_is_refused`; mutant: "a mutant that does not parse is let through" |
| A builtin a mutant reads is bound | `tools/mutants.py`, `tests/test_tools.py::Mutants.test_a_mutant_that_reads_a_name_its_target_binds_nowhere_or_does_not_parse_is_refused`; mutant: "a builtin a mutant reads is taken for a name its target lacks" |
