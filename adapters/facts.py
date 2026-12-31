"""The one snapshot of a pull request: every part of `facts/1`, each from its own read, put together and held to the
schema, with the title handed beside it (design section 3.3, decision 0039).

The pull request is read first and once more last (`adapters/pull.unchanged`): a push, a retarget, or any change
GitHub records on it between makes the parts of two pull requests, and the snapshot is refused, to be read again at the
next pass. The diff and the files are read by one compare pinned to the first read's head commit (issue 284), so a head
pushed away and back between the two reads still gives the parts of that commit. A part that cannot be read
refuses the whole; a list that was not read whole says so in its `complete` flag, and the Kernel defers on it.

`acceptance` is null, and whole, where no issue the pull request serves asks for a contract (`adapters/acceptance.py`),
and else the contract a person approved (`adapters/contract.py`), from reviews and checks read here. A Lens's thread
takes its category and severity from the Finding its Lens recorded, and every thread a Lens recorded must be in the
threads read, opened by that Lens, or the threads are not whole (`adapters/applied.py`, issue 338): every caller hands
what the Lenses recorded. The run records are the records port's, read once a pass: the caller says whether that read
was whole.

`read_at` is taken after the last read, never given by the caller. `last_push_at` is the push's own time where the head
branch's activity names the head, and `read_at` where it does not, so that an admission placed before the read never
reads as after a push it could not see. The known cost: a fork's head, which the base's activity never names, and a
push the activity has not listed yet, read as pushed at each pass, so a wait measured from the push starts again each
pass until GitHub names it.
"""
from __future__ import annotations

import datetime
import json
import pathlib

from adapters import acceptance, applied, checks, edits, pull, threads, timeline
from adapters.github import Unanswered
from kernel.terms import BOT_SUFFIX
from tools.jsonschema_lite import validate


class Moved(Unanswered):
    """The pull request changed while it was read: its head, its base, its merge state, or anything GitHub moves
    `updated_at` for.
    A kind of `Unanswered`, so a pass reads it again at the next one, and the approving act can tell it apart and class
    it `superseded` without reading any text (issue 195, ruling 4)."""

SCHEMA = json.loads((pathlib.Path(__file__).resolve().parent.parent / "schemas" / "facts.schema.json").read_text())


def _utc() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _named(err: Exception, part: str) -> Exception:
    """`err`, told which part of the snapshot failed, as `part`: a name of the snapshot's own, never what GitHub or the
    fault said, which the reader's step prints (`harness/read.py`; pull request 688, the dry run). A read GitHub did not
    answer and a fault of the part's own code are named alike (decision 0187). A Moved is no part."""
    if not isinstance(err, Moved):
        err.part = part
    return err


def snapshot(transport, repo: str, number: int, identities: dict, accounts: timeline.Accounts, runs_whole: bool,
             clock=_utc, kept=None, with_head: bool = False, opener=None, *, recorded: tuple, opened: dict,
             contracts=None) -> tuple:
    """`(facts/1, title)` for one pull request, or `(facts/1, title, head)` `with_head`: the head commit its first read
    gave, which the snapshot is held to, beside the facts and never in them (#193's ruling 10). `identities` gives the class's accounts (`adapters/pull.own`),
    `accounts` who acted, `runs_whole` whether the pass read the run records whole, `recorded` what the pull request's
    Lenses recorded (`adapters/applied.recorded`), `opened` what the opening Runs recorded of the pull requests they
    opened (`adapters/applied.opened`, issue 342), and `clock` the time after the last
    read. `kept`, where given, gets the timeline, reviews, threads and check runs reads, each with whether it was
    whole, once the snapshot is whole, for reconciliation (`adapters/seen.py`, decision 0061); `contracts`, a fresh
    dict, likewise any approved contract."""
    part = ["pull"]     # the read under way, which names a refusal (`_named`)
    try:
        return _snapshot(transport, repo, number, identities, accounts, runs_whole, clock, kept, with_head, opener,
                         recorded, opened, part, contracts)
    except Exception as err:
        raise _named(err, part[0])


