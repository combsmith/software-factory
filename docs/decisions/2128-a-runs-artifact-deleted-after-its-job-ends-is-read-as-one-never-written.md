# 2128. A Run's artifact deleted after its job ends is read as one never written

Status: accepted. 2026-12-17, the Solution Architect; issue 2071. Adds limits to decisions 0049, 0069 and the run job's row of 0224; nothing else changes.

## Decision

Once a job completes, its runtime token is refused a new artifact but can still delete its Run's by name (trial P-104, `trials/P-104.json`). So a step after the Engine that reaches that token may remove a record. Each reader, unchanged in `adapters/artifacts.py`, takes it as never written:

- `advice-cost` gone is no cost, counted at the worst case (decision 0224).
- `outcome` gone is none, whole (decision 0049): an attempt for a Run that failed or timed out, none for one cancelled.
- `applied` gone is not whole for a Run that succeeded (decision 0069), and none, whole, for one that did not.

Limits, each for an `outcome` deleted before a pass reads it:
- A `person` outcome gone lifts its Hold; the Role runs again up to `max_attempts`, or the Run ceiling if cancelled, and the push port refuses each (decisions 1222, 1225; issue 2130).
- A `capacity` or `github_capacity` outcome gone ends its wait; an `environment` one leaves the pause streak, and may hide `token_not_revoked`.

Other limits:
- A succeeded Run's deleted `applied` holds its pull request not whole until the Run leaves the records window.
- The running run job's token can create (P-104): a record planted before `apply` uploads is half-verified (issues 1846, 2131; decision 0219). A create finished after its job ends is untried (issue 2127).
- Seen within one run, its job holding `actions: read`; another job's artifact and a later delete are untried.

## Why

This corrects the ruling of 2026-12-17 on issue 2071, and supersedes the same sentence on P-104's page: a missing record is not always safe. The cost is spend, not a write, so severity stays low. Rejected: a missing `outcome` read as not whole, which fails the whole runs read (issue 2130 asks a narrower change); keeping the Engine step from the runtime token (decisions 0053, 0219, 0239).

## Boundaries

| Boundary | Check |
|---|---|
| A record its Run uploaded, then deleted, is read as one never written | `tests/test_adapters.py::test_a_runs_record_deleted_after_its_upload_is_read_as_one_never_written`, `adapters/artifacts.py`; mutant: "a record listed by none is not whole" |
