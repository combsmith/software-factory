"""The items port: the open pull requests of a repo, and its open issues, by number, with whether each list was read
whole (design section 3.3, L-53). Each is then read on its own, by `adapters/facts.py` or `adapters/issues.py`; nothing
here is a fact.

They are read by GraphQL, `pullRequests(states: OPEN)`, page by page in the order they were opened, so that a pull
request updated while the pages are read moves no other across a page (the shape `trials/P-32.json` recorded, read
there newest updated first). The list is whole only when every page was read, the last naming no next one, with as
many pull requests as GitHub counted on the first page and on every page since, each once, each of this repo. A page
GitHub answered with an error, or without the repo, is refused; a list read short says so and is never the whole
(L-53), so that the pass, refusing it, never reads a pull request that was not read as one that is not open.

The open issues are listed by the same pages and held to the same wholeness, `issues(states: OPEN, filterBy: {since})`,
asked only of those updated at or after `issues.served_from`. That leaves out none the Kernel serves: an issue is served
only if its present life began at or after that date (`kernel/issue.py`'s `served`), and its opening or the reopening
that began that life moved its `updatedAt` then. So an issue that has not moved since the date is not served, and is
not read: turning issues on serves what opens or moves from then, and sweeps no backlog. GitHub is asked from a second
before the date, since no trial has shown whether its `since` holds an issue updated in that very second; the Kernel's
`served` leaves out what began before it. With no date, the default, no issue is served, and none is listed or read.

The Controller's own tracking issue is no Work item: it is left out by the number its passes recorded writing it under,
which the caller hands as `apart`, never by its author, and the list is whole by every issue GitHub counted, that one
among them (issue 901)."""
from __future__ import annotations

import datetime

from adapters.github import Unanswered, request

PAGE = 100            # pull requests on one page
PAGES = 10            # pages read at most: a thousand open pull requests
STAMP = "%Y-%m-%dT%H:%M:%SZ"    # a time as the configuration and GitHub write one
QUERY = ("query OpenPullRequests($owner: String!, $name: String!, $after: String) {\n"
         "  repository(owner: $owner, name: $name) {\n"
         "    nameWithOwner\n"
         "    pullRequests(states: OPEN, first: %d, after: $after, orderBy: {field: CREATED_AT, direction: ASC}) {\n"
         "      totalCount\n"
         "      pageInfo { hasNextPage endCursor }\n"
         "      nodes { number createdAt }\n"
         "    }\n"
         "  }\n"
         "}" % PAGE)
ISSUES = ("query OpenIssues($owner: String!, $name: String!, $after: String, $since: DateTime!) {\n"
          "  repository(owner: $owner, name: $name) {\n"
          "    nameWithOwner\n"
          "    issues(states: OPEN, first: %d, after: $after, filterBy: {since: $since}, "
          "orderBy: {field: CREATED_AT, direction: ASC}) {\n"
          "      totalCount\n"
          "      pageInfo { hasNextPage endCursor }\n"
          "      nodes { number createdAt }\n"
          "    }\n"
          "  }\n"
          "}" % PAGE)


def _page(answer: dict, repo: str, listed: str) -> dict:
    """The connection `listed` of one page GitHub answered; refused where it is not this repo's, or has errors."""
    body = answer["body"] if answer["status"] == 200 and isinstance(answer["body"], dict) else None
    data = body.get("data") if isinstance(body, dict) and "errors" not in body else None
    found = data.get("repository") if isinstance(data, dict) else None
    if not isinstance(found, dict) or found.get("nameWithOwner") != repo or not isinstance(found.get(listed), dict):
        raise Unanswered("the open %s of %s could not be read" % (listed, repo))
    return found[listed]


def open_pull_requests(transport, repo: str, created=None) -> tuple:
    """`(numbers, whole)`: every open pull request of `repo` read, by number, in the order opened, and whether that was
    every one GitHub counts."""
    owner, name = repo.split("/")
    return _listed(repo, "pullRequests", lambda after: transport.send(request("POST", "/graphql", body={
        "query": QUERY, "variables": {"owner": owner, "name": name, "after": after}})), created)


def open_issues(transport, repo: str, since, *, apart, created=None) -> tuple:
    """`(numbers, whole)`: every open issue of `repo` updated at or after `since`, `issues.served_from`, by number, in
    the order opened, but those numbered in `apart`, the tracking issue's, and whether what GitHub listed was every one
    it counts; with no `since`, none, whole, and nothing asked."""
    if since is None:
        return [], True
    try:
        asked = (datetime.datetime.strptime(since, STAMP) - datetime.timedelta(seconds=1)).strftime(STAMP)
    except (TypeError, ValueError, OverflowError):
        raise Unanswered("issues.served_from is no time") from None
    owner, name = repo.split("/")
    numbers, whole = _listed(repo, "issues", lambda after: transport.send(request("POST", "/graphql", body={
        "query": ISSUES, "variables": {"owner": owner, "name": name, "after": after, "since": asked}})), created)
    return [number for number in numbers if number not in apart], whole


def _listed(repo: str, listed: str, ask, created=None) -> tuple:
    """The numbers on every page of one list, `listed`, each page asked by `ask` after the last one's cursor, and
    whether they were every one GitHub counts, each once."""
    numbers, count, after, whole = [], None, None, True
    for _ in range(PAGES):
        page = _page(ask(after), repo, listed)
        total, info, nodes = page.get("totalCount"), page.get("pageInfo"), page.get("nodes")
        if type(total) is not int or total < 0 or not isinstance(info, dict) or not isinstance(nodes, list) \
                or not isinstance(info.get("hasNextPage"), bool):
            return numbers, False
        count = total if count is None else count
        whole = whole and total == count
        for node in nodes:
            number = node.get("number") if isinstance(node, dict) else None
            if type(number) is not int or number < 1:
                return numbers, False
            numbers.append(number)
            # Each item's creation, by its number, for the floor of the run list's read (issue 1742).
            if created is not None:
                created[number] = node.get("createdAt")
        after = info.get("endCursor")
        if not info["hasNextPage"]:
            break
        if not isinstance(after, str) or not after:
            return numbers, False
    else:
        return numbers, False
    return numbers, whole and len(numbers) == count and len(set(numbers)) == len(numbers)
