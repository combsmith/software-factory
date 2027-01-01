# 2740. A fix's Result is held to the Decision that admitted it

Status: accepted. 2027-01-01, the Solution Architect; issue 2572, pull request 2740. Extends decision 2736.

## Decision

`harness/apply.py` holds a fix's Result to the Decision that admitted it, and `harness/task.py` carries that Decision's reason and evidence on the fix's Task.

| What | Decided |
|---|---|
| Which Result | A `fix-findings` Intent's; any other is applied as before |
| Its Result | Shown, in order, the Lens Finding of each gate the evidence names, as `harness/read.py`'s `fixes` matches them for the author, for open Findings, none for another reason; else `findings_not_the_decisions`, the Factory's |
| A gate gone, resolved, no longer gating, or facts unread | `pull_moved` |
| A person's gate, a person's Finding or a conflict | `human_finding_not_built` or `conflict_not_built`, as decision 2736 stops them |

Limits:
- `harness/apply_step.py` does not yet give `job` a fix's work, so no fix's Result reaches this hold yet.
- `harness/apply.py` and `harness/read.py`'s `fixes` each match a fix to its gates, both through `gate.gates(derive.as_read(...))`, each with its own test and mutants; folding them into one is deferred.

## Why

A fix pushes onto a branch a person reviews. It is held to the Findings its Decision named, so a Result shown others is never written.

## Boundaries

| Boundary | Check |
|---|---|
| A fix's Result is held to its Decision | `tests/test_apply.py::Apply.test_a_fixs_result_is_held_to_the_findings_its_decision_names`, `harness/apply.py`; mutant: "a fix's Result is held to no Decision" |
| Its Findings, no more and no fewer | `tests/test_apply.py::Apply.test_a_fixs_result_is_held_to_the_findings_its_decision_names`, `harness/apply.py`; mutant: "a fix's Result may be shown more or fewer Findings" |
| Its Findings in order | `tests/test_apply.py::Apply.test_a_fixs_result_is_held_to_the_findings_its_decision_names`, `harness/apply.py`; mutant: "a fix's Result may be shown its Findings in any order" |
| A fix for a failed check is shown none | `tests/test_apply.py::Apply.test_a_fixs_result_is_held_to_the_findings_its_decision_names`, `harness/apply.py`; mutant: "a fix for a failed check is held to threads" |
| A gate gone since the Decision is the item's move | `tests/test_apply.py::Apply.test_a_fixs_result_is_held_to_the_findings_its_decision_names`, `harness/apply.py`; mutant: "a thread gone since the Decision is the Factory's slip" |
| Its gates are read as the Kernel marks them | `tests/test_apply.py::Apply.test_a_fixs_result_is_held_to_the_findings_its_decision_names`, `harness/apply.py`; mutant: "a fix's Result is held to gates read unmarked" |
| Facts it cannot read are the item's move | `tests/test_apply.py::Apply.test_a_fixs_result_is_held_to_the_findings_its_decision_names`, `harness/apply.py`; mutant: "a fix's facts it cannot read let its Result through" |
| Each Finding is its own Lens's | `tests/test_apply.py::Apply.test_a_fixs_result_is_held_to_the_findings_its_decision_names`, `harness/apply.py`; mutant: "a fix's Finding is its Role's" |
| A fix for a person's Finding or a conflict is refused | `tests/test_apply.py::Apply.test_a_fixs_result_is_held_to_the_findings_its_decision_names`, `harness/apply.py`; mutant: "a fix the Harness does not build is held to no Finding" |
| A person's gate among the evidence is refused | `tests/test_apply.py::Apply.test_a_fixs_result_is_held_to_the_findings_its_decision_names`, `harness/apply.py`; mutant: "a person's gate is held as a Lens's" |
| A fix with no Decision is refused | `tests/test_apply.py::Apply.test_a_fixs_result_is_held_to_the_findings_its_decision_names`, `harness/apply.py`; mutant: "a fix with no Decision is held to none" |
| A fix's Result is held to the Decision that admitted it | `tests/test_apply.py::Apply.test_a_fixs_result_is_held_to_the_findings_its_decision_names`, `harness/apply.py`; mutant: "what a fix's Result is held to carries no Decision" |
| No other Intent's Result is held to one | `tests/test_apply.py::Apply.test_a_fixs_result_is_held_to_the_findings_its_decision_names`, `harness/apply.py`; mutant: "any Intent's Result is held to a fix's Decision" |
