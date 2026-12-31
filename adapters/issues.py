"""The issues port: one issue's facts, `issue-facts/1`, for `kernel/issue.py`'s `decide` (design sections 3.3 and 4.1).

The issue and its timeline are read by REST, the timeline by `adapters/timeline.py` as a pull request's is: whole only
when its last page names no next one, and an act an App made with a person's token, the opening among them, the App's
(decision 0218). One GraphQL read gives what REST does not, `lastEditedAt` and each change of the type: a key left out
refuses it, never reads as null. Both reads must name one `updatedAt`, and the changes of type, read whole, must
end on REST's type where any is read: GitHub times a change seconds after the update it makes (trials/P-72.json), so
a read between is refused as moved.

`content_id` hashes the title and the body, as the pull request's hashes its diff; neither text is kept.

The pull requests that close the issue are read by `adapters/linked.py`, after the rest and before the time is taken:
`linked` as it lists them, each with its keyword spans from the pass records before this pass, and `complete.linked`
true only where it reads the list and the spans whole, or as that port says where the records break their chain
(decision 0186). The issue is read once more after them, and refused if it moved, and `read_at` is taken after that: no
earlier than the closing references are read. `branch_head`, the head of the branch the next opening Run would push to,
is read by `adapters/branches.py` after them: a commit, or null where that branch does not stand, and `complete.branch`
true only where one of the two was read; false, with a null head, where it was not, the count of pull requests the
Factory opened for the issue among it (decision 0242, issue 1059). Where a commit stands there, `branch_pushed` tells
whether an earlier opening Run of the issue recorded pushing it to that branch, by `adapters/applied.py`'s `landed`
(decision 1208), read only then: true or false, a record past its retention, or none from a Run that did not succeed, false; where those records
cannot be read whole, the branch is not told, and the head is null. Where no branch stands, it is null. `base_head`, the default branch's head, is read once for each repo in a pass
by `default_head`, and left out where it could not be read (decisions 0226 and 0242). `complete.runs` is true: the pass
puts the records port's answer in its place (`controller/pass_.py`'s `asked`), and false here would leave every issue
unreadable.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import re
import urllib.parse

from adapters import applied, branches, effects, facts, linked, timeline
from adapters.github import Unanswered, raw, request
from kernel import gate, terms
from tools.jsonschema_lite import validate

SHA = re.compile(r"[0-9a-f]{40}")
TIME = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")
PAGE = 100            # changes of type read at most; more is not the whole timeline
STATES = ("open", "closed")
# Where each change of type names the type before and after: none, where it names neither.
TYPED = {"IssueTypeAddedEvent": (None, "issueType"), "IssueTypeChangedEvent": ("prevIssueType", "issueType"),
         "IssueTypeRemovedEvent": ("issueType", None)}
QUERY = """query IssueEdits($owner: String!, $name: String!, $number: Int!) {
  repository(owner: $owner, name: $name) {
    nameWithOwner
    issue(number: $number) {
      number updatedAt lastEditedAt
      timelineItems(itemTypes: [ISSUE_TYPE_ADDED_EVENT, ISSUE_TYPE_CHANGED_EVENT, ISSUE_TYPE_REMOVED_EVENT], first: %d) {
        pageInfo { hasNextPage }
        nodes {
          __typename
          ... on IssueTypeAddedEvent { createdAt issueType { name } }
          ... on IssueTypeChangedEvent { createdAt prevIssueType { name } issueType { name } }
          ... on IssueTypeRemovedEvent { createdAt issueType { name } }
        }
      }
    }
  }
}""" % PAGE

SCHEMA = json.loads((pathlib.Path(__file__).resolve().parent.parent / "schemas" / "issue-facts.schema.json").read_text())


def own(transport, repo: str, number: int) -> dict:
    """The issue as REST gives it, read once; refused where it is not issue `number`, or is a pull request."""
    answer = transport.send(request("GET", "/repos/%s/issues/%d" % (repo, number)))
    body = answer["body"]
    if answer["status"] != 200 or not isinstance(body, dict) or body.get("number") != number or "pull_request" in body:
        raise Unanswered("issue %d of %s could not be read" % (number, repo))
    return body


def content_id(title: str, body) -> str:
    """The content id of an issue's title and body, a body of None as empty: the one hash its facts and its text are
    held to."""
    return "sha256:" + hashlib.sha256(raw(json.dumps([title, body or ""], ensure_ascii=False))).hexdigest()


class Tracking(Exception):
    """The issue is the Controller's own tracking issue, which is no Work item: it is read no further (issue 931)."""


