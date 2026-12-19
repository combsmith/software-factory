# 2293. A reader on Google's host is tried by its first review Run

Status: accepted. 2026-12-19, the Solution Architect, on the Maintainer's word of that day; issue 2286, part of issue 390. Extends `docs/decisions/1893-an-advisory-reader-reaches-a-third-host-family-by-its-own-header.md`: a reader on Google's host no longer waits on a trial first.

## Decision

The reader `carbon` is configured on Google's host before any trial of its answer; the first review Run that asks it is that trial.

| What | Decided |
|---|---|
| Host and API | Google's host, `chat`; the model code from Google's models page |
| Effort | `high` in both slots: the model takes no `xhigh`, and `max` is sent as `xhigh` (decision 1893) |
| Caps | 64,000 output tokens, Google's default most; 190,000 prompt bytes; 900 seconds an ask; a share of 1,200, its lane its own |
| Price | $4 input and $20 output a million tokens, thinking counted as output: the Standard paid tier of https://aistudio.google.com/docs/pricing, read 2026-12-19 |
| Worst case | Astra 190,000 × 10 + 72,000 × 40 = $4.78; Kimi 190,000 × 2.3 + 64,000 × 11.5 = $1.173; `carbon` 190,000 × 4 + 64,000 × 20 = $2.04, each over a million. The sum, $7.993, is the new `advisory_worst_case_usd`, under the Run's ceiling of $9 |
| The trial's record | No fixture: a later record cites the Run's Result, its `answering_model`, counts and cost |

Limits:
- If that Result is `not_the_model` with no `answering_model`, or a completed read has no counts, a trial of the raw answer by a workflow of its own is owed, amending decision 1893.
- A wrong model code costs a second change and a Release, as it did for trial P-75.
- No check holds that a reader on another of Google's models names neither `xhigh` nor `max`.

## Why

The key may be used in CI alone, held by the served Release's advise step, so no trial runs without a protected edit or a Release. An untried answer fails safe: a name not the pin is `not_the_model` (decision 0243), and an unread cost counts at the worst case under the day's ceiling (decision 1939). A one-off workflow was rejected: a second holder of a production key for one call.

## Boundaries

| Boundary | Check |
|---|---|
| A reader on Google's host is asked a chat alone | `tests/test_tools.py::Repo.test_a_reader_is_an_advisory_lens_and_the_days_ceiling_has_no_default`, `tools/check_examples.py`; mutant: "a Google reader may be asked a response" |
| The worst case covers every reader's caps and prices | `tests/test_tools.py::Repo.test_a_reader_is_an_advisory_lens_and_the_days_ceiling_has_no_default`, `tools/check_examples.py`; mutant: "the worst case may be under what a read may cost" |
| Each host family's lane fits the step's whole | `tests/test_tools.py::Repo.test_a_reader_is_an_advisory_lens_and_the_days_ceiling_has_no_default`, `tools/check_examples.py`; mutant: "every reader's share is summed in one lane" |
