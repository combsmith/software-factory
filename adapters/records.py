"""The records port: the Factory's own run records, as the Kernel reads them (design section 3.10, decision 0036).

A record counts only if it is a run of one of the Factory's own Role workflow files, in the Factory repo, from its
default branch, started by a dispatch the pass job's own token made (P-9; decision 0051): a Role's Runs are
dispatched, never scheduled, and a run of any other workflow, branch, repo, event or dispatcher, a fork's pull
request and a person's dispatch among them, is never a Run (decision 0003, I-34). Which item a counted Run is on, its Intent, its Role, its content and its id come
from its run-name alone, `run-name/1`, and the item's type from the Intent. A counted record whose name is not yet a
run-name is unidentified: it is reported by its GitHub id, never dropped, and the list is read once more 5 s later, so
that only what is still unnamed then is reported (decision 0036, rulings 1 and 3).

Every read of the list asks for the default branch's dispatches alone, uncached, and keeps each answer's `date` and
`age` for the pass record, never the Kernel (ruling 4). The list is whole only when each run GitHub counts was read
once, every row readable and every counted run's outcome read (L-53); past `SERVED`, it is read on in slices
(issue 1737). A failed Run has its outcome read from its artifact by
`adapters/artifacts.py`, once the list is final, and for no other Run (decisions 0039 and 0049): one it cannot read
leaves the list not whole, so that no failed Run is ever read as no attempt. The pass reads at most `OUTCOMES` in one
read of the records, the newest first, and one past them leaves the list not whole (issue 1492).

When a Run began is read from its jobs, for a caller that asks (decision 0193): `run_started_at` is the run's
creation even while it waits in its item's lane, and so is a job's `started_at` until the job is `in_progress`, or
`completed` with a runner named (trials/P-64.json). `began_at` is the earliest such start among the latest attempt's
jobs, null for a completed Run none of whose jobs began, and absent where it has not begun or was not read.
"""
from __future__ import annotations

import datetime
import re
import time

from adapters import artifacts
from adapters.github import Unanswered, request
from kernel import issue
from kernel import terms

PAGE = 100           # runs on one page of a workflow's list
SERVED = 1000        # the most runs one slice of a list serves, however many it counts (L-53); past it, read on (issue 1737)
SLICES = 10          # the most slices of one workflow's list read, past which it is not whole (issue 1737): 9,991 runs,
                     # as each later slice gives its bound's run again
BEHIND = 45 * 24 * 60 * 60    # the floor stands at least this far behind now: past GitHub's 30 days of re-runs, which keep a
                              # run's creation, plus every window the pass reads Runs over
LIFE = 35 * 24 * 60 * 60      # how far an opening Run may predate its pull request: GitHub's ceiling on one workflow run,
                              # every queue and approval in it, counted from the run's creation (issue 1792). A run
                              # re-run late in its 30 days is not covered if GitHub counts per attempt (issue 1818)
WAIT = 5             # seconds before the one second read of a list holding an unidentified Run (decision 0036)
JOBS = 50            # the most Runs whose jobs one read of the records asks for (decision 0193)
OUTCOMES = 100       # the most failed Runs whose outcome one read of the records asks for, the newest first (issue 1492)
READ = "outcome_read"    # on a failed Run whose outcome, none, was read whole or kept as none (issue 1492)
NAME = re.compile(r"sf ([A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100})#([1-9][0-9]{0,8}) ([a-z][a-z-]{0,60}[a-z]) "
                  r"([a-z][a-z-]{0,60}[a-z]) (sha256:[0-9a-f]{4,64}) (r_[0-9A-Z]{6,26})")
# The Intents a pull request's Runs carry, as kernel/decide.py admits them, and an issue's, as kernel/issue.py counts
# them (issue 2689). A name with any other Intent cannot be placed on an item: its row cannot be read.
ON_PULL_REQUEST = {"review-change", "fix-findings", "adjudicate-findings", terms.ISSUE_APPROVAL, terms.RESOLVE_THREAD,
                   terms.ENQUEUE_MERGE, terms.DEQUEUE_MERGE}
ON_ISSUE = set(issue.INTENTS) | {terms.IMPLEMENT, terms.MARK_READY}
# GitHub's words for a run that has not started, and how each ends, as the run record holds them. A Run whose job never
# started, `startup_failure`, ran no Role and left no outcome: it is read as `cancelled`, no attempt, and the Run ceiling
# bounds it (decision 0049, issue 286), never as `failure`, which with no outcome is an attempt. A first attempt
# `skipped`, as the entry shim's `if:` may leave it, ran no Role either and reads the same; `_record` reads any later
# attempt otherwise (decision 0111). A word not here would leave the list not whole for as long as GitHub serves the
# row, and admit nothing anywhere.
NOT_STARTED = {"queued", "waiting", "requested", "pending"}
JOB_STATUSES = NOT_STARTED | {"in_progress", "completed"}     # a job's, as a run's: any other cannot be read
CONCLUSIONS = {"success": "success", "failure": "failure", "startup_failure": "cancelled", "cancelled": "cancelled",
               "skipped": "cancelled", "timed_out": "timed_out"}
