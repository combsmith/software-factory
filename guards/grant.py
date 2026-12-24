"""Whether a branch's rules and a commit's reports let decision 0239 grant `push_commits` (issue 1901; the Solution
Architect, 2026-12-13, 2026-12-14).

0239 grants no push where anything the workflows' read cannot see builds or reports on the branch. A required check is
seen only where pinned to the Actions App. Default setup, configured, refuses whatever the rules.

`refusal(rules, scan, actions)`: `rules` and `scan` from `adapters/settings.py`, `actions` the Actions App's id.
`reported(suites, statuses, deployers, own)`: one commit's reports, `own` the Apps the caller admits.
`evaluated(rulesets)`: the port's rulesets (issue 1921): unknown words refuse, else evaluate-mode branches.
`ran(runs, seen, suites, actions, base)`: a commit's Actions runs and suites (issue 1930).
Each gives None or the first refusing code.

Limits: an Actions check no job reports passes, and a CodeQL scanning rule while default setup is off; parameters'
values are not read but a tool's name; classic protection is one more rule (issue 1929).
"""
from __future__ import annotations

UNREADABLE = "grant_unreadable"         # an argument in no shape the port gives, an id no positive int, or two
                                        # reads of a commit that disagree
UNKNOWN = "grant_rule_unknown"          # a type not named inert, required_deployments among them
UNPINNED = "grant_check_unpinned"       # a required check that any App or status may meet
OUTSIDE = "grant_check_outside"         # a required check pinned to another App, an outside CI's
WORKFLOWS = "grant_workflow_rule"       # a workflow required from another repo, or one the read may not see
SCAN = "grant_scan_configured"          # default setup, configured, builds and reports on the branch
SUITE = "grant_suite_outside"           # a check suite with a run, of an App the caller does not admit
STATUS = "grant_status_reported"        # a status, which names no App
DEPLOYMENT = "grant_deployment_outside" # a deployment no admitted App acted for, an App's own token's among them
EVALUATED = "grant_ruleset_evaluated"   # a ruleset of branches in evaluate mode, its rules in no read of active rules
RULESET = "grant_ruleset_unknown"       # a ruleset of a target or an enforcement that no record names
PARAMETER = "grant_parameter_unknown"   # a parameter no record names, which may bring in a reader the read cannot see
SCAN_TOOL = "grant_scan_tool_outside"   # a scanning rule's tool other than CodeQL, whose results an outside scanner uploads
RUN = "grant_run_outside"               # an Actions run of no workflow the read saw at the commit, a dynamic one's among them

# The types `config/rulesets.json` and P-57 record that build and report nothing.
INERT = ("creation", "update", "deletion", "non_fast_forward", "pull_request", "merge_queue")
REQUIRED = "required_status_checks"
WORKFLOW = "workflows"
SCANNING = "code_scanning"
SCAN_STATES = ("configured", "not-configured")
CONFIGURED = "configured"
# The parameter names `config/rulesets.json` and P-57 record, Copilot's review not among them (issue 1922). Another
# type's parameters, `update`'s among them, are not read.
RECORDED = (
    ("pull_request", ("allowed_merge_methods", "dismiss_stale_reviews_on_push", "dismissal_restriction",
                      "require_code_owner_review", "require_extra_approval_for_unattributed_changes",
                      "require_last_push_approval", "required_approving_review_count",
                      "required_review_thread_resolution", "required_reviewers")),
    ("merge_queue", ("check_response_timeout_minutes", "grouping_strategy", "max_entries_to_build",
                     "max_entries_to_merge", "merge_method", "min_entries_to_merge", "min_entries_to_merge_wait_minutes")),
    ("code_scanning", ("code_scanning_tools",)),
)
CODEQL = "CodeQL"
RULE = ("type", "checks", "keys", "tools")
CHECK = ("context", "app")
SUITE_PAIR = ("app", "runs")
RULESET_PAIR = ("target", "enforcement")
RUN_FIELDS = ("event", "path", "head_branch", "head_repository")
FOLDER = ".github/workflows/"    # the folder whose files alone the workflows' read sees
ENDINGS = (".yml", ".yaml")
NAMED = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_.-"   # a workflow name's, as the read's
DYNAMIC = "dynamic"     # GitHub's own run, Pages' or Dependabot's or Copilot's, of no workflow file in the repo
SCAN_RUN = "dynamic/github-code-scanning/codeql"    # code scanning's, naming only the branch it ran on (P-117)
TAGS = "tag"            # a ruleset of tags holds no branch
BRANCHES = "branch"
JUDGED = ("active", "disabled")     # an active ruleset's rules are `refusal`'s to judge; a disabled one's run nothing
EVALUATE = "evaluate"


def _text(said) -> bool:
    return type(said) is str and bool(said)


def _check(check) -> bool:
    """Whether `check` is a `(context, app)` pair, the app an `int` or None."""
    return type(check) is tuple and len(check) == len(CHECK) and _text(check[0]) \
        and (check[1] is None or type(check[1]) is int)


def _words(said) -> bool:
    return type(said) is tuple and all(_text(word) for word in said)


def _rule(rule) -> bool:
    """Whether `rule` is a `(type, checks, keys, tools)` tuple, with checks only on a required checks rule and tools
    only on a scanning rule."""
    if not (type(rule) is tuple and len(rule) == len(RULE) and _text(rule[0]) and type(rule[1]) is tuple):
        return False
    _, _, keys, tools = rule
    if not (_words(keys) and _words(tools)) or (tools and rule[0] != SCANNING):
        return False
    return all(_check(check) for check in rule[1]) if rule[0] == REQUIRED else rule[1] == ()


