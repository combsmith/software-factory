"""Whether the issues a pull request closes ask for an acceptance contract, and the contract where one is asked
(design sections 3.13 and 4.8; decision 0047, the Maintainer's rule of 2026-10-21).

An issue asks for a contract only when a person adds the `factory:contract` label to it; no Intent asks on its own,
`implement` among them (decision 2605, which amends 0047). The label is read as the Kernel reads a control label
(`kernel/derive.py`'s `standing_labels`): it binds from when it is added until a person removes it, so what a person
placed only a person ends (L-17), and anyone else placing it again changes nothing; a removal in the same second is read
the way that asks. It asks only when a person, an account with write access and no App acting for it, placed it
(decision 0005). The issue's labels as GitHub lists them must agree with its timeline: a label the timeline does not
account for, renamed into the name or placed out of sight, is not read whole.

A pull request to a base other than the repo's default branch carries no closing reference at all (P-33), so whether
its issue asks cannot be read: it is not whole. The closing references are read in one GraphQL read, `totalCount` and
each issue's number as P-33 and P-46 recorded them, with each issue's repo and labels, which no trial has recorded yet;
each closing issue's label events from its REST timeline, whole by its `link` header and to ten pages at most, as
`adapters/timeline.py` bounds an issue's (decision 0234). The list is whole only when it holds every reference it
counts, once each, every one an issue of the pull request's own repo.

Where no issue asks, `acceptance` is null and read whole. Where one asks, it is `adapters/contract.py`'s read, from
the snapshot's reviews, given as `reviewed`, and its check runs, given as `ran`; two that ask, or reviews not read
whole, are not whole.

A pull request the Factory opens is bound to the issue it serves by its branch, `kernel/terms.py`'s `WORK_BRANCH`, never
by its body (issue 295): its author is the App of the Role that opens pull requests, and the ask is read from the issue
its branch names. Its closing references may leave that issue out, but they may name no other: one that does, a
branch of another shape or another repo, or an issue that is a pull request, is not read whole. Where they name another,
or count more than one, the facts say so too, `closes_another_issue`, so that a person is called (issue 1185). A pull request a person
opens keeps the closing references' reading, which its author writes, so an author who removes "Closes" before a pass
removes the ask (decision 0047). Where the Role that opens pull requests is named but its App's account is not known, a
pull request on a branch of that shape cannot be told for a person's, and is not read whole. No Role opens one in slice 1,
so none is bound yet.

It is bound by the Run that opened it as well (issue 342): the opening Run's own `applied/1` names the pull request in
its `open_pull_request` Effect (`adapters/applied.opened`). Where a Run names it, the Run's issue and the branch's must
agree; two Runs that name it, a Run of another issue that names it, or any opening Run that cannot be read or has not
finished, of whatever issue, leave it not read whole. Where none names it, it is not read whole either: `apply`'s
open Effect records every opening (decision 0097).
"""
from __future__ import annotations

import re

from adapters import checks, contract, timeline
from adapters.github import Unanswered, request
from kernel import gate, terms

# The opener's account when the Role that opens pull requests is named but its App's account is not known.
UNTOLD = (0, "untold")
BRANCH = re.compile(terms.WORK_BRANCH)
PAGE = 10      # closing references on one page, as P-33 and P-46 asked them; more than one page is not read whole
LABELS = 50    # an issue's labels on one page; more is not read whole
QUERY = """query FactsClosing($owner: String!, $name: String!, $number: Int!) {
  repository(owner: $owner, name: $name) {
    pullRequest(number: $number) {
      closingIssuesReferences(first: %d) {
        totalCount
        nodes { number repository { nameWithOwner } labels(first: %d) { totalCount nodes { name } } }
      }
    }
  }
}""" % (PAGE, LABELS)


def closing(transport, pull: dict) -> tuple:
    """`{number: whether GitHub lists the label on it}` for each issue the pull request closes, and whether that list
    was read whole."""
    found, whole, _ = _closing(transport, pull)
    return found, whole