FRESH = {"Cache-Control": "no-cache"}
# What an outcome says beside its fault, each a field of the run record, and of what kind (`engines`).
SAID = (("engine_started", bool), ("github_reset", int))
# The fault of a Run GitHub limited: only its reset is kept.
GITHUB_CAPACITY = "github_capacity"
# The faults an outcome names, as `outcome/1` holds them: one of these, once read, is that attempt's for good.
CONCLUDED = {"item", "capacity", "github_capacity", "environment", "superseded", "person"}
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
HTTP_DATE = re.compile(r"(Mon|Tue|Wed|Thu|Fri|Sat|Sun), ([0-9]{2}) ([A-Z][a-z]{2}) ([0-9]{4}) "
                       r"([0-9]{2}:[0-9]{2}:[0-9]{2}) GMT")
TIME = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")


def named(name: str):
    """A run-name read into the run record's item, Intent, Role, content id and Run id, or None if it is not one, or
    names an Intent no Lifecycle runs. An issue's Intents run on an issue, a pull request's on a pull request."""
    found = NAME.fullmatch(name) if isinstance(name, str) else None
    if not found:
        return None
    repo, number, intent, role, content, run = found.groups()
    if any(part in (".", "..") for part in repo.split("/")):
        return None
    kind = "issue" if intent in ON_ISSUE else "pull_request" if intent in ON_PULL_REQUEST else None
    if kind is None:
        return None
    return {"run": run, "item": {"repo": repo, "type": kind, "number": int(number)}, "intent": intent, "role": role,
            "content_id": content}


