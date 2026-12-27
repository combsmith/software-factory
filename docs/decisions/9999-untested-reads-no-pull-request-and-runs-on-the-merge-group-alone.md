# 9999. Untested reads no pull request and runs on the merge group alone

Status: accepted. 2026-12-27, the Solution Architect, under the sprint reset of 2026-12-26; issue 2277. Amends decision 0166's "reads every pull request" and the events of its row `Where it runs`.

## Decision

`.github/workflows/untested.yml` runs on `merge_group` alone, where `tools/untested.py` declines in each job, as 0166's `Where it runs` has it. `UNTESTED_FILE` in `tools/check_workflows.py` holds it so.

Kept: the file, its word-for-word hold and its two jobs (decision 2405), the tool, its tests and its mutants. Nothing else of 0166 changes.

The switch (0166) stays open and is the Maintainer's. The route back is one protected edit: `pull_request:` put back in the workflow and in `UNTESTED_FILE` together.

Limits: two jobs still start on each merge group and decline. Their time was not measured.

## Why

The head's tests job holds a runner for up to 36 minutes on every pull request, and the sprint is short of runners. Its month's numbers are in: after two fixes, 13 of 165 pull requests still ended over budget or in ERROR (issue 2277). `workflow_dispatch` alone was rejected: a workflow on a dispatch is held as a shim, and sparing this one would widen a security rule's exemption.

## Boundaries

| Boundary | Check |
|---|---|
| The workflow runs on the merge group alone, and a pull request trigger fails its hold | `tests/test_untested.py::Job.test_it_reads_no_pull_request_and_runs_on_the_merge_group_alone`, `.github/workflows/untested.yml`, `tools/check_workflows.py`; mutant: "untested reads a pull request again" |
