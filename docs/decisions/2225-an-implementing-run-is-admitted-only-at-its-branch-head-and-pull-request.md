# 2225. An implementing Run is admitted only at its branch head and pull request

Status: accepted. 2026-12-19, the Solution Architect; issue 2192. Extends decision 2193, which stands as it is.

## Decision

| What | Decided |
|---|---|
| The rule | An `issue-decision/1` admit whose intent is `implement` carries `pull_request` and a commit as `branch_head`. An admit whose `branch_head` is null carries `base_head`, and `base_head` stands only beside a null `branch_head`. |
| The keyword | `tools/jsonschema_lite.py` reads `allOf` as a list of `if` and `then` pairs and nothing else. Every pair is read; each `then` whose `if` holds reports its errors, and all of them are reported. |
| Fail closed | An `allOf` that is not a list, is empty, or holds a member with any keyword but `if`, `then` and annotations is refused (L-29). |
| Where | Once, in the admit of `schemas/issue-decision.schema.json`; 2193's opening pair moves into the list. |
| The sweeps | `tools/check_examples.py` reads each pair as if it stood beside the object's shape: a `then` narrows that shape and is no shape of its own; every pair is swept for unread keywords and, under a condition, for text. |

## Why

The Kernel writes an implementing admit at the pull request's head, and a first opening's at the base it branches from; 2193 left both unchecked, because two conditions in one object need `allOf`. A list of pairs under a home-made keyword was rejected: it is not JSON Schema, so no other validator reads it the same. A general `allOf` was rejected as wider than needed: the admit asks for conditions alone, and every keyword it may hold would need reading and sweeping again.

## Boundaries

| Boundary | Check |
|---|---|
| Every pair of an allOf is read | `tests/test_tools.py::Validator.test_each_pair_of_an_allof_is_read_and_every_pairs_errors_reported`, `tools/jsonschema_lite.py`; mutant: "only the first pair of an allOf is read" |
| Every pair's errors are reported | `tests/test_tools.py::Validator.test_each_pair_of_an_allof_is_read_and_every_pairs_errors_reported`, `tools/jsonschema_lite.py`; mutant: "a pair's errors in an allOf are dropped" |
| An empty allOf is refused | `tests/test_tools.py::Validator.test_an_allof_not_a_list_of_if_and_then_pairs_alone_is_refused`, `tools/jsonschema_lite.py`; mutant: "an empty allOf is accepted" |
| A member with a shape beside its pair is refused | `tests/test_tools.py::Validator.test_an_allof_not_a_list_of_if_and_then_pairs_alone_is_refused`, `tools/jsonschema_lite.py`; mutant: "a pair with a shape beside it is accepted" |
| An implementing Run has a branch head | `tests/test_tools.py::Examples.test_an_implementing_run_and_a_first_opening_are_admitted_only_as_the_kernel_admits_them`, `schemas/issue-decision.schema.json`; mutant: "an implementing Run may be admitted with no branch head" |
| An implementing Run has a pull request | `tests/test_tools.py::Examples.test_an_implementing_run_and_a_first_opening_are_admitted_only_as_the_kernel_admits_them`, `schemas/issue-decision.schema.json`; mutant: "an implementing Run may be admitted with no pull request" |
| An implementing Run's branch head is a commit | `tests/test_tools.py::Examples.test_an_implementing_run_and_a_first_opening_are_admitted_only_as_the_kernel_admits_them`, `schemas/issue-decision.schema.json`; mutant: "an implementing Run may be admitted at no branch head" |
| A first opening has a base head | `tests/test_tools.py::Examples.test_an_implementing_run_and_a_first_opening_are_admitted_only_as_the_kernel_admits_them`, `schemas/issue-decision.schema.json`; mutant: "a first opening may be admitted with no base head" |
| A base head stands only beside no branch | `tests/test_tools.py::Examples.test_an_implementing_run_and_a_first_opening_are_admitted_only_as_the_kernel_admits_them`, `schemas/issue-decision.schema.json`; mutant: "a base head may stand beside a commit" |
| A pair's then narrows an open object | `tests/test_tools.py::Examples.test_each_pair_of_an_allof_is_read_as_if_it_stood_beside_its_shape`, `tools/check_examples.py`; mutant: "an allOf's then is never read for an open object" |
| Every pair is swept for unread keywords | `tests/test_tools.py::Examples.test_each_pair_of_an_allof_is_read_as_if_it_stood_beside_its_shape`, `tools/check_examples.py`; mutant: "an allOf's pairs are never read for a keyword" |
| Every pair is swept for text | `tests/test_tools.py::Examples.test_each_pair_of_an_allof_is_read_as_if_it_stood_beside_its_shape`, `tools/check_examples.py`; mutant: "an allOf's pairs are never swept for text" |
