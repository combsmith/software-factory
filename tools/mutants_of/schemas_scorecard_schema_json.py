"""The mutants of `schemas/scorecard.schema.json`: tools/mutants.py runs them."""

SCORECARD = ("tests.test_tools.Examples.test_a_scorecard_shows_no_share_below_the_least_sample_and_no_score_for_human",)

TARGETS = ("schemas/scorecard.schema.json",)
MUTANTS = [
    # Issue 1674: no share below the least sample; acceptance beside the escaped defects; human gets counts alone.
    ("a share may stand on fewer than 20", "schemas/scorecard.schema.json",
     '          "maximum": 1\n        },\n        "of": {\n          "type": "integer",\n          "minimum": 20\n',
     '          "maximum": 1\n        },\n        "of": {\n          "type": "integer",\n          "minimum": 0\n',
     SCORECARD),
    ("a cost per Finding acted on may stand on fewer than 20", "schemas/scorecard.schema.json",
     '                  "minimum": 0\n                },\n                "of": {\n                  "type": "integer",\n'
     '                  "minimum": 20\n',
     '                  "minimum": 0\n                },\n                "of": {\n                  "type": "integer",\n'
     '                  "minimum": 0\n',
     SCORECARD),
    ("a row may show escaped defects without acceptance", "schemas/scorecard.schema.json",
     '        "unreadable",\n        "acted",\n        "alone",', '        "unreadable",\n        "alone",', SCORECARD),
    ("a fix-forward count need not say the day it is measured from", "schemas/scorecard.schema.json",
     '          "type": [\n            "object",\n            "null"\n          ],\n          "additionalProperties": false,\n'
     '          "required": [\n            "count",\n            "from"',
     '          "type": [\n            "object",\n            "integer",\n            "null"\n          ],\n'
     '          "additionalProperties": false,\n          "required": [\n            "count",\n            "from"',
     SCORECARD),
    ("human may be given a share", "schemas/scorecard.schema.json",
     '      "type": "object",\n      "additionalProperties": false,\n      "required": [\n        "severity",\n'
     '        "unreadable"\n      ],',
     '      "type": "object",\n      "required": [\n        "severity",\n        "unreadable"\n      ],', SCORECARD),
    ("human may be a Lens's row", "schemas/scorecard.schema.json",
     '            "advisory",\n            "tool"\n', '            "advisory",\n            "tool",\n            "human"\n',
     SCORECARD),
]
