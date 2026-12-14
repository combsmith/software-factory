"""The checks on a pull request's head and its place in the merge queue, in one GraphQL read of the head's status
rollup (design section 3.3; P-32's read gives the shape).

Every check run the head's rollup lists is given with its name exactly as GitHub gives it, the id of the App that
reported it, the path of the workflow file that ran it, null where GitHub names none, its conclusion, or its status
while it has not concluded, in GitHub's own word, lower-cased, and when it completed, with its workflow run's id, null
for a check no workflow ran, and its check suite's conclusion, lower-cased, null while the suite has not concluded
(trials/P-65.json, issue 681); the port drops, merges and renames
none (decisions 0015, 0018, 0022, 0026), and an Actions check with no file where its details are not its own job's (decision 0104). Whether the rollup itself keeps every check suite's run, and a re-run's alone
replaces an earlier one, is GitHub's, which P-42 asks. A status context, which is not a check run and names no App, is no
check. The list is whole only when its last page says there is no next one and every context it counts was read; read
over more than one page, only when every context carries its own id and none was read twice, since a rollup that moves
between pages can repeat one context and leave out another. A cursor that repeats, or pages past the count, end the read
short. Whether the pull request is in the merge queue is its entry, an object, or null: any other shape is refused. A
rollup of another commit than the head is refused, and so is one read while the pull request's head moved. A check
run's App GitHub does not show this token is read as null, whether the rollup gives it null or refuses it, FORBIDDEN,
at that check run's suite's App alone; any other error refuses the read (decision 0181).

"""
from __future__ import annotations

import re

from adapters.github import Unanswered, request

PAGE = 100
ACTIONS_APP = 15368     # GitHub Actions, the one App a job's token reports as (P-35)
JOB = re.compile(r"https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/actions/runs/([1-9][0-9]{0,18})/job/([1-9][0-9]{0,18})")
TIME = re.compile(r"[0-9]{4}-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])T([01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9]Z")
WORD = re.compile(r"[A-Z_]+")
QUERY = """query FactsChecks($owner: String!, $name: String!, $number: Int!, $after: String) {
  repository(owner: $owner, name: $name) {
    pullRequest(number: $number) {
      headRefOid
      mergeQueueEntry { position }
      commits(last: 1) {
        nodes {
          commit {
            oid
            statusCheckRollup {
              contexts(first: %d, after: $after) {
                totalCount
                pageInfo { hasNextPage endCursor }
                nodes {
                  __typename
                  ... on StatusContext { id }
                  ... on CheckRun {
                    id databaseId name conclusion status startedAt completedAt detailsUrl
                    checkSuite { conclusion app { databaseId } workflowRun { databaseId file { path } } }
                  }
                }
              }
            }
          }
        }
      }
    }
  }
}""" % PAGE
# The same read with the branch of each check run's suite beside it, asked for a draft's own checks alone. QUERY stays
# as the trials recorded it (trials/P-99.json, decision 0000); a test holds the two in step.
OF_BRANCHES = """query FactsChecks($owner: String!, $name: String!, $number: Int!, $after: String) {
  repository(owner: $owner, name: $name) {
    pullRequest(number: $number) {
      headRefOid
      mergeQueueEntry { position }
      commits(last: 1) {
        nodes {
          commit {
            oid
            statusCheckRollup {
              contexts(first: %d, after: $after) {
                totalCount
                pageInfo { hasNextPage endCursor }
                nodes {
                  __typename
                  ... on StatusContext { id }
                  ... on CheckRun {
                    id databaseId name conclusion status startedAt completedAt detailsUrl
                    checkSuite { conclusion branch { name } app { databaseId } workflowRun { databaseId file { path } } }
                  }
                }
              }
            }
          }
        }
      }
    }
  }
}""" % PAGE


# Where an App this token is not shown is refused: a check run's suite's App, by its place in the page (decision 0181).
SHOWN_APP = ["repository", "pullRequest", "commits", "nodes", 0, "commit", "statusCheckRollup", "contexts", "nodes"]


def _hidden(errors):
    """The places in the page of the check runs whose App GitHub refused this token, from the answer's errors: a set,
    empty where there are none, or None where any error is another kind, or at another place, which refuses the read."""
    if errors is None or errors == []:
        return set()
    if not isinstance(errors, list):
        return None
    places = set()
    for error in errors:
        path = error.get("path") if isinstance(error, dict) else None
        if not (isinstance(error, dict) and error.get("type") == "FORBIDDEN" and isinstance(path, list)
                and len(path) == len(SHOWN_APP) + 3 and _same(path[:len(SHOWN_APP)], SHOWN_APP)
                and type(path[len(SHOWN_APP)]) is int and path[len(SHOWN_APP) + 1:] == ["checkSuite", "app"]):
            return None
        places.add(path[len(SHOWN_APP)])
    return places


