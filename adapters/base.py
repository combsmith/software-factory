"""Where the commit an opening admission carries stands on the default branch at the push (decision 0242, issue 838).

`on_default(transport, repo, admitted)` reads the default branch's head as the issues port does (`issues.default_head`:
the repo names the branch, and its ref, never a name a tag could share, gives a commit's whole name). It then tells
three cases apart, `(case, head)`:

- `HEAD`: the admitted sha is that head. Nothing more is asked.
- `ANCESTOR`: GitHub's comparison of the admitted sha with that head says the head is ahead of it, by commits only
  the head holds, and their merge base is the admitted sha itself.
- `NEITHER`: the comparison says the head is behind it, their merge base the head, or apart from it, their merge
  base a third commit, each with the counts that say so: the admitted sha was rewritten away.

`(None, head)` where the comparison cannot be read, or says what no history holds, such as a head ahead of another
merge base, and `(None, None)` where the head cannot, or where the repo or the sha is told wrongly: then nothing is
compared, or nothing at all is asked. Neither is one of the three: an unread fact is never a case.

The port decides nothing. `harness/push.py` asks it before the write and once after it. It goes on
only where the case is in `GOES_ON`, and refuses in the third case and where nothing was told, whatever head is given
beside it; and it makes the work branch only while the head is the one its checks read. A later record names the
refusal's code and its fault.

Limit: GitHub answers a comparison with no common history, or a sha it does not hold, with a refusal, not a status;
that is read as untold, not as `NEITHER`. Both push nothing.
"""
from __future__ import annotations

import re

from adapters import issues
from adapters.branches import BRANCH
from adapters.github import Unanswered, request
from adapters.pull import COMPARED, MOVED, STATUSES

HEAD = "head"                   # the admitted sha is the default branch's head
ANCESTOR = "ancestor"           # it is an ancestor of that head
NEITHER = "neither"             # it is no commit of that head's history
GOES_ON = (HEAD, ANCESTOR)      # the two cases a push goes on in; nothing else is one
SHA = re.compile(r"[0-9a-f]{40}")
REPO = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?/[A-Za-z0-9_.-]{1,100}")
AHEAD, BEHIND, APART = "ahead", "behind", "diverged"    # GitHub's words for a head after, before or beside the base
ONE_UNREAD = "opening_branch_unread"    # the work's commit could not be compared with the default branch's head
NOT_ONE = "opening_branch_not_one"      # or it is not one commit, of one parent, beyond it
ELSEWHERE = "opening_branch_elsewhere"  # or the work branch stands at another commit, or at none
# The other codes a push's or an opening's checks give, here so that `adapters/push.py`'s `WHOSE` names their owners.
PUSH_BASE_UNREAD = "push_base_unread"        # the default head could not be read, or where the admitted commit stands
PUSH_OFF_DEFAULT = "push_base_off_default"   # at the first push, the admitted commit is no commit of the default head
PUSH_BASE_MOVED = "push_base_moved"          # the default head moved between the checks and the branch's write
OPENING_TOLD_WRONGLY = "opening_told_wrongly"
OPENING_BASE_UNREAD = "opening_base_unread"
OPENING_BASE_MOVED = "opening_base_moved"
OPENING_BASE_ELSEWHERE = "opening_base_elsewhere"
OPENING_PUSHES_UNREAD = "opening_pushes_unread"
OPENING_NOT_PUSHED = "opening_not_pushed"
OPENING_TITLE_BYTES = "opening_title_bytes"
OPENING_BODY_BYTES = "opening_body_bytes"
OPENING_UNREADABLE = "opening_unreadable"


def _sha(said) -> bool:
    return type(said) is str and SHA.fullmatch(said) is not None


def _count(said):
    """True for a count of commits above none, False for none, and None for what is no count."""
    return said > 0 if type(said) is int and said >= 0 else None


def _repo(said) -> bool:
    return type(said) is str and REPO.fullmatch(said) is not None and said.split("/")[1] not in (".", "..")


