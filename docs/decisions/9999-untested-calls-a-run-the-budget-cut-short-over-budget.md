# 9999. Untested calls a run the budget cut short over budget

Status: accepted. 2026-12-24, the Solution Architect, issue 2481. Amends the row `The budget` of decisions 0166 and 2298: a run the budget cut short that times out is over budget, no longer an ERROR.

## Decision

| What | Decided | Because |
|---|---|---|
| The budget | As 2298. 0166's `one cut is an ERROR` ends: a run `left` gave less than its limit, and that times out, is UNCHECKED over budget, never an ERROR and never a kill | The budget cut it, so its timeout says nothing of the test |
| A run given its whole limit | Its timeout stays the ERROR "the run took longer than 600 s", which decision 2377 codes `timed_out` | Only then did the test itself outlast `TIMEOUT` |

Limits: a cut run that would have outlasted `TIMEOUT` anyway is called over budget too. It is called slow only by a run that reaches it with its whole limit.

## Why

Near the end of the budget, a kill's confirmation may begin past the deadline and get only a few seconds. When that run was cut, untested called the hunk a test past 600 s, so a reader saw a slow test where there was none. The desk replay for issue 2277, part B, found it.

## Boundaries

| Boundary | Check |
|---|---|
| A confirmation the budget cut short is UNCHECKED over budget | `tests/test_untested.py::test_a_confirmation_the_budget_cut_short_is_over_budget_and_a_run_past_its_own_limit_is_not`, `tools/untested.py`; mutant: "a run the budget cut short is a timeout" |
| A run given its whole limit that times out stays a timeout | `tests/test_untested.py::test_a_confirmation_the_budget_cut_short_is_over_budget_and_a_run_past_its_own_limit_is_not`, `tools/untested.py`; mutant: "a run given its whole limit that times out is over budget" |