def tracking(issue: dict, controller) -> bool:
    """Whether REST's issue is the Controller's tracking issue: opened by its App, `controller`, by the account's id and
    type, and with a body the write step wrote, by the write step's own test (`adapters/effects.causes_of`). An issue
    the App opened with any other body is no tracking issue, and is served. An opener that cannot be read refuses the
    issue, as does a body left out of the App's issue, so that one is never served for want of them. With no App named, `controller` None, the write step writes no
    tracking issue, and none is one (decision 0233)."""
    if controller is None:
        return False
    _, ident, kind = timeline.Accounts.account(issue.get("user"))
    return (ident, kind) == tuple(controller) and effects.causes_of(_field(issue, "body")) is not None


def _snapshot(issue) -> tuple:
    """An issue's time, state and an open one's label names, each read or refused."""
    state = _field(issue, "state")
    if state not in STATES:
        raise Unanswered("the issue's state cannot be read")
    at = timeline._time(_field(issue, "updated_at"))
    if type(at) is not str or not TIME.fullmatch(at):
        raise Unanswered("the issue's time cannot be read")
    return at, state, _names(_field(issue, "labels"), "name") if state == "open" else ()


def _field(node, key: str):
    """`node[key]`, which must be there: a key left out is never read as null (decision 0218)."""
    if not isinstance(node, dict) or key not in node:
        raise Unanswered("the answer leaves out %s" % key)
    return node[key]


def _type(found):
    """A type's name, or None for none; refused where it is neither."""
    if found is None:
        return None
    name = found.get("name") if isinstance(found, dict) else None
    if not isinstance(name, str) or not name:
        raise Unanswered("an issue type that names no type")
    return name


def edits(transport, repo: str, number: int) -> dict:
    """What REST does not give, from one GraphQL read: `updated_at`, `last_edited_at`, each change of type as
    `issue-facts/1` holds it, and whether the changes were read whole."""
    owner, name = repo.split("/")
    answer = transport.send(request("POST", "/graphql", body={
        "query": QUERY, "variables": {"owner": owner, "name": name, "number": number}}))
    body = answer["body"] if answer["status"] == 200 and isinstance(answer["body"], dict) else None
    if body is None or "errors" in body:
        raise Unanswered("the edits of issue %d of %s could not be read" % (number, repo))
    found = _field(_field(body, "data"), "repository")
    issue = _field(found, "issue")
    if _field(found, "nameWithOwner") != repo or _field(issue, "number") != number:
        raise Unanswered("the edits read are of another issue")
    listed = _field(issue, "timelineItems")
    more, nodes = _field(_field(listed, "pageInfo"), "hasNextPage"), _field(listed, "nodes")
    if not isinstance(more, bool) or not isinstance(nodes, list):
        raise Unanswered("the changes of the issue's type cannot be read")
    changes = []
    for node in nodes:
        kind = _field(node, "__typename")
        was, now = TYPED.get(kind, (0, 0)) if isinstance(kind, str) else (0, 0)
        if was == 0:
            raise Unanswered("a change of type of a kind not asked")
        changes.append({"from": _type(_field(node, was)) if was else None, "to": _type(_field(node, now)) if now else None,
                        "at": timeline._time(_field(node, "createdAt"))})
    last = _field(issue, "lastEditedAt")
    return {"updated_at": timeline._time(_field(issue, "updatedAt")),
            "last_edited_at": None if last is None else timeline._time(last), "type_events": changes, "whole": not more}


def typed(issue: dict, edited: dict):
    """REST's type of the issue, held to its changes as `edits` read them. GitHub times a change of type two or three
    seconds after the update it makes, on either timeline, so a read between gives the type changed and no change for
    it under one `updatedAt` (trials/P-72.json): it is refused as moved where the changes, read whole, end on another
    type. With none read, REST's type stands: an issue with no change logged is read, never deferred for good. Changes
    read short end on none known, and leave the timeline not whole."""
    kind, changes = _type(_field(issue, "type")), edited["type_events"]
    if not edited["whole"]:
        return kind
    if changes and changes[-1]["to"] != kind:
        raise facts.Moved("the issue's type is not its last change's; it is read again at the next pass")
    return kind


