# 9999. The Engine tries the API key first and falls back to the subscription

Status: accepted. Replaces `docs/decisions/0033-the-factorys-model-credential-is-for-now-the-maintainers-own-subscription-and-a-trial-of-a-vendors-cli-records-no-repo.md`. Taken on 2026-11-30 for issue 1415.

## Decision

Headless `claude -p` calls in `harness/engine.py` try `ANTHROPIC_API_KEY` first when set and fall back once to `CLAUDE_CODE_OAUTH_TOKEN` when the API key is refused or out of credit.

- `credentials` orders present non-empty strings as `ANTHROPIC_API_KEY`, then `CLAUDE_CODE_OAUTH_TOKEN`; if neither is set, the Run fails with `credential_missing` before invoking the CLI.
- `environment` passes fixed variables, `HOME`, `TMPDIR`, and at most one credential into the CLI process alongside `CLAUDE_CODE_SUBPROCESS_ENV_SCRUB=1`.
- `_credential_unusable` returns true only on a failed call carrying `api_error_status` 401 or matching `UNUSABLE_KEY` (`credit balance (is )?too low`, `insufficient (credit|funds)`, `invalid (x-)?api[ -]?key`, `incorrect api key`, `authentication_error`), and never on healthy output or `MODEL_ENDED` (`--max-budget-usd`, max turns, structured-output retries). Rate limits (429), 5xx errors, wrong model, invalid schemas, and timeouts do not retry on the subscription.
- `harness/eval/canary.py` redacts whichever credential `env` holds before slicing `stderr`. `harness/eval/run.py` clears the spent key's temporary state on fallback, records the subscription call's outcome, and drops `ANTHROPIC_API_KEY` for later asks of that eval run.
- Both credentials are org secrets listed in `config/credential-ages.json` (`kind: "model"`). `tools/check_workflows.py` restricts `MODEL_SECRET` to `.github/workflows/run-jobs.yml`'s Engine step and `.github/workflows/eval.yml`'s `run` step.
- Decision 0033's CLI trial rules (`repo` as null and `as.kind` as `subscription` in `schemas/trial.schema.json` and `tools/check_trials.py`, with no `@` address) remain in force unchanged.

## Why

Promotional API credits cover headless `claude -p` runs while interactive sessions exclude them, letting promotional credits take primary CI load and keeping the Maintainer's subscription as automatic fallback if credits run out or a key is invalid. Trying only one credential per subprocess matches the scrub and CLI behavior already wired for combsmith/.github-private, while excluding `MODEL_ENDED` and 429/5xx prevents per-item budget caps or transient outages from silently spilling onto the subscription.

## Boundaries

| Boundary | Check |
|---|---|
| `harness/engine.py` tries `ANTHROPIC_API_KEY` before `CLAUDE_CODE_OAUTH_TOKEN` when both are set | `tests/test_harness.py::Engine.test_the_cli_is_given_exactly_the_named_environment_and_the_one_credential`, `tests/test_harness.py::Engine.test_an_unusable_api_key_falls_back_to_oauth`, `harness/engine.py`, mutant: "the subscription is tried before the API key" |
| Each CLI process receives at most one model credential in its scrubbed environment | `tests/test_harness.py::Engine.test_the_cli_is_given_exactly_the_named_environment_and_the_one_credential`, `harness/engine.py`, mutant: "the CLI is given both model credentials at once" |
| An unusable API key falls back once to the subscription; `MODEL_ENDED` and other faults never do | `tests/test_harness.py::Engine.test_an_unusable_api_key_falls_back_to_oauth`, `harness/engine.py`, mutant: "an unusable API key does not fall back to the subscription" |
| An eval run drops a spent API key and keeps the subscription call's cause | `tests/test_evals.py::EvalJob.test_an_eval_run_falls_back_from_an_unusable_api_key_and_drops_it_after`, `harness/eval/run.py`, mutant: "a spent API key is tried again on later cases of the eval run" |
| The canary redacts whichever model credential `env` holds before slicing `stderr` | `tests/test_evals.py::EvalJob.test_the_canary_is_red_unless_the_cli_answered`, `harness/eval/canary.py`, mutant: "the canary redacts only the subscription token" |
| Only `.github/workflows/run-jobs.yml` and `.github/workflows/eval.yml` name `ANTHROPIC_API_KEY` or `CLAUDE_CODE_OAUTH_TOKEN` | `tests/test_evals.py::TheSet.test_the_eval_workflow_names_each_credential_in_one_step_alone`, `tools/check_workflows.py`, mutant: "another workflow may name the API key" |
