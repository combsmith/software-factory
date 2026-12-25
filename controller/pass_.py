"""One pass of the Controller, as a function of what it read (design sections 2.3, 3.4 and 7.3, issue 193).

`run(reads, config, now, previous, mint)` builds the context from the reads, asks the Kernel about every item through
its entry points, and returns the pass record, the Runs to dispatch, each named by its run-name, the acts to make,
the view's three files, the alerts, and whether to start a successor. It decides nothing itself: every Decision is the
Kernel's, and what it reports of the Factory's own health is read from the reads and the pass records. It writes
nothing and reads no clock: `now` is given, and so is `mint`, which gives each new id. What it returns is written by the
workflows and the effects port. Every document it returns is validated against its schema, and one that is not valid
is refused whole, so that nothing is dispatched from a pass that cannot be replayed.

`reads` holds what the ports gave, as data:
- `started`: the run that started this pass, `{"event", "actor": {"id", "type"} or None, "attempt"}`, the attempt a
  whole number;
- `pause`: `FACTORY_PAUSED` as GitHub holds it, `{"org": value, "repos": {repo: value}}`, None where it is not set; a
  scope missing is one that was not read;
- `records`: what `adapters.records.runs` returned, or None if it raised;
- `pull_requests` and `issues`: `[{"facts", "title"}]`, the title beside the facts and never in them;
- `issue_apps_unreadable`: true where the issues' configuration names the queue App or a Lens's App as an issue's App
  (`controller/__main__.py`'s `reader`): no issue is decided, and the pass raises it as an alert (issue 901);
- `facts_reads`: each facts read's `{"date", "age"}`;
- `usage`: what was read of the window's job-minutes and GraphQL points, by `factory_job_minutes`, `org_job_minutes`
  and `graphql_points_peak_hour`, each missing until a port reads it;
- `seen`: what `adapters/seen.py` read of each Factory identity's writes, `seen/1`, or None;
- `effects`: the Effects recorded in the window, `{"applied": [applied/1], "written": [written/1], "whole"}`, or None;
  reconciliation matches the one to the other (`controller/reconcile.py`, decision 0061).

`config` holds `kernel`, the Kernel's configuration, which the issues' Kernel is given with each App named as REST spells
its Bot (`issue_config`); `lifecycles`, each Work item's; `feed`, `config/feed.json`;
`controller`, `config/controller.json`; and `release`, the Release that runs. `previous` is the pass records before this
one, or None if they could not be read; a list holding a record that is not a `pass/1` is read as None.
"""
from __future__ import annotations

import copy
import datetime
import re

from adapters import daily as daily_, keyword_spans
from controller import advisory as advisory_
from controller import credentials as credentials_
from controller import feed as feed_
from controller import health as health_
from controller import reads as reads_
from controller import reconcile as reconcile_
from controller import writes as writes_
from controller.shared import Refused, checked, key, moment, seconds, text
from kernel import decide as pull_request
from kernel import issue
from kernel import terms as t

# A head commit, as `pass/1` holds one.
COMMIT = re.compile(r"[0-9a-f]{40}")

# What started a pass, by the run that started it (decision 0043). Any other event is the relay's public one.
SCHEDULE, OWN_REPO, DISPATCHED = "schedule", "workflow_run", "workflow_dispatch"
# FACTORY_PAUSED, read exactly as GitHub holds a variable: any other value is unreadable (L-58).
PAUSED, NOT_PAUSED = "true", "false"
CAPACITY, ENVIRONMENT = health_.CAPACITY, health_.ENVIRONMENT
# A Run GitHub limited, and the moment its reset counts from, in seconds since (decision 1269).
GITHUB_CAPACITY = "github_capacity"
EPOCH = "1970-01-01T00:00:00Z"
NOT_RUN = "not_run"
NEVER_STARTED = "runs_never_started"
ISSUE_APPS = reads_.ISSUE_APPS
# The alert each issue left out for want of a read raises, once a pass: the budget spent, and the list read short.
ISSUE_ALERTS = {reads_.BUDGET: "issue_budget_spent", reads_.UNLISTED: "issue_list_unreadable"}
__all__ = ["Refused", "run", "rebuild", "wait_before_reading", "context_of", "issue_config"]


def earlier(previous, now: str):
    """The pass records that ran before `now`, oldest first; None if they could not be read, or one of them has a time
    that is no moment or no earlier than `now`. A record passed over would hide the pass it records: the last pass's
    read, or the gap the chain began after."""
    if previous is None or any(moment(r["now"]) is None or r["now"] >= now for r in previous):
        return None
    return sorted(previous, key=lambda r: r["now"])


# How long a pass its own token started waits before it reads. In P-55 a Run read as ended 2 and 3 seconds after its wake
# dispatched the pass, whose job began 5 and 6 seconds after: the margin was a few seconds, and nothing held it.
SUCCESSOR_WAIT = 30

# How long a review told yes for its advisory readers counts, from the `now` of the pass that told it, while no record
# lists its Run (issue 932). That pass's job dispatches it within its limit; GitHub lists it in seconds.
UNLISTED_SECONDS = 3600
UNLISTED_MOST = 1000        # the yeses a pass record carries at most, as pass/1 holds them
UNREAD = {"unreadable": True}    # the advisory ceiling's variable where the entry handed no read of it: never a text
# How long the alert for an advisory token not confirmed revoked stands after a pass first read it: an installation
# token's own hour (issue 925).
UNREVOKED_SECONDS = 3600
UNREVOKED_MOST = 1000       # the Runs a pass record carries at most, as pass/1 holds them


