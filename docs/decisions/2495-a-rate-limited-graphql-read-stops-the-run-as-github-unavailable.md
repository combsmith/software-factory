# 2495. A rate-limited GraphQL read stops the run as GitHub unavailable

Status: accepted. 2026-12-24, the Solution Architect; issue 2487. Extends decisions 1994, 2171 and 2474, which stand as they are.

## Decision

| What | Decided |
|---|---|
| The signal | A GraphQL 200 whose errors hold a map with `type` exactly `RATE_LIMITED` raises `Answered(429)`; `limited` in `adapters/github.py` holds the test. |
| The status | The 429 is a stand-in, not GitHub's own status, so the code reads `github_unavailable` and the later dates are `held_back` (decision 2171). |
| Other errors | Any other error in a 200 stays plain `Unanswered`, so its date is still skipped (decision 1994). |
| The reads | The later merges' closing references, and the closed port's threads, check run and closed list pages. |

Limits: a code GitHub renames falls back to `unanswered`, so the run reads on instead of stopping as at a 429. No header is read.

## Why

A rate limit is no answer (decision 1138), and reading on spends more reads against the same limit. GraphQL answers one with status 200, which the ports read as unanswered. A header was rejected: `Answered` keeps none (decision 2171), and `x-ratelimit-remaining: 0` can come with a good answer. The type is matched whole, as decision 0181 matches `FORBIDDEN`; no error's text is read.

## Boundaries

| Boundary | Check |
|---|---|
| A rate-limited read of the closing references is GitHub unavailable; no error's text is read | `tests/test_later.py::Later.test_a_rate_limited_answer_stops_the_run_as_github_unavailable`, `adapters/later.py`, `adapters/github.py`; mutant: "a rate-limited read of the closing references is unanswered" |
| A rate-limited read of threads is GitHub unavailable | `tests/test_adapters.py::Closed.test_a_rate_limited_read_of_threads_stops_the_run_as_github_unavailable`, `adapters/closed.py`; mutant: "a rate-limited read of threads is unanswered" |
| A rate-limited read of a check run is GitHub unavailable | `tests/test_adapters.py::PushedLines.test_a_rate_limited_read_of_a_check_run_stops_the_run_as_github_unavailable`, `adapters/closed.py`; mutant: "a rate-limited read of a check run is unanswered" |
| A rate-limited page of the closed list is GitHub unavailable | `tests/test_adapters.py::ClosedList.test_a_rate_limited_page_of_the_closed_list_stops_the_run_as_github_unavailable`, `adapters/closed.py`; mutant: "a rate-limited page of the closed list is unanswered" |
| An error's text is never read; only its type, matched whole | `tests/test_later.py::Later.test_a_rate_limited_answer_stops_the_run_as_github_unavailable`, `adapters/github.py`; mutant: "a rate limit is read from an error's text" |
