"""A repo's settings and a commit's reports decision 0239's push grant rests on, read with its caller's token
(issue 1901). A guard judges them.

- `token_default(transport, repo)`: `read` or `write`.
- `scan_setup(transport, repo)`: default setup as P-36 recorded it, `configured` or `not-configured`.
- `branch_rules(transport, repo, branch)`: its active rules in order, `(type, checks, keys, tools)`.
- `protected_checks`, `pattern_checks(transport, repo, branch)`: classic required checks; by pattern, also deployments.
- `check_suites`, `status_count`, `deployers`, `workflow_runs(transport, repo, sha)`: a commit's suites as
  `(app_id, runs)`, its count of statuses, each deployment's App or None, its runs as `(event, path, branch, home)`.

A check is `(context, app id or None)`. Each gives `(fact, None)`, else `(None, code)`. Limits: shapes
no trial recorded are GitHub's documented ones, but P-115's paged runs; a full or next-naming page is unreadable,
runs aside; rulesets' rules and an App building the branches are not read; a plan lacking classic protection is
unreadable; unposted reports are unseen."""
from __future__ import annotations

import re

from adapters.github import Unanswered, request
from adapters.rules import REPO

TOKEN_UNREADABLE = "token_default_unreadable"
SCAN_UNREADABLE = "code_scanning_unreadable"
RULES_UNREADABLE = "branch_rules_unreadable"
RULESETS_UNREADABLE = "rulesets_unreadable"
PROTECTION_UNREADABLE = "branch_protection_unreadable"
BRANCH_MISSING = "branch_protection_branch_missing"
SUITES_UNREADABLE = "check_suites_unreadable"
STATUSES_UNREADABLE = "commit_statuses_unreadable"
DEPLOYMENTS_UNREADABLE = "deployments_unreadable"
RUNS_UNREADABLE = "workflow_runs_unreadable"
TOKEN_DEFAULTS = ("read", "write")
UNPROTECTED = "Branch not protected"
NOT_FOUND = "Branch not found"
ANY_APP = -1        # classic protection's app_id for a check any App may meet
SCAN_STATES = ("configured", "not-configured")
REQUIRED = "required_status_checks"
SCANNING = "code_scanning"
PARAMETERED = ("pull_request", "merge_queue", SCANNING, REQUIRED)   # GitHub gives each its parameters, so none is unread
PAGE = 100          # the items asked for at once; a page that holds as many may have been cut
RUNS_PAGES = 10     # the pages of a commit's runs read at most: GitHub lists no more than 1,000 (issue 2257)
BRANCH = re.compile(r"[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*")
SHA = re.compile(r"[0-9a-f]{40}")
# A link header names a next page by `next` in its relation, quoted or not and among others (issue 2099), never by a
# target `<...>`, which may name a branch `next`; a target holds no quote, so spans no parameter.
TARGET = re.compile(r'<[^<>"]*>')
NEXT = "next"
PATTERNS = ("query($owner:String!,$name:String!){repository(owner:$owner,name:$name){branchProtectionRules(first:100)"
            "{pageInfo{hasNextPage} nodes{pattern requiresStatusChecks requiresDeployments"
            " requiredStatusChecks{context app{databaseId}}}}}}")


def _field(transport, path: str, key: str, words: tuple):
    """The word `key` holds in a 200's object answer to `GET path`, where it is one of `words`; else None."""
    try:
        answer = transport.send(request("GET", path))
    except Unanswered:
        return None
    body = answer["body"]
    if answer["status"] != 200 or not isinstance(body, dict):
        return None
    word = body.get(key)
    # Held to `str` before it is compared, so that no value's own equality runs.
    return word if type(word) is str and word in words else None


def _askable(repo) -> bool:
    """Whether `repo` names a repo, `owner/name`, so may be asked."""
    return type(repo) is str and REPO.fullmatch(repo) is not None and repo.split("/")[1] not in (".", "..")


def token_default(transport, repo) -> tuple:
    """`(word, None)`, the repo's default permission for `GITHUB_TOKEN`, `read` or `write`; or `(None, code)`."""
    word = _field(transport, "/repos/%s/actions/permissions/workflow" % repo, "default_workflow_permissions",
                  TOKEN_DEFAULTS) if _askable(repo) else None
    return (word, None) if word is not None else (None, TOKEN_UNREADABLE)


def scan_setup(transport, repo) -> tuple:
    """`(state, None)`, code scanning's default setup, `configured` or `not-configured`; or `(None, code)`."""
    state = _field(transport, "/repos/%s/code-scanning/default-setup" % repo, "state",
                   SCAN_STATES) if _askable(repo) else None
    return (state, None) if state is not None else (None, SCAN_UNREADABLE)


