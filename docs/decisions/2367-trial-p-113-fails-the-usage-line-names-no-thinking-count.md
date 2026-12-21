# 2367. Trial P-113 fails: the usage line names no thinking count

Status: accepted. 2026-12-21, the Solution Architect; issue 2302, and item 4 of issue 2333. Closes the trial that `docs/decisions/2293-a-reader-on-googles-host-is-tried-by-its-first-review-run.md` named, by route (b) after trial P-112 failed.

## Decision

Trial P-113 is recorded as failed in `trials/P-113.json`: the usage line for the reader on Google's host shows neither that the output count holds the thinking nor that it leaves it out.

| What | Decided |
|---|---|
| The line read | Review Run 50699928300's, on factory/v0.1.30 at effort high, the first whose read ended |
| What it settled | `answer_none` fired, not `total_above`, since `_rule` tests it first; the usage holds the three counts alone; the total is above the prompt by 32,768 |
| The verdict | Fail: thinking "not shown by this Run", the line showing neither; a `total_above` gap would be inconclusive under item 4 of issue 2333, which the trial schema cannot hold |
| The P-113 page | A total gap no named thinking count covers is inconclusive; it describes `flat=`, `unnamed=` and the known names |
| P-112's null counts | Each `removed` entry says its field held null and no credential |

Limits:
- No review Run on factory/v0.1.29 asked the reader: each stopped at the day's ceiling on 2026-12-20. The trial took the first ended read on it or a later Release, a change committed with the result.
- The output count is not yet checked, as decision 2293's Limits ask: trial P-114, read through the Maintainer's login, asks whether the lines' cost is at least the bill and the billed output no more than the summed gaps.
- A fixture keeps no null count (issue 1156); letting one through is issue 2357.

## Why

The line is the one view of the answer that needs no second holder of the key (decisions 0035, 2293). The read was cut short with a completion count of nought, and the total is above the two counts by 32,768, a part the host did not name: the gap shows a disagreement, not its cause.

## Boundaries

| Boundary | Check |
|---|---|
| A trial fixture keeps a count's name only with a whole number, so the P-113 and P-112 fixtures list each null count in `removed`, the null case | `tools/check_trials.py`, `tests/test_tools.py::Trials.test_a_credential_in_a_fixture_is_caught`; mutant: "any Azure count may be null" |
