# 2193. An opening is admitted only with its branch head

Status: accepted. 2026-12-18, the Solution Architect; issue 2168. Extends decision 0238, which stands as it is.

## Decision

| What | Decided |
|---|---|
| The rule | An `issue-decision/1` admit whose intent is `open-pull-request` carries `branch_head`: a commit, or null where the branch does not exist yet. |
| The keyword | `tools/jsonschema_lite.py` reads `if` and `then`, and no other condition. A `then` applies only where its `if` holds; the `if`'s own errors are never reported. |
| Fail closed | An `if` without a `then`, a `then` without an `if`, either one not a schema, and `else` are refused. Both are read whatever the value, so a keyword the validator does not implement is refused in either (L-29). |
| Where | Once, in the admit of `schemas/issue-decision.schema.json`. |
| The sweeps | `tools/check_examples.py` reads no `if`, nor a `then` beside a shape, as a shape; `additionalProperties` closes only by a type, value or reference. Every subschema is swept for unread keywords; text under a condition is held in a Run. |

Limits: two conditions in one object need `allOf`, which the validator does not read. So an implementing admit's `branch_head` and `pull_request`, and `base_head` exactly where `branch_head` is null, are not yet required; issue 2192 asks for them. NaN or an infinity in a field the `if` does not name turns the `then` off; the admit refuses that value anyway. An `additionalProperties` that refers to a schema of no type still closes, as before.

## Why

The Kernel always writes `branch_head` for an opening, and the Harness fails closed on one without it (issue 2126). The schema still let such an admit through, so a Decision the Kernel never makes would validate. `oneOf` was rejected: it needs exact counting, and its branches overlap. A check of the examples alone would test examples, not Decisions. Splitting the admit by intent would change what the Kernel writes and every reader of it.

## Boundaries

| Boundary | Check |
|---|---|
| A then applies only where its if holds | `tests/test_tools.py::Validator.test_a_then_is_read_only_where_its_if_holds_and_the_ifs_errors_are_never_reported`, `tools/jsonschema_lite.py`; mutant: "a then is read whatever its if says" |
| An if's own errors are never reported | `tests/test_tools.py::Validator.test_a_then_is_read_only_where_its_if_holds_and_the_ifs_errors_are_never_reported`, `tools/jsonschema_lite.py`; mutant: "an if's errors are reported" |
| A lone if or then, and else, are refused | `tests/test_tools.py::Validator.test_an_if_without_its_then_or_else_or_an_unknown_keyword_in_either_is_refused`, `tools/jsonschema_lite.py`; mutant: "an if without its then is accepted" |
| An unknown keyword in an untaken then is refused | `tests/test_tools.py::Validator.test_an_if_without_its_then_or_else_or_an_unknown_keyword_in_either_is_refused`, `tools/jsonschema_lite.py`; mutant: "a keyword the validator does not read inside an untaken then is let through" |
| An opening with no branch head is refused | `tests/test_tools.py::Examples.test_an_opening_is_admitted_only_with_its_branch_head`, `schemas/issue-decision.schema.json`; mutant: "an opening may be admitted with no branch head" |
| A then that applies reports its errors | `tests/test_tools.py::Validator.test_a_then_is_read_only_where_its_if_holds_and_the_ifs_errors_are_never_reported`, `tools/jsonschema_lite.py`; mutant: "a then is never read" |
| A reference that comes round through an if or a then is refused | `tests/test_tools.py::Validator.test_a_reference_that_comes_round_to_itself_through_an_if_or_a_then_is_refused`, `tools/jsonschema_lite.py`; mutant: "an if forgets the references followed" |
| An if or a then beside a shape is no shape | `tests/test_tools.py::Examples.test_a_condition_is_not_a_shape_and_annotations_alone_close_nothing`, `tools/check_examples.py`; mutant: "a then is read as a shape" |
| A then beside no shape is checked as one | `tests/test_tools.py::Examples.test_a_condition_is_not_a_shape_and_annotations_alone_close_nothing`, `tools/check_examples.py`; mutant: "a then beside no shape is passed over" |
| Annotations alone close nothing | `tests/test_tools.py::Examples.test_a_condition_is_not_a_shape_and_annotations_alone_close_nothing`, `tools/check_examples.py`; mutant: "annotations alone close an object" |
| A keyword the validator does not read is caught where no value reaches | `tests/test_tools.py::Examples.test_a_keyword_the_validator_does_not_read_is_caught_where_no_value_reaches`, `tools/check_examples.py`; mutant: "a keyword the validator does not read is caught only where a value reaches it" |
| Text under a condition is caught in what a Run carries | `tests/test_tools.py::Examples.test_text_under_a_condition_is_caught_in_what_a_run_carries`, `tools/check_examples.py`; mutant: "a condition is not swept for text" |
| What only constrains closes nothing | `tests/test_tools.py::Examples.test_a_condition_is_not_a_shape_and_annotations_alone_close_nothing`, `tools/check_examples.py`; mutant: "a constraint of nothing closes an object" |
| A schema swept as a condition is swept again as a field | `tests/test_tools.py::Examples.test_text_under_a_condition_is_caught_in_what_a_run_carries`, `tools/check_examples.py`; mutant: "a schema swept as a condition is not swept again as a field" |
