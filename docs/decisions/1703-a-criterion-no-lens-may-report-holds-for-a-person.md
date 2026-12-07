# 1703. A criterion no Lens may report holds for a person

Status: accepted. 2026-12-07, on the gap the Solution Architect named in ruling on issue 1698, ruled by the Factory Builder; issue 1699. Closes the limit `docs/decisions/1702-only-human-criteria-lacking-wait-for-a-person-under-their-own-code.md` names.

## Decision

Where an approved contract has a criterion, not of kind human, whose kind no required deterministic Lens may report, `kernel/derive.py` holds the item under `acceptance_no_reporter`, naming those criteria. The kind may be named null, left out, or named for a Lens that is no required deterministic one (`reporter`). Under `config/defaults.json` only kind `test` has one, so a criterion of any other kind but human holds.

It is read last among the contract's own readings: after an unapproved or changed contract, and after a result from anyone but its reporter, which defers. A job's result can so turn the Hold into that deferral, which still needs a person and admits nothing. Like them it admits no Run and takes a queued item out.

It is in `NEEDS_YOU_REASONS`, so the feed shows the Maintainer next. `config/feed.json` asks them to approve another contract, fix the configuration, or close.

Limits: a reporter Lens that exists but never runs still leaves a wait on it.

## Why

Nothing can pass such a criterion, yet the item read as waiting on a Lens until it went stale, and admitted Runs that could not help. A wait under `acceptance_evidence_missing` was rejected: it names a Lens that never comes. Holding at the contract's reading, as `contract_changed` does, bars those Runs and tells a person at once.

## Boundaries

| Boundary | Check |
|---|---|
| A criterion no Lens may report is a Hold, never a wait | `kernel/derive.py`, `tests/test_decide.py::test_a_criterion_no_lens_may_report_is_a_hold`, mutant: "a criterion no Lens may report waits for its result" |
| A human criterion is never held for lack of a reporter | `kernel/derive.py`, `tests/test_decide.py::test_a_criterion_no_lens_may_report_is_a_hold`, mutant: "a human criterion is held as having no reporter" |
| The Hold is shown as needing a person | `kernel/decide.py`, `tests/test_decide.py::test_a_criterion_no_lens_may_report_is_a_hold`, mutant: "a criterion no Lens may report is nobody's to see" |
| The feed asks for another contract, a fixed configuration, or a close | `config/feed.json`, `tests/test_decide.py::test_a_criterion_no_lens_may_report_is_a_hold`, mutant: "the feed asks of a criterion with no reporter what it asks of one waiting for a person" |
