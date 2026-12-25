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


def unread() -> dict:
    """A fresh copy of `UNREAD`, so that no caller can change it for the next."""
    return dict(UNREAD)


def _is_daily(row, repo: str, branch: str) -> bool:
    """Whether a listed run is a completed scheduled run of the daily file on `branch` of `repo`, as `passes.py` reads
    a run of the poller: its path bare, or with the branch's ref after it."""
    path_, _, ref = str(row.get("path", "")).partition("@")
    return (path_ == ".github/workflows/" + WORKFLOW and ref in ("", "refs/heads/" + branch)
            and row.get("event") == EVENT and row.get("status") == "completed" and row.get("head_branch") == branch
            and _name(row.get("repository")) == repo and _name(row.get("head_repository")) == repo)


def _listed(transport, repo: str, branch: str):
    """The run's id and conclusion, as the list answered them, or None for anything else."""
    if not (isinstance(repo, str) and REPO.fullmatch(repo) and ".." not in repo and not repo.endswith("/.")
            and isinstance(branch, str) and BRANCH.fullmatch(branch)):
        return None
    try:
        answer = transport.send(request("GET", path(repo, branch), headers={"Cache-Control": "no-cache"}))
    except Unanswered:
        return None
    body = answer.get("body") if answer.get("status") == 200 else None
    listed = body.get("workflow_runs") if isinstance(body, dict) else None
    total = body.get("total_count") if isinstance(body, dict) else None
    if not isinstance(listed, list) or len(listed) != 1 or type(total) is not int or total < 1:
        return None
    row = listed[0]
    if not isinstance(row, dict) or not _is_daily(row, repo, branch):
        return None
    ident, conclusion = row.get("id"), row.get("conclusion")
    if type(ident) is not int or ident < 1 or not isinstance(conclusion, str) or conclusion not in CONCLUSIONS:
        return None
    return ident, conclusion


def read(transport, repo: str, branch: str) -> dict:
    """The latest completed daily run on `branch` of `repo`, as `{"run": id, "conclusion": word}`, else `unread()`."""
    found = _listed(transport, repo, branch)
    return unread() if found is None else {"run": found[0], "conclusion": found[1]}
