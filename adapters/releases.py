"""A cut's GitHub Release, through the release step's one transport (issue 2658): the squash subjects between two
Release tags, read by GitHub's comparison of their commits, since the job's checkout is shallow and holds no history; and the
Release published on the tag with its notes. It decides nothing, and is asked only after the cut's tag was read back.
"""
from __future__ import annotations

from adapters.github import Unanswered, request

MOST = 100          # the commits of one page of a comparison
PAGES = 5           # the pages read at most: a longer history is not read whole, and publishes nothing


def subjects(transport, repo: str, previous: str, new: str):
    """The first line of each commit's message from commit `previous` to `new`, oldest first; None where a page is not
    a comparison `new` is ahead on, or the pages read miss a commit it counts or give one twice."""
    found, seen, total = [], set(), None
    for page in range(1, PAGES + 1):
        try:
            answer = transport.send(request("GET", "/repos/%s/compare/%s...%s?per_page=%d&page=%d"
                                            % (repo, previous, new, MOST, page)))
        except Unanswered:
            return None
        body = answer["body"]
        if answer["status"] != 200 or not isinstance(body, dict) or body.get("status") != "ahead" \
                or body.get("behind_by") != 0 or type(body.get("total_commits")) is not int \
                or not isinstance(body.get("commits"), list):
            return None
        if total is not None and body["total_commits"] != total:
            return None
        total = body["total_commits"]
        if total > MOST * PAGES:
            return None      # refused at the first page, before any more is asked
        for item in body["commits"]:
            message = item.get("commit", {}).get("message") if isinstance(item, dict) \
                and isinstance(item.get("commit"), dict) else None
            if not isinstance(message, str) or not isinstance(item.get("sha"), str) or item["sha"] in seen:
                return None
            seen.add(item["sha"])
            found.append(message.split("\n", 1)[0].rstrip("\r"))
        if len(found) >= total or not body["commits"]:
            break
    return found if total and len(found) == total else None


def publish(transport, repo: str, tag: str, commit: str, body: str):
    """The id of the GitHub Release published on `tag` with `body` as its notes, or None where GitHub did not answer
    it as made, published, on that tag. `commit` is the tag's own, so no other commit is ever named."""
    made = {"tag_name": tag, "target_commitish": commit, "name": tag, "body": body, "draft": False,
            "prerelease": False, "generate_release_notes": False}
    try:
        answer = transport.send(request("POST", "/repos/%s/releases" % repo, body=made))
    except Unanswered:
        return None
    found = answer["body"]
    ident = found.get("id") if answer["status"] == 201 and isinstance(found, dict) else None
    if type(ident) is not int or ident < 1 or found.get("tag_name") != tag or found.get("draft") is not False \
            or found.get("prerelease") is not False:
        return None
    return ident
