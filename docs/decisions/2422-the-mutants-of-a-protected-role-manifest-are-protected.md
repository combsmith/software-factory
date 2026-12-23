# 2422. The mutants of a protected Role manifest are protected

Status: accepted. 2026-12-23, the Solution Architect; issue 2412, split from issue 1908. Narrows record 1663's limit on targets that are not Python.

## Decision

The mutants of a Role's manifest that is itself on the protected list are protected too. `tools/mutants_of/roles_qa_lead_json.*` joins the list, one row at any suffix. `tests/test_apply.py` derives the set from the protected list alone, so the next Role whose manifest is protected fails the test until its mutants are listed.

Limits:
- A model Lens's input does not count. The review Role's manifest is held as its Lens's input, so its mutants stay reported under record 1663.
- The mutants of a Role's prompt and other own files stay reported.
- The test modules that kill them stay pushable.
- This must land before the Maintainer names qa-lead in `config/defaults.json`.

## Why

Once qa-lead is named, its own push could weaken the mutants that test its manifest. A later change to what the Role may do would then go untested. Records 1655 and 1663 both said to revisit when the authoring Role pushes; qa-lead, an author Role, is the first to push. Counting a model Lens's input as well was rejected: it would pull in the review Role's mutants, which record 1663 leaves reported and the Solution Architect kept so.

## Boundaries

| Boundary | Check |
|---|---|
| A push to the mutants of a protected Role manifest is refused; the review Role's stay reported | `tests/test_apply.py::Push.test_the_checks_that_hold_a_trust_boundary_are_on_the_repos_own_list`, `config/hooks.json`, mutant: "qa-lead's manifest: its mutants are pushed by a Role at another suffix" |