def refusal(rules, scan, actions):
    """None where `rules` and `scan` let the push grant stand, or the code of default setup or the first refusing rule. A
    parameter `RECORDED` leaves out of its type's refuses, and so does a scanning tool but CodeQL."""
    if not (type(rules) is tuple and all(_rule(rule) for rule in rules) and _text(scan) and scan in SCAN_STATES
            and type(actions) is int and actions > 0):
        return UNREADABLE
    if scan == CONFIGURED:
        return SCAN
    for kind, checks, keys, tools in rules:
        for _, app in checks:
            if app is None:
                return UNPINNED
            if app != actions:
                return OUTSIDE
        if kind == WORKFLOW:
            return WORKFLOWS
        if kind not in INERT + (REQUIRED, SCANNING):
            return UNKNOWN
        if any(kind == named and key not in names for named, names in RECORDED for key in keys):
            return PARAMETER
        if any(tool != CODEQL for tool in tools):
            return SCAN_TOOL
    return None


def _apps(own) -> bool:
    return type(own) is tuple and bool(own) and all(type(app) is int and app > 0 for app in own)


def _suite(suite) -> bool:
    """Whether `suite` is an `(app_id, runs)` pair, as the port gives it."""
    return type(suite) is tuple and len(suite) == len(SUITE_PAIR) and _apps(suite[:1]) and type(suite[1]) is int \
        and suite[1] >= 0


def reported(suites, statuses, deployers, own):
    """None where only `own`'s Apps report on a commit, or the code of the first report from outside the workflows."""
    if not (type(suites) is tuple and all(_suite(suite) for suite in suites) and type(statuses) is int and statuses >= 0
            and type(deployers) is tuple and all(app is None or _apps((app,)) for app in deployers) and _apps(own)):
        return UNREADABLE
    # A suite with no run passes, though an outside App's may mean it builds pull requests' heads, until
    # tests/test_settings.py::Waiting.test_an_installed_app_that_builds_the_branches_is_read_by_the_port holds. An
    # Actions suite counts as the workflows': `ran` matches the commit's runs to the workflows seen and to its suites.
    if any(runs and app not in own for app, runs in suites):
        return SUITE
    if statuses:
        return STATUS
    # An App's own token leaves a deployment's App null (P-30), so it refuses too. A deployment's statuses are not read.
    if any(app not in own for app in deployers):
        return DEPLOYMENT
    return None


def _ruleset(ruleset) -> bool:
    """Whether `ruleset` is a `(target, enforcement)` pair of words, as the port gives it."""
    return type(ruleset) is tuple and len(ruleset) == len(RULESET_PAIR) and all(_text(word) for word in ruleset)


def evaluated(rulesets):
    """None where no ruleset holds rules the read of a branch's active rules leaves out, or the first refusing code."""
    if not (type(rulesets) is tuple and all(_ruleset(ruleset) for ruleset in rulesets)):
        return UNREADABLE
    for target, enforcement in rulesets:
        if target not in (BRANCHES, TAGS) or enforcement not in JUDGED + (EVALUATE,):
            return RULESET
        if target == BRANCHES and enforcement == EVALUATE:
            return EVALUATED
    return None


def _workflow(path) -> bool:
    """Whether `path` names a workflow right in the workflows' folder, in the characters and endings the read gives."""
    name = path[len(FOLDER):]
    return path.startswith(FOLDER) and name.casefold().endswith(ENDINGS) and all(char in NAMED for char in name)


def _run(run) -> bool:
    """Whether `run` is `(event, path, branch, home)`: two names, then a branch and a head repository, each a name or none."""
    if not (type(run) is tuple and len(run) == len(RUN_FIELDS)):
        return False
    event, path, branch, home = run
    return _text(event) and _text(path) and (branch is None or _text(branch)) and (home is None or _text(home))


def ran(runs, seen, suites, actions, base, repo):
    """None; `UNREADABLE` if more `actions` suites ran than `runs`, or `RUN` for one outside `seen` or dynamic but
    code scanning's on `base` from `repo`. Limits: a run whose suite counts none, or listed twice, may stand for one
    missed (2292)."""
    if not (type(runs) is tuple and all(_run(run) for run in runs) and _text(repo)
            and _words(seen) and all(_workflow(path) for path in seen)
            and type(suites) is tuple and all(_suite(suite) for suite in suites) and _apps((actions,)) and _text(base)):
        return UNREADABLE
    # P-111: an Actions suite that ran holds one run, re-run or not; its count is its jobs'. More such suites than runs
    # is a run the read missed. A run is matched by its path, not the text that ran.
    if sum(1 for app, count in suites if app == actions and count) > len(runs):
        return UNREADABLE
    # Limits: another repo's workflow giving a seen path passes; evaluate mode waits for issue 1967.
    for event, path, branch, home in runs:
        # Issue 2464: a dynamic run from another repo's head, or none, is not shown to be the repo's own.
        if event == DYNAMIC and home != repo:
            return RUN
        # Issue 2256: code scanning's run naming the base names no work branch.
        if event == DYNAMIC and path == SCAN_RUN and branch == base:
            continue
        if event == DYNAMIC or path not in seen:
            return RUN
    return None
