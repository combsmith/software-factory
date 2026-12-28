"""The facts of a Consumer repo that `controller/consumers.py` holds to its `consumer/1` entry (design section 3.12;
decisions 0092 and 0224), read with its caller's token. The first of them (issue 401): the rest are still to come.

`read(transport, entry)` gives each fact in `FACTS` as `consumers.missing` takes it, or None where it cannot be read.
Every file is read at the default branch's head. A file is absent only on GitHub's own 404 for it; a script is present
as one file. The code owners are the first file of `CODE_OWNERS` found, none where there is none. Limits: classic
branch protection is not read, nor a rule's bypass; a branch with two review rules is unread, as is a code owners file
with an escape, a `#` past a line's start, or a space other than a space or a tab."""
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
    facts["review_rule"], facts["required_checks"] = rules(transport, repo, branch)
    return facts
