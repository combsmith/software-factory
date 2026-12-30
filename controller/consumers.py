"""What a Consumer repo misses against its `consumer/1` entry, as the readiness check of design section 3.12 compares
them (sections 4.2 and 4.5; decisions 0092 and 0224). Pure: it reads and writes nothing, and asks the Kernel nothing.

`missing` gives the sorted codes of what is missing; none means ready. A fact absent, None or of another shape gets
its own `_unread` code. `owner` is the machine user's code owner, `advisory` the advisory checks, `own` the Factory's
App slugs, each `combsmith-sf-` App's, never held to `GRANTS`. The facts, as GitHub gives them unless said:
- `scripts` `{path: bool}`; `review_rule`, the default branch's `pull_request` rule parameters, `{}` for none;
- `required_checks`, status checks and code-scanning tools; `code_owners`, lines `[pattern, [owner, ...]]`;
- `reviewers` `{name: bool}`, each configured; `fork_approval`; `workflow_token`;
- `secret_scanning`, `push_protection`: `enabled` or `disabled`;
- `default_branch`; `environments` `{name: {"policy", "branches": [[name, type]], "can_admins_bypass"}}`;
- `apps`, each `{"slug", "permissions"}`; `coderabbit_auto_approvals`, a truth value, true where no `.coderabbit.yaml`.
"""
from __future__ import annotations

# A policy under which a first-time contributor's fork run waits for a person (P-27 ran under the first).
WAITING = ("first_time_contributors", "all_external_contributors")
# An environment's own list of branches, and not every protected branch, as tools/environments_drift.py holds ours.
OWN_LIST = {"custom_branch_policies": True, "protected_branches": False}
CODERABBIT = "coderabbitai"
# A ruleset counts an approval only as main's does: exactly one, a code owner's, of the last push (decision 0092).
REVIEW_RULE = {"required_approving_review_count": 1, "require_code_owner_review": True,
               "require_last_push_approval": True, "dismiss_stale_reviews_on_push": True,
               "require_extra_approval_for_unattributed_changes": False}
# Each App outside the Factory's own, by slug, with the permissions the organisation's installations granted it, as
# trial P-39 read them (decision 2694). Only a pull request here clears a change: that is how the change is reported.
GRANTS = {
    "chatgpt-codex-connector": {"actions": "write", "checks": "read", "contents": "write", "issues": "write",
                                "metadata": "read", "pull_requests": "write", "statuses": "read", "workflows": "write"},
    "claude": {"actions": "write", "administration": "read", "checks": "write", "contents": "write",
               "discussions": "write", "issues": "write", "members": "read", "merge_queues": "read", "metadata": "read",
               "pull_requests": "write", "repository_creation": "write", "repository_hooks": "write",
               "statuses": "read", "vulnerability_alerts": "read", "workflows": "write"},
    "codeant-ai": {"actions": "read", "administration": "read", "checks": "write", "contents": "write",
                   "deployments": "read", "issues": "write", "members": "read", "metadata": "read",
                   "organization_administration": "read", "pull_requests": "write", "repository_hooks": "read",
                   "statuses": "write"},
    "coderabbitai": {"actions": "read", "checks": "write", "contents": "write", "discussions": "read",
                     "issues": "write", "members": "read", "merge_queues": "read", "metadata": "read",
                     "pull_requests": "write", "statuses": "write", "workflows": "write"},
    "combsmith-dependabot-automrg": {"checks": "read", "contents": "write", "metadata": "read",
                                     "pull_requests": "write", "statuses": "read", "workflows": "write"},
    "combsmith-otel-reader": {"actions": "read", "metadata": "read"},
    "combsmith-planner": {"issues": "read", "metadata": "read", "organization_projects": "write",
                          "pull_requests": "read"},
    "combsmith-release-manager": {"actions": "read", "contents": "write", "deployments": "write", "issues": "write",
                                  "metadata": "read", "workflows": "write"},
    "cubic-dev-ai": {"actions": "write", "administration": "read", "checks": "write", "contents": "write",
                     "deployments": "read", "issues": "write", "members": "read", "metadata": "read",
                     "organization_custom_properties": "read", "organization_custom_roles": "read",
                     "pull_requests": "write", "statuses": "read", "workflows": "write"},
    "gemini-code-assist": {"contents": "read", "issues": "write", "members": "read", "metadata": "read",
                           "pull_requests": "write"},
    "google-cloud-developer-connect": {"checks": "write", "contents": "read", "issues": "read", "metadata": "read",
                                       "pull_requests": "read", "statuses": "write"},
    "linear-code": {"actions": "write", "checks": "read", "contents": "write", "deployments": "read", "issues": "write",
                    "members": "read", "merge_queues": "read", "metadata": "read", "pull_requests": "write",
                    "statuses": "read", "workflows": "write"},
    "qodo-code-review": {"actions": "read", "checks": "read", "contents": "write", "discussions": "write",
                         "issues": "write", "metadata": "read", "pull_requests": "write"},
    "sonarqubecloud": {"checks": "write", "contents": "read", "members": "read", "metadata": "read",
                       "organization_copilot_seat_management": "read", "pull_requests": "write",
                       "security_events": "write", "statuses": "write"},
}
CODES = frozenset({
    "setup_script_missing", "test_script_missing", "scripts_unread",
    "review_rule_unmatched", "review_rule_unread",
    "ruleset_names_advisory", "required_checks_unread",
    "machine_user_not_code_owner", "code_owners_unread",
    "reviewer_unconfigured", "reviewers_unread",
    "fork_runs_unapproved", "fork_approval_unread",
    "workflow_token_writes", "workflow_token_unread",
    "secret_scanning_off", "secret_scanning_unread",
    "push_protection_off", "push_protection_unread",
    "environment_unrestricted", "environments_unread",
    "app_writes_security_events", "reviewer_grant_changed", "apps_unread",
    "coderabbit_approves_on_resolve", "coderabbit_config_unread",
})


