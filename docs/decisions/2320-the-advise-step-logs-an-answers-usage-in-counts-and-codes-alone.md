# 2320. The advise step logs an answer's usage in counts and codes alone

Status: accepted. 2026-12-20, the Solution Architect, ruled by the Factory Builder; issue 2302. Extends `docs/decisions/2293-a-reader-on-googles-host-is-tried-by-its-first-review-run.md`: its trial of the raw answer is this log line, not a workflow.

## Decision

For each read that ended, the advise step writes one line to its log, `harness.advise: <lens> usage <words>`, made by `adapters/advice.py`'s `usage_line`; trial P-113 reads it for the reader on Google's host.

| What | Decided |
|---|---|
| The words | `nulled=` the rule of `_counts` that fired, or `counted`; the prompt, completion and total counts; the cached and reasoning details; eight other fields at most of each object, then `unnamed=` the rest |
| A value | A whole count, or a closed code: `absent`, `not_count`; `nulled` takes `counted`, `prompt_none`, `answer_none`, `cached_above`, `total_above`, `reasoning_above` or `missing` |
| A name | Shown if it matches `[a-z][a-z_]{0,39}` whole; any other, or one the line already writes, is counted in `unnamed` |
| Where it goes | The step's stderr alone: no Decision, Result, record or Kernel input reads it |
| A read that did not end, or a fault in the line | No line; the Result stands |

Limits:
- The line holds no output count's split that the answer does not name: a thinking count it leaves out shows only by `total_tokens` or `reasoning_tokens`, so the thinking test is one-sided: a line that shows neither, or both, is "not shown by this Run", and an answer's length is never taken for its thinking.
- Trial P-112 failed: the first completed read held no counts and no cost, so route (b) of record 2293 is owed and is P-113, after a Release.
- The log is read through the Maintainer's login; no check holds that a Run's log is kept until P-113 is read.

## Why

A second holder of the key is refused (decisions 0035, 2293), so only the served Release's own step may see the raw answer. The line carries counts and codes, and from outside only at most 24 lower-case names of 40 characters, which no decision reads; a session that reads the log takes them as data.

## Boundaries

| Boundary | Check |
|---|---|
| The line names a usage field only if the pattern holds it whole | `adapters/advice.py`, `tests/test_advisory.py::Parser.test_the_usage_line_names_the_rule_that_drops_the_counts_in_counts_codes_and_plain_names_alone`; mutant: "a usage field's name is told by its start alone" |
| The line holds no value but a count or a code | `adapters/advice.py`, `tests/test_advisory.py::Parser.test_the_usage_line_names_the_rule_that_drops_the_counts_in_counts_codes_and_plain_names_alone`; mutant: "a usage value of any kind is shown" |
| Each read that ended logs its line, and no other read does | `harness/advise.py`, `tests/test_advise.py::Advise.test_each_read_that_ended_logs_its_usage_line_and_a_read_that_did_not_logs_none`; mutant: "the step logs a usage line for a read that did not end" |
| A fault in the line leaves the Result as it was | `harness/advise.py`, `tests/test_advise.py::Advise.test_each_read_that_ended_logs_its_usage_line_and_a_read_that_did_not_logs_none`; mutant: "a fault in the usage line fails the read" |
| A field named as one of the line's own words is counted, never shown twice | `adapters/advice.py`, `tests/test_advisory.py::Parser.test_the_usage_line_names_the_rule_that_drops_the_counts_in_counts_codes_and_plain_names_alone`; mutant: "a usage field named as one of the line's own words is shown" |
