# 2085. A uses step stopped at its own minute fails as a run step does

Status: accepted. 2026-12-17, the Solution Architect; issue 1957. Amends the Limits of `docs/decisions/1962-each-artifact-download-in-a-run-has-a-minute-of-its-own.md`: its last limit is narrowed to the download action itself; nothing else changes.

## Decision

A `uses:` step with no `continue-on-error` that runs past its own `timeout-minutes` fails its step, its job and its check run, and a later step under `always()` still runs. Trial P-100 showed it in the canary for a `node24` JavaScript action and for a composite action (`trials/P-100.json`). So a hung download in `.github/workflows/run-jobs.yml`, which refuses `continue-on-error`, is expected to fail its step at about its minute, as decision 1962 assumes.

Limits:
- The action stopped in the trial was `actions/github-script`; a hang inside `actions/download-artifact` itself was not shown.
- One run of each kind. The composite step ended 12 seconds past its minute, so a step may overrun its limit by seconds.

## Why

Decision 1962 gave each artifact download a minute on the strength of trial P-42, which stopped a `run:` step alone. The trial asked the same of a `uses:` step before any reader relied on it. Leaving the limit as written was rejected: it would still say a trial is owed.

## Boundaries

| Boundary | Check |
|---|---|
| Each download has its own minute | `tests/test_tools.py::Workflows.test_the_runs_jobs_keep_each_key_apart_and_always_leave_the_outcome`, `.github/workflows/run-jobs.yml`; mutant: "verify's download of the Result runs to its job's limit" |