def _named(branch) -> bool:
    """Whether `branch` may name a branch: no empty, dot or `.lock` part, no `..`, no other character."""
    return type(branch) is str and len(branch) <= 255 and BRANCH.fullmatch(branch) is not None and ".." not in branch \
        and "." not in branch.split("/") and not any(part.endswith(".lock") for part in branch.split("/"))


def _escaped(branch: str) -> str:
    return branch.replace("/", "%2F")


def _checks(rule: dict):
    """A `required_status_checks` rule's checks as `(context, integration_id or None)` pairs, or None if malformed."""
    parameters = rule.get("parameters")
    listed = parameters.get(REQUIRED) if type(parameters) is dict else None
    if type(listed) is not list:
        return None
    checks = []
    # NOSONAR below: a false positive; the line above returns unless `listed` is a list.
    for check in listed:  # NOSONAR
        if type(check) is not dict:
            return None
        context, app = check.get("context"), check.get("integration_id")
        if type(context) is not str or not context or not (app is None or type(app) is int):
            return None
        checks.append((context, app))
    return tuple(checks)


def _keys(rule: dict, kind: str):
    """The names of a rule's parameters, sorted, or None if malformed; a rule of another type may have none."""
    parameters = rule.get("parameters") if kind in PARAMETERED else rule.get("parameters", {})
    if type(parameters) is not dict or not all(type(key) is str and key for key in parameters):
        return None
    return tuple(sorted(parameters))


def _tools(rule: dict):
    """A `code_scanning` rule's tools by name, in order, or None if malformed."""
    parameters = rule.get("parameters")
    listed = parameters.get("code_scanning_tools") if type(parameters) is dict else None
    if type(listed) is not list:
        return None
    names = tuple(tool.get("tool") if type(tool) is dict else None for tool in listed)
    return names if all(type(name) is str and name for name in names) else None


def _more(answer: dict) -> bool:
    """Whether `answer`'s link header names a next page: `next` in any case outside its links' targets."""
    return NEXT in TARGET.sub("", str(answer["headers"].get("link", "")).lower())


def rules_listed(transport, repo, branch) -> tuple:
    """`(rules, None)`, the rules active on `branch` of `repo` as GitHub lists them; or `(None, code)`."""
    if not (_askable(repo) and _named(branch)):
        return None, RULES_UNREADABLE
    try:
        answer = transport.send(request("GET", "/repos/%s/rules/branches/%s?per_page=%d" % (repo, _escaped(branch), PAGE)))
    except Unanswered:
        return None, RULES_UNREADABLE
    body = answer["body"]
    if answer["status"] != 200 or type(body) is not list or len(body) >= PAGE:
        return None, RULES_UNREADABLE
    if _more(answer):
        return None, RULES_UNREADABLE
    return body, None


def rules_of(body) -> tuple:
    """`branch_rules` of the rules `rules_listed` gives."""
    rules = []
    for rule in body:
        kind = rule.get("type") if type(rule) is dict else None
        checks = (_checks(rule) if kind == REQUIRED else ()) if type(kind) is str and kind else None
        keys = _keys(rule, kind) if checks is not None else None
        tools = (_tools(rule) if kind == SCANNING else ()) if keys is not None else None
        if tools is None:
            return None, RULES_UNREADABLE
        rules.append((kind, checks, keys, tools))
    return tuple(rules), None


def branch_rules(transport, repo, branch) -> tuple:
    """`(rules, None)`, the rules active on `branch` of `repo` as `(type, checks, keys, tools)`; or `(None, code)`."""
    body, code = rules_listed(transport, repo, branch)
    return rules_of(body) if body is not None else (None, code)


def _classic(required):
    """Classic protection's required checks as `(context, app_id or None)` pairs, or None if malformed or if a context
    is listed in no check."""
    if required is None:
        return ()
    listed, contexts = (required.get("checks"), required.get("contexts")) if type(required) is dict else (0, 0)
    if type(listed) is not list or type(contexts) is not list:
        return None
    found = []
    for check in listed:
        context, app = (check.get("context"), check.get("app_id", 0)) if type(check) is dict else (None, 0)
        if not (type(context) is str and context) or not (app is None or type(app) is int and (app > 0 or app == ANY_APP)):
            return None
        found.append((context, None if app in (None, ANY_APP) else app))
    named = {context for context, _ in found}
    if not all(type(context) is str and context in named for context in contexts):
        return None
    return tuple(found)


def protected_checks(transport, repo, branch) -> tuple:
    """`(checks, None)`, classic protection's required checks on `branch`, none if unprotected; else `(None, code)`."""
    if not _named(branch) or not _askable(repo):
        return None, PROTECTION_UNREADABLE
    try:
        answer = transport.send(request("GET", "/repos/%s/branches/%s/protection" % (repo, _escaped(branch))))
    except Unanswered:
        return None, PROTECTION_UNREADABLE
    body = answer["body"]
    said = body.get("message") if type(body) is dict else None
    if answer["status"] == 404 and type(said) is str and said in (UNPROTECTED, NOT_FOUND):
        return ((), None) if said == UNPROTECTED else (None, BRANCH_MISSING)
    checks = _classic(body.get("required_status_checks")) if answer["status"] == 200 and type(body) is dict else None
    return (checks, None) if checks is not None else (None, PROTECTION_UNREADABLE)


