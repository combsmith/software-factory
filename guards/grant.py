"""Whether a branch's rules let decision 0239 grant `push_commits` (issue 1901, part 2; the Solution Architect's ruling
of 2026-12-13).

0239 grants no push where anything the read of the base's workflows cannot see builds or reports on the branch. A
required check is seen only where pinned to the Actions App. Code scanning's default setup is such a builder in its
own right, so while it is configured the grant is refused whatever the rules (the Solution Architect, 2026-12-14).

`refusal(rules, scan, actions)` is None, or the code of the first rule that refuses the grant: `rules` from
`adapters/settings.py`'s `branch_rules`, `scan` its `scan_setup` word, `actions` the Actions App's id.

Limits: an Actions check no job reports passes; a scanning rule passes while default setup is off, whatever its tools;
classic protection and evaluate-mode rulesets wait for part 4 and issue 1921.
"""
from __future__ import annotations

UNREADABLE = "grant_unreadable"         # an argument in no shape the port gives, or an id that is no positive int
UNKNOWN = "grant_rule_unknown"          # a type not named inert, required_deployments among them
UNPINNED = "grant_check_unpinned"       # a required check that any App or status may meet
OUTSIDE = "grant_check_outside"         # a required check pinned to another App, an outside CI's
WORKFLOWS = "grant_workflow_rule"       # a workflow required from another repo, or one the read may not see
SCAN = "grant_scan_configured"          # default setup, configured, builds and reports on the branch

# The types `config/rulesets.json` and P-57 record that build and report nothing.
INERT = ("creation", "update", "deletion", "non_fast_forward", "pull_request", "merge_queue")
REQUIRED = "required_status_checks"
WORKFLOW = "workflows"
SCANNING = "code_scanning"
SCAN_STATES = ("configured", "not-configured")
CONFIGURED = "configured"
RULE = ("type", "checks")
CHECK = ("context", "app")


def _text(said) -> bool:
    return type(said) is str and bool(said)


def _check(check) -> bool:
    """Whether `check` is a `(context, app)` pair, the app an `int` or None."""
    return type(check) is tuple and len(check) == len(CHECK) and _text(check[0]) \
        and (check[1] is None or type(check[1]) is int)


def _rule(rule) -> bool:
    """Whether `rule` is a `(type, checks)` pair, with checks only on a required checks rule."""
    if not (type(rule) is tuple and len(rule) == len(RULE) and _text(rule[0]) and type(rule[1]) is tuple):
        return False
    return all(_check(check) for check in rule[1]) if rule[0] == REQUIRED else rule[1] == ()


def refusal(rules, scan, actions):
    """None where `rules` and `scan` let the push grant stand, or the code of default setup or the first refusing rule."""
    if not (type(rules) is tuple and all(_rule(rule) for rule in rules) and _text(scan) and scan in SCAN_STATES
            and type(actions) is int and actions > 0):
        return UNREADABLE
    if scan == CONFIGURED:
        return SCAN
    for kind, checks in rules:
        for _, app in checks:
            if app is None:
                return UNPINNED
            if app != actions:
                return OUTSIDE
        if kind == WORKFLOW:
            return WORKFLOWS
        if kind not in INERT + (REQUIRED, SCANNING):
            return UNKNOWN
    return None
