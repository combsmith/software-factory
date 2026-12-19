# 2312. A change that breaks a test the head holds is blocking on any path

Status: accepted. 2026-12-19, the Solution Architect, at the Maintainer's ruling on issue 2309. Extends decisions 0088, 0095 and 0110; the rubric is version 3.

## Decision

| What | Decided | Because |
|---|---|---|
| The criterion | PR-6 in `config/rubric-pr-review.json`: no test the head holds, in or outside the diff, fails because of the change | Only PR-2 and PR-4 block, and PR-3 reads Python alone |
| Its weight | `functional`, `blocking`, with no `applies_when`, so it applies to every path | A document, fixture or JSON change can break a test as Python can |
| Its evidence | The diff, and the tests in the head that read what it changes | The reviewer reads the head and runs nothing; no Task holds test results (0110) |
| PR-3 | Unchanged: `major`, Python alone | Every answer that expects PR-3 at `major` would read off the rubric |
| The prompt | A Python logic error, or new behaviour with no test, falls under PR-3 even where a held test fails because of it, and PR-6 is then `met`; a test the change leaves failing any other way falls under PR-6 | One fault, one Finding: answers expecting PR-3 stay right (0110) |
| The eval | The scorer reads the rubric as it stands, so PR-6 joins the blocking word of decision 0150 with no code change | The next cut's gate run reads the new rubric |
| Limits: | No case expects PR-6 yet, so its recall is unmeasured (issue 2311). A Python logic fault that breaks a held test stays PR-3, `major`; where a renamed Python name falls is the review's reading | |

## Why

A review could approve a change to a fixture or a document that left a test failing, since no criterion applied to it. The required verify check still fails such a change, but the review should name it. Widening PR-3 was rejected: it would move every answer that now expects PR-3.

## Boundaries

| Boundary | Check |
|---|---|
| PR-6 is functional and blocking | `tests/test_evals.py::test_a_change_that_leaves_a_test_failing_is_blocking_on_any_path`, `config/rubric-pr-review.json`; mutant: "a change that breaks a test is only major" |
| PR-6 reaches a test outside the diff | `tests/test_evals.py::test_a_change_that_leaves_a_test_failing_is_blocking_on_any_path`, `config/rubric-pr-review.json`; mutant: "a change that breaks a test outside the diff is not judged" |
| PR-6 applies to every path | `tests/test_evals.py::test_a_change_that_leaves_a_test_failing_is_blocking_on_any_path`, `tests/test_coverage.py::test_a_criterion_that_applies_must_be_covered`, `config/rubric-pr-review.json`; mutant: "a change that breaks a test is judged in Python alone" |
| PR-6's evidence is what a Task holds | `tests/test_evals.py::test_a_change_that_leaves_a_test_failing_is_blocking_on_any_path`, `config/rubric-pr-review.json`; mutant: "a change that breaks a test is judged on test results no Task holds" |
| The review is told when to cite PR-6 and not PR-3 | `tests/test_evals.py::test_a_change_that_leaves_a_test_failing_is_blocking_on_any_path`, `roles/pr-review/prompt.md`; mutant: "the review is not told where a broken test is cited" |
| A Python logic error stays under PR-3 even when it breaks a held test | `tests/test_evals.py::test_a_change_that_leaves_a_test_failing_is_blocking_on_any_path`, `roles/pr-review/prompt.md`; mutant: "a logic error that breaks a test is cited under the tests' criterion" |
