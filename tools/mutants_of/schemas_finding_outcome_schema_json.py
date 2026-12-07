"""The mutants of `schemas/finding-outcome.schema.json`: tools/mutants.py runs them."""

OUTCOME_LINE = ("tests.test_tools.Examples.test_an_outcome_line_holds_codes_alone",)

TARGETS = ("schemas/finding-outcome.schema.json",)
MUTANTS = [
    # Issue 1674: an outcome line holds codes and numbers alone: no path, no person, no label, no held-out mark.
    ("a Finding's outcome line may carry any field", "schemas/finding-outcome.schema.json",
     '      "additionalProperties": false,\n      "required": [\n        "finding",',
     '      "required": [\n        "finding",', OUTCOME_LINE),
    ("an outcome line may carry any field at its top", "schemas/finding-outcome.schema.json",
     '  "type": "object",\n  "additionalProperties": false,\n  "required": [\n    "schema",',
     '  "type": "object",\n  "required": [\n    "schema",', OUTCOME_LINE),
    ("an escaped defect's event may carry any field", "schemas/finding-outcome.schema.json",
     '      "additionalProperties": false,\n      "required": [\n        "code",',
     '      "required": [\n        "code",', OUTCOME_LINE),
    ("an outcome may be any words", "schemas/finding-outcome.schema.json",
     '          "enum": [\n            "acted",\n            "declined",\n            "deferred",\n'
     '            "not_applicable",\n            "overridden",\n            "dropped",\n            "standing",\n'
     '            "unadopted",\n            "not_scored",\n            "unreadable"\n          ]\n',
     '          "type": "string"\n', OUTCOME_LINE),
]
