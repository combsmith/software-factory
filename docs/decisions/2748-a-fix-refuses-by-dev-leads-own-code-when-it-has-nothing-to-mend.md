# 2748. A fix refuses by dev-lead's own code when it has nothing to mend

Status: accepted. 2027-01-01, the Solution Architect; issue 2572, pull request 2748. Extends decision 2720.

## Decision

A fix, a Task of Intent `fix-findings`, is handed dev-lead's refusal, `round_changes_nothing`, as a round is. `harness/engine.py`'s `refusal` tells it by its Intent.

| What | Decided |
|---|---|
| Who is handed it | A Task of Intent `implement` or `fix-findings`, alone; an opening and a review keep their codes |
| When | The fix's Task lists no Finding, and dev-lead reads the head as leaving nothing to mend, as `roles/dev-lead/prompt.md` says |
| How it ends | The item's fault in `harness/apply.py`, before its Decision holds what it was shown: an attempt, with no Effect |

Limits:
- Only the prompt holds "lists no Finding": a fix with Findings listed may still refuse, and its Findings stay open.
- No mutant yet holds that `harness/apply.py` ends a refused fix before its Decision; it waits for a follow-on after pull request 2747.
- A refused fix leaves its pull request as it was, so the Kernel may admit it again until `max_attempts` stops it.
- Decision 2438's Limit, an author that pushes without opening is handed the review's code, is now met for `fix-findings` too.

## Why

A fix admitted for a failing check may find nothing left to mend at the head. It had only the review's code, which says the Task is no review, or a push no Finding asks for.

## Boundaries

| Boundary | Check |
|---|---|
| A fix is handed `round_changes_nothing` alone, as a round is | `tests/test_harness.py::Engine.test_an_answer_that_does_not_validate_is_no_result`, `harness/engine.py`; mutant: "a fix is handed the review's refusal" |
| Its Intent is read before its Effects: a fix that may open keeps dev-lead's code | `tests/test_harness.py::Engine.test_the_schema_handed_is_result_1_narrowed_and_never_a_copy_of_it`, `harness/engine.py`; mutant: "a fix that may open is handed the opening's refusal" |
| A fix is told that code, and neither the review's nor the opening's | `tests/test_evals.py::EvalJob.test_the_fixing_run_is_told_to_propose_once_a_finding_and_push_at_most_once`, `roles/dev-lead/prompt.md`; mutant: "a fix refuses by the review's code" |
| A fix is told to refuse only where its Task lists no Finding | `tests/test_evals.py::EvalJob.test_the_fixing_run_is_told_to_propose_once_a_finding_and_push_at_most_once`, `roles/dev-lead/prompt.md`; mutant: "a fix is not told when it has nothing to mend" |
| A fix with nothing to mend refuses, never completes | `tests/test_evals.py::EvalJob.test_the_fixing_run_is_told_to_propose_once_a_finding_and_push_at_most_once`, `roles/dev-lead/prompt.md`; mutant: "a fix with nothing to mend may answer completed" |
| A refused fix ends as an attempt before its Decision is read | `tests/test_apply.py::Apply.test_a_fixs_result_is_held_to_the_findings_its_decision_names`, `harness/apply.py`; mutant: "a refused fix is held to its Decision before its status" |
| A fix that may only open keeps dev-lead's code | `tests/test_harness.py::Engine.test_the_schema_handed_is_result_1_narrowed_and_never_a_copy_of_it`, `harness/engine.py`; mutant: "a fix that may only open is handed the opening's refusal" (issue 2755) |
