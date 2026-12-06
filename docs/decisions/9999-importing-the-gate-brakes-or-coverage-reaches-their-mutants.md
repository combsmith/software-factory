# 9999. Importing the gate, brakes or coverage reaches their mutants

Status: accepted. 2026-12-06, the Factory Builder, on the Solution Architect's ruling of that day; issue 1635. Narrows record 1618's limit.

## Decision

On a merge group, a change to any file that imports `kernel/gate.py`, `kernel/brakes.py` or `kernel/coverage.py`, directly or through other files, reaches every mutant of that target. `BY_CALLERS` in `tools/reached.py` names the three. Every other target's mutants are reached as record 1618 holds.

Limits:
- A named test module's imports are still not followed. The daily full run catches what that misses, after the merge.
- The rule is not applied to every target. Measured at main 6aeff976, that would take a change to `harness/push.py` from 401 mutants to 7,894. Following every named test module's imports instead would bring most merge groups to about 10,000 of 13,804. Both were declined on cost.

## Why

These three are protected, but code a Role may push calls them: `kernel/derive.py` reads the gate, `kernel/decide.py` and `kernel/issue.py` call the brakes. Their mutants are killed end to end through `decide`. Yet a change to `kernel/derive.py` reached none of the gate's 32 mutants, and a change to `kernel/decide.py` reached none of the three targets' 151. So a push that routes around the gate never ran the mutants that would catch it. The rule adds about 150 mutants to a merge group that changes the Kernel or the harness.

## Boundaries

| Boundary | Check |
|---|---|
| A change to a file that imports the gate, brakes or coverage, even indirectly, reaches their mutants | `tests/test_tools.py::MutantSelection.test_the_mutants_of_the_gate_the_brakes_and_coverage_are_reached_by_any_file_that_imports_them`, `tools/reached.py`, mutant: "a file that imports the gate, the brakes or coverage reaches none of their mutants" |
