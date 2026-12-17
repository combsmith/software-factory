# 1939. An advisory reader with no cost counts its own worst case

Status: accepted. 2026-12-14, the Solution Architect; issue 933. Amends the Spend row of `docs/decisions/0224-a-second-model-family-reads-a-change-as-an-advisory-lens-inside-the-reviews-run-and-pr-review-adopts-only-what-it-checked.md` and of `docs/decisions/0243-an-advisory-lenss-spend-configuration-and-model-pin-are-worded-by-the-configurations-keys.md`: a reader with no cost no longer makes its Run's cost unknown.

## Decision

The advise step writes a Run's cost as what its readers were billed, with each asked reader that gave no cost at its own worst case.

| What | Decided |
|---|---|
| Worst case | The reader's own, as decision 1881 words it: its prompt's bound and its output cap at its prices. Each billed cost is taken at its own whole millionths; the exact sum is counted up once to a whole millionth. |
| No Result | A reader that was asked and has no Result counts its worst case too, once the step has ended. |
| Unknown | The cost stays null for a step stopped while a reader had no Result, for a worst case that is no finite figure of nought or more, and for a sum past what `advice-cost/1` holds. |
| Another model | A reader answered by a model not its own bounds nothing: the cost stays null, since its prices are not that model's. |
| A refusal | A reader's refusal is not counted at nought. Trial P-76's filtered read said no tokens, and so did its cancelled read, whose billing is still owed. |

The pass counts a null cost as before.

Limits: the cost file does not say which dollars were billed and which are a bound. Owed before any refusal counts nought: a trial with a billing figure that names the request.

## Why

An author whose diff trips one reader's filter could shut the day's readers, since each such Run counted the whole worst case of every reader at no spend. The step already bounds each reader for the Run's ceiling, and `tools/check_examples.py` holds the configured worst case at or above those bounds together, so the count can only fall. Per-reader figures in `advice-cost/1` were rejected: the pass would price a Run from its own configuration, not the Run's.

## Boundaries

| Boundary | Check |
|---|---|
| A reader that gave no cost counts its own worst case beside what the others were billed | `tests/test_advise.py::Advise.test_a_reader_that_gives_no_cost_counts_its_own_worst_case`, `harness/advise.py`; mutant: "a reader that gave no cost makes the Run's cost unknown" |
| A reader asked with no Result counts its worst case once the step has ended | `tests/test_advise.py::Advise.test_a_reader_that_gives_no_cost_counts_its_own_worst_case`, `harness/advise.py`; mutant: "a reader asked with no Result leaves the cost unknown when the step has ended" |
| A step stopped while a reader had no Result leaves the cost unknown | `tests/test_advise.py::Advise.test_the_runs_cost_is_true_wherever_the_step_stops`, `harness/advise.py`; mutant: "a step stopped while a reader had no Result counts that reader's worst case" |
| A worst case that is no finite figure of nought or more leaves the cost unknown | `tests/test_advise.py::Advise.test_a_reader_that_gives_no_cost_counts_its_own_worst_case`, `harness/advise.py`; mutant: "a reader's worst case under nought is summed into the Run's cost" |
| An answer from another model leaves the cost unknown | `tests/test_advise.py::Advise.test_a_reader_that_gives_no_cost_counts_its_own_worst_case`, `harness/advise.py`; mutant: "another model's answer counts the pinned reader's worst case" |
| An ended answer that names no model leaves the cost unknown, cut short or not (issue 2083) | `tests/test_advise.py::Advise.test_a_reader_that_gives_no_cost_counts_its_own_worst_case`, `harness/advise.py`; mutant: "an answer that names no model counts the pinned reader's worst case" |
| A sum past what the schema holds is unknown | `tests/test_advise.py::Advise.test_a_reader_that_gives_no_cost_counts_its_own_worst_case`, `harness/advise.py`; mutant: "a Run's cost past what its schema holds is written" |
| The sum is exact and counted up once, so a float's noise is never billed | `tests/test_advise.py::Advise.test_a_reader_that_gives_no_cost_counts_its_own_worst_case`, `harness/advise.py`; mutant: "each worst case is counted up before the sum is" |
