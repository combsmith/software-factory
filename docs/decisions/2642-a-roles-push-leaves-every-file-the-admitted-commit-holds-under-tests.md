# 2642. A Role's push leaves every file the admitted commit holds under tests

Status: accepted. 2026-12-28, the Solution Architect; FR-14, issue 838. Extends decision 2437 and decision 2079's table of owners.

## Decision

A push that changes, removes or renames a file the admitted commit holds under `tests/` is refused, `push_test_altered`. Any depth and any name count: a helper or a fixture a test reads is part of that test. So is a new file Python may import in place of a module there: any file in a folder of its name, or a file of its name and another suffix. Any other new file under `tests/`, and a copy read from one, are let through. `guards/kept.py` holds it, on `guards/push.py`'s `existing`.

`push_test_altered` is the Role's, counted as its attempt, as `push_protected` is: an issue's text can steer a push, so it must not Hold. Changes or a tree in no shape keep `existing`'s codes, a person's.

Limits: no step of the Harness calls the guard yet; the call is a later hand pull request in `harness/push.py`, which names the Roles asked. FR-14's exception for a cited justification is not built. Another new file that changes what an existing test does is not held. `examples/`, `evals/`, `trials/`, `schemas/` and `tools/mutants_of/` are not tests here. A Consumer's tests wait on its manifest. FR-14's other two clauses are held elsewhere: the branch write never by force, and the draft's own checks (decision 0219).

## Why

Decision 0219 lists FR-14's guard among what is left before a Role writes code: a Role that changes the test it must pass can turn a red check green. The rejected routes: the Harness matching the base's patterns, a second reading where decision 2437 has one guard; a function in `guards/push.py`, which holds the push's sequence; decision 2437's narrower `tests/test_*.py`, which says where a new test may go and leaves a test's helpers open; and building the exception now, with no record for it.

## Boundaries

| Boundary | Check |
|---|---|
| A file the admitted tree holds under `tests/` is never changed, removed or renamed | `tests/test_guards.py::Kept.test_a_push_that_changes_removes_or_renames_a_file_the_tree_holds_under_tests_is_refused`, `guards/kept.py`; mutant: "a test the tree holds may be changed or removed" |
| A new package or file Python may import in place of a test is refused | `tests/test_guards.py::Kept.test_a_new_file_python_may_import_in_place_of_a_test_the_tree_holds_is_refused`, `guards/kept.py`; mutant: "a package of a test's name is let through" |
| A new test, a copy of one and a file outside `tests/` are let through | `tests/test_guards.py::Kept.test_a_new_test_a_copy_of_one_and_a_change_outside_tests_are_let_through`, `guards/kept.py`; mutant: "a file beside tests/ whose name begins with its letters is read as a test" |
| Changes or a tree in no shape keep `existing`'s codes | `tests/test_guards.py::Kept.test_changes_or_a_tree_in_no_shape_are_refused_under_the_codes_existing_gives`, `guards/kept.py`; mutant: "changes or a tree in no shape are let through" |
| The new code is the Role's | `tests/test_adapters.py::Push.test_every_code_of_the_patch_guard_and_the_port_names_whose_it_is`, `adapters/push.py`; mutant: "a changed test is a person's" |
| Every Role's push is asked, after its contract's check and before the base's | `tests/test_harness.py::Push.test_no_roles_push_alters_a_test_the_admitted_commit_holds`, `harness/push.py`; mutant: "a Role's push may alter a test the admitted commit holds" |
| No author Role is named until the push calls the guard, read as qa-lead's contract guard is | `tests/test_tools.py::Authority.test_an_author_role_named_waits_on_the_push_calling_the_kept_guard`, `tools/check_authority.py`; mutant: "a named author Role need not wait on the kept guard" |
