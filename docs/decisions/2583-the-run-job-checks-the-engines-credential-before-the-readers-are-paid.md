# 9999. The run job checks the Engine's credential before the readers are paid

Status: accepted. 2026-12-27, the Solution Architect; issue 2574. Extends decision 0224 and decision 2566.

## Decision

A step of its own in `.github/workflows/run-jobs.yml`, between `read` and `advise`, asks the model's credentials one fixed question. It exits 1 when none answers, so GitHub skips `advise` and the Engine.

| What | Decided |
|---|---|
| When it asks | Only where the advise step may ask a reader, by that step's own predicate, `harness/advise.py`'s `would_ask`; no `if:` is added |
| How it asks | `harness/engine.py`'s `answers`: the fixed `CHECK`, no Task text, `--tools ""`, the scrub, one credential a call, the key first, by decision 2566's fallback predicate; a call that fails ends it, as in the Engine |
| What it holds | The two model credentials and the CLI's path, as the Engine's step does; never an advisory key |
| Its cost | One turn, a dollar and 80 seconds at most a credential; the job's limit rises by its three minutes to 68 |
| Held by | `tools/check_workflows.py`'s word-for-word copy of the workflow |

Limits:
- A Run stopped here is `environment`, `run_failed`, with no Result: no `credential_missing` or other Engine reason is written.
- With the Engine skipped, `apply` writes no worst-case cost (decision 2135); the first step's file, no asks, stands.
- A credential that answers and then fails the Engine still costs the readers.
- The check's spend is counted nowhere; a Run it stops spent no model, by decision 0201.
- `would_ask` sees no reader's key or ceiling.
- Owed to the first trial Run: what the CLI leaves under `HOME`, and that the pin takes `--effort low`.

## Why

On 2026-12-26 every Run failed at the Engine within seconds, after the readers had run about ten minutes and been paid (issues 2561 and 2562). The readers run before the Engine, so a dead credential cost a full advisory spend per Run. A check inside the advise step was rejected: that step holds the advisory keys and no other secret (decision 0224).

## Boundaries

| Boundary | Check |
|---|---|
| A refused API key is followed by the subscription | `tests/test_harness.py::Engine.test_a_credential_is_checked_by_a_fixed_ask_with_no_tool`, `harness/engine.py`; mutant: "the credential check stops at a refused API key" |
| The check is given no tool and one credential a call | `tests/test_harness.py::Engine.test_a_credential_is_checked_by_a_fixed_ask_with_no_tool`, `harness/engine.py`; mutant: "the credential check is given both credentials" |
| The step fails only where no credential answers | `tests/test_advise.py::Credential.test_the_step_fails_only_where_no_credential_answers`, `harness/credential.py`; mutant: "the credential step passes where no credential answers" |
| The step asks only where a reader may be asked | `tests/test_advise.py::Credential.test_the_step_asks_only_where_a_reader_would_be_asked`, `harness/advise.py`; mutant: "the credential step is asked on a re-run or without the yes" |
| The workflow's step is held word for word | `tests/test_tools.py::Workflows.test_the_runs_jobs_keep_each_key_apart_and_always_leave_the_outcome`, `tools/check_workflows.py`; mutant: "the held run job lets the credential step fail open" |
