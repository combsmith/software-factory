# 2566. The Engine falls back to the subscription whenever its API key fails

Status: accepted. Replaces `docs/decisions/1416-the-engine-tries-the-api-key-first-and-falls-back-to-the-subscription.md`, 2026-12-26, the Maintainer; issue 2562.

## Decision

Headless `claude -p` calls in `harness/engine.py` try `ANTHROPIC_API_KEY` first when it is set. With `CLAUDE_CODE_OAUTH_TOKEN` set too, any failed call on the key falls back once to the token. A 401, 429, 400, 402, 5xx, 529, an unknown text or an exit 0 with no answer the CLI can read all fall back. A healthy answer (exit 0, `is_error` false), a `MODEL_ENDED` subtype, a wrong answering model or a timeout do not. `_credential_unusable` reads the call's exit and `is_error` alone, never a text.

- Each CLI call gets one model credential with `CLAUDE_CODE_SUBPROCESS_ENV_SCRUB=1`, or `credential_missing` when neither is set. The fallback gets only the remaining seconds, turns and budget, sums the key's spend into `usage`, and is skipped once any limit is spent.
- `harness/eval/canary.py` redacts whichever credential `env` holds before slicing `stderr`. `harness/eval/run.py` drops a failed `ANTHROPIC_API_KEY` for later asks, by the same predicate, and clears its state on fallback.
- `tools/check_workflows.py` holds both org secrets (`kind: "model"` in `config/credential-ages.json`) to `.github/workflows/run-jobs.yml` and `.github/workflows/eval.yml`. Decision 0033's CLI trial rules (`schemas/trial.schema.json`, `tools/check_trials.py`) remain in force.

Limits: a Task the service refuses under either credential is asked twice and fails on the token. An outage of both costs one more call. Both stay inside the Task's limits.

## Why

The API key is not topped up, and from 2026-12-26 16:25Z the service refused it in a shape decision 1416's 401 and text list missed. Every Run failed while the subscription could have served. The subscription is the Engine's working credential when the key is refused. A longer list of refusal shapes was rejected: each new shape would fail Runs again until a trial recorded it. Decision 1416 kept 429 and 5xx from falling back to spare a second call; the bounded retry makes that cost one call at most.

## Boundaries

| Boundary | Check |
|---|---|
| `harness/engine.py` tries `ANTHROPIC_API_KEY` before `CLAUDE_CODE_OAUTH_TOKEN` | `tests/test_harness.py::test_the_cli_is_given_exactly_the_named_environment_and_the_one_credential`, `tests/test_harness.py::test_api_key_fallback`, mutant: "subscription before API key" |
| `harness/engine.py` gives each CLI process at most one model credential | `tests/test_harness.py::test_the_cli_is_given_exactly_the_named_environment_and_the_one_credential`, mutant: "CLI gets both credentials" |
| A rate limit, usage limit, bill or outage on the key falls back | `harness/engine.py`, `tests/test_harness.py::test_api_key_fallback`, mutant: "a rate-limited API key does not fall back" |
| A failed key call with no answer falls back | `harness/engine.py`, `tests/test_harness.py::test_api_key_fallback`, mutant: "an API key that fails with no answer does not fall back" |
| A key call that exits 0 with no answer falls back | `harness/engine.py`, `tests/test_harness.py::test_api_key_fallback`, mutant: "an API key that exits 0 with no answer does not fall back" |
| A wrong answering model on the key does not fall back | `harness/engine.py`, `tests/test_harness.py::test_api_key_fallback`, mutant: "a wrong answering model on the API key falls back" |
| A healthy answer on the key does not fall back | `harness/engine.py`, `tests/test_harness.py::test_api_key_fallback`, mutant: "healthy answer falls back" |
| A model that ended on the key does not fall back | `harness/engine.py`, `tests/test_harness.py::test_api_key_fallback`, mutant: "cost ceiling on API key falls back" |
| The retry is bounded to the remaining limits and sums spend | `harness/engine.py`, `tests/test_harness.py::test_api_key_fallback`, mutant: "fallback drops API-key spend" |
| `harness/eval/run.py` drops a failed API key for later asks | `tests/test_evals.py::test_eval_api_key_fallback`, mutant: "a rate-limited API key is retried on later cases" |
| `harness/eval/canary.py` redacts whichever credential `env` holds before slicing `stderr` | `tests/test_evals.py::test_the_canary_is_red_unless_the_cli_answered`, mutant: "canary redacts only subscription" |
| `tools/check_workflows.py` confines both model secrets to the two workflows | `tests/test_evals.py::test_the_eval_workflow_names_each_credential_in_one_step_alone`, mutant: "another workflow may name the API key" |
