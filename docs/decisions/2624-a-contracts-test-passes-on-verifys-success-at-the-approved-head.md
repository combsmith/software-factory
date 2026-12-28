# 2624. A contract's test passes on verify's success at the approved head

Status: accepted. 2026-12-28, the Solution Architect; issue 2570. Extends decision 0025's results.

## Decision

`adapters/results.py` fills `acceptance.results` for criteria of kind `test` alone.

| What | Decided |
|---|---|
| When | Only where a person approved the contract and the head's digest is the approved one. |
| A ref that binds | A path, `::`, and a test's name or `Class.name`: a protected `tests/test_*.py`, not in a subfolder, holding a method `test...` of a top-level `TestCase` class. It is parsed, never run, under bounds of bytes and of tokens a line. |
| A pass | Each success of the configured reporter's check, the latest of its check suite, passes every bound criterion on this content. |
| An impostor | Every check of that name is given, another App's or workflow's too, so the Kernel's `foreign_results` refuses it. |
| No pass | A failure, a cancel or a check still running gives no result, never `failing`. |
| Not whole | A ref that does not bind, a file that does not parse, or check runs not read whole. |

Limits:
- A whole run's success says the suite passed, not that the test ran: a skipped test passes, and so may one that other code the run imports replaces. Per-test results are a follow-on.
- A file GitHub does not inline, over 1 MB, cannot bind; nor a class that reaches `TestCase` through another class. Each costs a wait, never a pass.
- `role`, `static`, `mutation` and `scenario` still have no reporter.

## Why

A labelled issue's pull request deferred forever: its contract was read, but no result ever was. Verify runs the whole suite, so its success is the only per-content signal there is. Per-test results would mean changing the protected workflows, which is a follow-on. A method discovery never runs could pass unbound, so only what it finds binds.

## Boundaries

| Boundary | Check |
|---|---|
| A test criterion passes on verify's success on the head, from that check | `tests/test_adapters.py::Results.test_a_test_criterion_passes_on_verifys_success_on_the_head`, `adapters/results.py`; mutant: "a criterion of another kind passes on verify" |
| A ref outside the protected files, undefined, or no method unittest runs is not whole | `tests/test_adapters.py::Results.test_a_ref_outside_the_protected_files_undefined_or_at_module_level_is_not_whole`, `adapters/results.py`; mutant: "a module-level test binds" |
| A failed or pending verify gives no result | `tests/test_adapters.py::Results.test_a_failed_or_pending_verify_gives_no_result`, `adapters/results.py`; mutant: "a failed verify passes a test criterion" |
| A verify check of another App or workflow is given for the Kernel to refuse | `tests/test_adapters.py::Results.test_a_verify_check_of_another_app_or_workflow_is_given_for_the_kernel_to_refuse`, `adapters/results.py`; mutant: "a verify check of another workflow is dropped" |
| The latest check of each check suite counts | `tests/test_adapters.py::Results.test_the_latest_check_of_each_check_suite_counts`, `adapters/results.py`; mutant: "an earlier check of a suite outweighs a later one" |
| A test file over the bound, with a deep line, or that does not parse, is not whole | `tests/test_adapters.py::Results.test_a_test_file_over_the_bound_or_that_does_not_parse_is_not_whole`, `adapters/results.py`; mutant: "a deep line is parsed" |
| Results only where a person approved the contract and the head's digest is the approved one | `tests/test_adapters.py::Results.test_no_result_is_read_where_the_head_differs_from_the_approved_contract_or_none_is_approved`, `adapters/contract.py`; mutant: "a result is read where the head's digest differs from the approved one" |
| A labelled, approved contract reads passing once verify succeeds | `tests/test_adapters.py::Results.test_a_labelled_approved_contract_reads_passing_on_verifys_success`, `adapters/acceptance.py`; mutant: "the asking issue's contract is read with no check runs" |
| Limit: a skipped test reads as passing | `tests/test_adapters.py::Results.test_a_skipped_test_reads_as_passing`, `adapters/results.py`; mutant: "a decorated test does not bind" |
| The snapshot hands the acceptance read its check runs | `tests/test_adapters.py::Snapshot.test_a_snapshot_hands_its_acceptance_read_the_check_runs_it_read`, `adapters/facts.py`; mutant: "the snapshot hands acceptance no check runs" |