def _hour_on(now: str) -> str:
    """`now` an hour on, or the last moment the one form can write where that is past it."""
    try:
        return text(moment(now) + datetime.timedelta(seconds=UNLISTED_SECONDS))
    except OverflowError:
        return "9999-12-31T23:59:59Z"


def records_before(previous, started):
    """The records before this pass, or None, unread, for a re-run or an attempt not read: GitHub lists no record of a
    re-run's first attempt, which may have read and written (trial P-83, decision 1446)."""
    attempt = started.get("attempt") if isinstance(started, dict) else None
    if type(attempt) is not int or attempt != 1:
        return None
    return previous


def started_by(started, accounts: dict) -> str:
    """What started the pass, read from its run and never from anything a dispatch carries (decision 0043).

    A re-run is `dispatch`, whatever event it keeps. A schedule's actor is never read. A dispatch is the `successor`
    only by the workflow's own token, an account told by its type and id. Any other event is the relay's public one:
    `relay` from the relay's account, `public` from anyone else. An account the configuration holds as null is no one's.
    """
    started = started if isinstance(started, dict) else {}
    if type(started.get("attempt")) is not int or started.get("attempt") != 1:
        return "dispatch"
    event = started.get("event")
    if event == SCHEDULE:
        return "schedule"
    if event == OWN_REPO:
        return "own_repo"
    actor = started.get("actor") if isinstance(started.get("actor"), dict) else {}
    who = (actor.get("id"), actor.get("type"))

    def is_(account) -> bool:
        return isinstance(account, dict) and (account["id"], account["type"]) == who

    if event == DISPATCHED:
        return "successor" if is_(accounts.get("workflow_token")) else "dispatch"
    return "relay" if is_(accounts.get("relay")) else "public"


def _scope(value) -> str:
    """One scope's FACTORY_PAUSED: paused, not paused, or unreadable. Not set is not paused."""
    if value is None or value == NOT_PAUSED:
        return "none"
    return "paused" if value == PAUSED else "unreadable"


def human_pause(read, repos) -> tuple:
    """`(paused, by)`: a Pause on the org or on any repo the pass reads is a Pause; then a scope that cannot be read
    makes the Pause unreadable (L-58). `by` names each scope that pauses, or that cannot be read."""
    read = read if isinstance(read, dict) else {}
    held = read.get("repos") if isinstance(read.get("repos"), dict) else {}
    scopes = [("org", read["org"] if "org" in read else object())]
    # Every repo read is a scope, whether or not an item of it is decided: a paused repo with nothing open still pauses.
    scopes += [("repo", held[repo] if repo in held else object()) for repo in sorted(set(repos) | set(held))]
    states = [(name, _scope(value)) for name, value in scopes]
    paused = sorted({name for name, state in states if state == "paused"})
    if paused:
        return True, paused
    unread = sorted({name for name, state in states if state == "unreadable"})
    if unread:
        return None, unread
    return False, []


def _never_ran(run_: dict) -> bool:
    """Whether GitHub started no job of this Run and nothing says otherwise. A re-run can carry the word and an outcome
    an earlier attempt left, and then the outcome is what it is (decision 0116)."""
    return "never_ran" in run_ and run_["outcome"] is None


def _streak(runs: list, now: str, rule: dict) -> list:
    """The faults since any Run last succeeded, inside the recent window: Runs that ended `environment`, and Runs GitHub
    started no job of (decision 0116), which write no outcome at all."""
    recent = [r for r in runs if r["status"] == "completed" and seconds(now, r["started_at"]) is not None
              and 0 <= seconds(now, r["started_at"]) < rule["window_seconds"]]
    recent.sort(key=lambda r: r["started_at"])
    succeeded = [i for i, r in enumerate(recent) if r["conclusion"] == "success"]
    since = recent[succeeded[-1] + 1:] if succeeded else recent
    return [r for r in since if r["outcome"] == ENVIRONMENT or _never_ran(r)]


def automatic_pause(runs: list, now: str, rule: dict):
    """Until when every Run waits because Admission paused itself, or None: faults in a row, since any Run last
    succeeded, from Runs on different items, inside the recent window (L-59), held for the window from the newest. An
    old streak is outside the window; one item's is that item's. It stops no act: only a person's Pause stops a dequeue,
    so that nothing but the Maintainer can keep a merge from being stopped (decision 0003)."""
    faults = _streak(runs, now, rule)
    items = {(r["item"]["repo"], r["item"]["type"], r["item"]["number"]) for r in faults}
    if len(faults) < rule["faults"] or len(items) < rule["items"]:
        return None
    return text(moment(faults[-1]["started_at"]) + datetime.timedelta(seconds=rule["window_seconds"]))


def automatic_causes(runs: list, now: str, rule: dict) -> list:
    """What holds the automatic pause, asked once it holds: `environment` for Runs that said so, and `runs_never_started`
    for Runs GitHub started no job of, so one cause is named as itself and not as an outage."""
    return sorted({NEVER_STARTED if _never_ran(r) else ENVIRONMENT for r in _streak(runs, now, rule)})


def never_started(runs: list, now: str, rule: dict) -> bool:
    """Whether Runs that never ran have stood on different items since any Run last succeeded, by the pause's counts
    and with no window but the read's floor (decision 1786). The pause lapses each hour, but a lasting cause runs each item to a Hold
    that dispatches nothing more, so the name outlasts the pause until a Run shows the cause is gone (decision 0116). A Run said to start after
    the pass counts for neither side, as the pause reads it: GitHub's clock is not the runner's."""
    done = sorted((r for r in runs if r["status"] == "completed" and seconds(now, r["started_at"]) is not None
                   and seconds(now, r["started_at"]) >= 0), key=lambda r: r["started_at"])
    succeeded = [i for i, r in enumerate(done) if r["conclusion"] == "success"]
    faults = [r for r in (done[succeeded[-1] + 1:] if succeeded else done) if _never_ran(r)]
    items = {(r["item"]["repo"], r["item"]["type"], r["item"]["number"]) for r in faults}
    return len(faults) >= rule["faults"] and len(items) >= rule["items"]


