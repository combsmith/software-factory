# 2231. A branch not made yet takes each classic rule that may match it

Status: accepted. 2026-12-18, the Solution Architect; 2026-12-19, the Factory Builder, on the security read's finding that a classic rule set by a pattern covers a branch once it is made. Issue 1929. Extends decision 0239, which stands as it is.

## Decision

The push grant reads classic protection's required checks on the base and the work branch, after each branch's rules. GitHub answers a missing branch with its own 404. A missing base refuses the grant as `branch_protection_unreadable`. A missing work branch takes the required checks of each classic rule whose pattern may match it, read from all the repo's classic rules: one that names it in any case, and any pattern of more than a branch's characters.

`adapters/settings.py` `protected_checks` and `pattern_checks`, and `harness/push_loop.py` `granted`, hold the exact form. Limits: classic protection set between the grant and the push is not seen until the next grant; classic protection's required deployments are not read; a private repo on a plan without classic protection answers 403, which refuses as unreadable.

## Why

A classic rule set by a pattern, such as `factory/*`, applies to a branch the moment a first push makes it, but GitHub reads no protection on a branch that does not exist yet. Refusing every missing work branch would refuse every first push, so the rules that may match it are read instead. GitHub's own pattern matching is not redone: a pattern that is not plain text may match, which can only refuse more. The base always exists, so a missing base is a fault, not a state.

## Boundaries

| Boundary | Check |
|---|---|
| A missing branch has its own code, apart from an unprotected one | `tests/test_settings.py::ProtectedChecks.test_classic_protections_required_checks_are_read_by_the_port`, `adapters/settings.py`; mutant: "a 404 of a missing branch is taken as unprotected" |
| A missing base refuses the grant | `tests/test_harness.py::PushLoop.test_the_grant_reads_each_branchs_rules_then_each_commits_reports_and_the_first_refusal_wins`, `harness/push_loop.py`; mutant: "a missing base is taken as a branch not made yet" |
| A missing work branch is judged by the checks of the classic rules that may match it | `tests/test_harness.py::PushLoop.test_a_work_branch_not_made_yet_is_judged_by_the_classic_patterns_that_may_match_it`, `harness/push_loop.py`; mutant: "a work branch not made yet has no classic checks" |
| A rule names the branch in any case, or by a pattern of more than a branch's characters | `tests/test_settings.py::PatternChecks.test_each_pattern_that_may_match_the_branch_brings_its_checks`, `adapters/settings.py`; mutant: "a pattern of more than a branch's characters is taken to match none" |
| Classic rules not read whole are unreadable | `tests/test_settings.py::PatternChecks.test_rules_not_read_whole_are_unreadable`, `adapters/settings.py`; mutant: "a page of rules that names a next is read" |
| Classic protection's two lists of checks are each GitHub's to give | `tests/test_settings.py::ProtectedChecks.test_classic_protection_not_read_whole_is_unreadable`, `adapters/settings.py`; mutant: "a missing list of checks is read as none" |
