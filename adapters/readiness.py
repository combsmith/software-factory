"""The facts of a Consumer repo that `controller/consumers.py` holds to its `consumer/1` entry (design section 3.12;
decisions 0092 and 0224), read with its caller's token (issue 401).

`read(transport, entry)` gives each fact in `FACTS` as `consumers.missing` takes it, or None where it cannot be read.
Every file is read at the default branch's head. A file is absent only on GitHub's own 404 for it; a script is present
as one file. The code owners are the first file of `CODE_OWNERS` found, none where there is none. Limits: classic
branch protection is not read, nor a rule's bypass; a branch with two review rules is unread, as is a code owners file
with an escape, a `#` past a line's start, or a space other than a space or a tab. An App on selected repos counts as
installed."""
from __future__ import annotations

import base64
import re
import urllib.parse

from adapters import issues, settings
from adapters.github import Unanswered, request

FACTS = ("default_branch", "scripts", "code_owners", "workflow_token", "review_rule", "required_checks",
         "secret_scanning", "push_protection", "fork_approval", "environments", "apps", "reviewers",
         "coderabbit_auto_approvals")
# A path as `consumer/1` names a file: no empty, dot or dot-dot part.
FILE = re.compile(r"(?!.*(?:^|/)\.{1,2}(?:/|$))[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*")
# Where GitHub looks for the code owners, in its order: it uses the first it finds.
CODE_OWNERS = (".github/CODEOWNERS", "CODEOWNERS", "docs/CODEOWNERS")
ABSENT = "Not Found"
REVIEW = "pull_request"
SWITCHES = ("enabled", "disabled")
SCANNING = ("secret_scanning", "secret_scanning_push_protection")
# The policies GitHub documents for a first-time contributor's fork run.
FORK_POLICIES = ("first_time_contributors_new_to_github", "first_time_contributors", "all_external_contributors")
# The App slug each Advisory reviewer `consumer/1` names is installed as.
REVIEWERS = {"coderabbit": "coderabbitai", "cubic": "cubic-dev-ai", "gemini-code-assist": "gemini-code-assist",
             "sonarqube-cloud": "sonarqubecloud"}
# CodeRabbit's two file names, and the keys down to its approvals switch.
RABBIT_FILES = (".coderabbit.yaml", ".coderabbit.yml")
RABBIT_PATH = ("reviews", "auto_approvals", "enabled")
# A key as CodeRabbit's schema writes one, and its switch's one form.
KEY = re.compile(r"([a-z][a-z0-9_]*):(?: (.*))?")
SWITCH = re.compile(r"(true|false)(?: +#.*)?")
PROPERTIES = re.compile(r"(?:[!&][^\s\"'\[\]{}]*(?:\s+|$))*")
CLOSED = re.compile(r"""(?:"(?:[^"\\]|\\.)*"|'(?:[^']|'')*'|\[[^][{}"']*\]|\{[^][{}"']*\})(?: +#.*)?""")


def _file(transport, repo: str, path: str, sha: str):
    """GitHub's object for the one file `path` at commit `sha`; False where GitHub says it is absent; else None."""
    try:
        answer = transport.send(request("GET", "/repos/%s/contents/%s?ref=%s" % (repo, path, sha)))
    except Unanswered:
        return None
    body = answer["body"]
    said = body.get("message") if type(body) is dict else None
    if answer["status"] == 404 and type(said) is str and said == ABSENT:
        return False
    found = (body.get("type"), body.get("path")) if type(body) is dict else (None,)
    # Each held to `str` before it is compared, so that no value's own equality runs.
    if answer["status"] != 200 or not all(type(word) is str for word in found) or found != ("file", path):
        return None
    return body


def _text(body: dict):
    """The text a file's object holds whole, or None."""
    content, size = body.get("content"), body.get("size")
    if body.get("encoding") != "base64" or type(content) is not str or type(size) is not int:
        return None
    try:
        data = base64.b64decode(content.replace("\n", ""), validate=True)
        return data.decode("utf-8") if len(data) == size else None
    except ValueError:      # bad base64 and bytes no UTF-8 are ValueErrors
        return None


def scripts(transport, repo: str, sha: str, paths) -> dict:
    """`{path: bool}`, whether each of `paths` is a file at commit `sha`; or None."""
    found = {}
    for path in paths:
        got = _file(transport, repo, path, sha) if type(path) is str and FILE.fullmatch(path) else None
        if got is None:
            return None
        found[path] = got is not False
    return found


def _owners(text: str):
    """Each line of a code owners file, `[pattern, [owner, ...]]`; None where a line holds what is not read."""
    lines = []
    for line in text.split("\n"):
        line = line[:-1] if line.endswith("\r") else line
        # GitHub breaks fields on spaces and tabs alone, so another space or a C0 control is not read, nor an escape.
        if "\\" in line or any(c not in " \t" and (c.isspace() or ord(c) < 0x20) for c in line):
            return None
        words = [word for word in re.split(r"[ \t]+", line.strip(" \t")) if word]
        if not words or words[0].startswith("#"):
            continue
        # Whether GitHub ends a line at a `#` past its start is not known, so such a line is not read.
        if "#" in line:
            return None
        lines.append([words[0], words[1:]])
    return lines


