# 1637. The tests' imports reach the mutants of the gate, brakes and coverage

Status: accepted. 2026-12-06, the Factory Builder, on the Solution Architect's ruling of that day; issue 1635. Narrows record 1618's limit on test imports.

## Decision

On a merge group, a mutant of `kernel/gate.py`, `kernel/brakes.py` or `kernel/coverage.py` is reached by a change to any file that a test module it names imports, directly or through other files. `FOLLOWED` in `tools/reached.py` names the three.

Limits:
- The graph is the head's. A changed file that drops its import of a target is still reached through the named test modules, which import its callers (`kernel/decide.py`, `kernel/issue.py`, `harness/apply.py`). A push that changes both a test module's imports and the chain below it escapes the chain, but the test module's own change still reaches the mutants it names.
- A named test module's load by name is not followed.
- A caller that no named test loads is neither reached nor guarded by these mutants: `kernel/issue.py`'s use of the gate is one (issue 1640).
- For every other target, a named test module's imports are still not followed. Following them for all targets would bring most merge groups to about 10,000 of 13,804 mutants. Following every importer of every target would take `harness/push.py` from 401 to 7,894. Both were declined on cost.

## Why

The three targets are protected, but code a Role may push calls them: `kernel/derive.py` reads the gate, and `kernel/decide.py` and `kernel/issue.py` call the brakes. Their mutants are killed end to end through those callers; coverage's through `harness/apply.py`, while `kernel/coverage.py` itself imports `kernel/derive.py`. Yet a change to `kernel/derive.py` reached none of the gate's 32 mutants, and a change to `kernel/decide.py` reached none of the 151. So a push that routes around the gate never ran the mutants that would catch it. A first draft followed the target's importers, which a dropped import escaped. Over main's last 100 commits, the rule adds about two mutants a merge group.

## Boundaries

| Boundary | Check |
|---|---|
| A change to what the tests of the gate, brakes or coverage import reaches their mutants | `tests/test_tools.py::MutantSelection.test_the_mutants_of_the_gate_the_brakes_and_coverage_are_reached_by_what_their_tests_import`, `tools/reached.py`, mutant: "what the tests of the gate, the brakes or coverage import reaches none of their mutants" |
| `kernel/derive.py`, `kernel/issue.py`, `harness/apply.py` and `tools/eval_result.py` each have a gate mutant naming its test (issue 1640); `sim/world.py`'s use, reached only by the simulator tests, stays a limit | `tests/test_issue.py::Accepted.test_an_insiders_issue_is_accepted_and_an_outsiders_is_not`, `kernel/gate.py`, mutant: "a stranger is a person to the issue Kernel" |