def _same(given: list, place: list) -> bool:
    """Whether `given` is `place` part for part, each of its own type: no false for the commit's 0, nor 0.0."""
    return all(type(a) is type(b) and a == b for a, b in zip(given, place))

def _shown_none(node) -> bool:
    """Whether `node` is a check run whose suite GitHub gives with its App null, as it does where it refused it."""
    if not isinstance(node, dict):
        return False
    suite = node.get("checkSuite")
    return node.get("__typename") == "CheckRun" and isinstance(suite, dict) and "app" in suite and suite["app"] is None


def own_job(details, check_id, run_id) -> bool:
    """Whether `details` is the URL of a job's own check: the job's form, its run's id `run_id` and its own `check_id`.
    GitHub leaves a check a job creates at `/runs/ID`, whatever details it was given (P-35). That is what one forging
    attempt showed and no promise of GitHub's, so anything else, a URL of no form or an id that is none, is not its own."""
    found = JOB.fullmatch(details) if isinstance(details, str) else None
    return bool(found) and all(type(i) is int and i > 0 for i in (check_id, run_id)) \
        and (int(found.group(1)), int(found.group(2))) == (run_id, check_id)


def check(node: dict) -> dict:
    """One check run as `facts/1` holds it; refused when any part GitHub gives cannot be read. Its App is null where
    GitHub gives the suite's App as null: an App this token is not shown, as another App's token is not shown a private
    App (decision 0181). The Kernel never takes a null App for a Lens's."""
    suite = node.get("checkSuite") if isinstance(node.get("checkSuite"), dict) else {}
    shown = suite.get("app", False)
    if shown is None:
        app = None
    else:
        app = shown.get("databaseId") if isinstance(shown, dict) and shown.get("databaseId") is not None else False
    run = suite.get("workflowRun")
    file = run.get("file") if isinstance(run, dict) else None
    if not (run is None or isinstance(run, dict)) or not (file is None or isinstance(file, dict)):
        raise Unanswered("a check run's workflow run cannot be read")
    path = file.get("path") if isinstance(file, dict) else None
    name, status, conclusion, done = node.get("name"), node.get("status"), node.get("conclusion"), node.get("completedAt")
    if not isinstance(name, str) or not name or \
            (app is not None and (not isinstance(app, int) or isinstance(app, bool) or app < 1)):
        raise Unanswered("a check run's name or App cannot be read")
    if path is not None and (not isinstance(path, str) or not path):
        raise Unanswered("a check run's workflow file cannot be read")
    word = conclusion if conclusion is not None else status
    if not isinstance(word, str) or not WORD.fullmatch(word):
        raise Unanswered("a check run's conclusion and status cannot be read")
    if done is not None and not (isinstance(done, str) and TIME.fullmatch(done)):
        raise Unanswered("a check run's completion time cannot be read")
    if (conclusion is None) != (done is None):
        raise Unanswered("a check run that concluded with no time, or has a time and no conclusion")
    # A check of GitHub Actions' not of its own job is read with no file, whatever file its suite names: so it is foreign
    # to a Lens a workflow runs, and the Kernel leaves that Lens unreadable, for the Maintainer, with no new fact. Another
    # App's keeps what its suite names, so one that names a file stays foreign to a Lens no workflow runs (decision 0104).
    own = own_job(node.get("detailsUrl"), node.get("databaseId"), run.get("databaseId") if run else None)
    out = {"name": name, "app_id": app, "workflow": None if app == ACTIONS_APP and not own else path,
           "conclusion": word.lower(), "completed_at": done}
    # Its workflow run's id, null for a check no workflow ran, and its suite's conclusion, null while the suite has not
    # concluded, so that the Kernel can tell a cancelled run's checks from a later run's on the same head
    # (trials/P-65.json, issue 681). QUERY asks both, so GitHub gives both; an answer that leaves one out, as a trial's
    # recorded before QUERY asked it, leaves the field out too, which the Kernel reads as no supersession at all (the
    # Factory Builder's ruling (B)). One given in any form but its own is refused, never read as none.
    if "workflowRun" in suite and (run is None or "databaseId" in run):
        run_id = run["databaseId"] if run else None
        if run is not None and not (type(run_id) is int and run_id > 0):
            raise Unanswered("a check run's workflow run's id cannot be read")
        out["run_id"] = run_id
    if "conclusion" in suite:
        said = suite["conclusion"]
        if said is not None and not (isinstance(said, str) and WORD.fullmatch(said)):
            raise Unanswered("a check run's suite's conclusion cannot be read")
        out["suite_conclusion"] = None if said is None else said.lower()
    return out


