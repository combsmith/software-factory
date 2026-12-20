# 9999. A spent credit is its own failure

Status: accepted. 2026-12-20, the Solution Architect, issue 2363. Extends decisions 1893 and 2294. Amends by row 1893's Quota.

## Decision

A host that says the reader's credit or quota is spent gives `no_credit`: a failed Result, asked once.

| What | Decided |
|---|---|
| Read as | An HTTP 402, or an error whose code is `insufficient_quota` at any status, 429 included. A fault in a list of one object, as Google's chat answers one, is read as that object. |
| Quota | Amends 1893's row: a 429 is `rate_limited` unless it says a credit is spent. Google's 429 of `RESOURCE_EXHAUSTED` stays `rate_limited`. |
| Asks | No wait and no second ask, whatever wait it names. One test, `out_of_credit` in `adapters/advice.py`, decides both. |
| Fallback | None is called: 2294 calls one on `transport`, `timed_out` or a twice-asked `rate_limited` alone. |
| Cost | Its usage is unread, so it counts at the reader's worst case (1939). |

## Why

A credit spent is mended by a person paying, never by a wait. Read as a rate limit, it buys a second ask and a fallback, then says that a wait would mend it; read as `transport`, it hides that the money is gone. Its own code shows on the check run, and its status is `failed`, as `no_key` is, since only a person mends either.

Limits: Google's shape for a spent credit has not been seen, so its 429 stays `rate_limited` until a trial records one. A 402 and `insufficient_quota` are untried on every host. A fallback on another family's credit is no stand-in for this, since 2294 keeps spend where it was routed.

## Boundaries

| Boundary | Check |
|---|---|
| A 429 that says its credit is spent is `no_credit`, not `rate_limited` | `tests/test_advisory.py::Parser.test_an_answer_is_a_read_only_when_it_completed_whole_from_the_pinned_model_and_parses`, `adapters/advice.py`; mutant: "a spent credit is read as a rate limit" |
| A 402 is `no_credit` | `tests/test_advisory.py::Parser.test_an_answer_is_a_read_only_when_it_completed_whole_from_the_pinned_model_and_parses`, `adapters/advice.py`; mutant: "a 402 is not a spent credit" |
| `insufficient_quota` at any status is `no_credit` | `tests/test_advisory.py::Parser.test_an_answer_is_a_read_only_when_it_completed_whole_from_the_pinned_model_and_parses`, `adapters/advice.py`; mutant: "an insufficient quota is no spent credit" |
| `no_credit` is `failed` | `tests/test_advisory.py::Parser.test_an_answer_is_a_read_only_when_it_completed_whole_from_the_pinned_model_and_parses`, `adapters/advice.py`, `examples/invalid/advice.a-spent-credit-on-an-incomplete-read.json`; mutant: "a spent credit is an incomplete read" |
| A fault in a list of one is read | `tests/test_advisory.py::Parser.test_an_answer_is_a_read_only_when_it_completed_whole_from_the_pinned_model_and_parses`, `adapters/advice.py`; mutant: "a fault in a list of one is not read" |
| A list of more than one is no fault | `tests/test_advisory.py::Parser.test_an_answer_is_a_read_only_when_it_completed_whole_from_the_pinned_model_and_parses`, `adapters/advice.py`; mutant: "a list of more than one fault is read as its first" |
| `no_credit` is a reason in `advice/1` | `tests/test_advisory.py::Schemas.test_an_advisory_result_holds_codes_and_findings_that_are_advisory_annotations`, `schemas/advice.schema.json`, `examples/advice.no-credit.json`; mutant: "advice/1 holds no reason for a spent credit" |
| A spent credit is not waited for | `tests/test_advise.py::Advise.test_a_spent_credit_is_failed_after_one_ask_and_never_waited_for`, `harness/advise.py`; mutant: "a spent credit is waited for and asked again" |
| A spent credit calls no fallback | `tests/test_advise.py::Advise.test_a_fallback_is_asked_only_where_its_first_reader_was_not_reached_in_time`, `harness/advise.py`; mutant: "a spent credit calls its fallback" |
