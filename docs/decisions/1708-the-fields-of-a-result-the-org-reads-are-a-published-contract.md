# 1708. The fields of a Result the org reads are a published contract

Status: accepted. 2026-12-07, the Solution Architect, adopted by the Factory Builder; issue 1707. Extends `docs/decisions/1687-outcome-history-past-retention-is-derived-and-written-once.md`.

## Decision

The org's observability pipeline reads each Run's `result` artifact, read-only, with its own token.

| What | Decided |
|---|---|
| Read | `schema`, `run`, `release`, `status`, `reason`, every field of `usage`, and the lengths of `findings`, `dispositions`, `coverage` and `shown`. |
| Held | Under `result/1` each of these keeps its name, its type, whether it may be null and whether it is required. Any other change to them is `result/2`. |
| Free | A set of codes may gain members. Every other field may change. |
| Where | The artifact `result` of the job `run`: result.json and result.sha256. |
| One way | Nothing the org computes is read here. 1687's rule on scores stands. |

The pin is a literal in the test below, so a change must edit it in view of this record.

Limits: retention, the reader's token, and what the reader drops or keeps are not held here. That nothing here reads the org's output is held only in part: the network rule keeps every read to the two transports.

## Why

The Result already says what a Run cost, without prose, so the org needs nothing new at runtime. A second, smaller artifact was rejected: it changes the Run's jobs for no new fact. Telemetry from inside a Run was rejected: it needs a fetch and the model's prose (decision 0044). `result/1` has changed in place before; a reader outside the repo cannot follow that, so its fields are pinned.

## Boundaries

| Boundary | Check |
|---|---|
| Each field the org reads keeps its name, type, null and required under `result/1` | `tests/test_tools.py::Examples.test_the_fields_the_org_reads_of_a_result_stand_as_published`, `schemas/result.schema.json`; mutant: "a Result's usage may leave out its session" |
| A status or an effort the org was told of stays listed | `tests/test_tools.py::Examples.test_the_fields_the_org_reads_of_a_result_stand_as_published`, `schemas/result.schema.json`; mutant: "result/1 loses a status the org was told of" |
| The Result is uploaded as `result`, from the folder result | `tools/check_workflows.py`, `tests/test_tools.py::Workflows.test_the_runs_jobs_keep_each_key_apart_and_always_leave_the_outcome`; mutant: "the Run's jobs are not held" |
| The job writes result.json and result.sha256 | `harness/run.py`, `tests/test_harness.py::Job.test_the_job_writes_the_result_and_its_digest_and_nothing_else`; mutant: "the digest is not written" |
| No code here reaches the network but the two transports, `adapters/github.py` and `adapters/azure.py` | `tools/check_repo.py`, `tests/test_tools.py::Repo.test_only_the_transport_reaches_the_network`; mutant: "ssl may be imported outside the two transports" |