def code_owners(transport, repo: str, sha: str):
    """The lines of the code owners file GitHub uses at commit `sha`, none where it finds none; or None."""
    for path in CODE_OWNERS:
        got = _file(transport, repo, path, sha)
        if got is False:
            continue
        text = _text(got) if got is not None else None
        return _owners(text) if text is not None else None
    return []


def rules(transport, repo: str, branch: str) -> tuple:
    """`(review_rule, required_checks)` from one read of `branch`'s rules: its one `pull_request` rule's parameters,
    `{}` for none, and the status checks and scanning tools it requires, in order. Each is None where unread."""
    body, _ = settings.rules_listed(transport, repo, branch)
    listed, _ = settings.rules_of(body) if body is not None else (None, None)
    if listed is None:
        return None, None
    found = [rule.get("parameters") for rule in body if rule["type"] == REVIEW]
    review = None if len(found) > 1 or not all(type(one) is dict and all(type(key) is str for key in one)
                                                for one in found) else dict(found[0]) if found else {}
    return review, [context for _, checks, _, _ in listed for context, _ in checks] \
        + [tool for *_, tools in listed for tool in tools]


def scanning(transport, repo: str) -> tuple:
    """`(secret_scanning, push_protection)`, each `enabled` or `disabled` as the repo's own read shows it, else None."""
    try:
        answer = transport.send(request("GET", "/repos/%s" % repo))
    except Unanswered:
        return None, None
    shown = answer["body"].get("security_and_analysis") if type(answer["body"]) is dict else None
    if answer["status"] != 200 or type(shown) is not dict:
        return None, None
    found = [shown.get(key) for key in SCANNING]
    found = [one.get("status") if type(one) is dict else None for one in found]
    # Held to `str` before it is compared, so that no value's own equality runs.
    return tuple(word if type(word) is str and word in SWITCHES else None for word in found)


def _listed(answer: dict, key: str):
    """The list a 200's object answer holds at `key`, where it is every one its count names on one short page; else None."""
    body = answer["body"]
    if answer["status"] != 200 or type(body) is not dict:
        return None
    listed, count = body.get(key), body.get("total_count")
    if type(listed) is not list or type(count) is not int or count != len(listed) or len(listed) >= settings.PAGE \
            or settings._more(answer):
        return None
    return listed


def _branches(transport, repo: str, name: str):
    """`[[name, type]]`, each branch or tag environment `name`'s own policies name, in GitHub's order; or None."""
    path = "/repos/%s/environments/%s/deployment-branch-policies?per_page=%d"
    try:
        # Quoted whole, so that a `/` in the name cannot change the path.
        listed = _listed(transport.send(request("GET", path % (repo, urllib.parse.quote(name, safe=""), settings.PAGE))),
                         "branch_policies")
    except (Unanswered, UnicodeError):     # a name no path can carry is unread
        return None
    if listed is None:
        return None
    found = [[one.get("name"), one.get("type")] if type(one) is dict else [None] for one in listed]
    return found if all(type(word) is str for one in found for word in one) else None


def environments(transport, repo: str):
    """`{name: {"policy", "branches", "can_admins_bypass"}}`, each environment as GitHub gives it; or None. Its own
    branches are read only where its policy names a list of its own."""
    try:
        listed = _listed(transport.send(request("GET", "/repos/%s/environments?per_page=%d" % (repo, settings.PAGE))),
                         "environments")
    except Unanswered:
        return None
    if listed is None:
        return None
    found = {}
    for one in listed:
        one = one if type(one) is dict else {}
        # An absent policy is unread, never any branch.
        name, policy, bypass = one.get("name"), one.get("deployment_branch_policy", 0), one.get("can_admins_bypass")
        if type(name) is not str or name in ("", ".", "..") or name in found or type(bypass) is not bool \
                or not (policy is None or type(policy) is dict):
            return None
        own = type(policy) is dict and policy.get("custom_branch_policies") is True
        branches = _branches(transport, repo, name) if own else []
        if branches is None:
            return None
        found[name] = {"policy": dict(policy) if policy is not None else None, "branches": branches,
                       "can_admins_bypass": bypass}
    return found


def _reviewers(listed: list, names):
    """`{name: bool}`, whether each reviewer of `names` is installed on all the organisation's repos and not suspended;
    or None where one is not known."""
    found = {}
    for name in names if type(names) is list else [None]:
        slug = REVIEWERS.get(name) if type(name) is str else None
        ones = [one for one in listed if one["app_slug"] == slug]
        if slug is None or len(ones) > 1:
            return None
        one = ones[0] if ones else {"suspended_at": ""}
        suspended, selection = one.get("suspended_at", 0), one.get("repository_selection")
        # Held to `str` before it is compared, so that no value's own equality runs.
        if type(suspended) is not str and (suspended is not None or type(selection) is not str or selection != "all"):
            return None
        found[name] = suspended is None
    return found


