# 9999. A change that breaks a test the head holds is blocking on any path

Status: accepted. 2026-12-19, the Solution Architect, at the Maintainer's ruling on issue 2309. Extends decisions 0088, 0095 and 0110; the rubric is version 3.

## Decision

| What | Decided | Because |
|---|---|---|
| The criterion | PR-6 in `config/rubric-pr-review.json`: no test the head holds, in or outside the diff, fails because of the change | Only PR-2 and PR-4 block, and PR-3 reads Python alone |
| Its weight | `functional`, `blocking`, with no `applies_when`, so it applies to every path | A document, fixture or JSON change can break a test as Python can |
| Its evidence | The diff, and the tests in the head that read what it changes | The reviewer reads the head and runs nothing; no Task holds test results (0110) |
| PR-3 | Unchanged: `major`, Python alone | Every answer that expects PR-3 at `major` would read off the rubric |
| The prompt | A test the change leaves failing falls under PR-6; a logic error, or new behaviour with no test, under PR-3 | Two criteria near one fault need a rule for which is cited |
| The eval | The scorer reads the rubric as it stands, so PR-6 joins the blocking word of decision 0150 with no code change | The next cut's gate run reads the new rubric |
| Limits: | No case yet expects PR-6, so its recall is not measured; the two cases are issue 2311's, the Maintainer's to add. A spurious PR-6 on a clean case fails it | |

## Why

A review could approve a change to a fixture or a document that left a test failing, since no criterion applied to it. The required verify check still fails such a change, but the review should name it. Widening PR-3 was rejected: it would move every answer that now expects PR-3.

## Boundaries

| Boundary | Check |
|---|---|
| PR-6 is functional and blocking | `tests/test_evals.py::test_a_change_that_leaves_a_test_failing_is_blocking_on_any_path`, `config/rubric-pr-review.json`; mutant: "a change that breaks a test is only major" |
| PR-6 applies to every path | `tests/test_evals.py::test_a_change_that_leaves_a_test_failing_is_blocking_on_any_path`, `tests/test_coverage.py::test_a_criterion_that_applies_must_be_covered`, `config/rubric-pr-review.json`; mutant: "a change that breaks a test is judged in Python alone" |
| PR-6's evidence is what a Task holds | `tests/test_evals.py::test_a_change_that_leaves_a_test_failing_is_blocking_on_any_path`, `config/rubric-pr-review.json`; mutant: "a change that breaks a test is judged on test results no Task holds" |
| The review is told when to cite PR-6 and not PR-3 | `tests/test_evals.py::test_a_change_that_leaves_a_test_failing_is_blocking_on_any_path`, `roles/pr-review/prompt.md`; mutant: "the review is not told where a broken test is cited" |