def _snapshot(transport, repo, number, identities, accounts, runs_whole, clock, kept, with_head, opener, recorded,
              opened, part: list, contracts=None) -> tuple:
    """`snapshot`'s reads, in order, each naming itself in `part` before it starts."""
    raw = {}
    approved = {}
    first = pull.read(transport, repo, number)
    own, title = pull.own(first, identities)
    part[0] = "base"
    branch = pull.base(transport, first)
    part[0] = "push"
    pusher, pushed_at = pull.last_push(transport, first)
    part[0] = "diff"
    content = pull.diff(transport, first, branch["head"])
    part[0] = "paths"
    paths = pull.changed_paths(transport, first, branch["head"])
    part[0] = "timeline"
    events, timeline_whole, timeline_cut = timeline.bounded(transport, first)
    raw["events"] = (events, timeline_whole)
    part[0] = "reviews"
    reviews, reviews_whole, reviews_cut = timeline.reviews(transport, first, events, accounts, branch["head"], raw,
                                                           timeline_whole)
    # What was cut at its bound, for the seen port, which reads those lists again from their end (issue 1009).
    raw["cut"] = {"events": timeline_cut, "reviews": reviews_cut}
    part[0] = "writer"
    writer = timeline.since_writer(events, accounts)
    part[0] = "labels"
    labels = timeline.label_events(events, accounts)
    part[0] = "checks"
    read = checks.read(transport, first, raw)
    part[0] = "acceptance"
    reviewed = (reviews, reviews_whole)
    ran = raw["check_runs"] + (content["content_id"],)
    contract, contract_whole, contract_cut, contract_other = acceptance.bounded(transport, first, accounts, opener, opened, reviewed, ran, approved)
    part[0] = "threads"
    found, threads_whole = applied.held(*threads.read(transport, first, accounts, raw), recorded, content["content_id"])
    part[0] = "edits"
    edited = edits.last_edited_at(transport, first)
    part[0] = "push"
    if pusher is not None and pushed_at is None:
        raise Unanswered("the head's push names its pusher but no time that can be read")
    part[0] = "unchanged"
    if not pull.unchanged(transport, first):
        raise Moved("the pull request changed while it was read; it is read again at the next pass")
    part[0] = "assembly"     # no read: the facts put together from what the reads gave, whose fault is none of theirs
    now = clock()
    facts = dict(own)
    facts.update({
        "schema": "facts/1",
        "last_pusher": pusher,
        "targets_protected": branch["protected"],
        "content_id": content["content_id"],
        "diff": content["diff"],
        "changed_paths": paths["changed_paths"],
        "label_events": labels,
        "last_push_at": pushed_at or now,
        "last_reopened_at": timeline.reopened_at(events),
        "description_edited_at": edited,
        "last_writer_action_at": writer["last_writer_action_at"],
        "reviews": reviews,
        "threads": found,
        "checks": read["checks"],
        "queue": read["queue"],
        "acts_since_writer": writer["acts_since_writer"],
        # A Lens Run whose applied/1 is past retention: its review is asked for again (issue 346).
        "expired_reviews": sorted(r["run"] for r in (recorded[2] if len(recorded) > 2 else ())
                                  if r.get("expired") is True),
        "acceptance": contract,
        "opened_for": acceptance.opened_for(first, opener, opened),
        "acceptance_bounded": contract_cut,
        "closes_another_issue": contract_other,
        "timeline_bounded": timeline_cut or reviews_cut,
        "complete": {"acceptance": contract_whole, "reviews": reviews_whole, "threads": threads_whole,
                     "checks": read["complete"], "diff": content["complete"],
                     "changed_paths": paths["complete"], "runs": runs_whole is True, "timeline": timeline_whole},
        "read_at": now,
    })
    part[0] = "schema"
    problems = validate(facts, SCHEMA)
    if problems:
        raise Unanswered("the snapshot does not hold to facts/1: %s" % problems[0])
    if kept is not None:
        kept.update(raw)
    if contracts is not None:
        contracts.update(approved)
    return (facts, title, str(first["head"]["sha"])) if with_head else (facts, title)


