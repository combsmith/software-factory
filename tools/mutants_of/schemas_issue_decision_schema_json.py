"""The mutants of `schemas/issue-decision.schema.json`: tools/mutants.py runs them."""

TARGETS = ("schemas/issue-decision.schema.json",)
MUTANTS = [
    # Issue 2168: the Kernel admits an opening at its branch's head, or at none where the branch does not exist yet.
    ("an opening may be admitted with no branch head", 'schemas/issue-decision.schema.json',
     '"if": {\n            "properties": {\n              "intent": {\n                "const": "open-pull-request"\n',
     '"if": {\n            "properties": {\n              "intent": {\n                "const": "no-intent"\n',
     ("tests.test_tools.Examples.test_an_opening_is_admitted_only_with_its_branch_head",)),
    # Issue 2192: an implementing Run at its draft's commit, and a base head exactly where the branch does not exist yet.
    ("an implementing Run may be admitted with no branch head", 'schemas/issue-decision.schema.json',
     '"branch_head",\n              "pull_request"\n', '"pull_request"\n',
     ("tests.test_tools.Examples.test_an_implementing_run_and_a_first_opening_are_admitted_only_as_the_kernel_admits_them",)),
    ("an implementing Run may be admitted with no pull request", 'schemas/issue-decision.schema.json',
     '"branch_head",\n              "pull_request"\n            ]', '"branch_head"\n            ]',
     ("tests.test_tools.Examples.test_an_implementing_run_and_a_first_opening_are_admitted_only_as_the_kernel_admits_them",)),
    ("an implementing Run may be admitted at no branch head", 'schemas/issue-decision.schema.json',
     '                "type": "string"\n', '                "type": ["string", "null"]\n',
     ("tests.test_tools.Examples.test_an_implementing_run_and_a_first_opening_are_admitted_only_as_the_kernel_admits_them",)),
    ("a first opening may be admitted with no base head", 'schemas/issue-decision.schema.json',
     '"then": {\n            "required": [\n              "base_head"\n', '"then": {\n            "required": [\n',
     ("tests.test_tools.Examples.test_an_implementing_run_and_a_first_opening_are_admitted_only_as_the_kernel_admits_them",)),
    ("a base head may stand beside a commit", 'schemas/issue-decision.schema.json',
     '"if": {\n            "required": [\n              "base_head"\n', '"if": {\n            "required": [\n              "no_field"\n',
     ("tests.test_tools.Examples.test_an_implementing_run_and_a_first_opening_are_admitted_only_as_the_kernel_admits_them",)),
    ("a base head may stand beside another intent", 'schemas/issue-decision.schema.json',
     '"intent": {\n                "const": "open-pull-request"\n              },\n              "branch_head"',
     '"branch_head"',
     ("tests.test_tools.Examples.test_an_implementing_run_and_a_first_opening_are_admitted_only_as_the_kernel_admits_them",)),
    ("a base head is asked of any Run at no branch", 'schemas/issue-decision.schema.json',
     '"type": "null"\n              },\n              "intent": {\n                "const": "open-pull-request"\n              }\n',
     '"type": "null"\n              }\n',
     ("tests.test_tools.Examples.test_an_opening_is_admitted_only_with_its_branch_head",)),
    # Issue 2259: a pull request is an implementing Run's alone.
    ("a pull request may stand beside another intent", 'schemas/issue-decision.schema.json',
     '"if": {\n            "required": [\n              "pull_request"\n', '"if": {\n            "required": [\n              "no_field"\n',
     ("tests.test_tools.Examples.test_an_implementing_run_and_a_first_opening_are_admitted_only_as_the_kernel_admits_them",
      "tests.test_apply.Job.test_work_read_at_another_head_than_the_admitted_one_is_superseded_before_any_mint")),
    # Issue 2228: a branch head is an opening's or an implementing Run's alone.
    ("a branch head may stand beside another intent", 'schemas/issue-decision.schema.json',
     '"required": [\n              "branch_head"\n            ]\n          },',
     '"required": [\n              "no_field"\n            ]\n          },',
     ("tests.test_tools.Examples.test_an_implementing_run_and_a_first_opening_are_admitted_only_as_the_kernel_admits_them",)),
]
