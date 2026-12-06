# 1655. The mutants of a protected target that runs a Role's code are protected

Status: accepted. 2026-12-06, the Solution Architect, ruled by the Factory Builder; issue 1644. Narrows record 1642's limit.

## Decision

A file of `tools/mutants_of/` is protected, at any suffix, where its target is protected and its imports reach code a Role may push. Fourteen files join record 1642's three: the two worlds of `sim/` and twelve checks of `tools/`. `config/hooks.json` lists them; `tests/test_apply.py` derives the set from `tools/reached.py`'s import graph and the push list, so a check that gains such an import fails until its mutants are listed. A protected file of mutants imports nothing; four that read `tools/mutants_of/common.py` now write its values in.

Limits:
- Seven files whose target is called by pushable code but reaches none stay reported: the patch and push guards, the list reader, the schema reader, the context and decisions checks, and the walk. Direct tests kill their mutants, so they cannot show a caller routing around the target.
- The files whose target is a model Lens's input, `harness/` and the like, are not ruled here (issue 1657).
- A target that is not Python, a workflow or the Makefile, is not ruled here.
- The named test modules stay pushable.
- Revisit when the authoring Role pushes.

## Why

Record 1642 counted the callers of a target, not what it imports. `sim/world.py` runs the Kernel's `decide`, and the checks run `adapters/`, `kernel/` and `controller/`. So a push could change what a protected target does, weaken a pushable test, and re-word the mutant that would then live. `tools/reached.py` already runs these mutants on such a change; only their text was open. Protecting all 59 reported files was rejected: it would have made 8 recent test-hardening pull requests protected edits, where these fourteen cost 4.

## Boundaries

| Boundary | Check |
|---|---|
| A push to the mutants of a protected target that reaches pushable code is refused; a called target's mutants are pushed | `tests/test_apply.py::Push.test_the_checks_that_hold_a_trust_boundary_are_on_the_repos_own_list`, `config/hooks.json`, mutant: "the world's mutants are pushed by a Role at another suffix" |