def _strings(value) -> bool:
    return type(value) is list and all(type(item) is str for item in value)


def _scripts(entry: dict, facts: dict) -> list:
    scripts = facts.get("scripts")
    paths = (("setup", "setup_script_missing"), ("test", "test_script_missing"))
    if type(scripts) is not dict or any(type(scripts.get(entry["verify"][key])) is not bool for key, _ in paths):
        return ["scripts_unread"]
    return [code for key, code in paths if scripts[entry["verify"][key]] is not True]


def _review_rule(facts: dict) -> list:
    rule = facts.get("review_rule")
    # A required reviewers value of any shape but a list is unread, never none.
    if type(rule) is not dict or type(rule.get("required_reviewers", [])) is not list:
        return ["review_rule_unread"]
    held = all(type(rule.get(key)) is type(value) and rule.get(key) == value for key, value in REVIEW_RULE.items())
    # A required reviewer is an approval counted otherwise; an absent or empty list names none.
    return [] if held and not rule.get("required_reviewers") else ["review_rule_unmatched"]


def _required_checks(facts: dict, advisory) -> list:
    checks = facts.get("required_checks")
    if not _strings(checks):
        return ["required_checks_unread"]
    barred = {name.strip().casefold() for name in advisory}
    return ["ruleset_names_advisory"] if any(check.strip().casefold() in barred for check in checks) else []


def _code_owners(facts: dict, owner) -> list:
    lines = facts.get("code_owners")
    if type(lines) is not list or not all(type(line) is list and len(line) == 2 and type(line[0]) is str
                                          and _strings(line[1]) for line in lines):
        return ["code_owners_unread"]
    # Every path is the owner's alone: a `*` line, and no line naming anyone else or no one.
    alone = any(line[0] == "*" for line in lines) \
        and all([name.casefold() for name in line[1]] == [owner.casefold()] for line in lines)
    return [] if alone else ["machine_user_not_code_owner"]


def _reviewers(entry: dict, facts: dict) -> list:
    configured = facts.get("reviewers")
    if type(configured) is not dict or any(type(configured.get(name)) is not bool for name in entry["reviewers"]):
        return ["reviewers_unread"]
    return [] if all(configured[name] is True for name in entry["reviewers"]) else ["reviewer_unconfigured"]


