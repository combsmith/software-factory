# 1416. The Engine tries the API key first and falls back to the subscription

Status: accepted. Replaces `docs/decisions/0033-the-factorys-model-credential-is-for-now-the-maintainers-own-subscription-and-a-trial-of-a-vendors-cli-records-no-repo.md`. Taken on 2026-11-30 for issue 1415.

## Decision

Headless `claude -p` calls in `harness/engine.py` try `ANTHROPIC_API_KEY` first when set and fall back once to `CLAUDE_CODE_OAUTH_TOKEN` on 401 or `UNUSABLE_KEY`, never on healthy output, `MODEL_ENDED`, 429, 5xx, wrong model, schema errors, or timeouts.

- Each CLI call gets one model credential with `CLAUDE_CODE_SUBPROCESS_ENV_SCRUB=1`, or `credential_missing` when neither is set. Fallback gets only remaining seconds, turns, and budget, sums prior spend into `usage`, and skips once any limit is spent.
- `harness/eval/canary.py` redacts whichever credential `env` holds before slicing `stderr`. `harness/eval/run.py` drops an unusable `ANTHROPIC_API_KEY` for later asks and clears its state on fallback.
- `tools/check_workflows.py` holds both org secrets (`kind: "model"` in `config/credential-ages.json`) to `.github/workflows/run-jobs.yml` and `.github/workflows/eval.yml`. Decision 0033's CLI trial rules (`schemas/trial.schema.json`, `tools/check_trials.py`) remain in force.

## Why

Promotional API credits cover headless `claude -p` runs while interactive sessions exclude them, letting credits carry CI load with the Maintainer's subscription as fallback inside the Task's budget.

## Boundaries

| Boundary | Check |
|---|---|
| `harness/engine.py` tries `ANTHROPIC_API_KEY` before `CLAUDE_CODE_OAUTH_TOKEN` | `tests/test_harness.py::test_the_cli_is_given_exactly_the_named_environment_and_the_one_credential`, `tests/test_harness.py::test_api_key_fallback`, mutant: "subscription before API key" |
| `harness/engine.py` gives each CLI process at most one model credential | `tests/test_harness.py::test_the_cli_is_given_exactly_the_named_environment_and_the_one_credential`, mutant: "CLI gets both credentials" |
| `harness/engine.py` falls back once only on an unusable API key | `tests/test_harness.py::test_api_key_fallback`, mutant: "unusable API key does not fall back" |
| `harness/engine.py` bounds the retry to remaining limits and sums spend | `tests/test_harness.py::test_api_key_fallback`, mutant: "fallback drops API-key spend" |
| `harness/eval/run.py` drops a spent API key and keeps the fallback call's cause | `tests/test_evals.py::test_eval_api_key_fallback`, mutant: "spent API key retried on later cases" |
| `harness/eval/canary.py` redacts whichever credential `env` holds before slicing `stderr` | `tests/test_evals.py::test_the_canary_is_red_unless_the_cli_answered`, mutant: "canary redacts only subscription" |
| `tools/check_workflows.py` confines both model secrets to `.github/workflows/run-jobs.yml` and `.github/workflows/eval.yml` | `tests/test_evals.py::test_the_eval_workflow_names_each_credential_in_one_step_alone`, mutant: "another workflow may name the API key" |