def capacity_until(runs: list, now: str, window: int):
    """Until when model Runs wait after the newest capacity fault: its start and the window, or None once that is
    past (design section 3.10). A Run's record has no time of its fault, so the window counts from its start."""
    starts = [r["started_at"] for r in runs if r["status"] == "completed" and r["outcome"] == CAPACITY
              and moment(r["started_at"]) is not None and r["started_at"] <= now]
    if not starts:
        return None
    until = text(moment(max(starts)) + datetime.timedelta(seconds=window))
    return until if until > now else None


def github_deferred(runs: list, now: str, rule: dict) -> list:
    """Where Runs wait for GitHub's limit to reset (decision 1269): for each Role and owner a Run of which ended
    `github_capacity`, `{"role", "owner", "until"}`, the latest of their waits, sorted, and none that is past; an owner
    is one in any case, as GitHub counts it. A wait is until the reset the Run gave, held to between `least_seconds`
    and `most_seconds` after the Run ended, the most never below the least; its start stands in for an end GitHub gave
    none of, and the pass's `now` for an end said to be after it. One that gave no whole number is `most_seconds`. The
    reset is a number from GitHub's header, never text, and the clamp bounds the worst a wrong one does."""
    epoch = moment(EPOCH)
    found = {}
    for r in runs:
        end = r.get("ended_at") if moment(r.get("ended_at")) is not None else r["started_at"]
        if r["status"] != "completed" or r["outcome"] != GITHUB_CAPACITY or moment(end) is None or moment(now) is None:
            continue
        ended = int((moment(min(end, now)) - epoch).total_seconds())
        least = ended + rule["least_seconds"]
        most = ended + max(rule["least_seconds"], rule["most_seconds"])
        reset = r.get("github_reset")
        wait = min(max(reset, least), most) if type(reset) is int else most
        key = (r["role"], r["item"]["repo"].partition("/")[0].casefold())
        found[key] = max(found.get(key, wait), wait)
    waits = [{"role": role, "owner": owner, "until": text(epoch + datetime.timedelta(seconds=wait))}
             for (role, owner), wait in sorted(found.items())]
    return [w for w in waits if w["until"] > now]


def passes_since(before: list, previous, now: str, gap: int):
    """The first pass after the last gap of the not-run alert's second reading, read from the pass records: a chain
    that ended with nothing due breaks nothing (decision 0043). With no record before it, a chain starts now; with
    records that cannot be read, or none that reaches the chain's start, it is not known."""
    if previous is None:
        return None
    if not before:
        return now if not previous else None
    later = now
    for record in reversed(before):
        if seconds(later, record["now"]) > gap:
            return later
        later = record["now"]
    oldest = before[0]["context"]["passes_since"]
    return oldest if moment(oldest) is not None else None


def context_of(records, pause_read, repos, rules: dict, now: str, before=(), previous=None) -> tuple:
    """`(listed, whole, runs, pause, automatic, capacity, context)`: the context the Kernel is given, from the records
    port's list, the Pause as read and the repos it is read for, and the pass records before, as one pass builds it.
    `apply` and the approving act build it so too, from their own reads and no records before, so that `passes_since`
    is unreadable, which defers nothing (decision 0043)."""
    listed, whole = reads_.run_records(records)
    runs = copy.deepcopy(records["runs"]) if listed else []
    pause = human_pause(pause_read, repos)
    automatic = automatic_pause(runs, now, rules["automatic_pause"]) if whole else None
    capacity = capacity_until(runs, now, rules["capacity_window_seconds"]) if whole else None
    # Not whole, the count of active Runs is null and defers every Run, so a deferral the list may hide holds too.
    context = {
        "paused": pause[0],
        "active_runs": len([r for r in runs if r["status"] != "completed"]) if whole else None,
        "model_deferred_until": max([u for u in (capacity, automatic) if u is not None], default=None),
        "passes_since": passes_since(list(before), previous, now, rules["not_run_seconds"]),
        "unidentified_runs": list(records["unidentified"]) if listed else None,
        "github_deferred": github_deferred(runs, now, rules["github_capacity"]) if whole else None,
    }
    return listed, whole, runs, pause, automatic, capacity, context


def counted(active, minted: int):
    """The count of active Runs an admission is asked again with: the context's, and `minted` Runs the pass counts before
    it; a count that is not whole stays as read, and the Kernel defers on it (decision 0003)."""
    return active + minted if type(active) is int and active >= 0 else active


def given(record: dict, entry: dict) -> dict:
    """The context `entry`'s Decision was made with: the record's, with the count of active Runs the entry holds. A
    record written before the pass counted its own Runs holds none, and every entry was asked with the context's."""
    return dict(record["context"], active_runs=entry.get("active_runs", record["context"]["active_runs"]))


