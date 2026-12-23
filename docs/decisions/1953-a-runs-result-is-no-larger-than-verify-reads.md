# 1953. A Run's Result is no larger than `verify` reads

Status: accepted. 2026-12-14, the Solution Architect; issue 1938. Amends the hand-over row of `docs/decisions/0219-a-run-that-writes-code-hands-over-a-patch-by-its-digest-apply-alone-pushes-and-the-items-own-checks-on-the-draft-are-its-build.md`: the Result beside the patch has a bound of its size.

## Decision

A Result's file is at most `RESULT_LARGEST`, four mebibytes, and the bound that counts is the reader's.

| What | Decided |
|---|---|
| The reader | `verify` reads at most the bound and one byte of the Result's file, never through a link or a linked folder, and refuses one larger as `result_unreadable`. `apply` then writes nothing. |
| The writer | The `run` job writes no Result larger: it writes a failed Result, `result_invalid`, with the usage the Run spent and no patch. |
| The patch | It has no bound of its own here: `effect/1` holds its text to 200,000 characters. |
| The folder | It has none either. The Engine's process may write into it; what it adds is uploaded and unpacked by `verify` and `apply`, and opened by neither. |

Limits: an artifact of any size or count of files is unpacked by `verify`, and by `apply` even where `verify` failed; a full disk fails the job, which may then leave no outcome. `apply` reads that file whole, and only once `verify` has succeeded on the same artifact; that an artifact's bytes do not change under its id is taken from GitHub, not shown here. The patch's fetch owes its bound when it is built. An upload has no limit of its own but its job's. A download that does not end is the workflow's part of the same issue, still owed.

## Why

The Engine's process runs as the step's own user in a folder made before it starts, so no check inside the `run` job holds against it: a process it left can write after the check. The job that reads is the one the Engine cannot reach. The writer's bound makes an honest Result too large say why. The figure is `advice/1`'s own.

## Boundaries

| Boundary | Check |
|---|---|
| `verify` takes a Result of the bound and refuses one a byte larger | `tests/test_steps.py::Verify.test_verify_takes_the_results_digest`, `harness/verify.py`; mutant: "verify takes a Result of any size" |
| `verify` follows no link at the Result's name | `tests/test_steps.py::Verify.test_verify_takes_the_results_digest`, `harness/verify.py`; mutant: "verify follows a link at the Result's name" |
| `verify` reads no Result through a linked folder | `tests/test_steps.py::Verify.test_verify_takes_the_results_digest`, `harness/verify.py`; mutant: "verify reads the Result through a linked folder" |
| The job writes a Result of the bound and, past it, a failed one with the Run's usage and no patch | `tests/test_harness.py::Job.test_the_job_writes_no_result_larger_than_verify_takes`, `harness/run.py`; mutant: "the job writes a Result of any size" |
| A model id past 128 characters is no model that answered, so no usage puts a Result past the bound (issue 2087) | `tests/test_harness.py::Job.test_the_job_writes_no_result_larger_than_verify_takes`, `tests/test_harness.py::Engine.test_an_answer_is_kept_only_from_the_pinned_model`, `harness/engine.py`; mutant: "a model id of any length is a model that answered" |
| A count or `turns` past 10**9, or a cost past 100000, `advice/1`'s figures, is not counted, and result/1 holds none past them (issue 2087) | `tests/test_harness.py::Engine.test_a_result_the_engine_wrote_is_filled_and_kept`, `tests/test_harness.py::Engine.test_an_answer_is_kept_only_from_the_pinned_model`, `harness/engine.py`, `schemas/result.schema.json`; mutant: "a count past its most is counted" |
| A sum past the same most is unknown, after the API key's fallback and over a review's passes (issue 2087) | `tests/test_harness.py::Engine.test_api_key_fallback`, `tests/test_harness.py::Passes.test_results_are_joined_by_the_merge_rule`, `harness/engine.py`, `harness/passes.py`; mutant: "a sum past its most after a fallback is counted" |
| `apply` takes a Result of the bound and none a byte larger | `tests/test_steps.py::Apply.test_apply_reads_with_reads`, `harness/apply_step.py`; mutant: "apply takes a Result past the bound" |
| `apply` reads no Result through a linked folder | `tests/test_steps.py::Apply.test_apply_reads_with_reads`, `harness/apply_step.py`; mutant: "apply reads the Result through a linked folder" |
| A push's bundle past four bytes a character of the patch's bound is the Role's, `bundle_too_large`, before it is hashed or read (issue 2448) | `tests/test_apply.py::Bundle.test_a_bundle_of_the_bound_is_taken_and_one_a_byte_larger_is_refused_unread`, `harness/bundle.py`; mutant: "a bundle of any size is taken" |
| `apply` refuses such a bundle as the Role's before any token is minted (issue 2448) | `tests/test_apply.py::Job.test_a_bundle_past_the_bound_is_refused_before_anything_is_minted`, `harness/apply.py`; mutant: "a bundle of any size is taken before the mint" |
