# 2720. dev-lead refuses a round that changes nothing by its own code

Status: accepted. 2026-12-31, the Solution Architect; issue 2571, and issue 2572 for a fix. Extends decisions 2438 and 2627, and meets 2627's second Limit.

## Decision

An implementing round refuses by its own code, `round_changes_nothing`, in `result/1`. `harness/engine.py` hands each Task one refusal, by `refusal`:

| What | Decided |
|---|---|
| The code | `refused`, `round_changes_nothing`, no Effect |
| Who is handed it | A Task of Intent `implement` or `fix-findings`, alone, told by its Intent before any Effect it permits |
| The other Tasks | An opening keeps `issue_asks_nothing`; any other Task, a review that pushes among them, keeps `task_not_a_review` |
| A fix | Refuses only where its Task lists no Finding and the head leaves nothing to mend |
| When | dev-lead reads the head as leaving nothing to change, as `roles/dev-lead/prompt.md` says; no verdict, the checks still decide |
| How it ends | The item's fault in `harness/apply.py`: an attempt, with no Effect and no Pause |

An answer with another Task's refusal is `result_invalid`. The Intent comes first because a Task's Effects cannot tell a round from a review that pushes. A manifest whose `implement` permits `open_pull_request` could hold both, and its round is still handed dev-lead's code.

Limits:
- A test that cannot pass without a change to a protected path has no code; it waits on a second one.
- `eval-case/1` types no implementing refusal, and dev-lead's set holds no case (decision 2627).
- A round that refuses leaves its draft's checks failing at the same head, so the Kernel may admit further rounds there until `max_attempts` or `max_implementing_rounds` stops them.
- Decision 2438's Limit, an author that pushes without opening is handed the review's code, is now met for `implement` alone.

## Why

A round admitted while the draft's checks fail may find the contract's tests already pass at the head. With no code of its own, dev-lead could only refuse as a review or push a change no criterion asks for. Keying the refusal on `open_pull_request` alone, as decision 2438 did, handed every round the review's code.

## Boundaries

| Boundary | Check |
|---|---|
| A fix is handed `round_changes_nothing` alone, as a round is | `tests/test_harness.py::Engine.test_an_answer_that_does_not_validate_is_no_result`, `harness/engine.py`; mutant: "a fix is handed the review's refusal" |
| An implementing round is handed `round_changes_nothing` alone | `tests/test_harness.py::Engine.test_an_answer_that_does_not_validate_is_no_result`, `harness/engine.py`; mutant: "an implementing Run is handed the review's refusal" |
| Its Intent is read before its Effects: a round that may open keeps its own code | `tests/test_harness.py::Engine.test_the_schema_handed_is_result_1_narrowed_and_never_a_copy_of_it`, `harness/engine.py`; mutant: "an implementing Run that may open is handed the opening's refusal" |
| A review, one that pushes among them, is never handed the round's code | `tests/test_harness.py::Engine.test_the_schema_handed_is_result_1_narrowed_and_never_a_copy_of_it`, `harness/engine.py`; mutant: "a review is handed the implementing refusal" |
| An opening is never handed the round's code | `tests/test_harness.py::Engine.test_the_schema_handed_is_result_1_narrowed_and_never_a_copy_of_it`, `harness/engine.py`; mutant: "an opening is handed the implementing refusal" |
| The model's codes hold dev-lead's refusal | `tests/test_apply.py::Apply.test_a_reason_is_one_of_the_engines_codes_and_one_its_status_may_give`, `harness/engine.py`; mutant: "dev-lead has no refusal of its own" |
| `result/1` holds the code | `tests/test_apply.py::Apply.test_a_reason_is_one_of_the_engines_codes_and_one_its_status_may_give`, `schemas/result.schema.json`; mutant: "result/1 holds no implementing refusal" |
| dev-lead is told its own code, and neither the review's nor the opening's | `tests/test_evals.py::EvalJob.test_the_implementing_run_is_told_to_ask_for_its_push_alone`, `roles/dev-lead/prompt.md`; mutant: "dev-lead refuses by the review's code" |
| dev-lead is told a fix's refusal, and neither the review's nor the opening's | `tests/test_evals.py::EvalJob.test_the_fixing_run_is_told_to_propose_once_a_finding_and_push_at_most_once`, `roles/dev-lead/prompt.md`; mutant: "a fix refuses by the review's code" |