def wait_before_reading(previous, now: str, config: dict, started=None) -> int:
    """Seconds to wait before this pass reads: none sooner than the gap after the last pass's read began, whatever
    started it (decision 0043). If the records cannot be read, the whole gap. A pass its own token started waits at
    least SUCCESSOR_WAIT, since a Run's wake dispatches it from inside the Run, which must end before it is read as ended
    (decision 0115)."""
    gap = config["controller"]["read_gap_seconds"]
    least = SUCCESSOR_WAIT if started_by(started, config["controller"]["accounts"]) == "successor" else 0
    before = earlier(reads_.previous_records(previous), now)
    if before is None:
        return max(gap, least)
    if not before:
        return least
    last = before[-1]
    began = min([r["date"] for r in last["reads"] if moment(r["date"]) is not None] or [last["now"]])
    return max(least, gap - seconds(now, began))


def rebuild(records: list, titles: dict, config: dict) -> list:
    """The feed's two files as each pass record left them, rebuilt from the records alone (decision 0002)."""
    return feed_.rebuild(records, titles, config["feed"],
                         lambda r: pull_request.unnamed_scope(r["context"], config["kernel"], r["now"])["alerts"])


def _run_name(item: dict, intent: str, role: str, content: str, run: str) -> str:
    return checked("sf %s#%d %s %s %s %s" % (item["repo"], item["number"], intent, role, content, run), "run-name")


def _acts(record: dict) -> set:
    """The acts a pass record decided, other than an approval, each by its item, action and content."""
    return {(key(e["decision"]["item"]), e["decision"]["action"], e["decision"].get("content_id"))
            for e in record["pull_requests"] + record["issues"]
            if e["decision"]["outcome"] == t.ACT and e["decision"]["action"] != "issue_approval"}


# The reasons of a deferral on facts read short, whose start and count of passes the records carry (issue 1313).
DEFERRING = ("facts_incomplete", "facts_incomplete_lasting")


def last_entries(before: list) -> tuple:
    """`(entries, when, skipped)`: the last record's entries and its `issue_budget` left-out entries, each by page as a
    list, and when that pass ran. Built once a pass, for `deferral` (issues 1313 and 1459)."""
    if not before:
        return {}, None, {}
    entries, skipped = {}, {}
    for e in before[-1]["pull_requests"] + before[-1]["issues"]:
        entries.setdefault(key(e["facts"]["item"]), []).append(e)
    for e in before[-1].get("left_out") or []:
        if e["code"] == reads_.BUDGET and e["item"] is not None and e["item"]["type"] == "issue":
            skipped.setdefault(key(e["item"]), []).append(e)
    return entries, before[-1]["now"], skipped


def deferral(entry: dict, last: tuple, read: bool, now: str) -> dict:
    """The facts that say since when, and for how many passes in a row, a pull request or an issue has deferred on facts
    read short (issue 1313), as `kernel.derive.lasting` reads them. They are carried from the last record's one entry
    for it, this pass counted, while that pass deferred it so and it has not moved since; else they start now, at one.
    Where the records before could not be read, the start is null, which the Kernel reads as the last push or the
    chain's start, and the count starts at one. State is never stored (decision 0002): the records keep both in the
    facts."""
    if not read:
        return {"deferred_since": None, "deferred_passes": 1}
    found = last_deferral(entry, last)
    if found is None:
        return {"deferred_since": now, "deferred_passes": 1}
    return {"deferred_since": found[0], "deferred_passes": found[1] + 1}


def last_deferral(entry: dict, last: tuple):
    """`(since, count)` from the item's one entry in the last record, while it deferred so unmoved; with no entry, from
    its one carrying `issue_budget` entry (issue 1459); else None."""
    entries, when, skipped = last
    found = entries.get(key(entry["facts"]["item"]), [])
    if (len(found) == 1 and unmoved(entry, found[0], when)
            and found[0]["decision"]["outcome"] == t.DEFER and found[0]["decision"]["reason"] in DEFERRING):
        count = found[0]["facts"].get("deferred_passes")
        if type(count) is int:
            return found[0]["facts"].get("deferred_since"), count
    held = [] if found else skipped.get(key(entry["facts"]["item"]), [])
    if len(held) == 1 and type(held[0].get("deferred_passes")) is int:
        return held[0].get("deferred_since"), held[0]["deferred_passes"]
    return None


# The most a pass record carries of keyword spans: an issue's pull requests (`CANDIDATES`, `adapters/linked.py`), one's
# spans, and a record's. An entry past any carries none (issue 985).
SPANS_PULLS, SPANS_EACH, SPANS_RECORD = 25, 8, 10000


def left_entry(found, code: str, last: tuple, before=None, room: int = 0) -> dict:
    """An entry of `left_out`: an issue the budget skips keeps its deferral unchanged, as a skip is no read (issue 1459)."""
    entry = {"item": reads_.item(found), "code": code}
    issue_ = entry["item"] is not None and entry["item"]["type"] == "issue"
    held = last_deferral({"facts": {"item": entry["item"]}}, last) if code == reads_.BUDGET and issue_ else None
    if held is not None:
        entry.update(deferred_since=held[0], deferred_passes=held[1])
    # An issue not read to its end keeps its spans as the records `before` give them whole, within the record's `room`;
    # unread, they are not whole, since an empty copy would say no pass saw a keyword (issue 985).
    if code in reads_.CARRYING and issue_:
        spans, whole = keyword_spans.read(before, entry["item"])
        sizes = [len(found) for found in spans.values()]
        if whole is True and len(sizes) <= SPANS_PULLS and all(n <= SPANS_EACH for n in sizes) and sum(sizes) <= room:
            entry["spans"] = [{"number": number, "keyword_spans": spans[number]} for number in sorted(spans)]
    return entry


def left_entries(left_out: list, why: list, last: tuple, before) -> list:
    out, room = [], SPANS_RECORD
    for found, code in zip(left_out, why):
        out.append(left_entry(found, code, last, before, room))
        room -= sum(len(row["keyword_spans"]) for row in out[-1].get("spans", ()))
    return out


