"""The mutants of `schemas/scorecard.schema.json`: tools/mutants.py runs them."""

SCORECARD = ("tests.test_tools.Examples.test_a_scorecard_shows_no_share_below_the_least_sample_and_no_score_for_human",)

TARGETS = ("schemas/scorecard.schema.json",)
MUTANTS = [
    # Issue 1674: no share below the least sample; acceptance beside the escaped defects; human gets counts alone.
    ("a share may stand on 19", "schemas/scorecard.schema.json", '"value": {"type": "number", "minimum": 0, "maximum": 1},\n        "of": {"type": "integer", "minimum": 20}', '"value": {"type": "number", "minimum": 0, "maximum": 1},\n        "of": {"type": "integer", "minimum": 19}', SCORECARD),
    ("a share must stand on 21", "schemas/scorecard.schema.json", '"value": {"type": "number", "minimum": 0, "maximum": 1},\n        "of": {"type": "integer", "minimum": 20}', '"value": {"type": "number", "minimum": 0, "maximum": 1},\n        "of": {"type": "integer", "minimum": 21}', SCORECARD),
    ("a cost per Finding acted on may stand on 19", "schemas/scorecard.schema.json", '"usd": {"type": "number", "minimum": 0},\n            "of": {"type": "integer", "minimum": 20}', '"usd": {"type": "number", "minimum": 0},\n            "of": {"type": "integer", "minimum": 19}',
     SCORECARD),
    ("a Lens's acceptance may be null", "schemas/scorecard.schema.json",
     'scored Findings",\n          "type": "object",', 'scored Findings",\n          "type": ["object", "null"],', SCORECARD),
    ("a Lens's escaped defects may be null", "schemas/scorecard.schema.json",
     'later merge changed",\n      "type": "object",', 'later merge changed",\n      "type": ["object", "null"],', SCORECARD),
    ("a fix-forward count need not say the day it is measured from", "schemas/scorecard.schema.json",
     '"required": ["count", "from"],', '"required": ["count"],', SCORECARD),
    ("human may be given a share", "schemas/scorecard.schema.json",
     'on a public feed",\n      "type": "object",\n      "additionalProperties": false,',
     'on a public feed",\n      "type": "object",', SCORECARD),
    ("a scored Lens may be named human", "schemas/scorecard.schema.json",
     '"pattern": "^(?!human$)[a-z0-9][a-z0-9-]*$", "maxLength": 64},\n        "kind"',
     '"pattern": "^[a-z0-9][a-z0-9-]*$", "maxLength": 64},\n        "kind"', SCORECARD),
    ("a scored Lens may be of kind human", "schemas/scorecard.schema.json",
     '"enum": ["role", "advisory"]', '"enum": ["role", "advisory", "human"]', SCORECARD),
    ("a deterministic check may be given acceptance", "schemas/scorecard.schema.json",
     '"additionalProperties": false,\n      "required": ["lens", "severity",', '"required": ["lens", "severity",', SCORECARD),
    ("a criterion's row may carry a cost", "schemas/scorecard.schema.json",
     '"additionalProperties": false,\n      "required": ["criterion",', '"required": ["criterion",', SCORECARD),
]