def _http_date(text: str) -> str:
    """An HTTP date, as RFC 1123 writes it, in the pass record's form; read by hand, so no locale can change it."""
    found = HTTP_DATE.fullmatch(text) if isinstance(text, str) else None
    if not found or found.group(3) not in MONTHS:
        raise Unanswered("a read of the run records has no date that can be read")
    _, day, month, year, clock = found.groups()
    when = "%s-%02d-%sT%sZ" % (year, MONTHS.index(month) + 1, day, clock)
    try:
        datetime.datetime.strptime(when, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        raise Unanswered("a read of the run records has no date that can be read") from None
    return when


def read_at(answer: dict) -> dict:
    """The answer's date and age, as the pass record keeps them; one that cannot be read is refused."""
    headers = answer.get("headers") or {}
    age = str(headers.get("age", "0"))
    if not age.isdigit() or not age.isascii():
        raise Unanswered("a read of the run records has an age that is not a count of seconds")
    return {"read": "runs", "date": _http_date(headers.get("date")), "age": int(age)}


def floor(created, now: str, runs=()):
    """Where a read of the run list may stop (issue 1742): the earliest of `now` less `BEHIND`, the items' creations,
    `created`, each less `LIFE`, and the Runs', `runs`, as they are. None, a full read, where any is no time."""
    created, runs = list(created), list(runs)
    if not _time(now) or not all(_time(c) for c in created + runs):
        return None
    try:
        return min([_less(now, BEHIND)] + [_less(c, LIFE) for c in created] + runs)
    except OverflowError:
        return None


def _less(when: str, seconds: int) -> str:
    return (datetime.datetime.strptime(when, "%Y-%m-%dT%H:%M:%SZ") - datetime.timedelta(seconds=seconds)).isoformat() + "Z"


def _list(transport, repo: str, workflow: str, branch: str, per_page: int, floor=None) -> tuple:
    """Every dispatch of one workflow file from the default branch, each id once, newest first. Past `SERVED`, the next
    slice is the runs created at or before the last slice's oldest second (issue 1737). Whole only if each slice was,
    and the ids number the first count."""
    base = "/repos/%s/actions/workflows/%s/runs?branch=%s&event=workflow_dispatch&per_page=%d" % (
        repo, workflow, branch, per_page)
    rows, reads, seen, first, bound = [], [], set(), None, None
    # A run dispatched after the first slice is newer than every bound and outside the first count: the next pass reads it.
    for _ in range(SLICES):
        url = base if bound is None else base + "&created=%3C%3D" + bound
        got, count, whole = _slice(transport, url, workflow, per_page, reads, floor)
        first = count if first is None else first
        if _crosses(got, floor):
            older = base.replace("per_page=%d" % per_page, "per_page=1") + "&created=%3C" + floor
            return _below(transport, older, got, rows, reads, seen, first, whole and len(got) <= count, floor)
        ids = [_id(row) for row in got]
        rows += [row for row, i in zip(got, ids) if i is None or i not in seen]
        seen.update(ids)
        if not whole or len(got) != min(count, SERVED) or len(set(ids)) != len(got):
            return rows, reads, False
        if count <= SERVED:
            return rows, reads, len(seen) == first
        # Inclusive, so a run of that second not yet served is read; a bound that is no time, or does not move, ends it.
        created = [row.get("created_at") if isinstance(row, dict) else None for row in got]
        if not all(_time(c) for c in created) or (bound is not None and not min(created) < bound):
            return rows, reads, False
        bound = min(created)
    return rows, reads, False


def _id(row):
    """A row's id if it is a whole number, else None, so an odd id is never hashed; `_record` leaves its row not
    whole."""
    found = row.get("id") if isinstance(row, dict) else None
    return found if isinstance(found, int) and not isinstance(found, bool) else None


def _crosses(rows: list, floor) -> bool:
    """Whether any of `rows` was created before `floor`, or has no creation to tell; never with no floor."""
    return floor is not None and any(not (isinstance(row, dict) and _time(row.get("created_at")))
                                     or row["created_at"] < floor for row in rows)


def _below(transport, url: str, got: list, rows: list, reads: list, seen: set, first: int, whole: bool, floor: str):
    """A walk ended at the page crossing `floor`, its older rows dropped. Whole if the slice was, with times and ids
    once, and the ids kept and the count read from `url`, with a run before `floor`, number the first."""
    if not all(isinstance(row, dict) and _time(row.get("created_at")) for row in got):
        return rows, reads, False
    once = len({_id(row) for row in got}) == len(got)
    got = [row for row in got if row["created_at"] >= floor]
    ids = [_id(row) for row in got]
    rows += [row for row, i in zip(got, ids) if i is None or i not in seen]
    seen.update(ids)
    if not whole or not once:
        return rows, reads, False
    try:
        answer = transport.send(request("GET", url, headers=FRESH))
        if answer["status"] != 200 or not isinstance(answer["body"], dict):
            return rows, reads, False
        reads.append(read_at(answer))
    except Unanswered:
        return rows, reads, False
    older, under = answer["body"].get("total_count"), answer["body"].get("workflow_runs")
    return rows, reads, type(older) is int and older >= 0 and len(seen) + older == first \
        and isinstance(under, list) and len(under) == min(older, 1) and all(
            isinstance(row, dict) and _time(row.get("created_at")) and row["created_at"] < floor for row in under)


def _slice(transport, url: str, workflow: str, per_page: int, reads: list, floor=None) -> tuple:
    """`(rows, count, whole)` of one slice, each page stamped into `reads`: whole only if every page was a list and
    gave the first page's count."""
    rows, page, count, whole = [], 1, None, True
    while True:
        answer = transport.send(request("GET", url if page == 1 else "%s&page=%d" % (url, page), headers=FRESH))
        if answer["status"] != 200 or not isinstance(answer["body"], dict):
            raise Unanswered("the runs of %s answered %d" % (workflow, answer["status"]))
        reads.append(read_at(answer))
        listed, total = answer["body"].get("workflow_runs"), answer["body"].get("total_count")
        if not isinstance(listed, list) or not isinstance(total, int) or isinstance(total, bool) or total < 0:
            return rows, len(rows) if count is None else count, False
        count = total if count is None else count
        whole = whole and total == count
        rows += listed
        if not listed or len(rows) >= count or len(listed) < per_page or len(rows) >= SERVED or _crosses(listed, floor):
            return rows, count, whole
        page += 1


def _record(row: dict, repo: str, branch: str, roles: set, dispatcher: tuple):
    """`(record, unidentified)` for one listed run: a record for a counted run its name names, its id, its record's
    creation and its status for a counted run its name does not yet, and neither for a run that does not count. None
    for a row that cannot be read."""
    if not isinstance(row, dict) or not isinstance(row.get("id"), int) or isinstance(row.get("id"), bool):
        return None
    path, _, ref = str(row.get("path", "")).partition("@")
    # None is no one's and counts no run; any other value that is no object cannot be read (issue 2262).
    actor, home, head = ({} if row.get(key) is None else row.get(key) for key in ("actor", "repository", "head_repository"))
    if not (isinstance(actor, dict) and isinstance(home, dict) and isinstance(head, dict)):
        return None
    # A value the test below reads, given and of a type GitHub does not give it, cannot be read (issue 2266).
    texts = (row.get("path"), row.get("event"), row.get("head_branch"), home.get("full_name"), head.get("full_name"),
             actor.get("type"))
    if not (all(_given_as(value, str) for value in texts) and _given_as(actor.get("id"), int)):
        return None
    counted = (path in roles and ref in ("", "refs/heads/" + branch) and row.get("event") == "workflow_dispatch"
               and row.get("head_branch") == branch
               and home.get("full_name") == repo
               and head.get("full_name") == repo
               and (actor.get("id"), actor.get("type")) == dispatcher)
    if not counted:
        return (None, None)
    status = row.get("status")
    status = "queued" if isinstance(status, str) and status in NOT_STARTED else status
    if status not in ("queued", "in_progress", "completed"):
        return None
    parts = named(row.get("name"))
    if parts is None:
        # Its record's creation and its status, from which the Kernel reads how long it has gone unnamed and whether
        # it may be running on an item now (issue 270).
        created = row.get("created_at")
        try:
            datetime.datetime.strptime(str(created), "%Y-%m-%dT%H:%M:%SZ")
        except ValueError:
            return None
        return (None, {"run": str(row["id"]), "created_at": created, "status": status})
    conclusion = row.get("conclusion")
    attempt = row.get("run_attempt")
    if status == "completed":
        if not isinstance(conclusion, str) or conclusion not in CONCLUSIONS:
            return None
        # The shim's `if:` runs a first attempt alone, and the list shows only the latest attempt (P-27): a row `skipped`
        # on any other may be a Run that ran and died, so it is an attempt, its outcome read as any failed Run's. Read as
        # no attempt, a person's re-run would erase the attempts a Hold stands on (decision 0111).
        first = isinstance(attempt, int) and not isinstance(attempt, bool) and attempt == 1
        never_ran = conclusion if conclusion == "startup_failure" or (conclusion == "skipped" and first) else None
        conclusion = "failure" if conclusion == "skipped" and not first else CONCLUSIONS[conclusion]
    elif conclusion is not None:
        return None
    started = row.get("run_started_at") or row.get("created_at")
    try:
        datetime.datetime.strptime(str(started), "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        return None
    record = dict(parts, status=status, conclusion=conclusion, outcome=None, started_at=started)
    # What `cancelled` alone cannot say: GitHub started no job, in its own word, since the two have different remedies. A
    # person's cancel and a concurrency group's say nothing here, so only this counts toward the automatic pause (0116).
    if status == "completed" and never_ran:
        record["never_ran"] = never_ran
    # When it ended, from which GitHub's limit is waited out (issue 838): never before it started.
    if status == "completed" and _time(row.get("updated_at")) and row["updated_at"] >= started:
        record["ended_at"] = row["updated_at"]
    # When it was dispatched, which a re-run keeps, and whether the pass job's own token re-ran it: reconciliation reads
    # the dispatch by the one, and a re-run by that token as a write no Effect records (decision 0063).
    created = row.get("created_at")
    try:
        datetime.datetime.strptime(str(created), "%Y-%m-%dT%H:%M:%SZ")
        record["dispatched_at"] = created
    except ValueError:
        pass
    # An attempt, or a re-run's re-runner, GitHub gives none of that can be read is null: reconciliation cannot tell.
    again = row.get("triggering_actor") if isinstance(row.get("triggering_actor"), dict) else {}
    if not (isinstance(attempt, int) and not isinstance(attempt, bool) and attempt >= 1):
        record["rerun_by_dispatcher"] = None
    elif attempt > 1:
        told = isinstance(again.get("id"), int) and not isinstance(again.get("id"), bool) and again["id"] > 0 \
            and again.get("type") in ("User", "Bot")
        record["rerun_by_dispatcher"] = (again["id"], again["type"]) == dispatcher if told else None
    return (record, None)


def _given_as(value, kind: type) -> bool:
    """Whether `value` is none, or of `kind`, a bool never an int: what a run's list may give for a value it names."""
    return value is None or isinstance(value, kind) and not isinstance(value, bool)


def _time(value) -> bool:
    """Whether `value` is a UTC time to the second on a day the calendar has, as a run record holds one."""
    if not (isinstance(value, str) and TIME.fullmatch(value)):
        return False
    try:
        datetime.datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        return False
    return True


def _began(transport, repo: str, github_id: int, attempt, done: bool) -> tuple:
    """`(found, whole)` from one read of a run's jobs, uncached: `found` is `{"began_at": time}`, the earliest start among the jobs
    that are in progress, or completed with a runner named; `{"began_at": None}` for a run that is `done`, every job
    of it completed and none begun; and `{}` where it has not begun yet or cannot be read. A job that waits gives its
    creation as its start, and one cancelled or skipped while it waited ends with no runner (P-64, P-44): neither is
    a start. Not whole: an answer that is no list of every job counted, each once, of the attempt the list gave, its runner a name or none, and in a
    status GitHub gives a job, a start that is no time, or a job not yet completed of a run that is, which an answer
    older than the list would give."""
    answer = transport.send(request("GET", "/repos/%s/actions/runs/%d/jobs?per_page=%d" % (repo, github_id, PAGE),
                                    headers=FRESH))
    body = answer["body"] if answer["status"] == 200 and isinstance(answer["body"], dict) else {}
    jobs = body.get("jobs")
    if not isinstance(jobs, list) or type(body.get("total_count")) is not int or body["total_count"] != len(jobs) \
            or len({str(j.get("id")) for j in jobs if isinstance(j, dict)}) != len(jobs) \
            or type(attempt) is not int or any(not isinstance(j, dict) or type(j.get("run_attempt")) is not int
                                               or type(j.get("id")) is not int
                                               or j["run_attempt"] != attempt for j in jobs):
        return {}, False
    if any(not isinstance(j.get("status"), str) or j["status"] not in JOB_STATUSES
           or not isinstance(j.get("runner_name"), (str, type(None)))
           or (done and j["status"] != "completed") for j in jobs):
        return {}, False
    starts = [j.get("started_at") for j in jobs if j.get("status") == "in_progress"
              or (j.get("status") == "completed" and isinstance(j.get("runner_name"), str) and j["runner_name"] != "")]
    if not all(_time(start) for start in starts):
        return {}, False
    if starts:
        return {"began_at": min(starts)}, True
    return ({"began_at": None} if done else {}), True


def begun(previous: list) -> dict:
    """When each Run began, as the pass records before this one read it from its jobs, by its Run id and when its
    attempt started: the last two at most, and the earlier's word only for a Run the later does not list. A time is
    kept for any Run, since a job's start stands once given (P-64), and null for a completed Run alone, whose jobs
    change no more. A key a record lists twice, with a beginning or without, is kept from neither listing, and
    nothing from what lists no runs: the pass's entry hands it `pass/1` records alone, each from before its pass. A
    re-run starts again, at another time, and is asked afresh."""
    def read(record) -> tuple:
        runs_ = record.get("runs") if isinstance(record, dict) else None
        if not isinstance(runs_, list):
            return {}, []
        found, listed = {}, []
        for r in runs_:
            key = (r.get("run"), r.get("started_at")) if isinstance(r, dict) else (None, None)
            if not all(isinstance(part, str) for part in key):
                continue
            listed.append(key)
            if "began_at" in r and (_time(r["began_at"]) or (r["began_at"] is None and r.get("status") == "completed")):
                found[key] = r["began_at"]
        return {key: found[key] for key in found if listed.count(key) == 1}, listed
    kept = {}
    for record in (list(previous[-2:]) if isinstance(previous, list) else []):
        found, listed = read(record)
        kept = {key: kept[key] for key in kept if key not in listed}
        kept.update(found)
    return kept


def known(previous: list) -> dict:
    """The outcomes the pass records before this one read, each by its Run id and when its attempt started, from the
    records `controller/pass_.earlier` placed before the pass, held to `pass/1` by `controller/reads.previous_records`,
    the Factory's own, last two at most (#285's ruling).

    An outcome is written once, by its attempt's final step, so one that named a fault is that attempt's for good; a
    re-run starts again, at another time, and is read afresh. A Run that left none is kept as none only once two passes
    in a row read none for that attempt and each read its list whole, its count of active Runs a count, or marks it
    `outcome_read`, read whole for that Run alone: a list read short may have read none where there was one, and an
    outcome GitHub listed late is read the pass after. A record before the mark is read by the list alone. A key
    either record lists twice is kept by neither; both are `pass/1` records. A fault the earlier read is kept where the
    later does not list its Run, so one failed list read costs no reads again; two in a row still do (issue 1628)."""
    def read(record) -> tuple:
        runs_ = record.get("runs") if isinstance(record, dict) else None
        if not isinstance(runs_, list):
            return {}, None
        context = record.get("context") if isinstance(record.get("context"), dict) else {}
        whole = type(context.get("active_runs")) is int
        found, listed = {}, []
        for r in runs_:
            if not (isinstance(r, dict) and isinstance(r.get("run"), str) and isinstance(r.get("started_at"), str)):
                continue
            listed.append((r["run"], r["started_at"]))
            outcome = r.get("outcome")
            if not (r.get("status") == "completed" and r.get("conclusion") not in (None, "success")
                    and (outcome in CONCLUDED if isinstance(outcome, str)
                         else outcome is None and (whole or r.get(READ) is True))):
                continue
            found[(r["run"], r["started_at"])] = outcome
        return {k: v for k, v in found.items() if listed.count(k) == 1}, listed
    records_ = list(previous[-2:]) if isinstance(previous, list) else []
    last, listed = read(records_[-1]) if records_ else ({}, [])
    before = read(records_[-2])[0] if len(records_) == 2 else {}
    faults = {k: v for k, v in before.items() if v is not None and k not in listed} if listed is not None else {}
    return {**faults, **{k: v for k, v in last.items() if v is not None or (k in before and before[k] is None)}}


def engines(previous: list) -> dict:
    """What each Run's outcome said beside its fault, by its Run id and when its attempt started: whether its Engine
    step started (issue 757), and when GitHub's limit resets (issue 838): the last record's word, or the one before's
    for a Run the last does not list, taken only beside an outcome `known` keeps. Only a true or a false is kept of the
    one, and a whole number of the other. A key a record lists twice is not kept."""
    def said_in(record) -> tuple:
        rows = record.get("runs") if isinstance(record, dict) else None
        if not isinstance(rows, list):
            return {}, None
        said, keys = {}, []
        for row in rows:
            key = (row.get("run"), row.get("started_at")) if isinstance(row, dict) else (None, None)
            if not (isinstance(key[0], str) and isinstance(key[1], str)):
                continue
            keys.append(key)
            told = {name: row[name] for name, kind in SAID if type(row.get(name)) is kind}
            if told:
                said[key] = told
        return {key: told for key, told in said.items() if keys.count(key) == 1}, keys
    if not (isinstance(previous, list) and previous):
        return {}
    said, listed = said_in(previous[-1])
    before = said_in(previous[-2])[0] if len(previous) > 1 and listed is not None else {}
    return {**{key: told for key, told in before.items() if key not in listed}, **said}


REVIEWING = "review-change"
ADVISED = ("advisory_asks", "advisory_cost_usd")
ATTEMPT = "advisory_attempt"    # a review re-run's attempt, which run-record/1 holds from 2 to ATTEMPTS
ATTEMPTS = 100
COSTS = 50           # the most Runs whose advisory cost one read of the records asks for (decision 0224), as JOBS is
DAY = len("2026-01-01")


def _numbered(attempt):
    """The attempt GitHub numbers a Run's latest, from 1 to ATTEMPTS, or None where it gives none that can be read."""
    return attempt if type(attempt) is int and 1 <= attempt <= ATTEMPTS else None


def _touched(record: dict, day: str) -> bool:
    """Whether a finished Run ran on `day`: on its start's, its end's or one between them (the Solution Architect,
    2026-11-27: a Run across midnight counts on both). One whose end GitHub gave none of may have ended on any day since
    its start, as the ceiling counts it, so it is read on each."""
    return record["started_at"][:DAY] <= day <= record.get("ended_at", day)[:DAY]


def advised(previous: list) -> dict:
    """What the pass records before this one read of each review Run's advisory cost, by its Run id, when its attempt
    started and the attempt's number, a first where the row names none (decision 0224): the two fields as the row holds them, from the last two records at most, and the
    earlier's word only for a Run the later does not list, as `begun` keeps a beginning. A row that holds a count of
    asks was read from its file, and a Run's cost is written once, so it is not read again. A row that holds a null
    cost and no count read no file where one could be: it is kept as none only once two records in a row say so, as
    `known` keeps an outcome that is not there, since GitHub may list an artifact a little after its Run ends. A key a
    record lists twice is kept from neither listing, and nothing is kept from what lists no runs."""
    def costs_in(one) -> tuple:
        rows = one.get("runs") if isinstance(one, dict) else None
        said, named_ = {}, []
        for row in rows if isinstance(rows, list) else []:
            attempt = (row.get("run"), row.get("started_at"), row.get(ATTEMPT, 1)) if isinstance(row, dict) else (None,) * 3
            if type(attempt[0]) is not str or type(attempt[1]) is not str or _numbered(attempt[2]) is None:
                continue
            named_.append(attempt)
            if ADVISED[1] in row:
                said[attempt] = {name: row[name] for name in ADVISED if name in row}
        return {attempt: cost for attempt, cost in said.items() if named_.count(attempt) == 1}, named_
    costs, absent = {}, {}
    for one in (previous[-2:] if isinstance(previous, list) else []):
        read_, named_ = costs_in(one)
        costs = {attempt: cost for attempt, cost in costs.items() if attempt not in named_}
        none = {attempt: cost for attempt, cost in read_.items() if ADVISED[0] not in cost}
        costs.update({attempt: cost for attempt, cost in read_.items() if attempt not in none})
        costs.update({attempt: cost for attempt, cost in none.items() if attempt in absent})   # the second record in a row
        absent = none
    return costs


def runs(transport, repo: str, branch: str, workflows: list, dispatcher: tuple, per_page: int = PAGE,
         sleep=time.sleep, kept=None, began=None, of=None, on=None, engines=None, advised=None, day=None,
         most=None, *, floor=None, outcomes=True) -> dict:
    """The run records of the Factory's Role workflows, the ids of counted Runs not yet named, whether the list was
    read whole, and each read's date and age for the pass record. `dispatcher` is the pass job's own token's account,
    by its id and type, `(id, "Bot")`: only a run it dispatched is a Run.

    `outcome` is the fault a completed Run that did not succeed names in its artifact, null otherwise, as for one
    that left or named none. `kept` is what `known` read from the pass records before: an outcome held there is not
    read again, for a row that names when its attempt started, and once in this list, whatever its status. Of the
    rest, `most`, the pass's `OUTCOMES`, are read, the newest by their start, the higher GitHub id first where two
    start at once, and a Run `kept` could never hold last; any older has a null outcome, no `outcome_read`, and leaves the list not whole, so a pass with no
    record before it works the list off over a few passes. None reads all of them, as the Harness reads its item's
    Runs: a Run there keeps nothing from one read to the next, so a cap would never be worked off. `outcome_read` marks
    a none read whole or kept, for `known` to keep it although the list was not whole. Each outcome read is stamped
    beside the list's reads, `read` `outcome`: one stamp for each Run's read, its artifacts listed and, where an
    outcome is listed, downloaded, so the pass record says how many outcomes a pass read. `github_ids` names each Run
    id's GitHub runs, which no run record holds, so that `adapters/applied.py` reads a Run's `applied/1` by the one
    GitHub run its name names (issue 338). Nothing calls `known` until
    the pass's entry, the effects port's next part (#193), hands it the records it placed.

    `engine_started`, where a failed Run's outcome says it, is whether its Engine step started, and `github_reset` when
    GitHub's limit resets; `engines` is what `engines` read of them from the pass records before, kept with an outcome
    `kept` holds (issues 757 and 838). A reset beside any other fault is
    not kept. `ended_at` is when a completed Run ended, GitHub's `updated_at`, where it is no earlier than its start.

    `began` is what `begun` read from the pass records before, and None asks no job: no record then says when it
    began. Given, each Run in progress or completed has its jobs read for `began_at` (`_began`), but one `began`
    holds, for a row that names when its attempt started, once in this list. A Run past the `JOBS` asked, or whose
    jobs cannot be read, has no `began_at` and leaves the list not whole. `of`, a list of items, bounds the asking
    to their Runs: another item's Run is not asked, says what `began` holds of it and no more, and leaves the list
    whole. The pass hands the open pull requests, so what it asks is its live work, not the list's history
    (decision 0196). `on`, an item, asks that item's Runs alone, as an act reading its own item again does, and all
    of them: a Run keeps nothing from one read to the next, so a cap on its item's Runs would never be worked off."""
    kept, engines, advised = kept or {}, engines or {}, advised or {}
    roles = {".github/workflows/%s" % name for name in workflows}
    # A `floor` ends the list's read there (issue 1742); one that is no time reads it whole.
    floor = floor if _time(floor) else None

    def read() -> tuple:
        records, unnamed, reads, whole, failed, ran = [], [], [], True, [], []
        attempts, ids = {}, {}
        for workflow in workflows:
            rows, got, complete = _list(transport, repo, workflow, branch, per_page, floor)
            reads += got
            whole = whole and complete
            for row in rows:
                found = _record(row, repo, branch, roles, dispatcher)
                if found is None:
                    whole = False
                    continue
                record, unidentified = found
                if record is not None:
                    records.append(record)
                    # A review re-run's record names its attempt, queued or not, whatever the day (decision 0224).
                    if record["intent"] == REVIEWING and _numbered(row.get("run_attempt")) != 1:
                        record[ATTEMPT] = _numbered(row.get("run_attempt"))
                    key = (record["run"], record["started_at"])
                    attempts[key] = attempts.get(key, 0) + 1
                    ids.setdefault(record["run"], []).append(row["id"])
                    if record["status"] == "completed" and record["conclusion"] != "success":
                        failed.append((record, row["id"], bool(row.get("run_started_at"))))
                    if record["status"] != "queued":
                        ran.append((record, row["id"], row.get("run_attempt"), bool(row.get("run_started_at"))))
                if unidentified is not None:
                    unnamed.append(unidentified)
        return records, unnamed, reads, whole, [(r, i, timed and attempts[(r["run"], r["started_at"])] == 1)
                                                for r, i, timed in failed], ids, [
            (r, i, attempt, timed and attempts[(r["run"], r["started_at"])] == 1) for r, i, attempt, timed in ran]

    records, unnamed, reads, whole, failed, ids, ran = read()
    if unnamed:
        sleep(WAIT)
        records, unnamed, again, whole, failed, ids, ran = read()
        reads += again
    # What was kept is not asked again, and does not count: of the rest, the newest are asked, in the list's order. A
    # Run that can never be kept, its start unnamed or its key listed twice, is asked after the rest, so that it never
    # holds the cap from a Run that can.
    held = {n: kept[(record["run"], record["started_at"])] for n, (record, _, keyed) in enumerate(failed)
            if keyed and (record["run"], record["started_at"]) in kept}
    fresh = [n for n in range(len(failed)) if n not in held]
    asking = set(sorted(fresh, key=lambda n: (failed[n][2], failed[n][0]["started_at"], failed[n][1]),
                        reverse=True)[:most])
    # `outcomes` False, as a closed item's read for the outcome job (decision 1994), asks none: each is then null and
    # unread, so that list never reaches `known` or a pass record.
    for n, (record, github_id, keyed) in enumerate(failed if outcomes else ()):
        if n in held:
            record["outcome"] = held[n]
            record.update(engines.get((record["run"], record["started_at"]), {}))
            if record["outcome"] is None:
                record[READ] = True
            continue
        if n not in asking:
            whole = False
            continue
        told, reset = [], []
        record["outcome"], read_whole = artifacts.outcome(
            transport, repo, github_id, record["run"],
            lambda answer: reads.append(dict(read_at(answer), read="outcome")), told, reset)
        if told:
            record["engine_started"] = told[0]
        if reset and record["outcome"] == GITHUB_CAPACITY:
            record["github_reset"] = reset[0]
        if record["outcome"] is None and read_whole:
            record[READ] = True
        whole = whole and read_whole
    asked = 0
    for record, github_id, attempt, keyed in ran if began is not None else []:
        if on is not None and record["item"] != on:
            continue
        if keyed and (record["run"], record["started_at"]) in began:
            record["began_at"] = began[(record["run"], record["started_at"])]
            # Null is a completed Run's alone: a list that gives the Run as running still asks its jobs again.
            if record["began_at"] is not None or record["status"] == "completed":
                continue
            del record["began_at"]
        if of is not None and record["item"] not in of:
            continue
        if asked == JOBS:
            whole = False
            continue
        asked += 0 if on is not None else 1     # one item's Runs are all asked: a Run keeps nothing to work a cap off
        found, answered = _began(transport, repo, github_id, attempt, record["status"] == "completed")
        record.update(found)
        whole = whole and answered
    # What each finished review Run of the day says its advisory reads cost (decision 0224): one small file, read once.
    # `day` is the UTC date of the pass's `now`, and None reads none. Nothing here makes the list less than whole or
    # ends the pass: what is not known the pass counts at its worst case. At most COSTS are asked for in one read. A
    # review re-run's record names its attempt, as read above, so that each before it counts the worst case, and null
    # where GitHub gives none that can be read, which counts as many as a Run may have (the Solution Architect, 2026-11-27).
    costs = 0
    for record, github_id, attempt, keyed in ran if day is not None else []:
        if record["status"] != "completed" or record["intent"] != REVIEWING or not _touched(record, day) \
                or _numbered(attempt) is None:
            continue
        if "never_ran" in record and attempt == 1:
            # Its one attempt ran no step, so it asked no reader: nothing to read, and nothing spent. A later attempt
            # that never ran says nothing of the ones before it, which may have asked: that Run is read as any other.
            record[ADVISED[0]] = 0
            continue
        if keyed and (record["run"], record["started_at"], attempt) in advised:
            record.update(advised[(record["run"], record["started_at"], attempt)])
            continue
        if costs == COSTS:
            continue
        costs += 1
        try:
            cost, read_whole = artifacts.advice_cost(
                transport, repo, github_id, record["run"], attempt,
                lambda answer: reads.append(dict(read_at(answer), read="advice_cost")))
        except Unanswered:
            # GitHub is not answering for artifacts: no more are asked for in this read, so that no pass waits out a
            # timeout for each of fifty. The Runs after it still take what was kept of them.
            costs = COSTS
            continue
        if cost is not None:
            record[ADVISED[0]], record[ADVISED[1]] = cost["asks"], cost["cost_usd"]
        else:
            # None, or no cost: counted at the worst case, and not asked for again once two passes in a row say so.
            record[ADVISED[1]] = None
    return {"runs": records, "unidentified": unnamed, "complete": whole, "reads": reads, "github_ids": ids}
