"""The mutants of `schemas/run-record.schema.json`: tools/mutants.py runs them."""

from tools.mutants_of.common import BEGAN

TARGETS = ("schemas/run-record.schema.json",)
MUTANTS = [
    # Issue 838: a run record holds a Run that ended on a person's code, as outcome/1 does.
    ("a run record may not say a Run ended person", "schemas/run-record.schema.json",
     '        "superseded",\n        "person",\n', '        "superseded",\n',
     ("tests.test_adapters.Records.test_an_outcome_is_read_once_and_kept_by_its_run_and_attempt",)),
    # Decision 0193: when a Run began is read from its jobs, under P-64's rule.
    ('a run record may not say it never began', 'schemas/run-record.schema.json',
     '        "string",\n        "null"\n      ],\n      "pattern"', '        "string"\n      ],\n      "pattern"', BEGAN),
    # Decision 0224: what a review Run's record says of its advisory reads.
    ("a run record may say it is a re-run's first attempt", 'schemas/run-record.schema.json',
     '      "minimum": 2,\n      "maximum": 100\n',
     '      "minimum": 1,\n      "maximum": 100\n', ('tests.test_controller.Advisory.test_a_review_run_is_told_yes_only_under_a_ceiling_and_a_worst_case_that_are_configured',)),
    ('a run record may count more asks than a Run may send', 'schemas/run-record.schema.json',
     '      "type": "integer",\n      "minimum": 0,\n      "maximum": 100\n    },\n    "advisory_cost_usd"',
     '      "type": "integer",\n      "minimum": 0\n    },\n    "advisory_cost_usd"', ('tests.test_controller.Advisory.test_a_review_run_is_told_yes_only_under_a_ceiling_and_a_worst_case_that_are_configured',)),
    ("a run record's advisory cost has no bound", 'schemas/run-record.schema.json',
     '      "minimum": 0,\n      "maximum": 100000\n    },\n    "advisory_attempt"',
     '      "minimum": 0\n    },\n    "advisory_attempt"', ('tests.test_controller.Advisory.test_a_review_run_is_told_yes_only_under_a_ceiling_and_a_worst_case_that_are_configured',)),
    # Carbon at b3e31205 part 5: the lower bounds, and the attempt's upper.
    ('a run record may count fewer asks than none', 'schemas/run-record.schema.json',
     '      "type": "integer",\n      "minimum": 0,\n      "maximum": 100\n    },\n    "advisory_cost_usd"',
     '      "type": "integer",\n      "maximum": 100\n    },\n    "advisory_cost_usd"', ('tests.test_controller.Advisory.test_a_review_run_is_told_yes_only_under_a_ceiling_and_a_worst_case_that_are_configured',)),
    ("a run record's advisory cost may be below nought", 'schemas/run-record.schema.json',
     '      "minimum": 0,\n      "maximum": 100000\n    },\n    "advisory_attempt"',
     '      "maximum": 100000\n    },\n    "advisory_attempt"', ('tests.test_controller.Advisory.test_a_review_run_is_told_yes_only_under_a_ceiling_and_a_worst_case_that_are_configured',)),
    ('a run record may name an attempt past the most a Run may have', 'schemas/run-record.schema.json',
     '      "minimum": 2,\n      "maximum": 100\n',
     '      "minimum": 2\n', ('tests.test_controller.Advisory.test_a_review_run_is_told_yes_only_under_a_ceiling_and_a_worst_case_that_are_configured',)),
    # Issue 1492: a run record marks a none read whole, and says nothing else of it.
    ("a run record may say its outcome was not read", "schemas/run-record.schema.json",
     '      "const": true\n    },\n    "engine_started"', '      "type": "boolean"\n    },\n    "engine_started"',
     ("tests.test_adapters.Records.test_at_most_a_hundred_failed_runs_outcomes_are_read_newest_first",)),
]
