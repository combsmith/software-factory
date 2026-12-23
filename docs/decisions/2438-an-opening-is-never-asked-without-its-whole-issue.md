# 2438. An opening is never asked without its whole issue

Status: accepted. 2026-12-23, the Solution Architect; issue 2434. Extends decisions 0146 and 0227, and settles what decision 2408 left to issue 2434.

## Decision

`harness/run.py` writes a `failed` Result, `issue_not_whole`, before the CLI starts, for a Task that permits `open_pull_request` and whose `omitted` names kind `issue`. The draft-alone Task of decision 0238 is held alike. The code is the item's own, in `THE_ITEMS` of `harness/apply.py`: the item's texts left the issue no room. It counts as an attempt and never pauses the Factory.

An author refuses by its own code, `issue_asks_nothing`, in `result/1`. `harness/engine.py` hands an opening's Task that refusal alone, and any other Task `task_not_a_review` alone. An answer with the other code is `result_invalid`. `roles/qa-lead/prompt.md` names the author's code and no longer the issue left out.

The refusal writes and removes nothing. A commit an earlier opening Run pushed stays on its branch with no pull request. A later opening Run admitted at that commit opens from it alone (decision 0238).

Limits: a review that lists no Finding is still asked with its issue left out, though the eval stops such a case. No check holds that the branch is left to a person once the attempts run out. Nothing binds a recovered draft to the issue's current text. An author that pushes without opening is handed the review's code. A long outside text ranked before the issue, or a budget cut by mistake, spends the item's attempts, as for `findings_not_shown`.

## Why

qa-lead could be asked for a contract from part of an issue, and spend a Run refusing it under the review's code. The Harness sees the omission before any model call, as it does for `findings_not_shown` (decision 0227). The name `issue_not_whole` is the eval's for the same case (decisions 0120 and 0228). Keeping the instruction as a second guard was rejected: each Task is handed one refusal, so the model has no true code for it.

## Boundaries

| Boundary | Check |
|---|---|
| An opening, pushing or the draft alone, whose issue was left out is never asked: `failed`, `issue_not_whole` | `tests/test_harness.py::Task.test_an_opening_is_never_asked_with_its_issue_left_out`, `harness/run.py`; mutant: "the draft-alone Run writes from part of the issue" |
| An opening that left out only other texts is asked as before | `tests/test_harness.py::Task.test_an_opening_is_never_asked_with_its_issue_left_out`, `harness/run.py`; mutant: "an opening is refused when other texts were left out" |
| A review that lists no Finding is asked with its issue left out, as before | `tests/test_harness.py::Task.test_an_opening_is_never_asked_with_its_issue_left_out`, `harness/run.py`; mutant: "any Run is refused with its issue left out" |
| `issue_not_whole` ends as the item's, never the environment's | `tests/test_apply.py::Apply.test_a_result_not_the_runs_or_not_completed_writes_nothing`, `harness/apply.py`; mutant: "an opening never asked for its issue is the Factory's fault" |
| An opening is handed `issue_asks_nothing` alone, any other Task `task_not_a_review` alone | `tests/test_harness.py::Engine.test_the_schema_handed_is_result_1_narrowed_and_never_a_copy_of_it`, `harness/engine.py`; mutant: "an opening is handed the review's refusal" |
| An answer with the other Task's refusal is `result_invalid` | `tests/test_harness.py::Engine.test_an_answer_that_does_not_validate_is_no_result`, `harness/engine.py`; mutant: "a Task is handed both refusals" |
| `result/1` holds both new codes | `tests/test_apply.py::Apply.test_a_reason_is_one_of_the_engines_codes_and_one_its_status_may_give`, `schemas/result.schema.json`; mutant: "result/1 holds no author's refusal" |
| qa-lead's instructions name the author's code, and neither the review's code nor the issue left out | `tests/test_evals.py::EvalJob.test_the_contract_is_told_when_to_refuse_and_when_to_ask_for_the_draft_alone`, `roles/qa-lead/prompt.md`; mutant: "qa-lead refuses by the review's code" |
