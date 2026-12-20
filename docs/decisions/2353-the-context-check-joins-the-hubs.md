# 2353. The context check joins the hubs

Status: accepted. 2026-12-20, the Factory Builder, under the Maintainer's pre-approval of 2026-11-08; issue 2347. Amends decision 2341's row `The hubs` under its row `Joining`.

## Decision

| What | Decided | Because |
|---|---|---|
| The hubs | 2341's seven, and `tools/check_context.py` 4 | Four of the nine PRs replayed that change it ended in a 600 s ERROR on the full reach, which 2341's `Joining` row admits |
| Its named set | Its mutant lists' tests and those reaching it, as 2341's; a new mutant lists the two `Verify` tests that alone killed 1561's revert, so they join it | Without them that kill is lost; with them it takes 177 s, not 742 s |
| The shares | At the desk, on 1555, 1561, 1564, 1570, 1574, 1604, 1825, 1831 and 1946: kills 12, then 13; ERRORs 4, then 0; UNCHECKED 0, then 3; a pass of the named set took 174 s | No kill is lost, and each run ends well within `TIMEOUT` |
| The three UNCHECKED | 1564 and 1570, each a cap moved in `SHRINKING`, and 1946's hunk at line 303 | 1570's mutant survives the whole suite, 2428 tests, so its ERROR hid a survivor, not a kill |
| Not here | `tools/check_trials.py`'s named set, 81 tests, takes 239 s alone, under 600 s (issue 2347's comment 7886290411), so it needs no record. CI's week since e08925c01 is read on issue 2277, its part B | Issue 2347 asks for both |
| Limits | 2341's. A narrowed pass is a row of the summary, with no warning, so a survivor here is seen only there | A 600 s ERROR had no warning either |

## Why

A change of a context file's cap ran past `TIMEOUT` on every test that reaches the check, so its hunks said nothing.

## Boundaries

| Boundary | Check |
|---|---|
| A file within its cap may not join the files that shrink | `tests/test_tools.py::Verify.test_another_working_tree_inside_this_one_is_not_read`, `tests/test_tools.py::Verify.test_every_check_has_a_test_in_which_it_fails`, `tools/check_context.py`; mutant: "a file within its cap may join the list of those that shrink" |