def _closing(transport, pull: dict) -> tuple:
    """As `closing`, and the closing references as GitHub gave them, for `another`."""
    repo = pull["base"]["repo"]["full_name"]
    owner, name = repo.split("/")
    variables = {"owner": owner, "name": name, "number": pull["number"]}
    answer = transport.send(request("POST", "/graphql", body={"query": QUERY, "variables": variables}))
    if answer["status"] != 200 or not isinstance(answer["body"], dict) or answer["body"].get("errors"):
        raise Unanswered("the closing references' read answered %d" % answer["status"])
    pr = answer["body"]
    for key in ("data", "repository", "pullRequest"):
        pr = pr.get(key) if isinstance(pr, dict) else None
    if not isinstance(pr, dict):
        raise Unanswered("the closing references' read gave no pull request")
    refs = pr.get("closingIssuesReferences")
    nodes = refs.get("nodes") if isinstance(refs, dict) else None
    total = refs.get("totalCount") if isinstance(refs, dict) else None
    if not isinstance(nodes, list) or not isinstance(total, int) or isinstance(total, bool) or total != len(nodes):
        return {}, False, refs
    found, whole = {}, True
    for node in nodes:
        number = node.get("number") if isinstance(node, dict) else None
        if not isinstance(number, int) or isinstance(number, bool) or number < 1:
            raise Unanswered("a closing reference names no issue GitHub gives")
        owned = node["repository"].get("nameWithOwner") if isinstance(node.get("repository"), dict) else None
        labels = node.get("labels") if isinstance(node.get("labels"), dict) else {}
        names = labels.get("nodes") if isinstance(labels.get("nodes"), list) else None
        counted = labels.get("totalCount")
        if owned != repo or number in found or names is None or not isinstance(counted, int) \
                or isinstance(counted, bool) or counted != len(names) \
                or not all(isinstance(n, dict) and isinstance(n.get("name"), str) for n in names):
            whole = False
            continue
        found[number] = any(n["name"] == terms.LABEL_CONTRACT for n in names)
    return found, whole, refs


def another(refs, repo: str, issue: int) -> bool:
    """Whether closing references `refs`, as GitHub gave them, name an issue other than `issue` of `repo`: one of another
    number or repo, or a count above one. GitHub is taken to list an issue once, so a count above one names another
    issue, past the page read too (P-33 and P-46 never showed one twice). A count GitHub has not caught up with, a
    count of one beside no issue, names none, nor does an issue GitHub could not give: no number, or no repo."""
    total = refs.get("totalCount") if isinstance(refs, dict) else None
    nodes = refs.get("nodes") if isinstance(refs, dict) else None
    if type(total) is int and total > 1:
        return True
    for node in nodes if isinstance(nodes, list) else ():
        node = node if isinstance(node, dict) else {}
        owned = node["repository"].get("nameWithOwner") if isinstance(node.get("repository"), dict) else None
        number = node.get("number")
        if type(number) is int and number >= 1 and isinstance(owned, str) and owned and (owned, number) != (repo, issue):
            return True
    return False


def placed(events: list, accounts: timeline.Accounts):
    """Who placed the `factory:contract` label as it stands after the issue's timeline, as `standing_labels` reads a
    control label, or None where it does not stand. An act an App took with a person's token is no person's."""
    standing = None
    found = []
    for event in events:
        event = timeline._object(event, "the timeline")
        if event.get("event") not in timeline.LABELS:
            continue
        label = event.get("label") if isinstance(event.get("label"), dict) else {}
        if not isinstance(label.get("name"), str) or not label["name"]:
            raise Unanswered("a label event names no label")
        if label["name"] != terms.LABEL_CONTRACT:
            continue
        by = accounts.actor(event.get("actor"))
        person = gate.is_person(by) and not timeline.via_app(event)
        found.append((timeline._time(event.get("created_at")), event["event"] == "labeled", person))
    # In the order they happened; of two in the same second, the removal first, so the label is read as placed.
    for _, labeled, person in sorted(found, key=lambda f: (f[0], f[1])):
        if labeled:
            if not (standing is not None and standing and not person):
                standing = person
        elif person:
            standing = None
    return standing


