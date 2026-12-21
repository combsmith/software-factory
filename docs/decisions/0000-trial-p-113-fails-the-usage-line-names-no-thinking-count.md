# 0000. Trial P-113 fails: the usage line names no thinking count

Status: accepted. 2026-12-21, the Solution Architect; issue 2302, and item 4 of issue 2333. Closes the trial that `docs/decisions/2293-a-reader-on-googles-host-is-tried-by-its-first-review-run.md` named, by route (b) after trial P-112 failed.

## Decision

Trial P-113 is recorded as failed in `trials/P-113.json`: the advise step's usage line for the reader on Google's host shows neither that the output count holds the thinking nor that it leaves it out.

| What | Decided |
|---|---|
| The line read | Review Run 50699928300's, on factory/v0.1.30 at effort high, the first whose read of the reader ended |
| What it settled | The rule that fired is `answer_none`, not `total_above`, since `_rule` tests it first; the usage object holds the three counts alone; the total is above the prompt count by 32,768 |
| The verdict | Fail: thinking "not shown by this Run", inconclusive under item 4 of issue 2333, since a total gap with no named part shows only that the counts disagree |
| The P-113 page | A total gap that no thinking count the line names covers is inconclusive; it describes the line's known names, `flat=` and `unnamed=` |
| P-112's null counts | Each `removed` entry says its field held null and no credential |

Limits:
- No review Run on factory/v0.1.29 asked the reader: each stopped at the day's ceiling on 2026-12-20, its actual spend and one Run's worst case above $50. The trial was moved, before any line was read, to the first ended read on that Release or a later one.
- The output count is not yet checked, as decision 2293's Limits ask: trial P-114 asks the bill, over a window where this reader is the key's only use, whether the cost the lines give is at least the amount billed, and whether the billed output tokens are no more than the summed gaps. It is read through the Maintainer's login.
- The fixtures keep no JSON null for a count, since the check refuses one (issue 1156); letting one through is a protected change, issue 2357.
- The fail goes to the Maintainer before the reader's counts are trusted.

## Why

The line is the only view of the raw answer that a second holder of the key would not need (decisions 0035, 2293). The read was cut short at the reader's cap with a completion count of nought, so the host counted its output in the total alone and named no part; the gap shows a disagreement, not its cause.

## Boundaries

| Boundary | Check |
|---|---|
| A trial fixture keeps a count's name only with a whole number, so the P-113 and P-112 fixtures list each null or `absent` count in `removed` | `tools/check_trials.py`, `tests/test_tools.py::Trials.test_a_credential_in_a_fixture_is_caught`; mutant: "any Azure count may be null" |
