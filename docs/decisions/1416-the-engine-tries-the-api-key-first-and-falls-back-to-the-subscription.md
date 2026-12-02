# 1416. The Engine tries the API key first and falls back to the subscription

Status: accepted. Replaces `docs/decisions/0033-the-factorys-model-credential-is-for-now-the-maintainers-own-subscription-and-a-trial-of-a-vendors-cli-records-no-repo.md`. Taken on 2026-11-30 for issue 1415.

## Decision

Headless `claude -p` calls in `harness/engine.py` try `ANTHROPIC_API_KEY` first when set and fall back once to `CLAUDE_CODE_OAUTH_TOKEN` when the API key is refused or out of credit.

- `environment` gives each CLI process at most one model credential alongside `CLAUDE_CODE_SUBPROCESS_ENV_SCRUB=1`; with neither set, the Run fails with `credential_missing` before calling the CLI.
- `_credential_unusable` holds only on a failed call with `api_error_status` 401 or matching `UNUSABLE_KEY`, never on healthy output, `MODEL_ENDED`, 429, 5xx, wrong model, schema errors, or timeouts. The retry gets only the remaining seconds, turns, and budget, adds the first call's reported spend into `usage`, and never starts once any limit is spent.
- `harness/eval/canary.py` redacts whichever credential `env` holds before slicing `stderr`. `harness/eval/run.py` clears a spent key's state on fallback and drops `ANTHROPIC_API_KEY` for later asks of that eval run.
- Both org secrets (`kind: "model"` in `config/credential-ages.json`) are confined by `tools/check_workflows.py` to `.github/workflows/run-jobs.yml` and `.github/workflows/eval.yml`. Decision 0033's CLI trial rules in `schemas/trial.schema.json` and `tools/check_trials.py` remain in force.

## Why

Promotional API credits cover headless `claude -p` runs while interactive sessions exclude them, letting credits take primary CI load while keeping the Maintainer's subscription as automatic fallback within the Task's single time, turn, and cost budget.

## Boundaries

| Boundary | Check |
|---|---|
| `harness/engine.py` tries `ANTHROPIC_API_KEY` before `CLAUDE_CODE_OAUTH_TOKEN` | `tests/test_harness.py::Engine.test_the_cli_is_given_exactly_the_named_environment_and_the_one_credential`, `tests/test_harness.py::Engine.test_an_unusable_api_key_falls_back_to_oauth`, `harness/engine.py`, mutant: "the subscription is tried before the API key" |
| Each CLI process gets at most one model credential in its scrubbed environment | `tests/test_harness.py::Engine.test_the_cli_is_given_exactly_the_named_environment_and_the_one_credential`, `harness/engine.py`, mutant: "the CLI is given both model credentials at once" |
| An unusable API key falls back once to the subscription; other faults never do | `tests/test_harness.py::Engine.test_an_unusable_api_key_falls_back_to_oauth`, `harness/engine.py`, mutant: "an unusable API key does not fall back to the subscription" |
| The subscription retry gets only the remaining limits and adds the first call's spend into `usage` | `tests/test_harness.py::Engine.test_an_unusable_api_key_falls_back_to_oauth`, `harness/engine.py`, mutant: "the subscription fallback drops what the API key spent" |
| An eval run drops a spent API key and keeps the subscription call's cause | `tests/test_evals.py::EvalJob.test_an_eval_run_falls_back_from_an_unusable_api_key_and_drops_it_after`, `harness/eval/run.py`, mutant: "a spent API key is tried again on later cases of the eval run" |
| The canary redacts whichever credential `env` holds before slicing `stderr` | `tests/test_evals.py::EvalJob.test_the_canary_is_red_unless_the_cli_answered`, `harness/eval/canary.py`, mutant: "the canary redacts only the subscription token" |
| Only `.github/workflows/run-jobs.yml` and `.github/workflows/eval.yml` name `ANTHROPIC_API_KEY` or `CLAUDE_CODE_OAUTH_TOKEN` | `tests/test_evals.py::TheSet.test_the_eval_workflow_names_each_credential_in_one_step_alone`, `tools/check_workflows.py`, mutant: "another workflow may name the API key" |
