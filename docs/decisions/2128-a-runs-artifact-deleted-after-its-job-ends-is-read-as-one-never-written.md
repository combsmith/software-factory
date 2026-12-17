# 2128. A Run's artifact deleted after its job ends is read as one never written

Status: accepted. 2026-12-17, the Solution Architect; issue 2071. Adds limits to decisions 0049, 0069 and the run job's row of 0224; nothing else changes.

## Decision

Once a job completes, its runtime token is refused a new artifact but can still delete its Run's by name (trial P-104, `trials/P-104.json`). So a step after the Engine that reaches that token may remove a record. Each reader takes a record gone as one never written, and `adapters/artifacts.py` does not change:

- `advice-cost` gone is no cost, counted at the worst case (decision 0224).
- `outcome` gone is none, whole: an attempt, not the fault it named (decision 0049).
- `applied` gone is not whole for a Run that succeeded (decision 0069), and none, whole, for one that did not.

Limits:
- A deleted `person` outcome lifts its Hold; the Role runs again up to `max_attempts`, and the push port refuses each (issue 2130).
- A deleted `capacity` or `github_capacity` outcome ends its wait; a deleted `environment` leaves the pause streak.
- A succeeded Run's deleted `applied` holds its pull request not whole until the Run leaves the records window.
- A record planted by the running run job before `apply` uploads is untried (decision 0219, issue 2131); so is a create finished after its job ends (issue 2127).
- A delete of another job's artifact is inferred; how long it stays open was not asked.

## Why

This corrects the ruling of 2026-12-17 on issue 2071, and the same sentence on P-104's page: a missing record is not always on the safe side. The cost is spend, not a write, so the severity stays low. Rejected: a missing `outcome` read as not whole, which fails the whole runs read (issue 2130 asks a narrower change); a failed Run's missing `applied` read as not whole; keeping the Engine step from the runtime token (decisions 0053, 0219, 0239).

## Boundaries

| Boundary | Check |
|---|---|
| A record its Run uploaded, then deleted, is read as one never written | `tests/test_adapters.py::test_a_runs_record_deleted_after_its_upload_is_read_as_one_never_written`, `adapters/artifacts.py`; mutant: "a record listed by none is not whole" |
