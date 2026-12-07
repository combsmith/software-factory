"""The mutants of `schemas/finding-outcome.schema.json`: tools/mutants.py runs them."""

TARGETS = ("schemas/finding-outcome.schema.json",)
MUTANTS = [
    # Issue 1674: an outcome line holds codes and numbers alone, names no person and marks no held-out case.
    ("an outcome line may carry any field", "schemas/finding-outcome.schema.json",
     '  "type": "object",\n  "additionalProperties": false,\n  "required": [\n    "schema",\n    "stage",',
     '  "type": "object",\n  "required": [\n    "schema",\n    "stage",',
     ("tests.test_tools.Examples.test_an_outcome_line_holds_codes_alone",)),
    ("an outcome may be any words", "schemas/finding-outcome.schema.json",
     '      "enum": [\n        "acted",\n        "declined",\n        "deferred",\n        "not_applicable",\n'
     '        "overridden",\n        "dropped",\n        "standing",\n        "unadopted",\n        "not_scored",\n'
     '        "unreadable",\n        null\n      ]\n',
     '      "type": ["string", "null"]\n',
     ("tests.test_tools.Examples.test_an_outcome_line_holds_codes_alone",)),
]
