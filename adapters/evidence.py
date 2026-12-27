"""What `next` shows of a Release, for its promotion to `stable` (issue 2573): `facts["evidence"]` as
`release/promote.py` reads it, counts and codes alone. It decides nothing.

- `served`: the release App marked a Deployment of the commit to `next` success. The first is the floor of the Runs.
- `runs`: the run file's Runs alone, newest first, each completed one's `applied/1` read by its one GitHub run,
  required of a success (decision 0069); one expired counts nothing (0049). `promote.runs` counts each Run once. The
  read stops at the bar; past `MOST` records short of it, it is not whole.
- `evals`: the gate's word, `facts["gate"]`, for the family whose Intent the judged set names.

It is whole only if every list and record was: a Run of two GitHub runs, or completed and unnamed, is not (0061).
"""
from __future__ import annotations

from adapters import artifacts, candidate, deployments, records
from release import promote

MOST = 100      # the `applied/1` records one step reads


def read(transport, repo: str, branch: str, workflows: list, dispatcher: tuple, creator: str, facts: dict,
         release: str, bar: dict) -> dict:
    """The evidence of `release`, on the commit `facts` were read of; see the module's docstring."""
    commit = facts.get("commit")
    since, whole = deployments.served(transport, repo, commit, deployments.ENVIRONMENT, creator)
    found = {"release": release, "served": since is not None, "whole": whole, "runs": 0, "evals": {}}
    if since is None:
        return found
    listed = records.runs(transport, repo, branch, workflows, dispatcher, floor=since, outcomes=False)
    whole = whole and listed["complete"] is True \
        and not any(u.get("status") == "completed" for u in listed["unidentified"])
    done = sorted((r for r in listed["runs"] if r["status"] == "completed"), key=lambda r: r["started_at"],
                  reverse=True)
    kept, read = [], 0
    for run in done:
        if promote.runs(kept, release) >= bar["runs"]:
            break
        ids = listed["github_ids"].get(run["run"], [])
        if len(ids) != 1:
            whole = False
            continue
        if read >= MOST:
            whole = False
            break
        read += 1
        record, ok = artifacts.applied(transport, repo, ids[0], run["run"], required=run["conclusion"] == "success")
        whole = whole and ok
        if isinstance(record, dict):
            kept.append(record)
    named = candidate.intent(transport, repo, commit)
    found.update(whole=whole and named is not None, runs=promote.runs(kept, release),
                 evals={family: facts.get("gate") for family in bar["families"] if family == named})
    return found
