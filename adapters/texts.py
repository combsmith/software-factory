"""The texts a Run's Task holds beside its diff: the body of each issue a pull request serves (decision 0110), and
what a Lens said on each of its own review threads a caller asks for (issue 856).

A review judges a change by what its issue asks (the rubric's PR-1), and a Task of the diff alone cannot. The issues are
the ones `adapters/acceptance.py` reads for the contract, by one rule: the one its branch binds it to, and else those it
closes. Each is read as GitHub gives it now, `by` naming who opened it, which is all GitHub says: `harness/task.py` holds an
issue's text `outside` whoever that is. An issue with no body has no text. What cannot be read whole raises, so that no
Task is built short of one.

A Lens's later review can rule on a Finding only if it is shown what it said. `findings` reads the first comment of each
thread asked for, by the thread's id, and holds it: a review thread of this pull request, whose first comment replies to
none, was made by that Lens's own App, as `adapters/timeline.Accounts` holds the Lenses', and was never edited. GitHub's
author is who made a comment, not who wrote the words it holds now, which anyone with write access can change (the
design's 3.3): an edited one is nobody's words that can be told, and is refused, the Lens's own edit with it. GitHub says
each with an explicit null, and a field it does not give proves nothing. No trial has recorded a review comment's
`lastEditedAt`; P-58 records a description's. It is a text as any other: data a Task carries under its writer's trust,
never a fact, a decision or a code. Which threads to ask for is the caller's, from the facts: `harness/read.py` asks.

What it cannot tell: a thread whose first comment was deleted reads its next as its first (trials P-49 and P-53), so a
Lens's own reply would be read as what it first said. No Factory write replies on a thread. And it bounds how many
threads it reads, never their length: what a Task keeps of them is `harness/task.py`'s."""
from __future__ import annotations

import datetime
import re

from adapters import acceptance, issues as issues_, threads as threads_, timeline
from adapters.github import Unanswered, request

THREADS = 50      # the most threads one call reads the texts of: a longer list raises, and none of it is read
# A review thread's id as GitHub gives one, and as a text's id carries it.
THREAD_ID = re.compile(r"[A-Za-z0-9_-]{1,100}")
# A comment's id as GitHub gives one, a legacy one in padded Base64 among them; anything else in its place is none.
COMMENT_ID = re.compile(r"[A-Za-z0-9_+/=-]{1,200}")
# The time of an edit as GitHub gives one; anything else in its place is no form GitHub gives (issue 974).
EDITED = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")
THREAD = """query TextsThread($id: ID!) {
  node(id: $id) {
    __typename
    ... on PullRequestReviewThread {
      id
      pullRequest { number repository { nameWithOwner } }
      comments(first: 1) {
        nodes {
          body
          replyTo { id }
          lastEditedAt
          author { __typename login ... on User { databaseId } ... on Bot { databaseId } }
        }
      }
    }
  }
}"""


def _edit_time(value) -> bool:
    """Whether `value` is the time of an edit as GitHub gives one: its form, and a time of the calendar."""
    if not isinstance(value, str) or not EDITED.fullmatch(value):
        return False
    try:
        datetime.datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        return False
    return True


def _held(value) -> dict:
    return value if isinstance(value, dict) else {}


def issues(transport, pull: dict, accounts, opener=None, opened=None) -> list:
    """`[{id, by, body}]`, one for each issue `pull` serves that has a body, in the order of their numbers."""
    numbers, whole = acceptance.served(transport, pull, opener, opened)
    if not whole:
        raise Unanswered("the issues the pull request serves cannot be read whole")
    repo = pull["base"]["repo"]["full_name"]
    found = []
    for number in numbers:
        answer = transport.send(request("GET", "/repos/%s/issues/%d" % (repo, number)))
        issue = answer["body"]
        if answer["status"] != 200 or not isinstance(issue, dict) or issue.get("number") != number or "pull_request" in issue:
            raise Unanswered("an issue the pull request serves answered %d" % answer["status"])
        body = issue.get("body")
        if body is None or body == "":
            continue
        if not isinstance(body, str):
            raise Unanswered("an issue's body cannot be read")
        found.append({"id": "issue:%d" % number, "by": accounts.actor(issue.get("user")), "body": body})
    return found