def apps(transport, repo: str, names) -> tuple:
    """`(apps, reviewers)` from one read of the Apps installed on the organisation that owns `repo`: each App's
    `{"slug", "permissions"}`, and whether each reviewer of `names` is configured. Each is None where unread."""
    try:
        listed = _listed(transport.send(request("GET", "/orgs/%s/installations?per_page=%d"
                                                % (repo.split("/")[0], settings.PAGE))), "installations")
    except Unanswered:
        return None, None
    if type(listed) is not list:
        return None, None
    # An App installed on selected repositories counts as on this one: it may be named missing, never left unseen.
    found = [{"slug": one.get("app_slug"), "permissions": one.get("permissions")} if type(one) is dict else {}
             for one in listed]
    if not all(type(app.get("slug")) is str and type(app.get("permissions")) is dict
               and all(type(key) is str and type(level) is str for key, level in app["permissions"].items())
               for app in found):
        return None, None
    return [dict(app, permissions=dict(app["permissions"])) for app in found], _reviewers(listed, names)


def _auto_approvals(text: str):
    """Whether `reviews.auto_approvals.enabled` in CodeRabbit's file `text` is true, as where not given; None where a
    line is not read. A line under a key off the path is passed over; any other is a plain key."""
    text = text.replace("\r\n", "\n")
    # A merge key, or a character not printable such as a BOM or a break YAML may read, is unread.
    if "<<" in text or any(c not in " \t\n" and not c.isprintable() for c in text):
        return None
    # Each path key's indent, and each depth's indent and keys.
    keys, levels, seen, value = [], [0], [set()], True
    for line in text.splitlines():
        body = line.lstrip(" \t")
        if "\t" in line[:len(line) - len(body)]:
            return None
        if not body or body.startswith("#"):
            continue
        indent = len(line) - len(body)
        while keys and indent <= keys[-1]:
            keys, levels, seen = keys[:-1], levels[:-1], seen[:-1]
        depth = len(keys)
        if depth == len(RABBIT_PATH):       # a line under the switch goes on its value
            return None
        levels[depth] = indent if levels[depth] is None else levels[depth]
        if indent > levels[depth]:
            continue
        found = KEY.fullmatch(body)
        if indent < levels[depth] or found is None or found.group(1) in seen[depth]:
            return None
        key, rest = found.group(1), (found.group(2) or "").strip(" ")
        seen[depth].add(key)
        if key != RABBIT_PATH[depth]:
            # A quote or flow off the path, after any tag or anchor, closes on its line, so no later line is inside it.
            rest = rest[PROPERTIES.match(rest).end():]
            if rest and rest[0] in "\"'[{!&" and not CLOSED.fullmatch(rest):
                return None
            continue
        switch = SWITCH.fullmatch(rest) if depth == len(RABBIT_PATH) - 1 else None
        # A key above the switch holds a mapping alone.
        if switch is None and (depth == len(RABBIT_PATH) - 1 or rest and not rest.startswith("#")):
            return None
        value = switch.group(1) == "true" if switch else value
        keys, levels, seen = keys + [indent], levels + [None], seen + [set()]
    return value


def coderabbit(transport, repo: str, sha: str):
    """Whether CodeRabbit approves by itself by its file at commit `sha`, true with none; or None, so too where
    `.coderabbit.yml` is found, as which it takes is not known."""
    found = [_file(transport, repo, path, sha) for path in RABBIT_FILES]
    if found[0] is None or found[1] is not False:
        return None
    text = _text(found[0]) if found[0] is not False else ""
    return _auto_approvals(text) if text is not None else None


def read(transport, entry: dict) -> dict:
    """Each fact of `FACTS` of the repo `entry` names, None where it cannot be read."""
    facts = dict.fromkeys(FACTS)
    repo = entry.get("repo")
    if not settings._askable(repo):
        return facts
    facts["workflow_token"] = settings.token_default(transport, repo)[0]
    facts["secret_scanning"], facts["push_protection"] = scanning(transport, repo)
    facts["fork_approval"] = settings._field(transport, "/repos/%s/actions/permissions/fork-pr-contributor-approval" % repo,
                                             "approval_policy", FORK_POLICIES)
    facts["environments"] = environments(transport, repo)
    facts["apps"], facts["reviewers"] = apps(transport, repo, entry.get("reviewers"))
    head = issues.default_branch(transport, repo)
    if head is None:
        return facts
    branch, sha = head
    verify = entry.get("verify") if type(entry.get("verify")) is dict else {}
    facts["default_branch"] = branch
    facts["scripts"] = scripts(transport, repo, sha, (verify.get("setup"), verify.get("test")))
    facts["code_owners"] = code_owners(transport, repo, sha)
    facts["coderabbit_auto_approvals"] = coderabbit(transport, repo, sha)
    facts["review_rule"], facts["required_checks"] = rules(transport, repo, branch)
    return facts
