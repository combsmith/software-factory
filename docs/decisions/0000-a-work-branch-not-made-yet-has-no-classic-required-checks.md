# 0000. A work branch not made yet has no classic required checks

Status: accepted. 2026-12-18, the Solution Architect; issue 1929. Extends decision 0239, which stands as it is.

## Decision

The push grant reads classic protection's required checks on the base and the work branch, after each branch's rules. GitHub answers a missing branch with its own 404. On the work branch that answer means no classic checks, since a first push makes the branch. On the base it refuses the grant as `branch_protection_unreadable`.

`adapters/settings.py` `protected_checks` and `harness/push_loop.py` `granted` hold the exact form. Limits: classic protection set on the work branch's name between the grant and the push is not seen until the next grant.

## Why

A first push has no branch to protect, so refusing it would refuse every first push. The base always exists, so a missing base is a fault, not a state. GitHub gives no other way to tell a missing branch from one with no protection.

## Boundaries

| Boundary | Check |
|---|---|
| A missing branch has its own code, apart from an unprotected one | `tests/test_settings.py::ProtectedChecks.test_classic_protections_required_checks_are_read_by_the_port`, `adapters/settings.py`; mutant: "a 404 of a missing branch is taken as unprotected" |
| A missing work branch lets the grant stand; a missing base refuses it | `tests/test_harness.py::PushLoop.test_the_grant_reads_each_branchs_rules_then_each_commits_reports_and_the_first_refusal_wins`, `harness/push_loop.py`; mutant: "a missing base is taken as unprotected" |