def _word(facts: dict, key: str, words: tuple, good: tuple, code: str) -> list:
    """A fact that is one of `words`: missing as `code` unless one of `good`."""
    value = facts.get(key)
    if type(value) is not str or value not in words:
        return ["%s_unread" % key]
    return [] if value in good else [code]


def _policy(value) -> bool:
    """A deployment branch policy as GitHub gives it: None, any branch, or its two flags, each a truth value."""
    return value is None or type(value) is dict and all(type(value.get(key)) is bool for key in OWN_LIST)


def _environments(facts: dict) -> list:
    branch, environments = facts.get("default_branch"), facts.get("environments")
    if type(branch) is not str or not branch or type(environments) is not dict \
            or not all(type(one) is dict and _policy(one.get("policy", "unread")) and type(one.get("branches")) is list
                       and type(one.get("can_admins_bypass")) is bool for one in environments.values()):
        return ["environments_unread"]
    alone = [[branch, "branch"]]
    held = all(one["policy"] == OWN_LIST and one["branches"] == alone and one["can_admins_bypass"] is False
               for one in environments.values())
    return [] if held else ["environment_unrestricted"]


def _apps(facts: dict, own) -> tuple:
    """The codes of the installed Apps, and whether CodeRabbit may be installed: so too where they were not read."""
    apps = facts.get("apps")
    if type(apps) is not list or not all(type(app) is dict and type(app.get("slug")) is str
                                         and type(app.get("permissions")) is dict
                                         and all(type(level) is str for level in app["permissions"].values())
                                         for app in apps):
        return ["apps_unread"], True
    writes = any(app["slug"] not in own and app["permissions"].get("security_events") == "write" for app in apps)
    # An App with no recorded grant has changed too: the comparison cannot tell a reviewer from any other App.
    changed = any(app["slug"] not in own and app["permissions"] != GRANTS.get(app["slug"]) for app in apps)
    codes = (["app_writes_security_events"] if writes else []) + (["reviewer_grant_changed"] if changed else [])
    return codes, any(app["slug"] == CODERABBIT for app in apps)


def _coderabbit(facts: dict, installed: bool) -> list:
    if not installed:
        return []
    value = facts.get("coderabbit_auto_approvals")
    # None is unread, never no file: the port reads no file as CodeRabbit's default, which approves once its last
    # thread is resolved (P-25).
    if type(value) is not bool:
        return ["coderabbit_config_unread"]
    return [] if value is False else ["coderabbit_approves_on_resolve"]


def missing(entry: dict, facts: dict, owner: str, advisory: list, own: list) -> list:
    """The codes of what the repo `entry` names is missing, by `facts`, sorted; none where it is ready."""
    facts = facts if type(facts) is dict else {}
    apps, installed = _apps(facts, own)
    found = _scripts(entry, facts) + _review_rule(facts) + _required_checks(facts, advisory) \
        + _code_owners(facts, owner) + _reviewers(entry, facts) \
        + _word(facts, "fork_approval", WAITING + ("first_time_contributors_new_to_github",), WAITING,
                "fork_runs_unapproved") \
        + _word(facts, "workflow_token", ("read", "write"), ("read",), "workflow_token_writes") \
        + _word(facts, "secret_scanning", ("enabled", "disabled"), ("enabled",), "secret_scanning_off") \
        + _word(facts, "push_protection", ("enabled", "disabled"), ("enabled",), "push_protection_off") \
        + _environments(facts) + apps + _coderabbit(facts, installed)
    return sorted(found)     # each part names a code once, and no two parts the same


def view(pass_id: str, release: str, found: list) -> dict:
    """`view-consumers/1`, the view's table of Consumer repos (design section 8.4), from each entry and its codes."""
    # One row to a repo, in the order of its name, so two passes that found the same write the same file.
    rows = [{"repo": entry["repo"], "ring": entry["ring"], "missing": sorted(set(codes))} for entry, codes in found]
    names = [row["repo"].casefold() for row in rows]
    if len(set(names)) != len(names):
        raise ValueError("a Consumer repo is given twice")
    return {"schema": "view-consumers/1", "pass": pass_id, "release": release,
            "consumers": sorted(rows, key=lambda row: row["repo"].casefold())}