def issue(transport, repo: str, number: int, accounts) -> tuple:
    """`(texts, content_id)` of an issue's Run's own issue: its body as the one text, by who opened it, none where it has
    no body, and the content id of that one answer's title and body (issue 838)."""
    found = issues_.own(transport, repo, number)
    if "title" not in found or "body" not in found:
        raise Unanswered("the issue's content cannot be read")
    title, body = found["title"], found["body"]
    if not isinstance(title, str) or not isinstance(body, (str, type(None))):
        raise Unanswered("the issue's content cannot be read")
    said = [{"id": "issue:%d" % number, "by": accounts.actor(found.get("user")), "body": body}] if body else []
    return said, issues_.content_id(title, body)


class NotOwn(Unanswered):
    """A thread was read, and what stands first on it is not its Lens's own unedited words: a comment edited, a reply
    where the first was deleted, or another account's. That is the item's own state, which a person changed, and no
    read that failed; a caller that must not let an item's state pass for the Factory's fault tells the two apart."""


def findings(transport, pull: dict, accounts, lens: str, threads: list) -> list:
    """`[{id, by, body}]`: what `lens` said on each of `threads`, the ids of the review threads asked for, in the order
    given; `id` is `thread:` and the thread's id. Each is the first comment of a review thread of `pull`, written by
    that Lens's own account and never edited; anything else, or a thread that cannot be read, raises, and so does a
    list that is none, names a thread twice or an id GitHub gives none like, or is longer than THREADS: nothing is asked
    of GitHub then."""
    if not isinstance(threads, list) or len(threads) > THREADS or len(set(map(repr, threads))) != len(threads) \
            or not all(isinstance(t, str) and THREAD_ID.fullmatch(t) for t in threads):
        raise Unanswered("the threads asked for cannot be read as a list of threads")
    if not isinstance(lens, str) or lens == "":
        raise Unanswered("no Lens is named whose words the threads would hold")
    repo, found = pull["base"]["repo"]["full_name"], []
    for ident in threads:
        answer = transport.send(request("POST", "/graphql", body={"query": THREAD, "variables": {"id": ident}}))
        if answer["status"] != 200 or not isinstance(answer["body"], dict) or answer["body"].get("errors"):
            raise Unanswered("a thread's read answered %d" % answer["status"])
        node = _held(_held(answer["body"].get("data")).get("node"))
        on = _held(node.get("pullRequest"))
        if node.get("__typename") != "PullRequestReviewThread" or node.get("id") != ident \
                or type(on.get("number")) is not int or on.get("number") != pull["number"] or _held(on.get("repository")).get("nameWithOwner") != repo:
            raise Unanswered("a thread asked for is not that review thread of this pull request")
        first = _held(node.get("comments")).get("nodes")
        said = first[0] if isinstance(first, list) and first and isinstance(first[0], dict) else {}
        # What GitHub does not say, or says in no form it gives, is a read that failed; what it says, a comment replied
        # to by its id or the time of an edit, and is not the Lens's own unedited first comment, is the thread's own state.
        # Both are read before either is told: a reply by an id GitHub gives does not hide an edit time it gives in no
        # form of its own (issue 974).
        reply, edited = said.get("replyTo", 0), said.get("lastEditedAt", 0)
        replied = isinstance(reply, dict) and isinstance(reply.get("id"), str) and COMMENT_ID.fullmatch(reply["id"]) is not None
        stamped = _edit_time(edited)
        if (reply is not None and not replied) or (edited is not None and not stamped):
            raise Unanswered("a thread's first comment says what it replies to, or when it was edited, in no form GitHub gives")
        # Whose words they are is told by the account alone, the Lens's own App: anyone else's are refused before their
        # write access is asked, a read that could fail and pass for one that failed (issue 974). A User's login GitHub
        # never gives is still a read that was wrong, as `timeline.Accounts` reads one, and is told before any state.
        login, account_id, kind = accounts.account(threads_._account(said.get("author")))
        if kind == "User":
            timeline._user(login)
        if replied:
            raise NotOwn("a thread's first comment replies to another")
        if stamped:
            raise NotOwn("a thread's first comment was edited")
        if (account_id, kind) not in accounts.lenses or accounts.lenses[(account_id, kind)] != lens:
            raise NotOwn("a thread's first comment is not the Lens's own")
        by, body = {"kind": "lens", "name": lens, "can_write": False}, said.get("body")
        if not isinstance(body, str) or body == "":
            raise Unanswered("a thread's first comment has no text")
        found.append({"id": "thread:%s" % ident, "by": by, "body": body})
    return found
