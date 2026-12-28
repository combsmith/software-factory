"""What `next` shows of a Release, for its promotion to `stable` (issue 2573): `facts["evidence"]` as
`release/promote.py` reads it, counts and codes alone. It decides nothing.

- `served`: the release App, `creator`'s `(id, type)`, marked a Deployment of the commit to `environment`, the
  `from` Channel's, success. The first is the floor of the Runs.
- `runs`: the run file's Runs alone, newest first, each completed one's `applied/1` read by its one GitHub run,
  required of a success (decision 0069); one expired counts nothing (0049). `promote.runs` counts each Run once. The
  read stops at the bar; past `MOST` records short of it, or with the list unanswered, it is not whole.
- `evals`: the gate's word, `facts["gate"]`, for the family whose Intent the judged set names.

It is whole only if every list and record was: a Run of two GitHub runs, or completed and unnamed short of the
bar's oldest Run, is not (0061).
"""
from __future__ import annotations

from adapters import artifacts, candidate, deployments, records
from adapters.github import Unanswered
from release import promote

MOST = 100      # the `applied/1` records one step reads


def read(transport, repo: str, branch: str, workflows: list, dispatcher: tuple, creator: tuple, environment: str,
         facts: dict, release: str, bar: dict) -> dict:
    """The evidence of `release`, on the commit `facts` were read of; see the module's docstring."""
    commit = facts.get("commit")
    since, whole = deployments.served(transport, repo, commit, environment, creator)
    found = {"release": release, "served": since is not None, "whole": whole, "runs": 0, "evals": {}}
    if since is None:
        return found
    try:
        listed = records.runs(transport, repo, branch, workflows, dispatcher, floor=since, outcomes=False)
    except Unanswered:
        return dict(found, whole=False)
    whole = whole and listed["complete"] is True
    done = sorted((r for r in listed["runs"] if r["status"] == "completed"), key=lambda r: r["started_at"],
                  reverse=True)
    kept, taken, reached = [], 0, None
    for run in done:
        if promote.runs(kept, release) >= bar["runs"]:
            break
        reached = run["started_at"]
        ids = listed["github_ids"].get(run["run"], [])
        if len(ids) != 1:
            whole = False
            continue
        if taken >= MOST:
            whole = False
            break
        taken += 1
        try:
            record, ok = artifacts.applied(transport, repo, ids[0], run["run"],
                                           required=run["conclusion"] == "success")
        except Unanswered:
            record, ok = None, False
        whole = whole and ok
        if isinstance(record, dict):
            kept.append(record)
    # At the bar, a Run still unnamed counts only if it is no older than the oldest Run read.
    floor = reached if promote.runs(kept, release) >= bar["runs"] else None
    whole = whole and not any(u.get("status") == "completed" and (floor is None or str(u.get("created_at")) >= floor)
                              for u in listed["unidentified"])
    named = candidate.intent(transport, repo, commit)
    found.update(whole=whole and named is not None, runs=promote.runs(kept, release),
                 evals={family: facts.get("gate") for family in bar["families"] if family == named})
    return found
