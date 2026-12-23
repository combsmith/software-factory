# 2395. A trial fixture keeps a null usage count the host sent

Status: accepted. 2026-12-22, the Solution Architect; issue 2357. Amends decision 2367, as the Decision says; the rule was issue 1156's, which no record held.

## Decision

The fixtures' check lets a usage count's name through with a whole number or null, as `refused_key` in `tools/check_trials.py` says. The redaction, `tools/redact_trial.py`, uses the same rule, so it keeps a null count.

This record supersedes three parts of decision 2367: its Limits line "A fixture keeps no null count", its Decision row "P-112's null counts", and its Boundary row's text, which stays unedited because a record is never edited. This pull request renames that row's mutant to "a count may not be null". 2367 stands in all else.

| What | Decided |
|---|---|
| Null | Kept for every count's name. Caps and counts are no longer told apart, and `KEY_CAPS` is gone |
| Anything else | A string, a number given as text, a negative, a fraction, a boolean, a list or an object stays refused |
| No value read | A count named in a line of text, with no value read, stays refused |
| The fixtures | P-112 and P-113 hold their null counts again, and `removed` no longer lists them |

Limits:
- A null under a count's name outside a usage, in a token cache say, is kept too. It holds nothing.

## Why

A host that gives no count sends null. The redaction listed those nulls under `removed`, as if they had held credentials, so P-112's fixture could not show in a form a check reads that its counts were null. A null holds no value, so letting it through cannot keep a credential. Keeping null for caps alone was rejected: nothing makes a cap's null safer than a count's.

## Boundaries

| Boundary | Check |
|---|---|
| A null count passes the check, and any other value but a whole number is refused | `tools/check_trials.py`, `tests/test_tools.py::Trials.test_a_credential_in_a_fixture_is_caught`; mutant: "a count may not be null" |
| The redaction keeps a null count, and refuses a count named in text | `tools/redact_trial.py`, `tools/check_trials.py`, `tests/test_tools.py::Redaction.test_an_advisory_readers_cap_and_counts_are_kept`; mutant: "a count named where no value is known is kept" |