def unmoved(entry: dict, before: dict, when: str) -> bool:
    """Whether an item is where the last pass, at `when`, read it as `before`: a pull request at the head read then, with
    no push after that pass (a push time the port could not read is the read's own time, and none). An issue has no
    head and no push, so only a pass that did not defer it so, or did not read it, starts its count again (issue
    1313)."""
    if entry["facts"]["item"]["type"] == "issue":
        return True
    head, pushed = entry.get("head"), entry["facts"].get("last_push_at")
    return (COMMIT.fullmatch(str(head)) is not None and before.get("read_head") == head
            and not (moment(pushed) is not None and pushed != entry["facts"].get("read_at") and pushed > when))


def read_head(entry: dict) -> dict:
    """The head commit a pull request's facts were read at, which the next pass's `deferral` compares (issue 1313)."""
    return {"read_head": entry["head"]} if COMMIT.fullmatch(str(entry.get("head"))) else {}


def status_head(entry: dict, kernel: dict) -> dict:
    """The head to carry, where a status goes on this item (#193's ruling 6): an open pull request, read with a commit,
    that is served and that a person has not left alone, as the Kernel reads that. Each is read from the facts, not the Decision:
    `derive` stops at an incomplete read before it reads either."""
    facts = entry["facts"]
    if not COMMIT.fullmatch(str(entry.get("head"))) or facts["state"] != "open" or facts.get("targets_protected") is not True:
        return {}
    return {} if pull_request.left_alone(facts, kernel) else {"head": entry["head"]}


def issue_config(kernel: dict) -> dict:
    """The Kernel's configuration as `kernel.issue.decide` is given it: each App `issues.label_apps` declares and each
    Intent's `app`, named in the configuration as config/apps.json names an App, carries the suffix REST spells a Bot's
    login with, as the issues port names an App; null stays null. A person's login holds no bracket, so none is read as
    an App's (decision 0218). What is not a name is left as it is, for the Kernel to read as unreadable. The pass record
    keeps the configuration as written, so an issue's Decision replays through this, as the pass asked it."""
    issues = copy.deepcopy(kernel.get("issues"))
    if not isinstance(issues, dict):
        return kernel
    bot = lambda name: name + t.BOT_SUFFIX if isinstance(name, str) and name else name
    if isinstance(issues.get("label_apps"), dict):
        issues["label_apps"] = {label: bot(name) for label, name in issues["label_apps"].items()}
    if isinstance(issues.get("intents"), dict):
        issues["intents"] = {name: dict(who, app=bot(who.get("app"))) if isinstance(who, dict) and "app" in who else who
                             for name, who in issues["intents"].items()}
    return dict(kernel, issues=issues)


def issue_order(listed: list, before) -> list:
    """The order the issues listed are read in: those the newest pass record that read the issues left out as
    `issue_budget` first, in the order it left them out, then the rest in the listing's order. So the issues go round as a queue: with the list
    unchanged each is read within as many passes as the budget's fit goes into it, which the listing's order among those
    left out would not give, since the last of them would be passed over for good. A last record that cannot be read,
    or holds no `left_out`, gives the listing's order. Derived from the record before alone, which a replay holds
    (decision 0234)."""
    # The newest record whose pass read the issues: one that read none, its list read short, owes nothing and keeps
    # nothing of the queue, so it is passed over (decision 0234, ruling B4).
    read = [r for r in before if not (isinstance(r, dict) and isinstance(r.get("left_out"), list)
                                      and reads_.UNLISTED_ENTRY in r["left_out"])] if isinstance(before, list) else []
    last = read[-1] if read else None
    held = last.get("left_out") if isinstance(last, dict) else None
    if not isinstance(held, list):
        return list(listed)
    owed = []
    for e in held:
        if isinstance(e, dict) and e.get("code") == reads_.BUDGET and isinstance(e.get("item"), dict) \
                and e["item"].get("type") == "issue":
            owed.append(e["item"]["number"])
    # Each listed number is kept as often as listed, so one listed twice is still read twice and left out as such (Kimi).
    return sorted(listed, key=lambda n: owed.index(n) if n in owed else len(owed))


def moved_once(left_out: list, why: list, before) -> set:
    """The pages of the items left out because they moved while read that the last pass record read and did not leave
    out as moved: each is deferred with no alert, once, and a pull request's writes are owed to the next pass (#658).
    An issue is graced as a pull request is (decision 0229). It is derived from that record, never kept: a last record
    that cannot be read, or holds no `left_out`, cannot say, so each move counts as a second."""
    last = before[-1] if isinstance(before, list) and before else None
    held = last.get("left_out") if isinstance(last, dict) else None
    if not isinstance(held, list):
        return set()
    again = {key(e["item"]) for e in held if e["code"] == reads_.MOVED and e["item"] is not None}
    return {key(i) for i, code in zip(left_out, why) if code == reads_.MOVED and reads_.item(i) is not None
            and key(i) not in again}


def mutants_daily(listed) -> dict:
    """The daily full mutant run as the entry read it, held to the form `adapters/daily.py` gives, else unread: a read
    the entry never handed, or one in any other form, is never a success (issue 2531)."""
    if (isinstance(listed, dict) and set(listed) == {"run", "conclusion"} and type(listed["run"]) is int
            and listed["run"] >= 1 and listed["conclusion"] in daily_.CONCLUSIONS):
        return dict(listed)
    return daily_.unread()