def _pinned(listed, required):
    """A classic rule's required checks, or None if malformed: a rule that requires checks gives a list."""
    if listed is None:
        return () if required is False else None
    found = []
    for check in listed if type(listed) is list else [None]:
        context, app = (check.get("context"), check.get("app", 0)) if type(check) is dict else (None, 0)
        pinned = app.get("databaseId") if type(app) is dict else 0
        if type(context) is not str or len(context) == 0 or not (app is None or type(pinned) is int and pinned > 0):
            return None
        found.append((context, None if app is None else pinned))
    return tuple(found)


def pattern_checks(transport, repo, branch) -> tuple:
    """`((checks, deploys), None)`: the required checks of the classic rules that may match `branch`, and whether one
    requires deployments; else `(None, code)` (record 2255)."""
    if not (_named(branch) and _askable(repo)):
        return None, PROTECTION_UNREADABLE
    owner, name = repo.split("/")
    try:
        answer = transport.send(request("POST", "/graphql", body={"query": PATTERNS, "variables": {"owner": owner, "name": name}}))
    except Unanswered:
        return None, PROTECTION_UNREADABLE
    body = answer["body"]
    data = body.get("data") if answer["status"] == 200 and type(body) is dict and "errors" not in body else None
    found = data.get("repository") if type(data) is dict else None
    found = found.get("branchProtectionRules") if type(found) is dict else None
    page, nodes = (found.get("pageInfo"), found.get("nodes")) if type(found) is dict else (None, None)
    if type(page) is not dict or page.get("hasNextPage") is not False or type(nodes) is not list or len(nodes) >= PAGE:
        return None, PROTECTION_UNREADABLE
    checks, deploys = [], False
    for node in nodes:
        node = node if type(node) is dict else {}
        pattern, required, deploying = node.get("pattern"), node.get("requiresStatusChecks"), node.get("requiresDeployments")
        listed = _pinned(node.get("requiredStatusChecks", 0), required) if type(pattern) is str and pattern else None
        if listed is None or type(required) is not bool or type(deploying) is not bool:
            return None, PROTECTION_UNREADABLE
        if pattern.lower() == branch.lower() or BRANCH.fullmatch(pattern) is None:
            checks.extend(listed if required else ())
            deploys = deploys or deploying
    return (tuple(checks), deploys), None


def rulesets(transport, repo) -> tuple:
    """`(rulesets, None)`, each ruleset `repo` lists, its organisation's among them, active or not, as a
    `(target, enforcement)` pair; or `(None, code)`."""
    if not _askable(repo):
        return None, RULESETS_UNREADABLE
    try:
        got = transport.send(request("GET", "/repos/%s/rulesets?includes_parents=true&per_page=%d" % (repo, PAGE)))
    except Unanswered:
        return None, RULESETS_UNREADABLE
    listed = got["body"]
    if got["status"] != 200 or type(listed) is not list or len(listed) >= PAGE:
        return None, RULESETS_UNREADABLE
    if _more(got):   # a next page, however short this one
        return None, RULESETS_UNREADABLE
    found = []
    for ruleset in listed:
        pair = (ruleset.get("target"), ruleset.get("enforcement")) if type(ruleset) is dict else ()
        # Each word held to `str`, so that no value's own equality runs in the guard.
        if not (pair and all(type(word) is str and word for word in pair)):
            return None, RULESETS_UNREADABLE
        found.append(pair)
    return tuple(found), None


def _commit(repo, sha) -> bool:
    """Whether `repo` may be asked about the commit `sha`, named by its full id."""
    return _askable(repo) and type(sha) is str and SHA.fullmatch(sha) is not None


def _body(transport, path: str):
    """The body of a 200's answer to `GET path`, or None."""
    try:
        got = transport.send(request("GET", path))
    except Unanswered:
        return None
    return got["body"] if got["status"] == 200 else None


def _listed(body, key: str):
    """The list under `key` of a counted answer, where its `total_count` is its exact length and below a page; else None."""
    if type(body) is not dict:
        return None
    listed, count = body.get(key), body.get("total_count")
    if type(listed) is not list or type(count) is not int:
        return None
    return None if count != len(listed) or count >= PAGE else listed


def _app(said) -> bool:
    return type(said) is int and said > 0


def _same(said, sha: str) -> bool:
    """Whether `said` names `sha`; held to `str` first, so that no value's own equality runs."""
    return type(said) is str and said == sha