def content_changed_at(created: str, last_edited, events: list) -> str:
    """When the title or the body last changed: the newer of `lastEditedAt`, which moves for the body alone, and the
    timeline's last rename, or the creation while neither has moved (trials/P-34.json). No list of the body's edits is
    read: its first edit leaves one dated at the creation beside it."""
    times = [timeline._time(created)]
    if last_edited is not None:
        times.append(last_edited)
    times += [timeline._time(ev.get("created_at")) for ev in events if ev.get("event") == "renamed"]
    return max(times)


def life(created: str, events: list, accounts: timeline.Accounts) -> dict:
    """`life_started_at`, `reopened_last_by`, `reopened_last_at` and `closed_first_at`, from the closes and reopenings
    in the timeline's order. A reopening by a person with write access began a new life, whose first close is none
    yet; anyone else's, an App's with a person's token among them, leaves it as it was."""
    began, by, last, closed = timeline._time(created), "never", None, None
    for ev in events:
        ev = timeline._object(ev, "the timeline")
        if ev.get("event") == "reopened":
            last = timeline._time(ev.get("created_at"))
            if gate.is_person(accounts.acted(ev)):
                began, by, closed = last, "writer", None
            else:
                by = "other"
        elif ev.get("event") == "closed" and closed is None:
            closed = timeline._time(ev.get("created_at"))
    return {"life_started_at": began, "reopened_last_by": by, "reopened_last_at": last, "closed_first_at": closed}


def _names(listed, key: str) -> list:
    """Each name of a list REST gives on the issue; refused where one cannot be read."""
    names = [node.get(key) if isinstance(node, dict) else None for node in listed] if isinstance(listed, list) else [None]
    if not all(isinstance(name, str) and name for name in names):
        raise Unanswered("a name on the issue cannot be read")
    return names


def comments(events: list, accounts: timeline.Accounts) -> tuple:
    """`(role_comments, last_writer_comment_at)`: each Factory App's latest comment, a Role's App held only under
    `roles` among them (issue 901), by its name, the one configured for its id where the configuration holds it
    (`timeline.Accounts.named`), and a person with write access's last comment, or None. A comment an App made with a
    person's token is no person's."""
    latest, said = {}, None
    for ev in events:
        if ev.get("event") != "commented":
            continue
        who = accounts.acted(ev)
        login, ident, kind = accounts.account(ev.get("actor"))
        at = timeline._time(ev.get("created_at"))
        if (ident, kind) in accounts.factory or (ident, kind) in accounts.roles:
            login = accounts.named(login, ident, kind)
            latest[login] = max(at, latest.get(login, at))
        elif gate.is_person(who):
            said = at if said is None or at > said else said
    return [{"by": login, "at": latest[login]} for login in sorted(latest)], said


def _body(answer) -> dict:
    return answer["body"] if isinstance(answer["body"], dict) and answer["status"] == 200 else {}


def default_head(transport, repo: str):
    """The head of `repo`'s default branch that `default_branch` reads, or None where it cannot be read. Read
    once for each repo in a pass, and handed to each issue's read as its `base_head`."""
    named = default_branch(transport, repo)
    return None if named is None else named[1]


def default_branch(transport, repo: str):
    """`(name, head)` of `repo`'s default branch, or None where it cannot be read: the repo's own read names the
    branch, and the branch's ref, never a name a tag could share, gives its head (decision 0226)."""
    try:
        branch = _body(transport.send(request("GET", "/repos/%s" % repo))).get("default_branch")
        if not (isinstance(branch, str) and branch):
            return None
        ref = _body(transport.send(request("GET", "/repos/%s/git/ref/heads/%s" % (repo, urllib.parse.quote(branch, safe="/")))))
    except (Unanswered, UnicodeError):     # a name no path can carry, a lone surrogate among them, is none too
        return None
    head = ref.get("object") if isinstance(ref.get("object"), dict) else {}
    sha = head.get("sha")
    if ref.get("ref") != "refs/heads/" + branch or head.get("type") != "commit" \
            or not (isinstance(sha, str) and SHA.fullmatch(sha)):
        return None
    return branch, sha


