# 9999. A fix answers each of its Findings once, in at most one push

Status: accepted. 2026-12-31, the Solution Architect; issue 2572. Extends decisions 0216 and 2627.

## Decision

`roles/dev-lead/prompt.md` gives dev-lead's `fix-findings` instructions a section of their own. `evals/dev-lead-fix-findings/cases.json` is that Intent's empty development set.

| What | Decided |
|---|---|
| When | A ready pull request the Factory opened for an issue (decision 0216) |
| What it is shown | The head, and the reason and evidence of the Kernel's Decision; no check's output |
| Its Findings | Each gate derive's `for_author` names: a Lens's by its `f_` id, labelled `role`, security ones too |
| A person's gate | A text labelled by its writer's trust; answered by the push alone, no Disposition; the person closes it |
| What it answers | One proposal each listed Finding, none for another; no decision, Finding or coverage |
| Its push | At most one, of one commit, through the author Role's App, never the opener's (decision 0005) |
| What binds it | The round's rules: the contract, its tests and its protected paths are not its own |
| The set | `dev-lead`, `fix-findings`, count 0, no `gate`: a development set (decision 0164) |

Limits:
- No field of `task/1` carries the Decision's reason and evidence yet; the fix Task of `harness/read.py` adds it.
- No Harness code builds or pushes a fix, and no manifest names dev-lead.
- The fix has no refusal of its own yet.
- A conflict with the base ends at the read step as a person's, never a fix's (issue 2723).
- Nothing says which person's gate a push meant to answer.
- A rejected proposal does not yet give the turn back to the author (issue 2724).
- `harness/run.py` loads one prompt a Role, so a round reads the fix's section too.

## Why

The Kernel admits `fix-findings` on a Factory-opened pull request, but dev-lead had no instructions for it. A Disposition names an `f_` id, which a person's thread lacks, and design section 4.3 leaves a person's Finding to that person. So the author proposes on a Lens's Findings alone.

## Boundaries

| Boundary | Check |
|---|---|
| The development set of `fix-findings` is listed, of its own Role and Intent | `tests/test_evals.py::TheSet.test_the_manifest_counts_its_cases_and_holds_no_case`, `tools/check_examples.py`; mutant: "the dev-lead fix-findings set is not held" |
| Each Intent is told which section is its | `tests/test_evals.py::EvalJob.test_each_of_dev_leads_intents_is_told_which_section_is_its`, `roles/dev-lead/prompt.md`; mutant: "each Intent is not told its section" |
| A fix is shown no check's output | `tests/test_evals.py::EvalJob.test_the_fixing_run_is_told_what_it_is_shown_and_whose_each_thread_is`, `roles/dev-lead/prompt.md`; mutant: "the fixing Run is shown a check's output" |
| A fix's Findings are named by id, security ones among them | `tests/test_evals.py::EvalJob.test_the_fixing_run_is_told_what_it_is_shown_and_whose_each_thread_is`, `roles/dev-lead/prompt.md`; mutant: "a security Finding is left out of the fix" |
| A person's thread is that person's to close | `tests/test_evals.py::EvalJob.test_the_fixing_run_is_told_what_it_is_shown_and_whose_each_thread_is`, `roles/dev-lead/prompt.md`; mutant: "a person's thread is the fixing Run's to close" |
| One proposal a listed Finding, and none for another | `tests/test_evals.py::EvalJob.test_the_fixing_run_is_told_to_propose_once_a_finding_and_push_at_most_once`, `roles/dev-lead/prompt.md`; mutant: "a fix proposes for a Finding it was not handed" |
| No decision on its own proposal | `tests/test_evals.py::EvalJob.test_the_fixing_run_is_told_to_propose_once_a_finding_and_push_at_most_once`, `roles/dev-lead/prompt.md`; mutant: "a fix judges its own proposal" |
| At most one push, and no other Effect | `tests/test_evals.py::EvalJob.test_the_fixing_run_is_told_to_propose_once_a_finding_and_push_at_most_once`, `roles/dev-lead/prompt.md`; mutant: "a fix may push more than once" |
