# 2293. A reader on Google's host is tried by its first review Run

Status: accepted. 2026-12-19, the Solution Architect, on the Maintainer's word of that day; issue 2286, part of issue 390. Extends `docs/decisions/1893-an-advisory-reader-reaches-a-third-host-family-by-its-own-header.md`: a reader on Google's host no longer waits on a trial first.

## Decision

The reader `carbon` is configured on Google's host before any trial of its answer; the first review Run that asks it is that trial.

| What | Decided |
|---|---|
| Host and API | Google's host, `chat`; the model code from Google's models page |
| Effort | `high` in both slots: the model takes no `xhigh`, and `max` is sent as `xhigh` (decision 1893) |
| Caps | 64,000 output tokens, Google's default; 190,000 prompt bytes; 900 seconds; a share of 1,200 |
| Price | $4 input, $20 output a million tokens, thinking as output: Standard tier, https://aistudio.google.com/docs/pricing, 2026-12-19 |
| Worst case | Astra 190,000 × 10 + 72,000 × 40 = $4.78; Kimi 190,000 × 2.3 + 64,000 × 11.5 = $1.173; `carbon` 190,000 × 4 + 64,000 × 20 = $2.04, each over a million. Sum $7.993, under the Run's $9 |
| The trial | The first review Run asking it; issue 2302 adds its fixture to `trials/`: `answering_model`, counts, cost |

Limits:
- A `not_the_model` with no `answering_model`, or a completed read with no counts, owes a trial of the raw answer by its own workflow.
- A wrong model code costs a change and a Release (trial P-75).
- No check holds that a reader on another of Google's models names neither `xhigh` nor `max`.
- The closing record checks the output count: if the output count excludes the thinking tokens and no total is given, a read is priced low.
- The day's $50 now admits six Runs of unknown cost, not eight.

## Why

The key may be used in CI alone, held by the served Release's advise step, so no trial runs without a protected edit or a Release. An untried answer fails safe: a name not the pin is `not_the_model` (decision 0243), and its null cost counts at the configured worst case under the day's ceiling (decisions 1939, 0243). A one-off workflow was rejected: a second holder of a production key for one call.

## Boundaries

| Boundary | Check |
|---|---|
| A reader on Google's host is asked a chat alone | `tests/test_tools.py::Repo.test_a_reader_is_an_advisory_lens_and_the_days_ceiling_has_no_default`, `tools/check_examples.py`; mutant: "a Google reader may be asked a response" |
| The worst case covers every reader's caps and prices | `tests/test_tools.py::Repo.test_a_reader_is_an_advisory_lens_and_the_days_ceiling_has_no_default`, `tools/check_examples.py`; mutant: "the worst case may be under what a read may cost" |
| Each host family's lane fits the step's whole | `tests/test_tools.py::Repo.test_a_reader_is_an_advisory_lens_and_the_days_ceiling_has_no_default`, `tools/check_examples.py`; mutant: "every reader's share is summed in one lane" |