def check_suites(transport, repo, sha) -> tuple:
    """`(suites, None)`, each App's check suite on commit `sha` as an `(app_id, runs)` pair; or `(None, code)`."""
    body = _body(transport, "/repos/%s/commits/%s/check-suites?per_page=%d" % (repo, sha, PAGE)) if _commit(repo, sha) \
        else None
    listed = _listed(body, "check_suites")
    if listed is None:
        return None, SUITES_UNREADABLE
    suites = []
    for suite in listed:
        if type(suite) is not dict or type(suite.get("app")) is not dict:
            return None, SUITES_UNREADABLE
        app_id, runs = suite["app"].get("id"), suite.get("latest_check_runs_count")
        if not (_app(app_id) and _same(suite.get("head_sha"), sha) and type(runs) is int and runs >= 0):
            return None, SUITES_UNREADABLE
        suites.append((app_id, runs))
    return tuple(suites), None


def status_count(transport, repo, sha) -> tuple:
    """`(count, None)`, the number of status contexts on commit `sha`; or `(None, code)`."""
    body = _body(transport, "/repos/%s/commits/%s/status?per_page=%d" % (repo, sha, PAGE)) if _commit(repo, sha) else None
    listed = _listed(body, "statuses")
    if listed is None or not _same(body.get("sha"), sha) or not all(type(status) is dict for status in listed):
        return None, STATUSES_UNREADABLE
    # GitHub calls a commit with no status pending; any other state says a context reported.
    if not listed and not _same(body.get("state"), "pending"):
        return None, STATUSES_UNREADABLE
    return len(listed), None


def deployers(transport, repo, sha) -> tuple:
    """`(apps, None)`, for each deployment of commit `sha` the App a person's token acted through, or None; else a code."""
    body = _body(transport, "/repos/%s/deployments?sha=%s&per_page=%d" % (repo, sha, PAGE)) if _commit(repo, sha) else None
    if not (type(body) is list and len(body) < PAGE):
        return None, DEPLOYMENTS_UNREADABLE
    apps = []
    for deployment in body:
        if type(deployment) is not dict or not _same(deployment.get("sha"), sha):
            return None, DEPLOYMENTS_UNREADABLE
        via = deployment.get("performed_via_github_app", False)
        if via is not None and not (type(via) is dict and _app(via.get("id"))):
            return None, DEPLOYMENTS_UNREADABLE
        apps.append(None if via is None else via["id"])
    return tuple(apps), None


def _home(repository):
    """A run's head repository's full name, None where GitHub gives none, or () where it cannot be read."""
    if repository is None:
        return None
    named = repository.get("full_name") if type(repository) is dict else ()
    return named if named is None or type(named) is str and named else ()


def workflow_runs(transport, repo, sha) -> tuple:
    """`(runs, None)`, each Actions run on commit `sha` as `(event, path, branch, home)`, read on each page while one
    count stands, `branch` its `head_branch` and `home` its head repository's, None where GitHub names none; or
    `(None, code)`."""
    if not _commit(repo, sha):
        return None, RUNS_UNREADABLE
    listed, count = [], None
    for page in range(1, RUNS_PAGES + 1):
        try:
            got = transport.send(request("GET", "/repos/%s/actions/runs?head_sha=%s&per_page=%d" % (repo, sha, PAGE)
                                         + ("&page=%d" % page if page > 1 else "")))
        except Unanswered:
            return None, RUNS_UNREADABLE
        body = got["body"] if got["status"] == 200 and type(got["body"]) is dict else {}
        rows, total = body.get("workflow_runs"), body.get("total_count")
        # Each page full but the last, and one count on every page, so a run made or gone between pages is unread.
        if not (type(rows) is list and type(total) is int and total < PAGE * RUNS_PAGES and (count is None or total == count)
                and len(rows) == min(PAGE, total - len(listed))):
            return None, RUNS_UNREADABLE
        listed, count = listed + rows, total
        if len(listed) == total:
            break
    if _more(got):   # a next page past the count, however short this one
        return None, RUNS_UNREADABLE
    runs, ids = [], set()
    for run in listed:
        pair = (run.get("event"), run.get("path")) if type(run) is dict else ()
        branch = run.get("head_branch") if type(run) is dict else None    # null where GitHub names none (issue 2256)
        home = _home(run.get("head_repository")) if type(run) is dict else None     # issue 2464
        # Each run once by its id: pages that shift between reads name one twice and miss another (issue 2257).
        if not (pair and all(type(word) is str and word for word in pair) and _same(run.get("head_sha"), sha)
                and (branch is None or type(branch) is str and branch) and home != ()
                and type(run.get("id")) is int and run["id"] > 0 and run["id"] not in ids):
            return None, RUNS_UNREADABLE
        ids.add(run["id"])
        runs.append(pair + (branch, home))
    return tuple(runs), None
