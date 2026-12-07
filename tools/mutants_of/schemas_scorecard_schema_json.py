"""The mutants of `schemas/scorecard.schema.json`: tools/mutants.py runs them."""

SCORECARD = ("tests.test_tools.Examples.test_a_scorecard_shows_no_share_below_the_least_sample_and_no_score_for_human",)

TARGETS = ("schemas/scorecard.schema.json",)
MUTANTS = [
    # Issue 1674: no share below the least sample; acceptance beside the escaped defects; human gets counts alone.
    ("a share may stand on 19", "schemas/scorecard.schema.json",
     '          "maximum": 1\n        },\n        "of": {\n          "type": "integer",\n          "minimum": 20\n',
     '          "maximum": 1\n        },\n        "of": {\n          "type": "integer",\n          "minimum": 19\n',
     SCORECARD),
    ("a share must stand on 21", "schemas/scorecard.schema.json",
     '          "maximum": 1\n        },\n        "of": {\n          "type": "integer",\n          "minimum": 20\n',
     '          "maximum": 1\n        },\n        "of": {\n          "type": "integer",\n          "minimum": 21\n',
     SCORECARD),
    ("a cost per Finding acted on may stand on 19", "schemas/scorecard.schema.json",
     '              "minimum": 0\n            },\n            "of": {\n              "type": "integer",\n'
     '              "minimum": 20\n',
     '              "minimum": 0\n            },\n            "of": {\n              "type": "integer",\n'
     '              "minimum": 19\n',
     SCORECARD),
    ("a Lens's acceptance may be null", "schemas/scorecard.schema.json",
     '"description": "Acted on, over the Lens\'s scored Findings",\n          "type": "object",',
     '"description": "Acted on, over the Lens\'s scored Findings",\n          "type": ["object", "null"],', SCORECARD),
    ("a Lens's escaped defects may be null", "schemas/scorecard.schema.json",
     'that a later merge changed",\n      "type": "object",', 'that a later merge changed",\n      "type": ["object", "null"],',
     SCORECARD),
    ("a fix-forward count need not say the day it is measured from", "schemas/scorecard.schema.json",
     '            "count",\n            "from"\n', '            "count"\n', SCORECARD),
    ("human may be given a share", "schemas/scorecard.schema.json",
     'no person is scored on a public feed",\n      "type": "object",\n      "additionalProperties": false,',
     'no person is scored on a public feed",\n      "type": "object",', SCORECARD),
    ("a scored Lens may be named human", "schemas/scorecard.schema.json",
     '"pattern": "^(?!human$)[a-z0-9][a-z0-9-]*$",\n          "maxLength": 64\n        },\n        "kind"',
     '"pattern": "^[a-z0-9][a-z0-9-]*$",\n          "maxLength": 64\n        },\n        "kind"', SCORECARD),
    ("a scored Lens may be of kind human", "schemas/scorecard.schema.json",
     '            "role",\n            "advisory"\n', '            "role",\n            "advisory",\n            "human"\n',
     SCORECARD),
    ("a deterministic check may be given acceptance", "schemas/scorecard.schema.json",
     '"additionalProperties": false,\n      "required": [\n        "lens",\n        "severity",',
     '"required": [\n        "lens",\n        "severity",', SCORECARD),
    ("a criterion's row may carry a cost", "schemas/scorecard.schema.json",
     '"additionalProperties": false,\n      "required": [\n        "criterion",', '"required": [\n        "criterion",',
     SCORECARD),
]