def run(reads: dict, config: dict, now: str, previous, mint) -> dict:
    """One pass: the record, the Runs to dispatch, the acts, the view, the alerts and whether a successor starts."""
    rules = reads_.configured(config["controller"])
    queue_named = writes_.queue_workflow(config["controller"]) is not None
    before = earlier(reads_.previous_records(previous), now)
    previous, before = (None, []) if before is None else (before, before)
    # Facts that are not facts, and an item listed twice, never reach the Kernel and no record could hold them: the
    # item is left out of this pass, as one alert, and every other item is decided as it would be without it.
    pulls, left_out, why = reads_.items(copy.deepcopy(reads.get("pull_requests")), "facts")
    refused = reads.get(ISSUE_APPS) is True     # the issues alone are refused: the pull requests are decided as ever
    issues, also, why_also = reads_.items(copy.deepcopy([] if refused else reads.get("issues")), "issue-facts")
    last = last_entries(before)
    for entry in pulls + issues:
        entry["facts"].update(deferral(entry, last, previous is not None, now))
    left_out, why = left_out + also, why + why_also
    # A pull request or an issue that moved while it was read, and had not in the last pass, is deferred with no alert:
    # the pass its change starts reads it again. Any other left out, or one that moved twice in a row, is the alert
    # (#658, decision 0229).
    graced = moved_once(left_out, why, before)
    # An issue the budget left unread, and the issue list read short, are each their own alert, and no fact's fault.
    alarmed = [i for i, code in zip(left_out, why) if code not in reads_.ISSUE_UNREAD
               and (reads_.item(i) is None or key(i) not in graced)]
    repos = {e["facts"]["item"]["repo"] for e in pulls + issues}

    records = reads.get("records")
    listed, whole, runs, pause, automatic, capacity, context = context_of(records, reads.get("pause"), repos, rules,
                                                                           now, before, previous)

    # A review a pass before told yes whose Run no record lists yet, as for the seconds between a dispatch and GitHub's
    # list, still asks: it counts as one in flight, at the worst case, and each record carries it to the next until its
    # record is listed or UNLISTED_SECONDS pass, so that a lag longer than the records the pass reads loses none. A Run
    # GitHub lists that no run-name names counts so too. With the records before unread, what they told is not known,
    # and no review is told yes (issue 932).
    listed_runs = {r["run"] for r in runs}
    observed = [(e["run"], e["told_at"]) for r in before for e in r.get("advisory_unlisted", [])] \
        + [(e["run"], r["now"]) for r in before for e in r["pull_requests"] if e.get("advisory_ask") is True]
    # A yes with no Run, or told at no moment or after `now`, cannot be counted or let lapse: it is carried no further,
    # and this pass, in doubt, tells no review yes, as with the records before unread. A Run told yes twice counts from
    # the later, so that no stale time lets it lapse early.
    doubt = any(type(run) is not str or seconds(now, at) is None or seconds(now, at) < 0 for run, at in observed)
    pending = {}
    for rid, at in observed:
        if type(rid) is str and seconds(now, at) is not None and seconds(now, at) >= 0:
            pending[rid] = max(pending.get(rid, at), at)
    # A pass in doubt cannot say what it carries, so it says until when none may be told yes, an hour on, and each pass
    # that reads that carries it to the next: a chain of passes that could not read the records before loses no yes. A
    # doubt no more than an hour past its own record's `now` is carried, to its last second; one further on, before that
    # `now`, or at no moment, is a new doubt.
    held = [(r["advisory_doubt_until"], r["now"]) for r in before if "advisory_doubt_until" in r]
    until = max([u for u, at in held if seconds(u, now) is not None and seconds(u, now) >= 0
                 and seconds(u, at) <= UNLISTED_SECONDS], default=None)
    if previous is None or doubt or any(seconds(u, now) is None or seconds(u, at) > UNLISTED_SECONDS or seconds(u, at) < 0
                                         for u, at in held):
        until = max(filter(None, [until, _hour_on(now)]))
    unlisted = {rid: at for rid, at in pending.items() if rid not in listed_runs and seconds(now, at) <= UNLISTED_SECONDS}
    # A Run listed with no run-name may be a review whose name is not read yet: it counts while it runs, and for an hour
    # after GitHub made it. One finished and older never ran a review's steps under the Factory's name, and counts nothing.
    unnamed = [u for u in context["unidentified_runs"] or [] if u["status"] != "completed"
               or seconds(now, u["created_at"]) is None or seconds(now, u["created_at"]) <= UNLISTED_SECONDS]
    told = [{"intent": advisory_.REVIEWING, "started_at": at} for at in unlisted.values()] + [
        {"intent": advisory_.REVIEWING, "started_at": u["created_at"], "status": u["status"]} for u in unnamed]

    def minting(d: dict) -> bool:
        """Whether the pass mints a Run for Decision `d`: an admission, an approval, or a queue act once its workflow is
        named, each a dispatch the records port counts active."""
        return d["outcome"] == t.ADMIT or d.get("action") == "issue_approval" \
            or (queue_named and d["outcome"] == t.ACT and d.get("action") in writes_.QUEUE_INTENTS)

    def asked(entries: list, decide, lifecycle: dict, given: dict) -> list:
        kernel = dict(given, lifecycle=lifecycle)
        out = []
        for entry in entries:
            facts = entry["facts"]
            facts["complete"] = dict(facts["complete"])
            # The facts port reads no run: the records port's list says whether the Runs were read whole.
            facts["complete"]["runs"] = facts["complete"].get("runs") is True and whole
            out.append({"entry": entry, "facts": facts, "decide": decide, "kernel": kernel,
                        "active_runs": context["active_runs"],
                        "decision": decide(facts, runs, context, kernel, now)})
        return out

    asked_ = asked(pulls, pull_request.decide, config["lifecycles"]["pull_request"], config["kernel"]) \
        + asked(issues, issue.decide, config["lifecycles"]["issue"], issue_config(config["kernel"]))
    # Each Run this pass mints is active once dispatched, so the pass admits no more Runs than `org_max_active_runs`
    # leaves room for, as each of them, asked again at its `apply`, finds (decision 0003). The count moves only an
    # admission, to a deferral: the Runs an approval or a queue act mints are counted first, whatever their place, and
    # each admission, in the record's order, is asked again with them and the admissions before it.
    taken = sum(1 for a in asked_ if minting(a["decision"]) and a["decision"]["outcome"] != t.ADMIT)
    for a in asked_:
        if a["decision"]["outcome"] == t.ADMIT:
            a["active_runs"] = counted(context["active_runs"], taken)
            a["decision"] = a["decide"](a["facts"], runs, dict(context, active_runs=a["active_runs"]), a["kernel"], now)
            taken += a["decision"]["outcome"] == t.ADMIT
    pass_id = mint("p")     # minted before any Run id, as it always was
    made = [dict({"facts": a["facts"], "decision": a["decision"], "run": mint("r") if minting(a["decision"]) else None,
                  "active_runs": a["active_runs"]}, **status_head(a["entry"], a["kernel"]),
                 **(read_head(a["entry"]) if a["decide"] is pull_request.decide else {}))
            for a in asked_]
    pull_requests, issues_ = made[:len(pulls)], made[len(pulls):]
    # Beside the Decision, never in it: whether the day's ceiling admits each admitted review's advisory reads (decision
    # 0224). Each review this pass admits counts the ones admitted before it, in the record's order, at the worst case.
    asking = list(told)
    lowered = reads.get("advisory_ceiling", UNREAD)
    # The readers the repo variable switches off, told to each review beside its yes (issue 2504).
    off = advisory_.switched_off((config.get("harness") or {}).get("readers"), reads.get("advisory_off", UNREAD))
    for e in made:
        d = e["decision"]
        if d["outcome"] == t.ADMIT and d["admit"]["intent"] == advisory_.REVIEWING:
            e["advisory_ask"] = until is None \
                and advisory_.admits(runs + asking, whole, now, config.get("harness") or {}, lowered)
            e["advisory_off"] = list(off["off"])
            asking.append({"intent": advisory_.REVIEWING, "started_at": now})

    # Every write a Factory identity made, matched to an Effect the Factory recorded; one alert for any that is not, and
    # one for a reconciliation that is short (I-33, decision 0061). What it found is in the record before it is checked.
    # The issues this pass served, read or left out, as the next pass's entry reads them from this record (issue 916).
    served = [e["facts"]["item"]["number"] for e in issues] \
        + [i["number"] for i in map(reads_.item, also) if i is not None and i["type"] == "issue"]
    found = reconcile_.reconcile(reads.get("seen"), reads.get("effects"), runs if listed and whole else None, before,
                                 rules["accounts"])
    # An issue still waiting keeps the unmatched writes the last record named on it, until it is read whole (issue 1752).
    found["unmatched"] += reconcile_.unmatched_waiting(
        before, [e["number"] for e in reads.get("waiting_issues") or ()], config["controller"]["home"]["repo"])
    # Read open, decided or left out: one reopened keeps what was carried (decision 0241).
    opened = [key(i) for i in [e["facts"]["item"] for e in pulls] + [reads_.item(i) for i in left_out] if i is not None]
    record = {"schema": "pass/1", "pass": pass_id, "release": config["release"], "now": now,
              "started_by": started_by(reads.get("started"), rules["accounts"]), "context": context, "runs": runs,
              "reads": (copy.deepcopy(records["reads"]) if listed else [])
              + [dict(r, read="facts") if isinstance(r, dict) else r for r in reads.get("facts_reads") or []],
              "pull_requests": pull_requests, "issues": issues_,
              "left_out": left_entries(left_out, why, last, None if previous is None else before),
              "reconciliation": reconcile_.entries(found),
              "reconciled": reconcile_.carried(before, reads.get("effects"), reads.get("seen"), now, reads.get("unread") or (),
                                               reads.get("gone") or (), reads.get("unread_issues") or (),
                                               reads.get("gone_issues") or (), served, found["hand"], found["taken"],
                                               opened, config["controller"]["home"]["repo"],
                                               reads.get("waiting_issues") or ())}
    # Each issue waiting from before the window, now or in the record before, is named beside the short alert it
    # raises (issue 1811); never the tracking issue (1780).
    record["reconciliation"] += reconcile_.waiting_long(
        record["reconciled"].get("waiting_issues", []) + [e for e in reconcile_.waiting_issues(before) if e[
            "number"] not in (reads.get("tracking_issues") or ())], reads.get("seen"),
        config["controller"]["home"]["repo"])
    carry = sorted([{"run": rid, "told_at": at} for rid, at in unlisted.items()]
                   + [{"run": e["run"], "told_at": now} for e in record["pull_requests"] if e.get("advisory_ask") is True],
                   key=lambda e: e["run"])
    # More than a record holds: what is left off was told within the hour, so a doubt of an hour on covers it.
    if len(carry) > UNLISTED_MOST:
        carry, until = carry[:UNLISTED_MOST], max(filter(None, [until, _hour_on(now)]))
    record["advisory_unlisted"] = carry
    record["advisory_ceiling"] = advisory_.day_ceiling((config.get("harness") or {}).get(advisory_.CEILING), lowered)
    record["advisory_off"] = off
    record["mutants_daily"] = mutants_daily(reads.get("mutants_daily"))
    if until is not None:
        record["advisory_doubt_until"] = until
    # A Run whose advisory token was not confirmed revoked is read once. Each record carries it on, stamped when first
    # read, so its alert stands the token's hour and one failed tracking write loses nothing (issue 925).
    first_read = {}
    for r in before:
        for e in r.get("advisory_unrevoked", []):
            # A stamp at no moment, or after the pass, cannot lapse: it is stamped now.
            placed = seconds(now, e["at"]) is not None and seconds(now, e["at"]) >= 0
            at = e["at"] if placed else now
            first_read[e["run"]] = min(at, first_read.get(e["run"], at))    # the earliest of either record
    for run_ in advisory_.unrevoked(reads.get("effects")):
        first_read.setdefault(run_, now)
    standing = sorted((at, run_) for run_, at in first_read.items() if seconds(now, at) <= UNREVOKED_SECONDS)
    # More than a record holds would refuse the pass: the latest stamps are kept, so the alert stands longest.
    record["advisory_unrevoked"] = [{"run": run_, "at": at} for at, run_ in sorted(standing[-UNREVOKED_MOST:],
                                                                                    key=lambda e: e[1])]
    checked(record, "pass")
    # The next pass would refuse a late or unparseable waiting stamp in this record, so refuse it now (issue 1805).
    late = reads_.stamped_late(record)
    if late:
        raise Refused("pass/1: %s" % "; ".join(late))
    entries = record["pull_requests"] + record["issues"]
    ids = [record["pass"]] + [e["run"] for e in entries if e["run"] is not None]
    if len(set(ids)) != len(ids):
        raise Refused("pass/1: the mint gave an id twice")

    dispatch, acts = [], []
    for e in entries:
        d = e["decision"]
        if d["outcome"] == t.ADMIT:
            name = _run_name(d["item"], d["admit"]["intent"], d["admit"]["role"], d["admit"]["content_id"], e["run"])
            dispatch.append({"run": e["run"], "name": name})
        elif d["outcome"] == t.ACT and d["action"] == "issue_approval":
            name = _run_name(d["item"], t.ISSUE_APPROVAL, config["kernel"]["owner_role"], d["content_id"], e["run"])
            dispatch.append({"run": e["run"], "name": name})
        elif d["outcome"] == t.ACT and d["action"] in writes_.QUEUE_INTENTS and e["run"] is not None:
            name = _run_name(d["item"], writes_.QUEUE_INTENTS[d["action"]], config["kernel"]["owner_role"], d["content_id"],
                             e["run"])
            dispatch.append({"run": e["run"], "name": name})
        elif d["outcome"] == t.ACT:
            acts.append(d)

    # An unnamed Run defers only inside the window or until it completes; past the window it is an alert, by its run id,
    # and past max_unnamed_runs of them every Run defers (issue 270).
    unnamed = pull_request.unnamed_scope(context, config["kernel"], now)

    def gap(later: str, earlier_: str) -> bool:
        return seconds(later, earlier_) > rules["not_run_seconds"]

    # The first pass after six hours with none raises the not-run alert, and the next pass clears it (decision 0043).
    raised = bool(before) and gap(now, before[-1]["now"])
    cleared = len(before) >= 2 and gap(before[-1]["now"], before[-2]["now"]) and not raised
    # A stored credential near its limit, or whose row cannot be read, is one alert, each by its secret's name alone
    # (L-37, issue 305).
    due, names_due = credentials_.due(config.get("credentials"), now)
    causes = automatic_causes(runs, now, rules["automatic_pause"]) if automatic is not None else []
    alerts = health_.alerts([e["decision"]["reason"] for e in entries], context, capacity, causes,
                            bool(alarmed), raised, unnamed, reconcile_.alerts(found), due,
                            whole and never_started(runs, now, rules["automatic_pause"]),
                            bool(record["advisory_unrevoked"]),
                            record["advisory_ceiling"].get("code") == advisory_.UNREADABLE,
                            off.get("code") == advisory_.OFF_UNREADABLE, record["mutants_daily"])
    alerts = sorted(alerts + [ISSUE_APPS]) if refused else alerts
    alerts = sorted(set(alerts) | {ISSUE_ALERTS[code] for code in why if code in ISSUE_ALERTS})
    decided = [e["facts"]["item"] for e in entries]
    titles = {key(e["facts"]["item"]): e.get("title") if isinstance(e.get("title"), str) else ""
              for e in pulls + issues if e["facts"]["item"] in decided}
    feed = feed_.view(record, before, titles, config["feed"], unnamed["alerts"], record["reconciliation"])
    record["credentials_due"] = names_due
    feed["health"] = health_.health(record, before, pause, causes, alerts, reads.get("usage"), rules)
    # A successor only for an item due at the pass's end: an act made here, whose next Decision is due at once, and not
    # one the pass before made too, which did not take. A Run's end starts the next pass itself, and a pass deferred by
    # a Run it cannot name starts none (decisions 0036, 0043).
    done = _acts(before[-1]) if before else set()
    due = [d for d in acts if (key(d["item"]), d["action"], d.get("content_id")) not in done]
    successor = bool(due) and not unnamed["defers"] and not unnamed["bounded"]
    # The one write no Decision calls for: recorded, so the effects port can hold a plan's successor to it; and the
    # alerts, which the tracking issue reports.
    record["successor"] = successor
    record["alerts"] = sorted(alerts)
    return {"record": record, "dispatch": dispatch, "acts": acts, "view": feed, "alerts": alerts,
            "cleared": [NOT_RUN] if cleared else [], "left_out": left_out, "successor": successor}
