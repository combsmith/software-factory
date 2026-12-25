# 2512. A repo variable may switch an advisory reader off

Status: accepted. 2026-12-25, the Solution Architect; issue 2504, "harness: let a repo Variable switch an advisory reader off without a cut". Extends decision 2384; amends the Cost row of decision 2294 and the Spend row of decision 0224.

## Decision

The repo variable `FACTORY_ADVISORY_OFF` may switch named advisory readers off, without a Release. A reader switched off is asked nothing and costs nothing.

| What | Decided |
|---|---|
| Where | The variable of the repo the Controller runs for, read by its pass as decision 2384's ceiling is; no org's variable counts |
| Form | Configured readers' names, a comma between two, no space, each once, at most 16. Unset, no reader is off |
| Malformed or unreadable | A name no reader has, one twice, any other text, a refusal or a bad body: every configured reader is off, with an alert of its own, `advisory_off_unreadable`, and no pause. The day's yes stands |
| Told | Each entry that holds `advisory_ask` holds `advisory_off`; the pass record's `advisory_off` holds the names and the readers off, never the text |
| The step | A reader the entry names is `incomplete`, `switched_off`, after `rerun` and `budget` and before `no_key`; an entry with no list it can read switches every reader off |
| Cost | A reader switched off is dropped before the per-Run ceiling counts; a first reader switched off never calls its fallback, `not_called`. `admits` is unchanged |
| What is owed | A second part builds the step's rows in `harness/advise.py`, where a record holding the code switches every reader off, listed or not; it adds their Boundary rows and the design's §4.7 row |

Limits:
- As with 2384, a repo admin who is not the Maintainer can switch readers off; only the Factory's Apps are held from writing it.
- The second part merges after this one: a step before its pass would read every entry as all off.

## Why

The Maintainer asked to drop a reader whose credit runs out, or that misbehaves, in a minute. Switching off only lowers spend, so a variable that cannot be read switches every reader off rather than guess which are on.

## Boundaries

| Boundary | Check |
|---|---|
| The variable names only configured readers, once each, in its one form | `tests/test_controller.py::Advisory.test_the_off_variable_names_only_configured_readers_once_each`, `controller/advisory.py`; mutant: "an off variable may name a reader twice" |
| A malformed variable switches every reader off | `tests/test_controller.py::Advisory.test_the_off_variable_names_only_configured_readers_once_each`, `controller/advisory.py`; mutant: "an off variable in no form switches no reader off" |
| GitHub holding none is unset; any other answer but a value is unreadable | `tests/test_adapters.py::AdvisoryOff.test_an_off_variable_github_holds_none_of_is_unset_and_one_set_is_its_text`, `tests/test_adapters.py::AdvisoryOff.test_an_off_variable_refused_or_answered_otherwise_is_unreadable`, `adapters/pause.py`; mutant: "an off variable GitHub holds none of is unreadable" |
| An unreadable variable, or a read never handed, switches every reader off | `tests/test_controller.py::Record.test_the_pass_tells_each_review_the_readers_the_off_variable_switches_off`, `controller/pass_.py`; mutant: "a read the entry never handed is read as no reader off" |
| Each review is told the readers off, and the record holds no text | `tests/test_controller.py::Record.test_the_pass_tells_each_review_the_readers_the_off_variable_switches_off`, `controller/pass_.py`, `schemas/pass.schema.json`; mutant: "the pass tells no review the readers switched off" |
| An unreadable variable raises an alert of its own, and no pause | `tests/test_controller.py::Record.test_an_unreadable_off_variable_raises_an_alert_of_its_own_and_no_pause`, `controller/health.py`; mutant: "an unreadable off variable raises no alert" |
