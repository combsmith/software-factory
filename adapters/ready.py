"""The mark ready's write (decision 2646): the author Role's App marks its own draft ready at the decided head, through
its own token, narrowed to that draft by `Readying`.

Two requests are sent: the draft read and the mutation `markPullRequestReadyForReview`, once, read back. A failure's
fault is read from the answer's status, shape and errors' codes, compared whole; the ready step reads the draft again.

Limits: not held yet. No trial has recorded the mutation by an App's installation token: its answer on a draft or a
ready pull request, its refusal without `pull_requests: write`, and its event's actor. Until one has (the Maintainer's),
the shapes are those GitHub's schema publishes, and no step runs it. The mutation takes no expected head: one sent
as the head moves marks the new head ready, recorded `head_moved`. A 403 of a secondary rate limit reads as a refused
token, as in `adapters/queue.py`.
"""
from __future__ import annotations

import re

from adapters.github import LIMITED, Unanswered, request
from adapters.queue import NODE, REFUSED, SHA
from kernel import terms

READY = ("mutation($id: ID!) { markPullRequestReadyForReview(input: {pullRequestId: $id}) { pullRequest { id isDraft "
         "headRefOid } } }")
BRANCH = re.compile(terms.WORK_BRANCH)


class Readying:
    """The author Role's transport, narrowed to one draft: read it, and mark it ready by the node id its own read
    answered with, so no other pull request of the repo is written. Anything else is refused before it leaves."""

    def __init__(self, transport, item: dict):
        self._transport, self._item = transport, dict(item)
        self._pull = "/repos/%s/pulls/%d" % (item["repo"], item["number"])
        self._node = None

    def send(self, req: dict) -> dict:
        method, path, body = req.get("method"), req.get("path"), req.get("body")
        if method == "GET" and path == self._pull and body is None:
            answer = self._transport.send(req)
            read = _body(answer) or {}
            if read.get("number") == self._item["number"] and isinstance(read.get("node_id"), str) \
                    and NODE.fullmatch(read["node_id"]) is not None:
                self._node = read["node_id"]
            return answer
        if method == "POST" and path == "/graphql" and isinstance(body, dict) and body == {
                "query": READY, "variables": {"id": self._node}} and self._node is not None:
            return self._transport.send(req)
        raise Unanswered("a request the author Role's token may not send to mark a draft ready")


def _body(answer):
    body = answer.get("body") if isinstance(answer, dict) and answer.get("status") == 200 else None
    return body if isinstance(body, dict) else None


def _ended(answer, state: str):
    """The fault of an answer that is no answer at all, or None: no answer, a rate limit or GitHub unavailable, and a token
    refused."""
    status = answer.get("status") if isinstance(answer, dict) else None
    if status in REFUSED:
        return {"state": "refused", "key": None, "fault": "environment", "reason": "token_refused"}
    if status is None or status == 429 or status >= 500:
        return {"state": state, "key": None, "fault": "environment", "reason": "github_unavailable"}
    return None


def pull(transport, item: dict) -> dict:
    """`{node, head, ref, open, draft, fault, reason}` of the draft read again: its node id, its head's whole sha and
    branch, from this repo alone, whether it is open and a draft. One that cannot be read is the environment's."""
    try:
        answer = transport.send(request("GET", "/repos/%s/pulls/%d" % (item["repo"], item["number"])))
    except Unanswered:
        answer = None
    none = {"node": None, "head": None, "ref": None, "open": None, "draft": None}
    ended = _ended(answer, "refused")
    if ended is not None:
        return dict(none, fault=ended["fault"], reason=ended["reason"])
    body = _body(answer) or {}
    head = body.get("head") if isinstance(body.get("head"), dict) else {}
    home = head.get("repo") if isinstance(head.get("repo"), dict) else {}
    if body.get("number") != item["number"] or not isinstance(body.get("node_id"), str) \
            or NODE.fullmatch(body["node_id"]) is None or not isinstance(head.get("sha"), str) \
            or SHA.fullmatch(head["sha"]) is None or not isinstance(head.get("ref"), str) \
            or BRANCH.fullmatch(head["ref"]) is None or home.get("full_name") != item["repo"] \
            or body.get("state") not in ("open", "closed") or type(body.get("merged")) is not bool \
            or type(body.get("draft")) is not bool:
        return dict(none, fault="environment", reason="pull_unreadable")
    return {"node": body["node_id"], "head": head["sha"], "ref": head["ref"],
            "open": body["state"] == "open" and not body["merged"], "draft": body["draft"], "fault": None, "reason": None}


def mark(transport, node: str, head: str) -> dict:
    """The mark ready of `node`, sent once: `applied`, keyed by its node id, only where read back no draft at `head`;
    at another head, superseded. Errors are the item's, but a rate limit's or a refused token's codes."""
    try:
        answer = transport.send(request("POST", "/graphql", body={"query": READY, "variables": {"id": node}}))
    except Unanswered:
        answer = None
    ended = _ended(answer, "failed")
    if ended is not None:
        return ended
    body = _body(answer)
    if body is None:
        return {"state": "failed", "key": None, "fault": "environment", "reason": "not_read_back"}
    errors = body.get("errors")
    codes = {e.get("type") for e in errors if isinstance(e, dict)} if isinstance(errors, list) else set()
    if LIMITED in codes:
        return {"state": "failed", "key": None, "fault": "environment", "reason": "github_unavailable"}
    if "FORBIDDEN" in codes:
        return {"state": "refused", "key": None, "fault": "environment", "reason": "token_refused"}
    if errors:
        return {"state": "failed", "key": None, "fault": "item", "reason": "ready_refused"}
    data = body.get("data") if isinstance(body.get("data"), dict) else {}
    back = data.get("markPullRequestReadyForReview")
    back = back.get("pullRequest") if isinstance(back, dict) else None
    if isinstance(back, dict) and back.get("id") == node and back.get("isDraft") is False \
            and isinstance(back.get("headRefOid"), str) and SHA.fullmatch(back["headRefOid"]) is not None:
        if back["headRefOid"] == head:
            return {"state": "applied", "key": node, "fault": None, "reason": None}
        return {"state": "failed", "key": None, "fault": "superseded", "reason": "head_moved"}
    return {"state": "failed", "key": None, "fault": "environment", "reason": "not_read_back"}
