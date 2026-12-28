# 0000. A contract's test passes on verify's success at the approved head

Status: accepted. 2026-12-28, the Solution Architect; issue 2570. Extends decision 0025's results.

## Decision

`adapters/results.py` fills `acceptance.results` for criteria of kind `test` alone.

| What | Decided |
|---|---|
| When | Only where a person approved the contract and the head's digest is the approved one. |
| A ref that binds | A file's path, `::`, and a test's name or `Class.name`: a protected `tests/test_*.py`, holding a method named `test...` of a `TestCase` class at the module's top. The file is parsed, never run, under a bound of bytes. |
| A pass | Each success of the configured reporter's check, the latest of its check suite, passes every bound criterion on this content. |
| An impostor | Every check of that name is given, another App's or workflow's too, so the Kernel's `foreign_results` refuses it. |
| No pass | A failure, a cancel or a check still running gives no result, never `failing`. |
| Not whole | A ref that does not bind, a file that does not parse, or check runs not read whole. |

Limits:
- A whole run's success stands for each test it names, a skipped one included.
- A file GitHub does not inline, over 1 MB, cannot bind; nor a class that reaches `TestCase` through another class. Each costs a wait, never a pass.
- `role`, `static`, `mutation` and `scenario` still have no reporter.

## Why

A labelled issue's pull request deferred forever: its contract was read, but no result ever was. Verify runs the whole suite, so its success is the only per-content signal there is. Per-test results would mean changing the protected workflows, which is a follow-on. A method unittest never runs could pass unbound, so only what discovery runs binds.

## Boundaries

| Boundary | Check |
|---|---|
| A test criterion passes on verify's success on the head, from that check | `tests/test_adapters.py::Results.test_a_test_criterion_passes_on_verifys_success_on_the_head`, `adapters/results.py`; mutant: "a criterion of another kind passes on verify" |
| A ref outside the protected files, undefined, or no method unittest runs is not whole | `tests/test_adapters.py::Results.test_a_ref_outside_the_protected_files_undefined_or_at_module_level_is_not_whole`, `adapters/results.py`; mutant: "a module-level test binds" |
| A failed or pending verify gives no result | `tests/test_adapters.py::Results.test_a_failed_or_pending_verify_gives_no_result`, `adapters/results.py`; mutant: "a failed verify passes a test criterion" |
| A verify check of another App or workflow is given for the Kernel to refuse | `tests/test_adapters.py::Results.test_a_verify_check_of_another_app_or_workflow_is_given_for_the_kernel_to_refuse`, `adapters/results.py`; mutant: "a verify check of another workflow is dropped" |
| The latest check of each check suite counts | `tests/test_adapters.py::Results.test_the_latest_check_of_each_check_suite_counts`, `adapters/results.py`; mutant: "an earlier check of a suite outweighs a later one" |
| A test file over the bound, or that does not parse, is not whole | `tests/test_adapters.py::Results.test_a_test_file_over_the_bound_or_that_does_not_parse_is_not_whole`, `adapters/results.py`; mutant: "a test file over the bound is parsed" |
| A labelled, approved contract reads passing once verify succeeds | not held yet: `tests/test_adapters.py::Results.test_a_labelled_approved_contract_reads_passing_on_verifys_success` |
| Limit: a skipped test reads as passing | `tests/test_adapters.py::Results.test_a_skipped_test_reads_as_passing`, `adapters/results.py`; mutant: "a decorated test does not bind" |