def asks(transport, repo: str, number: int, listed: bool, accounts: timeline.Accounts) -> tuple:
    """`(asked, whole, cut)`: whether the issue asks for a contract by its label, a person's placement that stands;
    whether that was read whole: its timeline read whole, and agreeing with whether GitHub lists the label on it; and
    whether the timeline was cut. Anyone can comment, so the timeline is read to `timeline.BOUND` pages, as the issues
    port reads an issue's: one past them is not whole, and cut (issue 986, decision 0234)."""
    events, whole, cut = timeline.bounded(transport, {"number": number, "base": {"repo": {"full_name": repo}}})
    standing = placed(events, accounts)
    return standing is True, whole and (standing is not None) == listed, cut


def labelled(transport, repo: str, number: int) -> bool:
    """Whether GitHub lists the `factory:contract` label on issue `number`; refused where it is no issue."""
    answer = transport.send(request("GET", "/repos/%s/issues/%d" % (repo, number)))
    body = answer["body"]
    if answer["status"] != 200 or not isinstance(body, dict) or body.get("number") != number:
        raise Unanswered("the bound issue answered %d" % answer["status"])
    labels = body.get("labels")
    if "pull_request" in body or not isinstance(labels, list) \
            or not all(isinstance(n, dict) and isinstance(n.get("name"), str) for n in labels):
        raise Unanswered("the bound issue is no issue whose labels can be read")
    return any(n["name"] == terms.LABEL_CONTRACT for n in labels)


def bound(pull: dict, opener, opened=None):
    """The issue a pull request is bound to by its branch and its opening Run: its number where `opener`, the account of
    the App that opens the Factory's pull requests, authored it; None where another account did, or no Role opens one;
    False where it cannot be read whole: the opener's on a branch of another shape or another repo, or, with the opener
    untold, any pull request on a branch of the Factory's shape, or where `opened`, what the opening Runs recorded, is
    not whole for it, or names it for another issue, twice, or not at all."""
    if opener is None:
        return None
    head = pull.get("head") if isinstance(pull.get("head"), dict) else {}
    ref = head.get("ref")
    shaped = BRANCH.fullmatch(ref) if isinstance(ref, str) else None
    if opener == UNTOLD:
        return False if shaped else None
    user = pull.get("user") if isinstance(pull.get("user"), dict) else {}
    if (user.get("id"), user.get("type")) != tuple(opener):
        return None
    same = (head.get("repo") or {}).get("full_name") == pull["base"]["repo"]["full_name"]
    if not (shaped and same):
        return False
    issue = int(shaped.group(1))
    # An opening Run that cannot be read, of any issue, may be the one that opened this pull request on another issue's
    # branch: nothing the opener opened is read whole while one is.
    if not isinstance(opened, dict) or opened.get("whole") is not True or opened.get("unreadable"):
        return False
    named = opened.get("named", {}).get(pull.get("number"), [])
    if len(named) != 1 or any(served != issue for _, served in named):
        return False
    return issue


def opened_for(pull: dict, opener, opened=None):
    """The issue the Factory opened the pull request for, as `facts/1` holds it: the number `bound` gives, and None
    where it gives none, another account's pull request, or cannot tell. What it cannot tell `read` gives as not whole,
    so the Kernel defers; a truth value is never a number. It is given for the rule that admits the author Role's fix
    only on a pull request the Factory opened (issue 823)."""
    number = bound(pull, opener, opened)
    return number if type(number) is int else None