def read(transport, repo: str, number: int, accounts: timeline.Accounts, clock=facts._utc, *, identities: dict,
         earlier, controller=None, kernel=None, base_head=None, opener=None, runs=None, role=None) -> tuple:
    """`told`'s `(facts, title)`, as the pass reads an issue."""
    return told(transport, repo, number, accounts, clock, identities=identities, earlier=earlier,
                controller=controller, kernel=kernel, base_head=base_head, opener=opener, runs=runs, role=role)[:2]


def told(transport, repo: str, number: int, accounts: timeline.Accounts, clock=facts._utc, *, identities: dict,
         earlier, controller=None, kernel=None, base_head=None, opener=None, runs=None, role=None,
         contracts=None) -> tuple:
    """`(facts, title, branch)`: `issue-facts/1` for one issue of `repo`, held to its schema, its title beside the facts,
    never in them, for the view alone. `accounts` tells who acted, the Factory's Apps among them, `identities` the class's
    accounts of a pull request that closes it (`adapters/pull.own`), `earlier` the pass records before this pass, oldest
    first, or None where they could not be read, and `clock` gives the time after the last read. `controller` is the
    Controller's App's account, `(id, type)`: the issue it opened as its tracking issue is refused, `Tracking`, at its
    first read, before any other is sent (decision 0233). `kernel`, the Kernel's configuration, says whether the
    Factory's linked draft's checks are read (`adapters/draft_checks.py`). `base_head` is the pass's `default_head`:
    None leaves the fact out, unread, and the opening Run of a branch that does not exist defers (decision 0226).
    `opener` is the account of the App that opens the Factory's pull requests, `adapters/facts.py`'s `opener_of`, which
    names the work branch; with none, the branch is not told (`adapters/branches.py`). `runs` is the records port's list
    and `role` the Role that opens pull requests, whose opening Runs' records tell whether a head that stands is one
    the Factory pushed (`adapters/applied.landed`)."""
    issue = own(transport, repo, number)
    if tracking(issue, controller):
        raise Tracking("issue %d of %s is the Controller's tracking issue" % (number, repo))
    events, whole, cut = timeline.bounded(transport, {"number": number, "base": {"repo": {"full_name": repo}}})
    edited = edits(transport, repo, number)
    if edited["updated_at"] != _field(issue, "updated_at"):
        raise facts.Moved("the issue changed while it was read; it is read again at the next pass")
    kind = typed(issue, edited)
    title, body, state = _field(issue, "title"), _field(issue, "body"), _field(issue, "state")
    if state not in STATES or not isinstance(title, str) or not isinstance(body, (str, type(None))):
        raise Unanswered("the issue's state or content cannot be read")
    created = timeline._time(_field(issue, "created_at"))
    lived = life(created, events, accounts)
    # Who opened it is told as any act is (decision 0218).
    opened = {"actor": _field(issue, "user"), "performed_via_github_app": _field(issue, "performed_via_github_app")}
    author, labels = accounts.acted(opened), timeline.label_events(events, accounts)
    writer = timeline.since_writer(events, accounts)
    apps, said = comments(events, accounts)
    # Read whatever the timeline's bound did: a record not whole still opens a span for each keyword it read (0186).
    # `contracts` keeps each linked draft's contract a person approved, outside the facts (`harness/work.py`).
    closing, closing_whole, linked_cut, broken = linked.read(transport, repo, number, edited["updated_at"],
                                                     lived["life_started_at"], identities, accounts, earlier, kernel,
                                                     contracts)
    branch_head, branch_whole, branch = branches.work_head(transport, repo, number, opener)
    pushed = None
    if branch_head is not None:
        shas, pushed_whole = applied.landed(transport, repo, runs, role, number, branch)
        pushed = branch_head in shas if pushed_whole else None
        branch_head, branch_whole = (branch_head, branch_whole) if pushed_whole else (None, False)
    # A merge may have closed it since: read once more, as `adapters/pull.unchanged` does.
    if _field(own(transport, repo, number), "updated_at") != _field(issue, "updated_at"):
        raise facts.Moved("the issue changed while its pull requests were read; it is read again at the next pass")
    now = clock()
    found = dict(lived, **{
        "schema": "issue-facts/1",
        "item": {"repo": repo, "type": "issue", "number": number},
        "state": state,
        "author": author,
        "type": kind,
        "type_events": edited["type_events"],
        "label_names": _names(_field(issue, "labels"), "name"),
        "assignees": _names(_field(issue, "assignees"), "login"),
        "content_id": content_id(title, body),
        "content_changed_at": content_changed_at(created, edited["last_edited_at"], events),
        "label_events": labels,
        "linked": closing,
        "role_comments": apps,
        "last_writer_action_at": writer["last_writer_action_at"],
        "last_writer_comment_at": said,
        "acts_since_writer": writer["acts_since_writer"],
        "branch_head": branch_head,
        "branch_pushed": pushed,
        "complete": {"timeline": whole and edited["whole"], "linked": closing_whole, "runs": True,
                     "branch": branch_whole},
        "timeline_bounded": cut or linked_cut,
        "spans_broken": broken,
        "read_at": now,
    }, **({} if base_head is None else {"base_head": base_head}))
    problems = validate(found, SCHEMA)
    if problems:
        raise Unanswered("the issue's facts do not hold to issue-facts/1: %s" % problems[0])
    # The branch is the one whose head `branch_head` is, or None where the facts tell none (decision 1208, issue 838).
    return found, title, branch if branch_whole else None