def read(transport, pull: dict, kept=None, branches: bool = False) -> dict:
    """The head's check runs and whether they were read whole, whether the pull request is in the merge queue, and
    every page is of the head the pull request's first read named. `kept`, where given, keeps each check run's node as
    GitHub gave it, and the same whole, for reconciliation (`adapters/seen.py`)."""
    # `branches` asks each suite's branch too, which the kept nodes then carry (`adapters/draft_checks.py`): a caller
    # chooses between the port's two queries, and gives it no text.
    runs = []
    found = _read(transport, pull, runs, branches is True)
    if kept is not None:
        kept["check_runs"] = (runs, found["complete"])
    return found


def _read(transport, pull: dict, runs: list, branches: bool) -> dict:
    owner, name = pull["base"]["repo"]["full_name"].split("/")
    found, after, queue, seen, total, ids, cursors = [], None, None, 0, None, [], set()
    while True:
        variables = {"owner": owner, "name": name, "number": pull["number"], "after": after}
        if branches:
            answer = transport.send(request("POST", "/graphql", body={"query": OF_BRANCHES, "variables": variables}))
        else:
            answer = transport.send(request("POST", "/graphql", body={"query": QUERY, "variables": variables}))
        hidden = _hidden(answer["body"].get("errors")) if isinstance(answer["body"], dict) else None
        if answer["status"] != 200 or hidden is None:
            raise Unanswered("the checks' read answered %d" % answer["status"])
        pr = (((answer["body"].get("data") or {}).get("repository") or {}).get("pullRequest")) or {}
        nodes = ((pr.get("commits") or {}).get("nodes")) or []
        commit = (nodes[0] or {}).get("commit") if len(nodes) == 1 and isinstance(nodes[0], dict) else None
        if not isinstance(commit, dict) or commit.get("oid") != pull["head"]["sha"]:
            raise Unanswered("the checks were read of another commit than the head")
        if pr.get("headRefOid") != pull["head"]["sha"]:
            raise Unanswered("the pull request's head moved while its checks were read")
        entry = pr.get("mergeQueueEntry", False)
        if not (entry is None or isinstance(entry, dict)):
            raise Unanswered("the pull request's place in the merge queue cannot be read")
        queue = entry is not None
        rollup = commit.get("statusCheckRollup")
        if hidden and rollup is None:
            raise Unanswered("a check's App was refused, and the rollup gives no check")
        if rollup is None:
            return {"checks": found, "complete": after is None, "queue": queue}
        contexts = rollup.get("contexts") if isinstance(rollup, dict) else None
        page = (contexts or {}).get("pageInfo") if isinstance(contexts, dict) else None
        if not isinstance(contexts, dict) or not isinstance(contexts.get("nodes"), list) or not isinstance(page, dict):
            return {"checks": found, "complete": False, "queue": queue}
        if any(not isinstance(i, int) or not 0 <= i < len(contexts["nodes"]) or not _shown_none(contexts["nodes"][i])
               for i in hidden):
            raise Unanswered("a check's App was refused, and the rollup gives it anyway")
        counted = contexts.get("totalCount")
        total = counted if total is None else total
        for node in contexts["nodes"]:
            if not isinstance(node, dict):
                raise Unanswered("a check of the rollup is not one GitHub gives")
            seen += 1
            ids.append(node.get("id"))
            if node.get("__typename") == "CheckRun":
                found.append(check(node))
                runs.append(node)
            elif node.get("__typename") != "StatusContext":
                raise Unanswered("a context GitHub does not give: %r" % (node.get("__typename"),))
        if page.get("hasNextPage") is False:
            whole = isinstance(total, int) and not isinstance(total, bool) and counted == total and seen == total
            if after is not None:
                whole = whole and all(isinstance(i, str) and i for i in ids) and len(set(ids)) == len(ids)
            return {"checks": found, "complete": whole, "queue": queue}
        if page.get("hasNextPage") is not True or not isinstance(page.get("endCursor"), str) or not page["endCursor"]:
            return {"checks": found, "complete": False, "queue": queue}
        if page["endCursor"] in cursors or not isinstance(total, int) or isinstance(total, bool) or seen >= total:
            return {"checks": found, "complete": False, "queue": queue}
        cursors.add(page["endCursor"])
        after = page["endCursor"]
