# 2255. Each classic rule that may match a branch is read

Status: accepted. 2026-12-19, the Solution Architect. Issue 2233. Extends record 2231, lifting its two limits, and narrows its second Boundary row: a missing work branch stands only where no classic rule that may match it refuses.

## Decision

After each branch's classic protection, the push grant reads all the repo's classic rules. A rule may match a branch if it names it in any case, or if its pattern is more than a branch's characters. Where a rule that may match either branch requires deployments, it is one more `required_deployments` rule, which `guards/grant.py` refuses. A missing work branch also takes the required checks of each rule that may match it, where the rule requires them; a branch that exists keeps the checks REST reads. A switch that is not a bool is `branch_protection_unreadable`.

`adapters/settings.py` `pattern_checks` and `harness/push_loop.py` `granted` hold the exact form. Limits: the environments a rule names are not read; that REST's classic protection carries no deployments is GitHub's documented shape, which no trial records.

## Why

A classic rule set by a pattern, such as `factory/*`, applies to a branch the moment a first push makes it, but GitHub reads no protection on a branch that does not exist yet. Required deployments are something the grant's reads cannot see, so decision 0239 grants no push where they are set; REST does not give them, so they are read from the rules. GitHub's own pattern matching is not redone: a pattern that is not plain text may match, which can only refuse more. GraphQL may answer no rules to a token without `administration: read`, which the base's REST read refuses, so that read comes first.

## Boundaries

| Boundary | Check |
|---|---|
| The base's protection is read before any pattern | `tests/test_harness.py::PushLoop.test_the_bases_protection_is_read_before_any_pattern`, `harness/push_loop.py`; mutant: "the work branch is read before the base" |
| A missing work branch is judged by the checks of the classic rules that may match it | `tests/test_harness.py::PushLoop.test_a_work_branch_not_made_yet_is_judged_by_the_classic_patterns_that_may_match_it`, `harness/push_loop.py`; mutant: "a work branch not made yet has no classic checks" |
| A rule that may match either branch and requires deployments refuses the grant | `tests/test_harness.py::PushLoop.test_the_grant_reads_each_branchs_rules_then_each_commits_reports_and_the_first_refusal_wins`, `harness/push_loop.py`; mutant: "a classic rule's required deployments are not judged" |
| A branch that exists keeps the checks REST reads | `tests/test_harness.py::PushLoop.test_the_grant_reads_each_branchs_rules_then_each_commits_reports_and_the_first_refusal_wins`, `harness/push_loop.py`; mutant: "a branch that is made takes its patterns' checks" |
| A rule whose required checks are turned off brings none | `tests/test_settings.py::PatternChecks.test_each_pattern_that_may_match_the_branch_brings_its_checks`, `adapters/settings.py`; mutant: "a rule whose required checks are turned off brings its checks" |
| A rule names the branch in any case, or by a pattern of more than a branch's characters | `tests/test_settings.py::PatternChecks.test_each_pattern_that_may_match_the_branch_brings_its_checks`, `adapters/settings.py`; mutant: "a pattern of more than a branch's characters is taken to match none" |
| A rule that requires checks but lists none is unreadable | `tests/test_settings.py::PatternChecks.test_rules_not_read_whole_are_unreadable`, `adapters/settings.py`; mutant: "a rule that requires checks and lists none is read as requiring none" |
| A switch for required checks that is no bool is unreadable | `tests/test_settings.py::PatternChecks.test_rules_not_read_whole_are_unreadable`, `adapters/settings.py`; mutant: "a switch for required checks that is no bool is read" |
| A switch for required deployments that is no bool is unreadable | `tests/test_settings.py::PatternChecks.test_rules_not_read_whole_are_unreadable`, `adapters/settings.py`; mutant: "a switch for required deployments that is no bool is read" |
| Classic rules not read whole are unreadable | `tests/test_settings.py::PatternChecks.test_rules_not_read_whole_are_unreadable`, `adapters/settings.py`; mutant: "a page of rules that names a next is read" |
