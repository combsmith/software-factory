# 1881. A Run's advisory readers are held to a ceiling of its own

Status: accepted. 2026-12-12, the Solution Architect; the Maintainer agreed the figure of 9 that day; issue 1749. Amends the Spend row of `docs/decisions/0224-a-second-model-family-reads-a-change-as-an-advisory-lens-inside-the-reviews-run-and-pr-review-adopts-only-what-it-checked.md` and of `docs/decisions/0243-an-advisory-lenss-spend-configuration-and-model-pin-are-worded-by-the-configurations-keys.md`: beside the day's ceiling, each Run has its own.

## Decision

The advise step holds a Run's readers to `advisory_ceiling_usd_per_run`, as well as the day's ceiling the pass holds.

| What | Decided |
|---|---|
| Worst case | A reader's is its `prompt_characters` at its input price and its `output_tokens` at its output price, both per million. One that is no finite figure of nought or more is past the ceiling. |
| Order | The readers to be asked are asked in `advisory`'s order while their worst cases together are at most the ceiling, both rounded to the millionth. |
| Past it | The first reader past the ceiling, and each after it, asks nothing and is `incomplete`, `budget`, as the day's ceiling refuses. |
| Not due | A reader with no key, or with a diff too large for it, spends none of the ceiling. |
| No figure | With no ceiling, or one that is not a number above nought and at most 10,000, no reader is asked. The figure is the Maintainer's; the configuration holds 9. |

Limits: the ceiling bounds what one Run may cost at the worst; what it spends is still counted by the day's ceiling, and a reader refused is not asked later.

## Why

New readers are coming on two more credits, and the day's ceiling alone lets one Run ask them all. A cap per Run keeps the order of `advisory` the order of worth: the readers first in it are asked first. Counting worst cases, not spend, decides before any reader is asked, and needs no clock.

## Boundaries

| Boundary | Check |
|---|---|
| A reader past the ceiling asks nothing and is `budget` | `tests/test_advise.py::Advise.test_a_runs_readers_are_asked_in_order_while_their_worst_cases_fit_its_ceiling`, `harness/advise.py`; mutant: "a reader past the Run's ceiling is asked" |
| Worst cases that sum to the ceiling are asked | `tests/test_advise.py::Advise.test_a_runs_readers_are_asked_in_order_while_their_worst_cases_fit_its_ceiling`, `harness/advise.py`; mutant: "a Run's readers may cost exactly their ceiling and no reader is asked" |
| With no ceiling no reader is asked | `tests/test_advise.py::Advise.test_a_runs_readers_are_asked_in_order_while_their_worst_cases_fit_its_ceiling`, `harness/advise.py`; mutant: "with no ceiling every reader is asked" |
| A worst case counts its prompt | `tests/test_advise.py::Advise.test_a_runs_readers_are_asked_in_order_while_their_worst_cases_fit_its_ceiling`, `harness/advise.py`; mutant: "a reader's worst case leaves out its prompt" |
| The ceiling is a figure above nought | `tests/test_tools.py::Repo.test_a_runs_ceiling_is_a_figure_beside_the_days_with_no_default`, `schemas/harness.schema.json`; mutant: "a Run's ceiling may be nought" |
| A worst case of no finite figure is past the ceiling | `tests/test_advise.py::Advise.test_a_runs_readers_are_asked_in_order_while_their_worst_cases_fit_its_ceiling`, `harness/advise.py`; mutant: "a reader's worst case of no finite figure is under any ceiling" |
| A reader not due spends none of it | `tests/test_advise.py::Advise.test_a_runs_readers_are_asked_in_order_while_their_worst_cases_fit_its_ceiling`, `harness/advise.py`; mutant: "a reader not to be asked spends the ceiling" |
| The pass reserves a Run's own read at the lesser of the worst case and the Run's ceiling (issue 1915) | `tests/test_controller.py::Advisory.test_a_run_is_reserved_no_more_than_its_own_ceiling`, `controller/advisory.py`; mutant: "a Run's own reservation passes its ceiling" |
| A Run in flight or of unknown cost counts that lesser figure. Limits: one in flight at a Release before this record is undercounted until its cost is read | `tests/test_controller.py::Advisory.test_a_run_is_reserved_no_more_than_its_own_ceiling`, `controller/advisory.py`; mutant: "a Run in flight is counted past its ceiling" |
