"""The daily full mutant run, read as GitHub lists it: the latest completed run on the default branch (issue 2531;
the Solution Architect's ruling of 2026-12-25 on it).

`.github/workflows/mutants-daily.yml` calls `mutants-all.yml` on its schedule (decision 1618). GitHub lists the run
under the caller's file, so that list is read: its newest completed scheduled run on the branch, one to the page,
with the Controller's token under the need `read:records.runs`. It hands back the pass record's `mutants_daily`: the
run's id and its conclusion, a word of GitHub's enum below, or `UNREAD` where the list was not answered 200, lists no
run, or lists one that is not such a run of this repo. It decides nothing: what a conclusion means is the pass's."""
from __future__ import annotations

import re

from adapters.github import Unanswered, request

WORKFLOW = "mutants-daily.yml"
EVENT = "schedule"
CODE = "mutants_daily_unread"
UNREAD = {"run": None, "conclusion": None, "code": CODE}
# Every conclusion GitHub gives a completed run; one it adds later is unread until it is listed here.
CONCLUSIONS = ("success", "failure", "cancelled", "skipped", "timed_out", "action_required", "neutral", "stale",
               "startup_failure")
REPO = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?/[A-Za-z0-9_.-]{1,100}")
BRANCH = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,99}")


def path(repo: str, branch: str) -> str:
    """The path of the list: the newest completed scheduled run of the daily file on `branch`, one to the page."""
    return "/repos/%s/actions/workflows/%s/runs?branch=%s&event=%s&status=completed&per_page=1" % (
        repo, WORKFLOW, branch, EVENT)


def _name(value):
    """The full name a run's repository object gives, or None for anything that is not one."""
    return value.get("full_name") if isinstance(value, dict) else None


def read(transport, repo: str, branch: str) -> dict:
    """The latest completed daily run on `branch` of `repo`, as `{"run": id, "conclusion": word}`, else `UNREAD`."""
    if not (isinstance(repo, str) and REPO.fullmatch(repo) and ".." not in repo
            and isinstance(branch, str) and BRANCH.fullmatch(branch) and ".." not in branch):
        return dict(UNREAD)
    try:
        answer = transport.send(request("GET", path(repo, branch), headers={"Cache-Control": "no-cache"}))
    except Unanswered:
        return dict(UNREAD)
    body = answer.get("body") if answer.get("status") == 200 else None
    listed = body.get("workflow_runs") if isinstance(body, dict) else None
    total = body.get("total_count") if isinstance(body, dict) else None
    if not isinstance(listed, list) or len(listed) != 1 or type(total) is not int or total < 1:
        return dict(UNREAD)
    row = listed[0]
    if not isinstance(row, dict):
        return dict(UNREAD)
    ident, conclusion = row.get("id"), row.get("conclusion")
    if (type(ident) is not int or ident < 1 or row.get("path") != ".github/workflows/" + WORKFLOW
            or row.get("event") != EVENT or row.get("status") != "completed" or row.get("head_branch") != branch
            or _name(row.get("repository")) != repo or _name(row.get("head_repository")) != repo
            or not isinstance(conclusion, str) or conclusion not in CONCLUSIONS):
        return dict(UNREAD)
    return {"run": ident, "conclusion": conclusion}
