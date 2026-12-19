# 2231. The push grant reads classic protection's required checks

Status: accepted. 2026-12-18, the Solution Architect; 2026-12-19, the Factory Builder, on the split of the pattern rules' read to issue 2233. Issue 1929. Extends decision 0239, which stands as it is.

## Decision

The push grant reads classic protection's required checks on the base and the work branch, after each branch's rules, and judges them as one more required checks rule. GitHub answers a missing branch with its own 404. A missing base refuses the grant as `branch_protection_unreadable`; a missing work branch reads no classic checks.

`adapters/settings.py` `protected_checks` and `harness/push_loop.py` `granted` hold the exact form. Limits: a work branch not made yet does not yet read the classic rules whose pattern may match it (issue 2233); classic protection set between the grant and the push is not seen until the next grant; classic required deployments are not read (issue 2233); a private repo on a plan without classic protection answers 403, which refuses as unreadable.

## Why

GitHub reads no protection on a branch that does not exist yet, and refusing every missing work branch would refuse every first push. A classic rule set by a pattern applies once the push makes the branch, so the rules that may match it are read in issue 2233; that gap was there before this record, so leaving it is no regression. The base always exists, so a missing base is a fault, not a state.

## Boundaries

| Boundary | Check |
|---|---|
| A missing branch has its own code, apart from an unprotected one | `tests/test_settings.py::ProtectedChecks.test_classic_protections_required_checks_are_read_by_the_port`, `adapters/settings.py`; mutant: "a 404 of a missing branch is taken as unprotected" |
| A missing work branch lets the grant stand; a missing base refuses it | `tests/test_harness.py::PushLoop.test_the_grant_reads_each_branchs_rules_then_each_commits_reports_and_the_first_refusal_wins`, `harness/push_loop.py`; mutant: "a missing base is taken as unprotected" |
| Classic protection's two lists of checks are each GitHub's to give | `tests/test_settings.py::ProtectedChecks.test_classic_protection_not_read_whole_is_unreadable`, `adapters/settings.py`; mutant: "a missing list of checks is read as none" |
