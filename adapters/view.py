"""A dated file of the view, created once (decision 1687; issue 1686): `PUT /repos/{repo}/contents/{path}` on a branch,
through the one transport, with the token its caller holds, naming no blob, so GitHub refuses a path that holds a file
and nothing here updates or reads one. The port sends the text it is given; that it is `days.file`'s is held where the
two are joined (issue 1686). It hands back a state and a code, never a text of GitHub's. `already_there` is
the one refusal trial P-87 recorded where a file was, and P-101 where an empty one was, told by its message, compared
to a constant and not kept; it says the path is taken, not what holds it. That message was seen under the Maintainer's
login, on a branch with no rule: under the view App's token, any other answer is `failed`, and the date is tried again."""
from __future__ import annotations

import base64
import datetime
import re

from adapters.github import RedirectRefused, Unanswered, request

REPO = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?/[A-Za-z0-9_][A-Za-z0-9_.-]{0,99}")
BRANCH = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}(?:/[A-Za-z0-9][A-Za-z0-9._-]{0,99}){0,3}")
# The two dated folders of design section 8.7, and no other path of the repo: no workflow, no file of its owners.
PATH = re.compile(r"view/(?:outcomes|later)/20[0-9]{2}-[0-9]{2}-[0-9]{2}\.jsonl")
LARGEST = 1024 * 1024       # bytes a file may hold, before they are sent as base64
# What GitHub answers, 422, to a create that names no blob where a file is (trials P-87 and P-101).
ALREADY = 'Invalid request.\n\n"sha" wasn\'t supplied.'
CREATED, ALREADY_THERE, FAILED = "created", "already_there", "failed"
REFUSED = {401: "token_refused", 403: "token_refused", 404: "token_refused", 409: "conflict", 429: "github_unavailable"}


def _limited(answer: dict) -> bool:
    """Whether a 403 is a rate limit's, no request left or a time to wait, as `adapters/push.py` tells one (decision
    1138)."""
    headers = answer.get("headers")
    headers = {str(name).lower(): value for name, value in headers.items()} if type(headers) is dict else {}
    return str(headers.get("x-ratelimit-remaining")) == "0" or "retry-after" in headers


def create(transport, repo: str, branch: str, path: str, content: str) -> tuple:
    """`(CREATED, None)` for a file made at `path` on `branch`, `(ALREADY_THERE, None)` where one was, or `(FAILED, code)`.
    Nothing is sent for a repo, branch or path not in its form, or content not text within LARGEST."""
    if transport is None or not all(type(part) is str for part in (repo, branch, path, content)) \
            or not REPO.fullmatch(repo) or not BRANCH.fullmatch(branch) or not PATH.fullmatch(path) \
            or len(content) > LARGEST:
        return FAILED, "not_sent"
    try:
        datetime.date(*[int(part) for part in path.split("/")[2][:10].split("-")])     # a day a calendar holds
        held = content.encode("utf-8")
    except ValueError:
        return FAILED, "not_sent"
    if len(held) > LARGEST:
        return FAILED, "not_sent"
    made = {"message": "view: " + path, "content": base64.b64encode(held).decode("ascii"), "branch": branch}
    try:
        answer = transport.send(request("PUT", "/repos/%s/contents/%s" % (repo, path), body=made))
    except RedirectRefused:
        return FAILED, "unexpected"
    except Unanswered:
        return FAILED, "github_unavailable"
    if type(answer) is not dict:
        return FAILED, "unexpected"
    status, body = answer.get("status"), answer.get("body")
    if type(status) is not int:
        return FAILED, "unexpected"
    if status == 201:
        held = body.get("content") if isinstance(body, dict) else None
        if isinstance(held, dict) and held.get("path") == path:
            return CREATED, None
        return FAILED, "unexpected"
    if status == 422 and isinstance(body, dict) and body.get("message") == ALREADY:
        return ALREADY_THERE, None
    if 500 <= status <= 599 or (status == 403 and _limited(answer)):
        return FAILED, "github_unavailable"
    return FAILED, REFUSED.get(status, "unexpected")