def accounts_of(controller: dict) -> tuple:
    """`(identities, approver, lenses, factory)`, each account by its id and type as `controller/1` holds it: the
    class's accounts for `adapters/pull.own`, and who acted for `adapters/timeline.Accounts`. The queue App's is
    `queue_of`'s, and among the Factory's."""
    held = controller["accounts"]
    bots = lambda entries: {(a["id"], "Bot") for a in entries}
    maintainer = {(held["maintainer"]["id"], "User")} if held["maintainer"] else set()
    identities = {"agent": bots(held["agents"]), "maintainer": maintainer, "dependency": bots(held["dependencies"])}
    approver = (held["approver"]["id"], "User") if held["approver"] else (0, "User")
    lenses = {(a["id"], "Bot"): a["lens"] for a in held["lenses"]}
    factory = bots(held["agents"]) | set(lenses) | ({(held["controller"]["id"], "Bot")} if held["controller"] else set())
    queue = queue_of(controller)
    return identities, approver, lenses, factory | ({queue} if queue else set())


def roles_of(controller: dict) -> set:
    """Each Role App's bot account `controller/1` holds under `roles`, `(id, "Bot")`: whose comment on an issue is that
    Role's (`adapters/issues.comments`). They are kept apart from `accounts_of`'s Factory accounts, whose labels the act
    ceiling counts: a Role's act is its Run's, bounded by the Run ceiling, on a pull request as on an issue (issue 901)."""
    return {(account["id"], "Bot") for account in (controller["accounts"].get("roles") or {}).values()
            if isinstance(account, dict)}


def app_names_of(controller: dict, apps: dict) -> dict:
    """`{(id, "Bot"): name}`: each Factory App whose bot account `controller/1` holds, the Controller's and each Role's,
    by the name config/apps.json gives it with the suffix REST spells a Bot's login with, so that
    `adapters/timeline.Accounts` names that App by its id. An App the configuration does not name is left out, and is
    named by its login."""
    held = controller["accounts"]
    accounts = [("controller", held.get("controller"))] + sorted((held.get("roles") or {}).items())
    return {(account["id"], "Bot"): apps[code]["name"] + BOT_SUFFIX for code, account in accounts
            if isinstance(account, dict) and isinstance(apps.get(code), dict) and apps[code].get("name")}


def queue_of(controller: dict):
    """The queue App's bot account, `(id, "Bot")`, as `controller/1` holds it, or None while it has none (issue 381):
    the one account `adapters/timeline.Accounts` types queue (issue 389)."""
    held = controller["accounts"].get("queue")
    return (held["id"], "Bot") if isinstance(held, dict) else None


def opener_role(kernel: dict):
    """The Role the configuration names for `open-pull-request`, or None where no Role opens pull requests (slice 1)."""
    intent = kernel["issues"]["intents"]["open-pull-request"]
    return intent["role"] if isinstance(intent, dict) else None


def opener_of(controller: dict, kernel: dict, apps: dict):
    """The bot account, `(id, "Bot")`, of the App that opens the Factory's pull requests: the App, in config/apps.json, of
    the Role the configuration names for `open-pull-request`, as `controller/1` holds its account. None where no Role
    opens one, so no pull request is bound to an issue by its branch (slice 1); `acceptance.UNTOLD` where one does but
    its App or its account cannot be told (issue 295)."""
    intent = kernel["issues"]["intents"]["open-pull-request"]
    if intent is None:
        return None
    app = apps.get(intent["role"]) if isinstance(apps.get(intent["role"]), dict) else {}
    account = controller["accounts"]["roles"].get(intent["role"])
    if not app.get("name") or app["name"] != intent["app"] or not isinstance(account, dict) \
            or account.get("login") != app["name"] + "[bot]":
        return acceptance.UNTOLD
    return account["id"], "Bot"


def run_files_of(controller: dict) -> list:
    """The workflow files whose runs are an item's Runs, wherever the records port lists them: the run and approval files,
    and the queue App's once `controller/1` names it with that App's account beside it, so each act it lands is counted
    from its Run (issue 381)."""
    workflows = controller["workflows"]
    queue = workflows["queue"] if controller["accounts"]["queue"] is not None else None
    return [workflows["run"], workflows["approval"]] + ([queue] if queue is not None else [])


def dispatcher_of(controller: dict) -> tuple:
    """The pass's token's account, by id and type, which alone dispatches a Run; with none held, no account GitHub gives,
    id 0, so that no run is a Run."""
    token = controller["accounts"]["workflow_token"]
    return (token["id"], token["type"]) if token else (0, "Bot")
