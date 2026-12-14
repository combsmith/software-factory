"""The mutants of `schemas/task.schema.json`: tools/mutants.py runs them."""

TARGETS = ("schemas/task.schema.json",)
MUTANTS = [
    # Decision 0224: a Task says in codes what became of each advisory read (issue 948).
    ('what became of an advisory read may be said in words', 'schemas/task.schema.json',
     '"pattern": "^[a-z][a-z0-9_]{0,63}$"\n          }\n        }\n      }\n    },\n    "omitted"',
     '"minLength": 1\n          }\n        }\n      }\n    },\n    "omitted"', ('tests.test_harness.Handed.test_a_review_is_handed_each_finding_of_a_read_that_holds_quoted_and_told_what_became_of_each_read',)),
    ('an advisory read may have any status', 'schemas/task.schema.json',
     '"failed",\n              "unread"\n',
     '"failed",\n              "unread",\n              "skipped"\n', ('tests.test_harness.Handed.test_a_review_is_handed_each_finding_of_a_read_that_holds_quoted_and_told_what_became_of_each_read',)),
    ('a Task may tell of more advisory reads than there are Lenses', 'schemas/task.schema.json',
     '"maxItems": 8,\n      "items": {\n        "type": "object",\n        "additionalProperties": false,\n        "required": [\n          "lens",',
     '"items": {\n        "type": "object",\n        "additionalProperties": false,\n        "required": [\n          "lens",', ('tests.test_harness.Handed.test_a_review_is_handed_each_finding_of_a_read_that_holds_quoted_and_told_what_became_of_each_read',)),
]
