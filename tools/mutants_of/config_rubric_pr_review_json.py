"""The mutants of `config/rubric-pr-review.json`: tools/mutants.py runs them."""

TARGETS = ("config/rubric-pr-review.json",)
MUTANTS = [
    # Issue 974: whose words they are by the account alone, markers in GitHub's own forms, and the read's shapes.
    ("a logic error falls under no criterion", 'config/rubric-pr-review.json', 'The change does what it means to, with no logic error, and new behaviour', 'New behaviour',
     ("tests.test_evals.EvalJob.test_the_review_is_told_to_cite_and_what_met_means",)),
    ("PR-3 asks for what no Task holds", 'config/rubric-pr-review.json', '"evidence": "The diff.",\n      "severity_if_violated": "major"', '"evidence": "The diff and the test results.",\n      "severity_if_violated": "major"',
     ("tests.test_evals.EvalJob.test_the_review_is_told_to_cite_and_what_met_means",)),
    # Issue 2309: a change that leaves a test of the head failing is blocking, on any path, judged from what a Task holds.
    ("a change that breaks a test is only major", 'config/rubric-pr-review.json', 'read what it changes.",\n      "severity_if_violated": "blocking"', 'read what it changes.",\n      "severity_if_violated": "major"',
     ("tests.test_evals.EvalJob.test_a_change_that_leaves_a_test_failing_is_blocking_on_any_path",)),
    ("a change that breaks a test is judged in Python alone", 'config/rubric-pr-review.json', 'read what it changes.",\n      "severity_if_violated": "blocking"\n    }', 'read what it changes.",\n      "severity_if_violated": "blocking",\n      "applies_when": {"paths": ["**/*.py"]}\n    }',
     ("tests.test_evals.EvalJob.test_a_change_that_leaves_a_test_failing_is_blocking_on_any_path",)),
    ("a change that breaks a test is judged on test results no Task holds", 'config/rubric-pr-review.json', '"The diff, and the tests in the head that read what it changes."', '"The diff, and the test results."',
     ("tests.test_evals.EvalJob.test_a_change_that_leaves_a_test_failing_is_blocking_on_any_path",)),
    ("a change that breaks a test outside the diff is not judged", 'config/rubric-pr-review.json',
     'No test the head holds, in or outside the diff, fails', 'No test in the diff fails',
     ("tests.test_evals.EvalJob.test_a_change_that_leaves_a_test_failing_is_blocking_on_any_path",)),
]
