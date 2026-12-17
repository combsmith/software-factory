# 2128. A Run's artifact deleted after its job ends is read on the safe side

Status: accepted. 2026-12-17, the Solution Architect; issue 2071. Adds a limit to `docs/decisions/0069-what-a-lens-recorded-holds-its-threads-and-gives-each-its-category.md` and to the run job's row of `docs/decisions/0224-a-second-model-family-reads-a-change-as-an-advisory-lens-inside-the-reviews-run-and-pr-review-adopts-only-what-it-checked.md`; nothing else changes.

## Decision

Once a job completes, its runtime token is refused a new artifact but can still delete one of its Run's by name (trial P-104, `trials/P-104.json`). So a step after the Engine that reaches that token may remove a record `apply` uploaded. Each reading of a record gone stays on the safe side, and `adapters/artifacts.py` does not change:

- `advice-cost` gone is no cost, and the pass counts the Run at the worst case (decision 0224).
- `outcome` gone is none, read whole, as a Run that left none (decision 0049).
- `applied` gone from a Run that succeeded leaves its reads not whole (decision 0069); from one that did not, it is none, read whole.

Limits:
- A Run that did not succeed and lost its `applied` reads as one that recorded nothing.
- That a delete reaches another job's artifact is inferred, and how long it stays open was not asked.
- Whether a create begun while the job ran can be finished after it ends is untried (issue 2127).

## Why

The trial for issue 1846 found the delete open with the create refused, so nothing can be put in place of a record `apply` uploaded. A missing record is already read on the safe side by each reader. Rejected: a failed Run's missing `applied` read as not whole, which would hold every failed Run that wrote nothing; keeping the Engine step from the runtime token (decisions 0053, 0219 and 0239); a read before `apply` uploads; a digest kept outside the Run, held as the fallback if issue 2127 fails.

## Boundaries

| Boundary | Check |
|---|---|
| A record `apply` uploaded, then deleted, is read on the safe side | `tests/test_adapters.py::test_a_record_apply_uploaded_then_deleted_is_read_on_the_safe_side`, `tests/test_adapters.py::test_a_lens_runs_applied_record_is_read_by_the_one_github_run_its_name_names`, `adapters/artifacts.py`; mutant: "a run listing none where one is required is whole" |