def _serving(transport, pull: dict, opener, opened) -> tuple:
    """`(found, issue, whole, named)`: what `closing` found, the issue the branch binds the pull request to or None, and
    whether those were read whole, which they are not where the base is not the default branch, whose pull requests
    carry no closing reference, or where the closing references name another issue than the bound one; and whether they
    do so, by `another`, the fact `closes_another_issue` (issue 1185)."""
    base = pull["base"]
    if not base.get("ref") or base.get("ref") != (base.get("repo") or {}).get("default_branch"):
        return {}, None, False, False
    issue = bound(pull, opener, opened)
    if issue is False:
        return {}, None, False, False
    found, whole, refs = _closing(transport, pull)
    if issue is not None and (not whole or any(number != issue for number in found)):
        return {}, None, False, another(refs, pull["base"]["repo"]["full_name"], issue)
    return found, issue, whole, False


def result_check(node: dict) -> dict:
    """The check that reported a result, as `facts/1` holds it: its name, App and workflow file, read as the checks port
    reads any check (`adapters/checks.py`). So a check of GitHub Actions' whose details are not its own job's has no
    file, and a result it gave is foreign to the Lens that reports its criterion's kind: from its workflow, where a
    workflow runs that Lens, and from its App where none does, since no Lens of GitHub Actions' runs with no workflow
    (`tools/check_workflows.py`). The results' port reads each result's check by this (decisions 0104 and 0149). A
    check it cannot read is refused, as the checks port refuses one, and so is one whose App it is not shown (decision
    0181): the results' port then reads short, so the Kernel defers."""
    found = checks.check(node)
    if found["app_id"] is None:
        raise Unanswered("a result's check names no App this token is shown")
    return {"name": found["name"], "app_id": found["app_id"], "workflow": found["workflow"]}


def served(transport, pull: dict, opener=None, opened=None) -> tuple:
    """`(numbers, whole)`: the issues the pull request serves, in order, by the rule `read` holds it to."""
    found, issue, whole, _ = _serving(transport, pull, opener, opened)
    return ([issue] if issue is not None else sorted(found)), whole


def read(transport, pull: dict, accounts: timeline.Accounts, opener=None, opened=None) -> tuple:
    """`(acceptance, whole)`: null and whole where no issue the pull request serves asks for a contract; null and not
    whole where one asks, where the issues cannot be read whole, or where the base is not the default branch, whose
    pull requests carry no closing reference to read. The issue it serves is the one its branch binds it to, where the
    opener's App opened it, and else the issues it closes."""
    contract, whole, _, _ = bounded(transport, pull, accounts, opener, opened)
    return contract, whole


def bounded(transport, pull: dict, accounts: timeline.Accounts, opener=None, opened=None, reviewed=None,
            ran=None, contracts=None) -> tuple:
    """`(acceptance, whole, cut, named)`: as `read`, with the asking issue's contract read from `reviewed` and
    `ran`, its approved one kept into `contracts`, and whether an issue's timeline was cut at its bound, the fact
    `acceptance_bounded`, deferred on its own code (decision 0234). Every issue is read, so a cut one is taken as
    whatever another gave. `named` says whether a bound pull request's closing references name another issue, the fact
    `closes_another_issue`."""
    found, issue, whole, named = _serving(transport, pull, opener, opened)
    repo = pull["base"]["repo"]["full_name"] if issue is not None or found else None
    if issue is not None:
        found = {issue: found[issue] if issue in found else labelled(transport, repo, issue)}
    ended, cut = False, False
    asking, short = [], False
    for number, listed in found.items():
        asked, read_whole, past = asks(transport, repo, number, listed, accounts)
        ended, cut = ended or asked or not read_whole, cut or past
        asking, short = asking + [number] * asked, short or not read_whole
    if whole and asking and not short:
        return _asked(transport, repo, pull, asking, reviewed, ran, contracts) + (cut, named)
    return None, whole and not ended, cut, named


def _asked(transport, repo, pull: dict, asking: list, reviewed, ran, contracts=None) -> tuple:
    """`(acceptance, whole)` of the one issue that asks, `adapters/contract.py`'s read from `reviewed`, the snapshot's
    reviews and whether they were read whole, and from `ran`, its check runs."""
    if len(asking) != 1 or reviewed is None or reviewed[1] is not True:
        return None, False
    return contract.read(transport, repo, asking[0], reviewed[0], pull["head"]["sha"], ran, contracts)
