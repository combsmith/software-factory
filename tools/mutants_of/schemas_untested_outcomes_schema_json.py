"""The mutants of `schemas/untested-outcomes.schema.json`: tools/mutants.py runs them."""

UNSAID = ("tests.test_untested.Halves.test_an_artifact_without_its_seconds_or_past_their_bound_is_left_unread",)

TARGETS = ("schemas/untested-outcomes.schema.json",)
MUTANTS = [
    # Issue 2466: an artifact says how long the head's tests ran, at most their job's limit.
    ("untested-outcomes/1 takes an artifact without its seconds", "schemas/untested-outcomes.schema.json",
     '    "seconds",\n    "outcomes"\n', '    "outcomes"\n', UNSAID),
    ("untested-outcomes/1 takes seconds past the tests job's limit", "schemas/untested-outcomes.schema.json",
     '"maximum": 2160', '"maximum": 2161', UNSAID + ("tests.test_untested.Outcomes.test_the_bound_on_seconds_is_the_tests_jobs_limit",)),
]