def on_default(transport, repo, admitted) -> tuple:
    """`(case, head)`: `HEAD`, `ANCESTOR` or `NEITHER` for where `admitted` stands on `repo`'s default branch, read
    now, with that head; `(None, head)` where the comparison cannot be read, `(None, None)` where the head cannot, or
    where `repo` or `admitted` is told wrongly, with nothing asked."""
    if not (_repo(repo) and _sha(admitted)):
        return None, None
    head = issues.default_head(transport, repo)
    if not _sha(head):
        return None, None
    if head == admitted:
        return HEAD, head
    try:
        answer = transport.send(request("GET", "/repos/%s/compare/%s...%s?per_page=1" % (repo, admitted, head)))
    except Unanswered:
        return None, head
    body = answer.get("body") if isinstance(answer, dict) and answer.get("status") == 200 else None
    body = body if isinstance(body, dict) else {}
    base = body.get("merge_base_commit") if isinstance(body.get("merge_base_commit"), dict) else {}
    status, counts = body.get("status"), (_count(body.get("ahead_by")), _count(body.get("behind_by")))
    if status == AHEAD and base.get("sha") == admitted and counts == (True, False):
        return ANCESTOR, head
    if status == BEHIND and base.get("sha") == head and counts == (False, True) \
            or status == APART and _sha(base.get("sha")) and base.get("sha") not in (admitted, head) \
            and counts == (True, True):
        return NEITHER, head
    return None, head


def _changed(rows):
    """`(paths, previous)` of a comparison's files, or None for a list that is empty, could be cut, or holds a row
    `adapters/pull.py`'s `changed_paths` would not read."""
    # A comparison lists at most COMPARED files and counts them nowhere: a shorter list is read as whole, on GitHub's
    # word alone, as `adapters/pull.py`'s cap is.
    if type(rows) is not list or not 0 < len(rows) < COMPARED:
        return None
    paths, previous = [], []
    for row in rows:
        row = row if isinstance(row, dict) else {}
        name, status, before = row.get("filename"), row.get("status"), row.get("previous_filename")
        status = status if type(status) is str else None
        moved = status in MOVED
        if not (type(name) is str and name) or status not in STATUSES \
                or (moved and not (type(before) is str and before)) or (not moved and before is not None):
            return None
        paths.append(name)
        if moved:
            previous.append(before)
    return (paths, previous) if len(set(paths)) == len(paths) else None


def beyond(transport, repo, default, commit) -> tuple:
    """`((paths, previous), None)`: the files `commit` changes from its parent, and where its renames and copies were,
    where GitHub says it is one commit, of one parent, beyond `default` (decision 0239); else `(None, NOT_ONE)`, or
    `(None, ONE_UNREAD)`."""
    if not (_repo(repo) and _sha(default) and _sha(commit)):
        return None, ONE_UNREAD
    try:
        answer = transport.send(request("GET", "/repos/%s/compare/%s...%s" % (repo, default, commit)))
    except Unanswered:
        return None, ONE_UNREAD
    if not isinstance(answer, dict) or answer.get("status") != 200 or not isinstance(answer.get("body"), dict):
        return None, ONE_UNREAD
    body = answer["body"]
    commits, base = body.get("commits"), body.get("merge_base_commit")
    top = commits[0] if type(commits) is list and len(commits) == 1 and isinstance(commits[0], dict) else {}
    parents = top.get("parents") if type(top.get("parents")) is list else []
    parent = parents[0].get("sha") if len(parents) == 1 and isinstance(parents[0], dict) else None
    if body.get("status") == AHEAD and parent != default:
        return None, NOT_ONE
    if body.get("status") not in (AHEAD, APART) or type(body.get("ahead_by")) is not int or body["ahead_by"] != 1 \
            or top.get("sha") != commit or not _sha(parent) or not isinstance(base, dict) or base.get("sha") != parent:
        return None, NOT_ONE
    changed = _changed(body.get("files"))
    return (changed, None) if changed is not None else (None, ONE_UNREAD)


def stands_at(transport, repo, branch, commit):
    """None where the work branch's head, read by its ref, is `commit`; `ELSEWHERE` where it is another commit or no
    branch stands; `ONE_UNREAD` where it cannot be read (decision 0239)."""
    if not (_repo(repo) and type(branch) is str and BRANCH.fullmatch(branch) and _sha(commit)):
        return ONE_UNREAD
    try:
        answer = transport.send(request("GET", "/repos/%s/git/ref/heads/%s" % (repo, branch)))
    except Unanswered:
        return ONE_UNREAD
    if not isinstance(answer, dict) or answer.get("status") not in (200, 404):
        return ONE_UNREAD
    if answer["status"] == 404:
        return ELSEWHERE
    ref = answer.get("body") if isinstance(answer.get("body"), dict) else {}
    head = ref.get("object") if isinstance(ref.get("object"), dict) else {}
    if ref.get("ref") != "refs/heads/" + branch or head.get("type") != "commit" or not _sha(head.get("sha")):
        return ONE_UNREAD
    return None if head["sha"] == commit else ELSEWHERE
