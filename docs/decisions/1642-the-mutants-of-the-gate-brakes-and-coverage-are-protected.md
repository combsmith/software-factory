# 1642. The mutants of the gate, brakes and coverage are protected

Status: accepted. 2026-12-06, the Solution Architect, ruled by the Factory Builder; issue 1636. Narrows record 1617's limit.

## Decision

`tools/mutants_of/kernel_gate.*`, `kernel_brakes.*` and `kernel_coverage.*` are protected paths of `config/hooks.json`, at any suffix. Every other file of `tools/mutants_of/` stays reported. A file of mutants is protected where its protected target runs with code a Role may push.

Limits:
- The named test modules stay pushable, so a test that calls a target directly or reads its source could kill a mutant without testing the rule. A model Lens catches that.
- The mutants of `kernel/derive.py`, `kernel/decide.py`, `kernel/terms.py` and `kernel/issue.py` stay pushable, as record 1617 leaves them.
- The other 59 files whose target is protected stay reported by choice, though some of their targets reach pushable code (issue 1644).
- Revisit when the authoring Role pushes.

## Why

`kernel/derive.py` reads the gate, `kernel/decide.py` and `kernel/issue.py` call the brakes, and `kernel/coverage.py` imports `kernel/derive.py`. The gate's mutants are killed end to end through those callers, the brakes' and coverage's in part, and record 1637 makes a change to them run those mutants. So a push that routes around the gate leaves a mutant alive, unless the same push can re-word or drop that mutant, which record 0154 does not prevent. The three files bind nothing from `tools/mutants_of/common.py`, which stays pushable. Protecting all 62 files was rejected: 8 recent test-hardening pull requests would have become protected edits, and none touched these three.

## Boundaries

| Boundary | Check |
|---|---|
| A push to the mutants of the gate, brakes or coverage is refused; the rest of `tools/mutants_of/` is pushed | `tests/test_apply.py::Push.test_the_checks_that_hold_a_trust_boundary_are_on_the_repos_own_list`, `config/hooks.json`, mutant: "the gate's mutants are pushed by a Role at another suffix" |