def stood(transport, repo: str, number: int, accounts: timeline.Accounts) -> dict:
    """What `kernel/issue.py`'s `stands` reads of issue `number`, for the pull request the Factory opened for it
    (decision 0232): its state, its own label events, told by account as `read` tells them, and whether its timeline was
    read whole. Its linked pull requests, its edits and its content are not read. An issue that moved while read is
    read once more, whole, and no older than it was seen; one that moved again is refused, and the pull request defers
    (record 2197)."""
    try:
        return _stood(transport, repo, number, accounts)
    except facts.Moved as moved:
        return _stood(transport, repo, number, accounts, moved.seen, moved.told)


def _stood(transport, repo: str, number: int, accounts: timeline.Accounts, seen=None, told=()) -> dict:
    """One read of how the issue stands. A closed issue is closed from its state alone, its timeline unread. An open
    one is read once more after its timeline, and `Moved` if its time, state or labels moved, carrying the newer read,
    or its second alone where both share it, and its label events. A read after `seen` is newer, or the same, and tells
    `told` first.
    Its timeline is read to `timeline.BOUND` pages, as `read` reads it; one cut there is not whole (issue 1132)."""
    issue = own(transport, repo, number)
    if seen is None and _field(issue, "state") == "closed":
        return {"state": "closed", "label_events": [], "complete": {"timeline": False}}
    first = _snapshot(issue)
    if seen is not None and (first[0] < seen[0] or first[0] == seen[0] and first != seen):
        raise Unanswered("the issue read again is older than it was seen")
    state = first[1]
    if state == "closed":
        return {"state": state, "label_events": [], "complete": {"timeline": False}}
    events, whole, _cut = timeline.bounded(transport, {"number": number, "base": {"repo": {"full_name": repo}}})
    labels = timeline.label_events(events, accounts)
    if labels[:len(told)] != list(told):
        raise Unanswered("the issue's timeline read again is older than it was seen")
    again = _snapshot(own(transport, repo, number))
    if again != first:
        moved = facts.Moved("the issue changed while it was read")
        moved.seen = first if first[0] > again[0] else again if again[0] > first[0] else (again[0],)
        moved.told = labels
        raise moved
    if whole and not _agree(first[2], labels, seen[2] if seen is not None and len(seen) == 3 else ()):
        moved = facts.Moved("the issue's labels and its timeline disagree")
        moved.seen, moved.told = first, labels
        raise moved
    return {"state": state, "label_events": labels, "complete": {"timeline": whole}}


def _agree(names, labels: list, seen=()) -> bool:
    """Whether the Hold and hands-off are on the issue just where their last events applied them, and each seen on
    the issue before has an event (record 2226)."""
    for name in (terms.LABEL_HOLD, terms.LABEL_HANDS_OFF):
        told = [event["action"] == "labeled" for event in labels if event["label"] == name]
        if (name in names) != (told[-1:] == [True]) or name in seen and not told:
            return False
    return True
