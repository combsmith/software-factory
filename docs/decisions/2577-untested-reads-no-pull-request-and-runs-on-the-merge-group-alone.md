# 2577. Untested reads no pull request and runs on the merge group alone

Status: accepted. 2026-12-27, the Solution Architect, under the sprint reset of 2026-12-26; issue 2277. Amends 0166's "reads every pull request" and its row `Where it runs`, and 2490's rows `The shares` and `adapters/azure.py` 481.

## Decision

`.github/workflows/untested.yml` runs on `merge_group` alone, where `tools/untested.py` declines in each job, as 0166's `Where it runs` has it. `UNTESTED_FILE` in `tools/check_workflows.py` holds it so.

Kept: the file, its word-for-word hold and its two jobs (decision 2405), the tool, its tests and its mutants. Nothing else of 0166 changes.

The switch (0166) stays open and is the Maintainer's. The route back is one protected edit: `pull_request:` put back in the workflow and in `UNTESTED_FILE` together.

2490's `The shares` row gains CI's share: 15 of 86 pull requests since e08925c01, and 6 of 27 since 2490. Its row for `adapters/azure.py` 481 rests on a desk replay run without `MUTATING`. CI runs each edit's tests with it, where the mutant-texts check cannot fail (issue 2485), so that replay says nothing of CI's ERROR there.

The budget work of issue 2277 is unfinished, and it comes before the route back.

Limits: two jobs still start on each merge group and decline. Their time was not measured.

## Why

The head's tests job holds a runner for up to 36 minutes on every pull request, and the sprint is short of runners. Its numbers are in: after two fixes, a desk replay of week 4 left 13 of 165 pull requests over budget or in ERROR. On CI it was 15 of 86 since e08925c01, and 6 of 27 since 2490 (issue 2277). `workflow_dispatch` alone was rejected: a workflow on a dispatch is held as a shim, and sparing this one would widen a security rule's exemption.

## Boundaries

| Boundary | Check |
|---|---|
| The workflow runs on the merge group alone, and a pull request trigger fails its hold | `tests/test_untested.py::Job.test_it_reads_no_pull_request_and_runs_on_the_merge_group_alone`, `.github/workflows/untested.yml`, `tools/check_workflows.py`; mutant: "untested reads a pull request again" |
