"""The mutants of `schemas/issue-decision.schema.json`: tools/mutants.py runs them."""

TARGETS = ("schemas/issue-decision.schema.json",)
MUTANTS = [
    # Issue 2168: the Kernel admits an opening at its branch's head, or at none where the branch does not exist yet.
    ("an opening may be admitted with no branch head", 'schemas/issue-decision.schema.json',
     '        "required": [\n          "branch_head"\n        ]\n', '        "required": []\n',
     ("tests.test_tools.Examples.test_an_opening_is_admitted_only_with_its_branch_head",)),
]
