"""The facts of a Consumer repo that `controller/consumers.py` holds to its `consumer/1` entry (design section 3.12;
decisions 0092 and 0224), read with its caller's token. The first of them (issue 401): the rest are still to come.

`read(transport, entry)` gives each fact in `FACTS` as `consumers.missing` takes it, or None where it cannot be read.
Every file is read at the default branch's head. A file is absent only on GitHub's own 404 for it; a script is present
as one file. The code owners are the first file of `CODE_OWNERS` found, none where there is none. Limits: classic
branch protection is not read, nor a rule's bypass; a branch with two review rules is unread, as is a code owners file
with an escape in it."""
from __future__ import annotations

import base64
import re

from adapters import issues, settings
from adapters.github import Unanswered, request

FACTS = ("default_branch", "scripts", "code_owners", "workflow_token", "review_rule", "required_checks")
# A path as `consumer/1` names a file: no empty, dot or dot-dot part.
FILE = re.compile(r"(?!.*(?:^|/)\.{1,2}(?:/|$))[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*")
# Where GitHub looks for the code owners, in its order: it uses the first it finds.
CODE_OWNERS = (".github/CODEOWNERS", "CODEOWNERS", "docs/CODEOWNERS")
ABSENT = "Not Found"
REVIEW = "pull_request"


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
    """Each line of a code owners file, `[pattern, [owner, ...]]`, its comment cut; None if a line escapes."""
    lines = []
    for line in text.splitlines():
        # An escaped space or `#` changes where a pattern ends, which is not read.
        if "\\" in line:
            return None
        words = line.split()
        cut = next((at for at, word in enumerate(words) if word.startswith("#")), len(words))
        if cut:
            lines.append([words[0], words[1:cut]])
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


def review_rule(transport, repo: str, branch: str):
    """The parameters of the one `pull_request` rule active on `branch`, `{}` for none; or None."""
    try:
        answer = transport.send(request("GET", "/repos/%s/rules/branches/%s?per_page=%d"
                                        % (repo, settings._escaped(branch), settings.PAGE)))
    except Unanswered:
        return None
    body = answer["body"]
    if answer["status"] != 200 or type(body) is not list or len(body) >= settings.PAGE or settings._more(answer) \
            or not all(type(rule) is dict for rule in body):
        return None
    found = [rule.get("parameters") for rule in body if type(rule.get("type")) is str and rule["type"] == REVIEW]
    if len(found) > 1 or not all(type(one) is dict and all(type(key) is str for key in one) for one in found):
        return None
    return dict(found[0]) if found else {}


def required_checks(transport, repo: str, branch: str):
    """The names of the status checks and code scanning tools the rules on `branch` require, in GitHub's order; or None."""
    rules, _ = settings.branch_rules(transport, repo, branch)
    if rules is None:
        return None
    return [context for _, checks, _, _ in rules for context, _ in checks] + [tool for *_, tools in rules for tool in tools]


def read(transport, entry: dict) -> dict:
    """Each fact of `FACTS` of the repo `entry` names, None where it cannot be read."""
    facts = dict.fromkeys(FACTS)
    repo = entry.get("repo")
    if not settings._askable(repo):
        return facts
    facts["workflow_token"] = settings.token_default(transport, repo)[0]
    head = issues.default_branch(transport, repo)
    if head is None:
        return facts
    branch, sha = head
    verify = entry.get("verify") if type(entry.get("verify")) is dict else {}
    facts["default_branch"] = branch
    facts["scripts"] = scripts(transport, repo, sha, (verify.get("setup"), verify.get("test")))
    facts["code_owners"] = code_owners(transport, repo, sha)
    if settings._named(branch):
        facts["review_rule"] = review_rule(transport, repo, branch)
        facts["required_checks"] = required_checks(transport, repo, branch)
    return facts
