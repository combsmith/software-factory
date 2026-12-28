# 2627. dev-lead's instructions and its empty set come before its manifest

Status: accepted. 2026-12-28, the Solution Architect's ruling on issue 2571's first piece; issue 2571, pull request 2627. Extends decisions 0217, 0219 and 0242, and copies record 2408's split for qa-lead.

## Decision

`roles/dev-lead/prompt.md` is the instructions of `dev-lead`, the author of every commit after the opening one (design sections 4.1 and 9.1), for its one Intent, `implement`. `evals/dev-lead/cases.json` is that Intent's development set, with no case. No manifest comes with them: it waits on dev-lead's App, which the Maintainer registers.

| What | Decided |
|---|---|
| The round | A Run on the draft the Factory opened, at the draft's head, while its checks fail (decision 0217): one push, one commit |
| The target | The tests the contract names for its criteria of kind `test`; the code they test changes, never the tests |
| What it may not touch | Each path the contract lists in `protected_paths`, any workflow, a check's configuration, and any secret |
| What it answers | One `push_commits`, no other Effect; no Finding and no verdict. The draft's ready mark is the Factory's |
| The set | `role` `dev-lead`, `intent` `implement`, count 0 and no `gate`, so a development set (decision 0164); cases are the Maintainer's, in the private home |

Limits:
- No manifest names dev-lead, and no Intent of `config/defaults.json` names it as `author_role`, so nothing runs these instructions yet.
- The instructions name no refusal: a Task with no opening is handed the review's code, `task_not_a_review`, and dev-lead's own code comes with the wiring in `harness/`.
- `roles/dev-lead/` is not protected in `config/hooks.json`; it joins with the manifest, as qa-lead's did (record 2422).
- Only the instructions keep the push off `protected_paths`; the guard of FR-14 holds it once built.

## Why

Trial P-120 hands dev-lead's instructions to five issues before `harness/work.py` builds its Task, so the instructions come first. A gate Intent names an eval set of its own Role and Intent, so the set comes before the manifest, as it did for qa-lead.

## Boundaries

| Boundary | Check |
|---|---|
| The development set of `implement` is listed, of its own Role and Intent | `tests/test_evals.py::TheSet.test_the_manifest_counts_its_cases_and_holds_no_case`, `tools/check_examples.py`; mutant: "the dev-lead set is not held" |
| The round is told the contract's tests are its target, never its to change | `tests/test_evals.py::EvalJob.test_the_implementing_run_is_told_the_contracts_tests_are_its_target_and_not_its_to_change`, `roles/dev-lead/prompt.md`; mutant: "the implementing Run may change the tests to pass" |
| The round is told no path the contract protects is its | `tests/test_evals.py::EvalJob.test_the_implementing_run_is_told_the_contracts_tests_are_its_target_and_not_its_to_change`, `roles/dev-lead/prompt.md`; mutant: "the implementing Run may change a protected path" |
| The round adds nothing unasked and gives no verdict | `tests/test_evals.py::EvalJob.test_the_implementing_run_is_told_to_add_nothing_unasked_and_give_no_verdict`, `roles/dev-lead/prompt.md`; mutant: "the implementing Run may give a verdict" |
| The round asks for its push alone, and never marks the draft ready | `tests/test_evals.py::EvalJob.test_the_implementing_run_is_told_to_ask_for_its_push_alone`, `roles/dev-lead/prompt.md`; mutant: "the implementing Run may mark its draft ready" |
