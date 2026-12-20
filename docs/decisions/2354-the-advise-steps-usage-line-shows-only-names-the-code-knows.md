# 2354. The advise step's usage line shows only names the code knows

Status: accepted. Replaces `docs/decisions/2320-the-advise-step-logs-an-answers-usage-in-counts-and-codes-alone.md`, 2026-12-20, the Solution Architect; issue 2333.

## Decision

For each read that ended, the advise step writes one line to its log, `harness.advise: <lens> usage <words>`, made by `adapters/advice.py`'s `usage_line`; trial P-113 reads it for the reader on Google's host.

| What | Decided |
|---|---|
| The words | `nulled=`, the rule of `_counts` that fired or `counted`; the prompt, completion and total counts; the cached and reasoning details; each `KNOWN` field given, in its order; `flat=`; `unnamed=`; then each details object's `KNOWN_DETAILS` fields and `unnamed=` |
| A value | A whole count, or a closed code: `absent`, `not_count`; `nulled` takes `counted`, `prompt_none`, `answer_none`, `cached_above`, `total_above`, `reasoning_above` or `missing` |
| A name | Shown only if the code lists it, whole: `KNOWN` holds Google's and DeepSeek's, `KNOWN_DETAILS` OpenAI's. Any other is counted, never shown |
| `flat=` | The top-level fields named as a detail of the prompt or completion count, `<count>_details_...`; counted apart from `unnamed=`, never shown |
| The rule | `_rule` alone decides it; `_counts` returns its counts |
| When it is built | Before the answer is read into a Result, so a fault in the read loses no line |
| Where it goes | The step's stderr alone: no Decision, Result, record or Kernel input reads it |
| A read that did not end, or a fault in the line | No line; the Result stands |

Limits:
- A field the code does not list shows only as a count, so a new provider's thinking count is unseen until its name is added here and in the code.
- The thinking test stays one-sided, as decision 2320 said: a line that shows neither `total_tokens` above the parts nor `reasoning_tokens` nor `thoughts_token_count` is "not shown by this Run". Item 4 of issue 2333, the P-113 page and reading a total gap with no named part as inconclusive, is left to the trials lane's second pull request for issue 2302, which closes 2333; until then P-113.md keeps its one-sided reading.
- The line tests each usage name once against a set, so its cost grows with the answer's names, not their square; no test times it, as a timed test would not be stable.
- The log is read through the Maintainer's login; no check holds that a Run's log is kept until P-113 is read.

## Why

Decision 2293's trial of the raw answer is this line, and only the served Release's own step may see that answer (decisions 0035, 2293). Decision 2320 let a plain name from outside reach the log; now no outside text reaches it, so a session that reads the log reads only the code's words and counts.

## Boundaries

| Boundary | Check |
|---|---|
| A name the code does not list is counted, never shown | `adapters/advice.py`, `tests/test_advisory.py::Parser.test_the_usage_line_names_the_rule_that_drops_the_counts_in_counts_codes_and_plain_names_alone`; mutant: "a usage field the code does not know is shown" |
| A name is known only whole | `adapters/advice.py`, `tests/test_advisory.py::Parser.test_the_usage_line_names_the_rule_that_drops_the_counts_in_counts_codes_and_plain_names_alone`; mutant: "a usage field's name is told by its start alone" |
| The known fields are shown in the code's order | `adapters/advice.py`, `tests/test_advisory.py::Parser.test_the_usage_line_names_the_rule_that_drops_the_counts_in_counts_codes_and_plain_names_alone`; mutant: "the known usage fields are shown in the answer's order" |
| A detail's known fields are shown | `adapters/advice.py`, `tests/test_advisory.py::Parser.test_the_usage_line_names_the_rule_that_drops_the_counts_in_counts_codes_and_plain_names_alone`; mutant: "a known detail is not shown" |
| A detail given flat is not counted in `unnamed=` | `adapters/advice.py`, `tests/test_advisory.py::Parser.test_the_usage_line_names_the_rule_that_drops_the_counts_in_counts_codes_and_plain_names_alone`; mutant: "a detail given flat is counted as unnamed" |
| A detail given flat is counted in `flat=` | `adapters/advice.py`, `tests/test_advisory.py::Parser.test_the_usage_line_names_the_rule_that_drops_the_counts_in_counts_codes_and_plain_names_alone`; mutant: "a detail given flat is not counted" |
| The line is built before the Result is read | `harness/advise.py`, `tests/test_advise.py::Advise.test_each_read_that_ended_logs_its_usage_line_and_a_read_that_did_not_logs_none`; mutant: "the usage line is built after the Result is read" |
| A fault in the line leaves the Result as it was | `harness/advise.py`, `tests/test_advise.py::Advise.test_each_read_that_ended_logs_its_usage_line_and_a_read_that_did_not_logs_none`; mutant: "a fault in the usage line fails the read" |
| A field named as one of the line's own words is counted, never shown twice | `adapters/advice.py`, `tests/test_advisory.py::Parser.test_the_usage_line_names_the_rule_that_drops_the_counts_in_counts_codes_and_plain_names_alone`; mutant: "a usage field named as one of the line's own words is shown" |
| The line holds no value but a count or a code | `adapters/advice.py`, `tests/test_advisory.py::Parser.test_the_usage_line_names_the_rule_that_drops_the_counts_in_counts_codes_and_plain_names_alone`; mutant: "a usage value of any kind is shown" |
| Each read that ended logs its line, and no other read does | `harness/advise.py`, `tests/test_advise.py::Advise.test_each_read_that_ended_logs_its_usage_line_and_a_read_that_did_not_logs_none`; mutant: "the step logs a usage line for a read that did not end" |
