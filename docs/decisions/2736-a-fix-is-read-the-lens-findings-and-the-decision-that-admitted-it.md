# 2736. A fix is read the Lens Findings and the Decision that admitted it

Status: accepted. 2026-12-31, the Solution Architect; issue 2572. Extends decisions 0110, 0216, 2716 and 2729, and discharges 2729's first Limit.

## Decision

`harness/read.py` reads the author Role's `fix-findings` Task inputs on a pull request, and `task/1` carries the Decision that admitted it.

| What | Decided |
|---|---|
| Which Run | A pull request's `fix-findings` of the Kernel's `author_role`; any other is read as before |
| Not built yet | A Decision for a person's Finding, `human_finding_not_built`, or for a conflict, `conflict_not_built`, before the pull request is read |
| Its Findings | Each gate the Decision's evidence names, in that order, as `gate.gates` reads the facts the Kernel marks; security ones too |
| Each Finding | The thread's own Lens's `f_` id and words, read as a review's (issue 856) |
| A gate gone, facts unread or unmarkable, or a person's gate | `pull_moved`, or `human_finding_not_built`, whatever id it shares |
| A failed check or criterion | No Finding |
| The Task | `decision`: the reason and evidence, from the pass record, on a `fix-findings` Task alone; evidence is codes, at most 100; refused on any other Intent |

Limits:
- No port reads a person's thread or review text yet (issue 2734), so no fix is built for one; the Kernel still admits it (issue 2735).
- A gate opened since the Decision is not shown, and one is matched by its id alone: its turn is read again at the next Decision.
- Evidence outside the Task's one pattern, a check named with a slash among it, is no Task.
- A Finding whose words cannot be read ends the Run `findings_not_shown` in `harness/run.py`, as a review's does.
- No Harness code gives a fix its work or pushes it yet.

## Why

A fix mends what the Kernel named. The review's own rule, the Run's Lens's threads, shows the author nothing. A person's gate given by id alone would be answered unread, because `whose_turn` hands it back after the author's push. So a fix is built only where each gate's words can be read.

## Boundaries

| Boundary | Check |
|---|---|
| A fix is shown the Lens gates its Decision names, in that order | `tests/test_steps.py::Reader.test_the_reader_hands_a_fix_the_lens_findings_its_decision_names`, `harness/read.py`; mutant: "a fix is shown its Role's own Lens's Findings" |
| Each Finding is its own Lens's | `tests/test_steps.py::Reader.test_the_reader_hands_a_fix_the_lens_findings_its_decision_names`, `harness/read.py`; mutant: "a fix's Finding's text is asked of its Role" |
| The gates are read as the Kernel marks them | `tests/test_steps.py::Reader.test_the_reader_hands_a_fix_the_lens_findings_its_decision_names`, `harness/read.py`; mutant: "a fix's gates are read unmarked" |
| A fix for a failed check is shown no Finding | `tests/test_steps.py::Reader.test_the_reader_hands_a_fix_the_lens_findings_its_decision_names`, `harness/read.py`; mutant: "a fix for a failed check is shown gates" |
| A gate gone stops the read | `tests/test_steps.py::Reader.test_the_reader_hands_a_fix_the_lens_findings_its_decision_names`, `harness/read.py`; mutant: "a gate gone is shown" |
| Facts it cannot read stop the read | `tests/test_steps.py::Reader.test_the_reader_hands_a_fix_the_lens_findings_its_decision_names`, `harness/read.py`; mutant: "a fix whose facts cannot be read is shown none" |
| Marks it cannot make stop the read | `tests/test_steps.py::Reader.test_the_reader_hands_a_fix_the_lens_findings_its_decision_names`, `harness/read.py`; mutant: "a fix whose marks cannot be made reads the facts unmarked" |
| A person's request under a Lens gate's id builds no fix | `tests/test_steps.py::Reader.test_the_reader_hands_a_fix_the_lens_findings_its_decision_names`, `harness/read.py`; mutant: "a gate's first holder alone is asked whether it is a person" |
| A person's gate builds no fix | `tests/test_steps.py::Reader.test_the_reader_hands_a_fix_the_lens_findings_its_decision_names`, `harness/read.py`; mutant: "a person's gate is shown to a fix" |
| A fix for a person's Finding is not built | `tests/test_steps.py::Reader.test_the_reader_hands_a_fix_the_lens_findings_its_decision_names`, `harness/read.py`; mutant: "a fix for a person's Finding is built" |
| A conflict's fix is not built | `tests/test_steps.py::Reader.test_the_reader_hands_a_fix_the_lens_findings_its_decision_names`, `harness/read.py`; mutant: "a conflict's fix is built" |
| Only the author's fix is read as one | `tests/test_steps.py::Reader.test_the_reader_hands_a_fix_the_lens_findings_its_decision_names`, `harness/read.py`; mutant: "another Role's fix is read as the author's" |
| A fix's Task carries its Decision | `tests/test_harness.py::Task.test_a_fix_is_told_the_reason_and_evidence_of_the_decision_that_admitted_it`, `harness/task.py`; mutant: "a fix is told no Decision" |
| No other Task carries one | `tests/test_harness.py::Task.test_a_fix_is_told_the_reason_and_evidence_of_the_decision_that_admitted_it`, `harness/task.py`; mutant: "every Task is told its Decision" |
