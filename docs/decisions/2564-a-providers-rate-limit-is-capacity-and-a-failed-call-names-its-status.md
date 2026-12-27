# 2564. A provider's rate limit is capacity, and a failed call names its status

Status: accepted. 2026-12-26, the Solution Architect. Extends decision 0146 by one code, `engine_rate_limited`, and leaves 1416's fallback as it is.

## Decision

A failed Result of a Run the CLI was asked names the provider's HTTP status, and a 429 is the provider's capacity.

| What | Decided |
|---|---|
| The status | `api_error_status` on `result/1`: the integer the CLI gives, 100 to 599, or null where it names none in that form. `harness/engine.py`'s `provider_status` reads it. |
| Who fills it | The Harness, only on a failed Result after the call, from the last call; null where the CLI could not start or timed out. The CLI is never handed it; an answer writing it is `result_invalid`. |
| The code | `engine_rate_limited` where the call failed and the status is 429. A 529, a 5xx, a 401 or none stay `engine_failed`; a model that ran out stays `no_answer`. |
| Its outcome | `harness/apply.py` ends it `capacity`, so every model Run waits out the capacity window (design section 3.10). |
| The eval | An Engine fault, never the reviewer's, failed by its call alone; it is not asked again, as a 4xx is not. |

Limits: a usage limit the CLI states only in words is still `engine_failed`, since no trial has recorded its shape. No text of the CLI's is kept. One 429 defers every model Run for `capacity_window_seconds`; the CLI's own retries come first, so it is a lasting limit, not a burst.

## Why

Since 16:25Z on 2026-12-26 every Engine call failed in about a second, and the Result said nothing of the provider. The cause could not be read from the Factory's own records. Each such Run ended `environment`, so the streak raised the automatic pause. A 429 is the provider's limit, which design section 3.10 names `capacity`. A capacity Run counts toward the Run ceiling, as decision 0202 counts every Run that reached its Engine.

## Boundaries

| Boundary | Check |
|---|---|
| A failed call's Result names the status in range, null out of it or in words | `tests/test_harness.py::test_a_failed_calls_result_names_the_providers_status`, `harness/engine.py`, `examples/invalid/result.a-provider-status-past-http.json`; mutant: "a status past HTTP's is kept" |
| A failed call's 429 is `engine_rate_limited`; a 529 stays `engine_failed` | `tests/test_harness.py::test_a_failed_calls_result_names_the_providers_status`, `harness/engine.py`; mutant: "a rate limit is the Engine's failure" |
| A call that answered is kept, whatever status it names | `tests/test_harness.py::test_a_failed_calls_result_names_the_providers_status`, `harness/engine.py`; mutant: "a call that answered names a rate limit" |
| A Result never asked names no status, and the CLI is never handed it | `tests/test_harness.py::test_a_failed_calls_result_names_the_providers_status`, `harness/engine.py`; mutant: "the CLI is handed the provider's status" |
| `apply` ends a rate-limited Result `capacity` | `tests/test_apply.py::test_a_result_not_the_runs_or_not_completed_writes_nothing`, `harness/apply.py`; mutant: "a rate limit is the environment's" |
| The eval counts it the Engine's, its word kept | `tests/test_evals.py::test_a_fault_of_the_engine_or_the_factory_is_not_the_reviewers`, `harness/eval/__init__.py`; mutant: "a rate limit is the reviewer's fault" |
