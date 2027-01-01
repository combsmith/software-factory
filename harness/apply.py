"""What `apply` does with one Result: whether it may write at all, what it writes, and what it records (design sections
2.3, 3.6 to 3.8 and 3.10, issue 194's rulings 5 and 7, decision 0050).

`refusal(...)` reads the item again and the Result, and gives the one reason, a code, why nothing may be written, or
None. In this order, so that each has its own code: the item closed, its content moved, the Factory paused, the item
held, or the Kernel, asked again with this Run left out, not admitting this Run's Intent on this content, all a change
under the Run (`superseded`); then the Result: not this Run's or this Release's, giving a reason its status may not
give (decision 0146), not completed, uncovered (decision
0049), asking for an Effect the Task does not permit or naming one twice, an opening's draft `harness/draft.py`
refuses or one on no issue's Run, posting a raised Finding other than once, a
Finding that does not gate on a thread or one that gates on an annotation, a Finding where it has no place, on a path
the change does not hold, or adopted from a reviewer the configuration does not name advisory or from neither
that reviewer's thread here nor its Result held (decision 0145); a Disposition that gives neither half or both, or
the half this Run's Role may not make; a `security` Finding accepted before its author's proposal can be read; and last, unless asked
to leave it out, a posted Finding on lines no hunk of its file holds on the head's side (decision 0146), the one check
that needs the diff, so that `job` reads the diff only for a Result every other check let through (decision 0148). Each
is the Role's (`item`), but a failed Result for a reason not in
`THE_ROLES`, and an uncovered Result whose rubric cannot be read, are the Factory's (`environment`). No Result resolves a thread: the owner's decisions are recorded as `applied/1`'s
rulings, on which the Kernel resolves a Lens's thread as its own act, through the queue App (issue 389).

`requests(...)` is what is written, in `effect/1`'s order, each with what `apply`, never the Result, decides: a review
is a comment on the commit the Decision admitted, so a Role's review never approves; a check run's name, conclusion
and `external_id` are the Task's Role's and the Run's. `applied(...)` and `outcome(...)` record what was read back,
and only that: an Effect is `applied` only with the key its surface was read back by, and a posted Finding is written
whole as `finding/1` from its read-back surface (decision 0038, L-41).

Nothing here reads a clock, a file or the network: the job hands in the item read again, the run records and the
context, and the effects port's read-backs.
"""
from __future__ import annotations

import hashlib
import json
import re

from adapters import github, identity
from adapters import push as sending
from adapters.applied import LANDED, OPENED, PUSHED
from adapters.base import ELSEWHERE
from adapters.effects import TOKEN_REFUSED
from adapters.rules import PROTECTED
from adapters.rules import UNREADABLE as LIST_UNREADABLE
from guards import contracted, judged
from guards.push import NOT_PERMITTED
from harness import bundle, engine, open_draft, shared
from harness import contract as decoding
from harness import push as pushing
from harness import task as task_
from kernel import derive, gate
from kernel import issue
from kernel import terms as t
from kernel.coverage import covered
from kernel.decide import WORK_ITEM as PULL_REQUEST
from kernel.decide import decide
from tools.hooks import protected

# The order `apply` writes in: effect/1's, one list for each type (section 3.6), a push first, the opening next
# (decision 0238). No Role resolves a thread: the Lens rules, and resolving is the Kernel's act, which the queue App
# carries out (issue 389).
ORDER = ("push_commits", "open_pull_request", "submit_review", "create_check_run", "comment")
# The halves of a Disposition, and the kind of Role that may make each (section 3.8).
PROPOSES = "author"
DECIDES = "owner"
# What `apply` reads again with the Role App's own token (the Maintainer, 2026-10-22): every fact the Kernel is asked
# on, the run records with each failed Run's outcome, and the Pause (slice 1's third dry run stopped without it).
# tests/test_token_needs.py holds it to every read `harness/reread.py` makes.
READS = ("read:facts.item", "read:facts.state", "read:facts.is_draft", "read:facts.class", "read:facts.author",
         "read:facts.mergeable", "read:facts.targets_protected", "read:facts.actor.can_write", "read:facts.content_id",
         "read:facts.diff", "read:facts.last_pusher", "read:facts.label_events", "read:facts.last_push_at",
         "read:facts.last_writer_action_at", "read:facts.reviews", "read:facts.threads", "read:facts.checks",
         "read:facts.acceptance", "read:records.runs", "read:records.artifacts", "read:pass.pause")
# What an issue's `apply` reads through its Role's App (decision 0054, issue 1862): the issue and its linked draft with
# that draft's checks, the work and base branches, the Runs, the Pause, and what decision 0239's grant reads.
GRANT_READS = ("read:grant.settings", "read:grant.rules", "read:grant.checks", "read:grant.statuses",
               "read:grant.deployments", "read:grant.runs")
ISSUE_READS = ("read:facts.item", "read:facts.acceptance", "read:facts.state", "read:facts.checks",
               "read:facts.content_id", "read:pass.pause", "read:records.runs", "read:records.artifacts") + GRANT_READS
# What the author Role's fix reads through its App (issue 2572): a pull request's reads, and the grant its push reads.
FIX_READS = READS + GRANT_READS
THREAD = re.compile(r"PRRT_[A-Za-z0-9_-]+")
# A fix the Harness does not build yet, by its Decision's reason, as `harness/read.py` stops it (decision 2736).
FIX_NOT_BUILT = {"human_finding": "human_finding_not_built", "conflict": "conflict_not_built"}
# A character no path from the top of the repo holds: a control character, which a layer below could cut it at, and a
# backslash, which another reading takes for `/` (issue 139).
UNREADABLE_PATH = re.compile(r"[\x00-\x1f\x7f\\]")
# How a Result that did not complete ends, by its reason: the Role's fault, or the Factory's. A Run with no answer stays
# an attempt on its item, as it can't be told from a model that gave none, whose text must not pause the Factory (decision 0121).
# So does one another model answered: an item's text can call a fallback model, by a refusal, and must not pause the
# Factory either (decision 0147).
THE_ROLES = ("result_invalid", "task_too_large", "no_answer", "engine_model")
# A Run never asked because a Finding it lists could not be shown (issue 856), or an opening's issue had no room (issue
# 2434): the item's own state, which anyone who can write may make, so it must not pause the Factory either.
THE_ITEMS = THE_ROLES + ("findings_not_shown", "issue_not_whole")
STANDS = "finding_stands"       # why a review sets a criterion aside whose only fault is a Finding it rules rejected
# The branch a pull request the Factory opens stands on: the issue it serves and the count opened for it (decision 0068).
WORK_BRANCH = re.compile(t.WORK_BRANCH)
# A reason as applied/1 holds one: a code, never a sentence.
CODE = re.compile(r"[a-z_]+")
# The parts of an issue's admission beside its Role, Intent and content that `apply` holds its Run to (decision 0226).
CARRIED = ("pull_request", "branch_head", "base_head")
# The longest path a posted Finding may name (decision 0145).
PATH_LONGEST = 4096
# `job`'s `work`, what a push and an opening are given (issue 838), and `fetch`, if given; with none, either is
# refused, `work_not_given`, and an opening after a push that did not land, `push_not_applied`.
WORK = ("reader", "branch", "branch_head", "login", "judged", "runs")
MESSAGE = "%s: the work of run %s for issue #%d"
NOT_GIVEN = "work_not_given"     # a push or an opening with no work given
NOT_APPLIED = "push_not_applied"    # an opening after a push that did not land
UNOWNED = "refusal_unowned"    # refused on a code `WHOSE` does not name
NOT_READ_BACK = "not_read_back"    # what a recovery refused on a reason that is not a code records
# The fault of a push's code, as `adapters/push.py`'s `WHOSE` names whose it is (decisions 1222, 1224, 1269).
FAULT = {sending.ROLE: "item", sending.PERSON: "person", sending.PORT: "environment", sending.SUPERSEDED: "superseded",
         sending.GITHUB: "github_capacity"}


def _owned(code) -> tuple:
    """How a Run refused on `code` ends: as its owner's by `WHOSE`, else the environment's own code (decision 2079)."""
    if type(code) is str and code in sending.WHOSE:
        return FAULT[sending.WHOSE[code]], code
    return "environment", UNOWNED


def push_refusal(paths, previous_paths, protected_list):
    """Why a Role's push may not land, or None (issue 139): `push_protected` where a path it changes, or one a path of
    it was renamed or copied from, is on the base's list (`adapters/rules.py`), every protected path and each model
    Lens's input, matched as `tools/hooks/protected.py` matches them. A push lands content no model Lens has reviewed:
    one that touches what a person must judge, or what a model Lens is given, is refused, and a person pushes such a
    change (decisions 0004, 0005 and 0052); one that touches only a deterministic Lens's input lands, and converges
    once every model Lens has reviewed its head (decision 0020). A path that
    cannot be read as one from the top of the repo (an empty name, `.` or `..`, a control character or a backslash), or
    paths that are no list, could be any, and are refused too. A list that is none, or empty, or holds what the Kernel
    reads as no pattern (`kernel/derive.py`'s `readable_pattern`), or a pattern with a control character or a backslash,
    which no path it is matched against may hold and so protects nothing, is `push_list_unreadable`, never nothing to
    touch. `harness/bundle.py`'s `held` calls this on every push Effect, before anything is minted."""
    if not isinstance(protected_list, list) or not protected_list \
            or not all(derive.readable_pattern(p) and not UNREADABLE_PATH.search(p) for p in protected_list):
        return LIST_UNREADABLE
    if not isinstance(paths, (list, tuple)) or not isinstance(previous_paths, (list, tuple)):
        return PROTECTED
    every = protected.entries([(pattern, "") for pattern in protected_list])
    for path in list(paths) + [p for p in previous_paths if p is not None]:
        names = path.split("/") if isinstance(path, str) else None
        if names is None or not all(names) or any(n in (".", "..") for n in names) or UNREADABLE_PATH.search(path) \
                or any(whole.match(path.casefold()) for _, _, _, whole in every):
            return PROTECTED
    return None


def opened(effect_id: str, issue: int, branch: str, back) -> dict:
    """The `open_pull_request` Effect an opening Run records in its own `applied/1` (issue 342, decision 0097), from the
    effects port's read-back `{state, number, head, reason}`. It is `applied` or `already_applied` only keyed by the
    pull request's number as read back, in the form `adapters/applied.py`'s `opened` reads, digits with no leading
    zero, and only for one read back on `branch`, the work branch the Run was admitted to open, which names `issue`,
    the issue the Run serves: one on another branch, or another issue's, is not the one this Run opened, and recording
    it would bind it to this Run's issue. A refusal or a failure keeps its reason where that is a code; anything less is
    `failed`, `not_read_back`. `harness/open_draft.py` gives it for the opening `job` dispatches."""
    back = back if isinstance(back, dict) else {}
    state, number, reason = back.get("state"), back.get("number"), back.get("reason")
    shaped = WORK_BRANCH.fullmatch(branch) if isinstance(branch, str) else None
    if state in ("applied", "already_applied") and type(number) is int and number > 0 and type(issue) is int \
            and shaped and shaped.group(1) == str(issue) and back.get("head") == branch:
        return {"id": effect_id, "type": OPENED, "state": state, "key": str(number), "reason": None}
    if state in ("failed", "refused") and isinstance(reason, str) and CODE.fullmatch(reason):
        return {"id": effect_id, "type": OPENED, "state": state, "key": None, "reason": reason}
    return {"id": effect_id, "type": OPENED, "state": "failed", "key": None, "reason": "not_read_back"}


def gates(finding: dict) -> bool:
    """Whether a raised Finding gates: a `security` one at any severity, any other when blocking or major (section 4.2)."""
    return finding["category"] == gate.SECURITY or finding["severity"] in gate.GATING_SEVERITIES


def finding_id(lens: str, surface: dict) -> str:
    """A Finding's id, from its source and its surface's key, never from its text (section 3.7)."""
    said = "%s %s %s" % (lens, surface["type"], surface["key"])
    return "f_" + hashlib.sha256(said.encode()).hexdigest()[:16]


def shown(facts: dict, role: dict, kernel: dict) -> list:
    """`[(finding id, thread id)]`: the Findings a review is shown and must rule on, in the facts' order (issue 856). Each
    is an open thread of the Role's own that gates, as `kernel/gate.py` reads one, of a category the Role owns and no
    security Finding's, which no Run may yet accept. So an expired Run's thread, whose category cannot be read, is none.
    The reader builds the Task's Findings from it. `apply` never reads it again: what a review was shown is what its
    Result's `shown` says, which the Harness filled from the Task and the Result's digest binds."""
    return [(finding_id(role["name"], {"type": "thread", "key": th["id"]}), th["id"])
            for th in gate.gating_threads(facts, kernel)
            if th["opened_by"]["kind"] == "lens" and th["opened_by"]["name"] == role["name"]
            and th["category"] in role.get("owns", ()) and th["category"] != gate.SECURITY]


def posts(effects: dict) -> list:
    """`(effect id, type, finding ref)` for each place the Result posts a raised Finding."""
    out = []
    for review in effects.get("submit_review", ()):
        out += [(review["id"], "submit_review", c["finding"]) for c in review["comments"]]
    for check in effects.get("create_check_run", ()):
        out += [(check["id"], "create_check_run", a["finding"]) for a in check["annotations"]]
    return out


def _this_run(listed, github_run) -> bool:
    """Whether a Run listed before its name is this job's own: its GitHub id, which the records port gives as digits,
    is this job's `GITHUB_RUN_ID`, compared as the same text whatever type either was given as."""
    return isinstance(listed, dict) and str(listed.get("run")) == str(github_run)


def _superseded(task: dict, facts: dict, runs: list, context: dict, kernel: dict, now: str, github_run):
    """The code of a change under the Run, beside the Kernel's for `not_admitted`, or None. Its type's Kernel is asked
    again, this Run left out: a Run in progress admits nothing, and this one is; nor does a Run listed before its name,
    and this one may be, so its own `GITHUB_RUN_ID` is dropped (decision 0036). Another unidentified Run defers it."""
    # By the item's type (decisions 0028, 0031): facts of another item, or an item of neither type, are asked of none.
    kind = task["item"].get("type")
    if facts.get("item") != task["item"] or kind not in (PULL_REQUEST, issue.WORK_ITEM):
        return "not_admitted"
    if facts["state"] != "open":
        return "item_closed"
    if facts["content_id"] != task["content_id"]:
        return "content_moved"
    if context.get("paused") is not False:
        return "paused" if context.get("paused") else "pause_unreadable"
    others = [r for r in runs if r["run"] != task["run"]]
    held = issue.derive if kind == issue.WORK_ITEM else derive.derive
    if held(facts, others, kernel)["state"] == t.HELD:
        return "item_held"
    # This Run is left out of the Runs counted active too, as it is left out of the list.
    mine = [r for r in runs if r["run"] == task["run"] and r["status"] != "completed"]
    # A count that cannot be this Run's, a flag or one under this Run's own, is left as read: the Kernel defers on it.
    active = context.get("active_runs")
    if mine and type(active) is int and active >= len(mine):
        context = dict(context, active_runs=active - len(mine))
    if isinstance(context.get("unidentified_runs"), list):
        context = dict(context, unidentified_runs=[u for u in context["unidentified_runs"]
                                                   if not _this_run(u, github_run)])
    if kind == issue.WORK_ITEM:
        again = issue.decide(facts, others, context, kernel, now)
        # The admission as the Task carries it, each part the Decision named; still_admitted leaves the base out (0226).
        was = {part: task[part] for part in ("role", "intent", "content_id") + CARRIED if part in task}
        same = issue.still_admitted({"admit": was}, again)
    else:
        again = decide(facts, others, context, kernel, now)
        same = again.get("admit") == {"role": task["role"], "intent": task["intent"], "content_id": task["content_id"]}
    if again["outcome"] != t.ADMIT or not same:
        code = again["reason"]
        return ("not_admitted", code) if isinstance(code, str) and CODE.fullmatch(code) else "not_admitted"
    return None


def _given(work, item: dict) -> bool:
    """Whether `work` is `WORK`, each field of its type, its branch, on an issue's Run, that issue's."""
    if type(work) is not dict or not set(WORK) <= set(work) <= set(WORK) | {"fetch"}:
        return False
    shaped = WORK_BRANCH.fullmatch(work["branch"]) if isinstance(work["branch"], str) else None
    if shaped is None:
        return False
    # Refused before the mint (issue 2133): a push uses these after it, an opening's recovery before it.
    head, contract = work["branch_head"], work["judged"]
    if not (callable(getattr(work["reader"], "send", None)) and type(work["runs"]) is dict
            and (head is None or isinstance(head, str) and sending.SHA.fullmatch(head) is not None)
            and (contract is None or type(contract) is tuple and len(contract) == 2)):
        return False
    return isinstance(work["login"], str) and bool(work["login"]) \
        and callable(work.get("fetch", bundle.fetch_bundle)) \
        and (item["type"] != "issue" or shaped.group(1) == str(item["number"]))


def _fetched(said: dict, fetch) -> tuple:
    """The bundle taken by its digest, or `(None, (fault, code))` as `harness/bundle.py`'s `held` gives them."""
    try:
        data = fetch(said["artifact"], said["digest"])
    except bundle.NotHandedOver:
        return None, ("item", "bundle_not_handed_over")
    except (bundle.Unfetched, github.Unanswered, OSError):
        return None, ("environment", "bundle_unfetched")
    if isinstance(data, bytes) and len(data) > bundle.LARGEST:
        return None, ("item", "bundle_too_large")
    if not isinstance(data, bytes) or said["digest"] != "sha256:" + hashlib.sha256(data).hexdigest():
        return None, ("item", "bundle_digest_differs")
    return data, None


def _others(runs, run: str, github_run):
    """`runs` without this Run (I-38): its record, GitHub ids and nameless listing; any other shape passes as read."""
    if type(runs) is not dict:
        return runs
    out = dict(runs)
    if isinstance(runs.get("runs"), list):
        out["runs"] = [r for r in runs["runs"] if not (isinstance(r, dict) and r.get("run") == run)]
    if isinstance(runs.get("unidentified"), list):
        out["unidentified"] = [u for u in runs["unidentified"] if not _this_run(u, github_run)]
    if isinstance(runs.get("github_ids"), dict):
        out["github_ids"] = {k: v for k, v in runs["github_ids"].items() if k != run}
    return out


def _dispatch(admit: dict, result: dict, head: str, work, role: dict, github_run) -> tuple:
    """`(told, None)`, what the push and the opening are told, or `(None, (fault, code))`, before any token is minted;
    a recovery's refusal is `(None, (fault, code, the code it read))`, which `applied` records."""
    pushes, openings = result["effects"].get(PUSHED) or (), result["effects"].get(OPENED) or ()
    if not pushes and not openings:
        return {}, None
    item = admit["item"]
    if not _given(work, item):
        return None, ("environment", NOT_GIVEN)
    # An opening's or an implementing Run's work read at another head than the one it was admitted at is superseded as
    # opening_branch_elsewhere, before any mint (issue 2169).
    if "branch_head" in admit and work["branch_head"] != admit["branch_head"]:
        return None, _owned(ELSEWHERE)
    told, branch, paths = {}, work["branch"], None
    for push in pushes:
        data, why = _fetched(push["bundle"], work.get("fetch", bundle.fetch_bundle))
        if why is not None:
            return None, why
        paths = bundle.names(data)
        if paths is None:
            return None, ("item", "bundle_unreadable")
        issue = int(WORK_BRANCH.fullmatch(branch).group(1))
        # qa-lead's push is held to the contract it writes for its issue, so no judged one protects it (issue 2439).
        mine = role["name"] == contracted.ROLE
        if mine and item["type"] != "issue":
            return None, _owned(NOT_PERMITTED)
        # Names that `harness/push.py`'s check must refuse are refused before the mint (issue 2443).
        why = contracted.named(issue, paths[0], paths[1]) if mine else None
        if mine and why is None:
            # So are its sections, and the contract read from its own bytes, with no tree read (issue 2453).
            changes, why = contracted.created(data)
            why = why or contracted.refusal(issue, decoding._contract(changes, issue), changes, {})
        if why is not None:
            return None, _owned(why)
        told[PUSHED] = {"repo": item["repo"], "branch": branch, "parent": head, "head": work["branch_head"],
                        "message": MESSAGE % (role["name"], admit["run"], issue), "patch": data,
                        "judged": None if mine else work["judged"], "contracted": issue if mine else None}
    for opening in openings:
        why, made = open_draft.text(opening, item["number"])
        if why is not None:
            return None, ("item", why)
        title, body = made
        said = {"effect": opening["id"], "issue": item["number"], "repo": item["repo"], "branch": branch,
                "commit": None, "judged": work["judged"], "title": title, "body": body, "login": work["login"]}
        if paths is not None:
            told[OPENED] = dict(said, paths=list(paths[0]), previous=list(paths[1]))
            continue
        if work["branch_head"] is None:
            # No work branch: the Role asked to open with nothing pushed, its own attempt (decision 2079).
            return None, _owned(open_draft.NOT_PUSHED)
        said, why = open_draft.recovered(work["reader"], dict(said, commit=work["branch_head"]),
                                         _others(work["runs"], admit["run"], github_run), role["name"])
        if why is not None:
            # A reason that is not a code was not read back (issue 2140).
            why = why if isinstance(why, str) and CODE.fullmatch(why) else NOT_READ_BACK
            return None, _owned(why) + (why,)
        told[OPENED] = said
    return told, None


def _sent(work: dict, transport, kind: str, req: dict, written: list, write) -> dict:
    """One Effect's read-back: a push by `harness/push.py`, an opening by `harness/open_draft.py`, others by `write`."""
    if kind == PUSHED:
        sender = sending.transport(transport, req["repo"], req["branch"])
        landed, why = pushing.push(work["reader"], sender, req) if sender is not None else (None, sending.NOT_SENT)
        # A reason that is not a code was not read back (issue 2140).
        if why is not None:
            return {"state": "refused", "reason": why} if isinstance(why, str) and CODE.fullmatch(why) else {}
        # Only a commit on the branch it was told has landed.
        return {"state": "applied", "key": landed[0], "branch": landed[1]} if landed and landed[1] == req["branch"] \
            and isinstance(landed[0], str) and sending.SHA.fullmatch(landed[0]) else {}
    if kind == OPENED:
        if req["commit"] is None:
            req = dict(req, commit=next(back["key"] for _, k, back in written if k == PUSHED))
        entry = open_draft.open_draft(work["reader"], transport, req)
        return {"state": entry["state"], "key": entry["key"], "reason": entry["reason"]}
    return write(transport, kind, req)


def _effects(task: dict, result: dict, facts: dict, advisory, adoptable: dict):
    effects = result["effects"]
    if any(kind not in task["permitted_effects"] for kind in effects if effects[kind]):
        return "effect_not_permitted"
    ids = [e["id"] for kind in ORDER for e in effects.get(kind, ())]
    if len(ids) != len(set(ids)):
        return "effect_named_twice"
    # An opening's draft is held to `harness/draft.py`'s rules, its title with the issue's number and its body with the
    # closing line, before any token is minted: a refused draft is the Role's attempt. Only an issue's Run opens one.
    for opening in effects.get("open_pull_request", ()):
        item = task["item"]
        why = open_draft.text(opening, item["number"])[0] if item["type"] == "issue" else "opening_not_on_issue"
        if why:
            return why
    # A review is recovered as this App's one on this commit (section 3.6): a second would be read back as the first.
    if len(effects.get("submit_review", ())) > 1:
        return "review_twice"
    # A thread's id is global, and the App's token reaches every item it is installed on: an Effect on a thread is
    # on one of this item's (decision 0038).
    threads = {th["id"] for th in _threads(facts)}
    on = [e["on"] for e in effects.get("comment", ()) if e["on"] != "item"]
    if any(thread not in threads for thread in on):
        return "thread_not_on_item"
    raised = {f["ref"]: f for f in result["findings"]}
    if len(raised) != len(result["findings"]):
        return "finding_named_twice"
    posted = posts(effects)
    refs = [ref for _, _, ref in posted]
    if any(ref not in raised for ref in refs):
        return "finding_not_raised"
    if any(refs.count(ref) != 1 for ref in raised):
        return "finding_not_posted_once"
    for _, kind, ref in posted:
        finding = raised[ref]
        # A Finding that gates is a review comment, one that does not an annotation, never a thread (section 3.7).
        if kind == "submit_review" and not gates(finding):
            return "finding_does_not_gate"
        if kind == "create_check_run" and gates(finding):
            return "finding_gates"
        # A posted Finding is placed on lines: a whole file is no place a review comment or an annotation can be.
        # A range is read from its first line to its last: one that ends before it starts has no place.
        where = finding.get("location", {})
        if "start_line" not in where or where.get("end_line", where["start_line"]) < where["start_line"]:
            return "finding_has_no_place"
        # A Finding names a place in the change: a place outside it is no Finding of this review. The place is a path
        # the change holds on its head's side, a renamed file by its new name, as the facts name it, and of at most
        # PATH_LONGEST characters, however long a path the facts hold (decision 0145).
        if len(where["path"]) > PATH_LONGEST or where["path"] not in {c["path"] for c in _changed(facts)}:
            return "finding_not_on_change"
        # One adopted is adopted from a reviewer the configuration names advisory, and from that reviewer's thread on
        # this item: a surface the facts cannot show on this item is no Finding of this review.
        adopted = finding.get("adopted_from")
        if adopted is not None:
            if adopted["lens"] not in advisory:
                return "adopted_lens_not_advisory"
            surface = adopted["surface"]
            # An annotation is adopted only by the id of a Finding of its Lens's Result held in this Run (issue 1931).
            if surface["type"] == "annotation":
                if surface["key"] not in adoptable.get(adopted["lens"], ()):
                    return "adopted_surface_not_on_item"
            elif surface["type"] != "thread" or not any(
                    th["id"] == surface["key"] and _opened_by(th, adopted["lens"]) for th in _threads(facts)):
                return "adopted_surface_not_on_item"
    return None


def off_hunks(task: dict, result: dict):
    """`finding_not_in_hunk` where a posted Finding's lines are not all on one hunk of its file on the head's side, as
    the Task's diff gave them to the model (decision 0146), or None. GitHub refuses a review comment off the diff, but
    not an annotation, so each is held here. It is the last check, and the one that needs the diff (decision 0148)."""
    spans = hunks(task)
    raised = {f["ref"]: f for f in result["findings"]}
    for _, _, ref in posts(result["effects"]):
        where = raised[ref]["location"]
        last = where.get("end_line", where["start_line"])
        if not any(first <= where["start_line"] and last <= end for first, end in spans.get(where["path"], ())):
            return "finding_not_in_hunk"
    return None


def _opened_by(thread: dict, lens: str) -> bool:
    """Whether a thread in the facts was opened by that Lens."""
    by = thread.get("opened_by")
    return isinstance(by, dict) and by.get("kind") == "lens" and by.get("name") == lens


def hunks(task: dict) -> dict:
    """`{path: [(first, last), ...]}`: the lines each hunk of a file holds on the head's side, from the Task's diff as
    the model was given it (decision 0137), each file by its name at the head. A file the Task's diff leaves out, or
    deletes, or changes with no line on the head's side, has none, and so does one whose name cannot be read; a Task
    that holds no diff, as `admitted` gives one, holds no line (decision 0148)."""
    out = {}
    for text in task.get("texts", ()):
        if not text["id"].startswith("diff:"):
            continue
        for part in task_.FILE_START.split(text["body"]):
            path, named, spans = None, False, []
            for row in task_.ROW.findall(part):
                header = task_.HUNK.match(row)
                if header:
                    # A hunk that holds no line of the head's file is a span no line is in.
                    first = int(header.group(2))
                    spans.append((first, first + int(header.group(3) or 1) - 1))
                # The head's name is read once, before the first hunk: a line in a hunk is led by its number or a mark.
                elif row.startswith("+++ ") and not named and not spans:
                    path, named = _head_name(row[4:].rstrip("\n")), True
            if path is not None and spans:
                out.setdefault(path, []).extend(spans)
    return out


# How git writes a name with a character it quotes: between double quotes, each such character escaped as C escapes it,
# and each byte past ASCII as three octal digits.
QUOTED = re.compile(r'"((?:[^"\\]|\\.)*)"')
ESCAPED = re.compile(r"\\([0-7]{3}|[abtnvfr\"\\])")
ESCAPES = {"a": 7, "b": 8, "t": 9, "n": 10, "v": 11, "f": 12, "r": 13, '"': 34, "\\": 92}


def _head_name(said: str):
    """A file's name at the head from what follows `+++ `, or None: `/dev/null` for a file deleted, and a name git
    quoted that is no UTF-8."""
    # Git ends a name that holds a space with a tab, after the closing quote of one it quoted.
    if said.endswith("\t"):
        said = said[:-1]
    quoted = QUOTED.fullmatch(said)
    if quoted:
        try:
            said = ESCAPED.sub(lambda m: chr(int(m.group(1), 8) if len(m.group(1)) == 3 else ESCAPES[m.group(1)]),
                               quoted.group(1)).encode("latin-1").decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            return None
    return said[2:] if said.startswith("b/") and len(said) > 2 else None


def _dispositions(task: dict, result: dict, facts: dict, role: dict, authority: dict):
    """A Disposition gives one half, the one this Run's Role may make: a proposal is the author's, and a decision the
    owner's of the Finding's category, read from its thread in the facts (section 3.8). A Run rules on every Finding it
    was shown and on no other. What it was shown is the Result's own `shown`, the Harness's word from the Task, which
    the model is never handed and the Result's digest binds; it is never worked out again from the item as it is now,
    where a thread opened or reopened since would pass for one the Run read (issue 856)."""
    threads = {fid: th for th in _threads(facts) for fid in _findings_of(facts, th["id"])}
    named = [d["finding"] for d in result["dispositions"]]
    asked = [s["finding"] for s in result.get("shown", ())]
    listed = set(asked)
    if len(named) != len(set(named)):
        return "disposition_given_twice"
    for d in result["dispositions"]:
        halves = [h for h in ("proposal", "decision") if h in d]
        if len(halves) != 1:
            return "disposition_halves"
        # A Disposition is on a Finding the Run was shown, whose thread is on this item.
        if d["finding"] not in listed or d["finding"] not in threads:
            return "disposition_of_no_finding"
        if halves[0] == "proposal":
            if role["kind"] != PROPOSES or role["name"] != authority["author_role"]:
                return "disposition_not_yours"
        else:
            owner = authority["categories"].get(threads[d["finding"]]["category"], {}).get("owner")
            if role["kind"] != DECIDES or role["name"] != owner:
                return "disposition_not_yours"
    # An accepted decision is the ruling the Kernel resolves a Lens's thread on, through the queue App (issue 389). The
    # owner may accept a security Finding only on a proposal of fixed or not applicable, and that proposal is in the
    # author's Run, which `apply` cannot read yet: no accepted decision on a security thread is taken (Muse's read). It
    # waits on the fix Intent, which brings the author's proposal to the owner's Task.
    for d in result["dispositions"]:
        if d.get("decision", {}).get("result") == "accepted" and threads[d["finding"]]["category"] == "security":
            return "security_proposal_unread"
    # Silence on a Finding the review was shown is no ruling on it.
    if any(fid not in named for fid in asked):
        return "finding_not_ruled"
    # A criterion set aside because a Finding stands needs a Finding this Result rules as standing. With none shown the
    # code is a reason as any other, as it was before a review could be shown one.
    stands = asked and any(c.get("reason") == STANDS for c in result["coverage"])
    if stands and not any(d.get("decision", {}).get("result") == "rejected" for d in result["dispositions"]):
        return "finding_stands_unruled"
    return None


def rulings(result: dict, facts: dict) -> list:
    """`applied/1`'s rulings: each decision of a Result `_dispositions` took, `{finding, thread, result}`, the thread
    the Finding is on. The Lens's own record, by which the Kernel resolves its thread (issue 389)."""
    threads = {fid: th["id"] for th in _threads(facts) for fid in _findings_of(facts, th["id"])}
    return [{"finding": d["finding"], "thread": threads[d["finding"]], "result": d["decision"]["result"]}
            for d in result["dispositions"] if "decision" in d]


def _threads(facts: dict) -> list:
    """The item's threads: a pull request's, as its facts list them; an issue has none."""
    return facts["threads"] if facts["item"]["type"] == PULL_REQUEST else []


def _changed(facts: dict) -> list:
    """The paths the item's change holds: a pull request's; an issue holds no change a Finding can be on."""
    return facts["changed_paths"] if facts["item"]["type"] == PULL_REQUEST else []


def _findings_of(facts: dict, thread: str) -> list:
    """The ids a thread's Finding may have, from every Lens that could have opened it."""
    return [finding_id(th["opened_by"]["name"], {"type": "thread", "key": th["id"]})
            for th in _threads(facts) if th["id"] == thread and isinstance(th.get("opened_by"), dict)]


def _decided(task: dict, result: dict, facts: dict, runs: list, kernel: dict):
    """Why a fix's Result is not its Decision's, or None (issue 2572): its `shown` is, in order, the Lens Finding of
    each gate the evidence names for open Findings, as `harness/read.py`'s `fixes` matches them, else none."""
    if task["intent"] != task_.FIX:
        return None
    decided = task.get("decision")
    if not isinstance(decided, dict):
        return "environment", "findings_not_the_decisions"
    if decided["reason"] in FIX_NOT_BUILT:
        return "environment", FIX_NOT_BUILT[decided["reason"]]
    owed, opened = [], decided["reason"] == "findings_open"
    try:
        found = gate.gates(derive.as_read(facts, runs, kernel), kernel) if opened else []
    except (AttributeError, KeyError, TypeError):
        return "superseded", "pull_moved"
    for ident in decided["evidence"] if opened else ():
        held = [g for g in found if g["id"] == ident]
        if not held:
            return "superseded", "pull_moved"
        if any(g["by"]["kind"] != "lens" for g in held):
            return "environment", FIX_NOT_BUILT["human_finding"]
        owed.append(finding_id(held[0]["by"]["name"], {"type": "thread", "key": ident}))
    if [s["finding"] for s in result.get("shown", ())] != owed:
        return "environment", "findings_not_the_decisions"
    return None


def refusal(task: dict, result: dict, facts: dict, runs: list, context: dict, kernel: dict, now: str, role: dict,
            rubric, authority: dict, advisory, github_run=None, lines: bool = True, adoptable=None) -> tuple:
    """`(fault, reason)` why nothing may be written, the Kernel's code after `not_admitted`, or None. `rubric` is the
    Intent's when it reviews, else None; `advisory` the reviewers the configuration names advisory; `github_run` is this
    job's own `GITHUB_RUN_ID`. With `lines` false, every check but a Finding's lines is made, which needs no diff; by
    default that one is made too, so a caller that forgets fails closed: a Task with no diff, as `admitted` gives, is
    the Factory's refusal, `diff_not_given` (decision 0148)."""
    # `adoptable`: each advisory Lens's Finding ids of its Result held in this Run, none where not given (issue 1931).
    moved = _superseded(task, facts, runs, context, kernel, now, github_run)
    if moved:
        return ("superseded", moved) if isinstance(moved, str) else ("superseded",) + moved
    if (result["run"], result["release"]) != (task["run"], task["release"]):
        return "item", "result_not_the_runs"
    # A reason is one its status may give: the model's with `incomplete` or `refused`, the Harness's with `failed`, and
    # none with `completed`.
    if not engine.reason_given(result):
        return "item", "reason_not_the_status"
    if result["status"] != "completed":
        reason = result["reason"] or result["status"]
        if reason == "engine_rate_limited":
            return "capacity", reason      # the provider's limit, which defers every model Run (design section 3.10)
        return ("item" if reason in THE_ITEMS or result["status"] != "failed" else "environment"), reason
    if rubric is not None:
        said, _ = covered(rubric, result["coverage"], result["findings"], _changed(facts))
        if said != "covered":
            return ("item", "uncovered") if said == "uncovered" else ("environment", "coverage_unreadable")
    decided = _decided(task, result, facts, runs, kernel)
    if decided:
        return decided
    why = _effects(task, result, facts, advisory, adoptable or {}) or _dispositions(task, result, facts, role, authority)
    if why is None and lines:
        # A Finding's lines are held of the Task's diff: a Task that carries none was handed in without it, which is
        # the Factory's slip, never the Role's, and nothing is written (decision 0148).
        if "texts" not in task:
            return "environment", "diff_not_given"
        why = off_hunks(task, result)
    return ("item", why) if why else None


# GitHub refuses a comment review with neither a body nor a comment: one the Role left both empty is sent this line.
NO_COMMENT = "This review raises no new finding that gates."


def requests(task: dict, result: dict, head: str, role: dict, since: str = None, told=None) -> list:
    """`(effect id, type, request)` for each Effect, in the order written. What each request carries beyond the
    Result's own words is `apply`'s: the commit, the event, the check run's name and conclusion and its key, and for a
    comment, which has no key, when the Run began and its place among the Run's comments, by which it is recovered."""
    raised = {f["ref"]: f for f in result["findings"]}
    out = []
    # A push lands on the admitted commit, the opening after it; the branch is the work's.
    for kind in (PUSHED, OPENED):
        out += [(e["id"], kind, told[kind]) for e in result["effects"].get(kind, ())]
    for review in result["effects"].get("submit_review", ()):
        out.append((review["id"], "submit_review", {
            "commit": head, "event": "COMMENT",
            "body": review["body"] if (review["body"] or "").strip() else ("" if review["comments"] else NO_COMMENT),
            "comments": [dict(_place(raised[c["finding"]]), finding=c["finding"], body=c["body"])
                         for c in review["comments"]]}))
    for check in result["effects"].get("create_check_run", ()):
        out.append((check["id"], "create_check_run", {
            "commit": head, "name": "factory / %s" % role["name"], "conclusion": "success",
            "external_id": "%s:%s" % (task["run"], check["id"]),
            "annotations": [dict(_place(raised[a["finding"]]), finding=a["finding"], body=a["body"],
                                 severity=raised[a["finding"]]["severity"]) for a in check["annotations"]]}))
    # A comment on the item is recovered by its place among the Run's comments on the item, and no other's.
    index = 0
    for comment in result["effects"].get("comment", ()):
        out.append((comment["id"], "comment", {"on": comment["on"], "body": comment["body"], "since": since,
                                                "index": index}))
        index += comment["on"] == "item"
    return out


def _place(finding: dict) -> dict:
    where = finding["location"]
    start = where["start_line"]
    return {"path": where["path"], "start_line": start, "end_line": where.get("end_line", start)}


def applied(task: dict, result: dict, written: list, role: dict, refused=None, ruled=()) -> dict:
    """`applied/1`. `written` is `(effect id, type, read-back)` for each Effect the port was asked to write, its
    read-back `{state, key, surfaces, reason}`. An Effect is `applied` or `already_applied` only with the key it was
    read back by, and each Finding it posted only with the surface it was read back on; anything less is `failed`,
    `not_read_back`. A refused Result lists each Effect it asked for `refused`, with the reason, and posts nothing
    and rules on nothing; `ruled` is a Result's rulings, which a taken one records whatever its Effects did."""
    effects, findings = [], []
    if refused is not None:
        for kind in ORDER:
            for e in result["effects"].get(kind, ()):
                effects.append({"id": e["id"], "type": kind, "state": "refused", "key": None, "reason": refused})
        return {"schema": "applied/1", "run": task["run"], "release": task["release"], "effects": effects,
                "findings": [], "rulings": []}
    raised = {f["ref"]: f for f in result["findings"]}
    for effect_id, kind, back in written:
        state, key, surfaces = back.get("state"), back.get("key"), back.get("surfaces") or {}
        refs = [ref for e, _, ref in posts(result["effects"]) if e == effect_id]
        # A push is recorded with its branch, which `landed` reads.
        branch = back.get("branch") if kind == PUSHED else None
        if state in ("applied", "already_applied") and isinstance(key, str) and key and all(
                _surface(kind, key, ref, surfaces.get(ref)) for ref in refs) \
                and (kind != PUSHED or isinstance(branch, str) and WORK_BRANCH.fullmatch(branch)):
            effects.append(dict({"id": effect_id, "type": kind, "state": state, "key": key, "reason": None},
                                **({"branch": branch} if kind == PUSHED else {})))
            for ref in refs:
                findings.append(_finding(task, role, raised[ref], kind, key, surfaces[ref]))
        elif state in ("failed", "refused") and back.get("reason"):
            effects.append({"id": effect_id, "type": kind, "state": state, "key": None, "reason": back["reason"]})
        else:
            effects.append({"id": effect_id, "type": kind, "state": "failed", "key": None, "reason": "not_read_back"})
    return {"schema": "applied/1", "run": task["run"], "release": task["release"], "effects": effects,
            "findings": findings, "rulings": list(ruled)}


def _surface(kind: str, key: str, ref: str, at) -> bool:
    """Whether a posted Finding's surface was read back: a review comment's thread, or an annotation on the check run
    read back, keyed by that check run and the Finding's ref."""
    if kind == "create_check_run":
        return at == "%s:%s" % (key, ref)
    return isinstance(at, str) and THREAD.fullmatch(at) is not None


def _finding(task: dict, role: dict, raised: dict, kind: str, key: str, at: str) -> dict:
    """`finding/1`, written whole from the surface read back: a review comment's thread, or an annotation on the
    check run read back, keyed by the check run and the Finding's ref."""
    surface = {"type": "thread", "key": at} if kind == "submit_review" else {"type": "annotation", "key": at}
    out = {"schema": "finding/1", "id": finding_id(role["name"], surface),
           "source": {"lens": role["name"], "kind": "role", "actor": role["app"] + "[bot]"}, "surface": surface,
           "location": dict(raised["location"]), "category": raised["category"], "severity": raised["severity"],
           "criterion": raised["criterion"], "content_id": task["content_id"]}
    if "adopted_from" in raised:
        out["adopted_from"] = {"lens": raised["adopted_from"]["lens"], "surface": dict(raised["adopted_from"]["surface"])}
    return out


def outcome(task: dict, record: dict, refused=None) -> dict:
    """`outcome/1`: null for a Run whose every Effect was read back; the refusal's fault and code; or `environment`,
    `effect_failed`, when an Effect was not."""
    if refused is not None:
        fault, reason = refused
    elif any(e["state"] in ("failed", "refused") for e in record["effects"]):
        fault, reason = "environment", "effect_failed"
    else:
        fault, reason = None, None
    return {"schema": "outcome/1", "run": task["run"], "release": task["release"], "outcome": fault, "reason": reason}


def admitted(record: dict, run: str, role: dict, findings: list) -> dict:
    """What `apply` holds a Result to, from the Decision that admitted Run `run` in the pass record and the Role's
    manifest, as the Task was built: or Refused, as a Run no Decision admitted finds none (section 3.5)."""
    if shared.errors(record, "pass") or shared.errors(role, "role") or not isinstance(findings, list):
        raise task_.Refused("the pass record, the manifest or the findings cannot be read")
    entry = task_.decision_of(record, run)
    if entry is None:
        raise task_.Refused("no Decision admitted Run %s" % run)
    admit = entry["decision"]["admit"]
    intents = [i for i in role["intents"] if i["name"] == admit["intent"]]
    if role["name"] != admit["role"] or len(intents) != 1:
        raise task_.Refused("the manifest is not the admitted Role's, or does not declare its Intent")
    return {"run": run, "release": record["release"], "role": admit["role"], "intent": admit["intent"],
            "content_id": admit["content_id"], "item": dict(entry["decision"]["item"]),
            "permitted_effects": task_.permitted(admit, intents[0]), "findings": list(findings),
            **({"decision": task_.fixed(entry["decision"])} if admit["intent"] == task_.FIX else {}),
            **{part: admit[part] for part in CARRIED if part in admit}}


def taken(data: bytes, digest: str):
    """The Result `run` uploaded, taken by the digest `run` reported and never by name (section 3.6), or None."""
    if not isinstance(data, bytes) or digest != "sha256:" + hashlib.sha256(data).hexdigest():
        return None
    try:
        result = json.loads(data.decode("utf-8"))
    except ValueError:
        return None
    return result if not shared.errors(result, "result") else None


def job(admit: dict, result, read, write, mint, role: dict, config: dict, now: str, held=None, work=None) -> tuple:
    """`(applied/1, outcome/1)` for one Result. `read()` is the item read again, `(facts, head, runs, context, diff)`,
    `diff()` its diff's bytes, read only for a completed Result that posts a Finding and that every check needing no diff
    let through, from which the Task's diff is built again as the Run was given it (decisions 0146 and 0148);
    `mint(permissions)` a token for the item's repo with exactly those, as a transport, and `write(transport, type,
    request)` the effects port's read-back of one Effect. `held(effects)` is why a Result's push may not land, or None,
    `harness/bundle.py`'s `held` given the base commit and the read token: a Result that asks for a push with no `held`
    is refused, the Factory's, `push_not_held` (issue 139). Nothing is minted for a Result that is refused, and the
    token is revoked when the Effects are written, whatever happened (`mint` returns `(transport, revoke)`)."""
    if result is None:
        record = {"schema": "applied/1", "run": admit["run"], "release": admit["release"], "effects": [],
                  "findings": [], "rulings": []}
        return record, _ended(admit, ("environment", "result_unreadable"))
    seen = read()
    # The commit apply read is kept only where its read found the content the Run was admitted on (issue 2064): the
    # record's word, not checked. Taken before Effects; a diff read as other bytes moved that content, and keeps none.
    kept = seen[1] if seen[0].get("content_id") == admit["content_id"] and type(seen[1]) is str \
        and sending.SHA.fullmatch(seen[1]) else None
    record, ended = _job(admit, result, seen, write, mint, role, config, now, held, work)
    if kept is not None and ended.get("reason") != "content_moved":
        record = dict(record, head=kept)
    return record, ended


def _job(admit: dict, result: dict, seen: tuple, write, mint, role: dict, config: dict, now: str, held, work) -> tuple:
    """`job`'s `(applied/1, outcome/1)` for a Result read, from the item as `read()` gave it again, `seen`."""
    facts, head, runs, context, diff = seen
    # Every check that needs no diff is made first, a change under the Run among them, by the facts and the Result alone:
    # the diff is read again only for a Result they all let through, so no read of it can hide a change under the Run or
    # turn the Result's own refusal into the environment's (decisions 0146 and 0148).
    why = refusal(admit, result, facts, runs, context, config["kernel"], now, role, config["rubric"],
                  config["authority"], config["advisory"], config["github_run"], lines=False,
                  adoptable=config.get("adoptable"))
    if why is not None and len(why) > 2:
        record = dict(applied(admit, result, [], role, refused=why[1]), reasked=why[2])
        return record, outcome(admit, record, why[:2])
    if why is not None:
        record = applied(admit, result, [], role, refused=why[1])
        return record, outcome(admit, record, why)
    # The Task's diff, built again from the bytes the Decision admitted and cut as the Run's was: the lines a posted
    # Finding is held to (decision 0146), and so read only for a Result that posts one. Bytes that are not that content
    # are a change under the Run.
    texts = []
    if result["status"] == "completed" and posts(result["effects"]):
        try:
            text, _ = task_.diff_of(diff(), facts, admit, config)
        except task_.Refused:
            record = applied(admit, result, [], role, refused="content_moved")
            return record, outcome(admit, record, ("superseded", "content_moved"))
        texts = [text]
    admit = dict(admit, texts=texts)
    off = off_hunks(admit, result)
    if off is not None:
        record = applied(admit, result, [], role, refused=off)
        return record, outcome(admit, record, ("item", off))
    # A push is held to the base's list before any token is minted: refused, nothing is written (issue 139); one to a
    # repo not the Factory's own, before its bundle is taken (the 11-28 ruling).
    if result["status"] == "completed" and result["effects"].get("push_commits"):
        why = judged.consumer(admit["item"]["repo"], pushing._home()["repo"])
        pushed = ("environment", why) if why is not None else held(result["effects"]) if held is not None \
            else ("environment", "push_not_held")
        if pushed is not None:
            record = applied(admit, result, [], role, refused=pushed[1])
            return record, outcome(admit, record, pushed)
    told, refused = _dispatch(admit, result, head, work, role, config["github_run"])
    if refused is not None:
        record = applied(admit, result, [], role, refused=refused[-1])
        return record, outcome(admit, record, refused[:2])
    # When the Run began: its record's start, or, while it is listed before its name, its run's creation (decision
    # 0036). Neither read, a comment on the item cannot be recovered, and is refused as unreadable.
    since = next((r["started_at"] for r in runs if r["run"] == admit["run"]), None)
    if since is None and isinstance(context.get("unidentified_runs"), list):
        since = next((u["created_at"] for u in context["unidentified_runs"] if _this_run(u, config["github_run"])),
                     None)
    asked = requests(admit, result, head, role, since, told)
    ruled = rulings(result, facts)
    # A comment on the item is recovered by when the Run began: not read, nothing is minted and nothing written.
    if since is None and any(kind == "comment" and req["on"] == "item" for _, kind, req in asked):
        record = applied(admit, result, [], role, refused="run_start_unread")
        return record, outcome(admit, record, ("environment", "run_start_unread"))
    if not asked:
        record = applied(admit, result, [], role, ruled=ruled)
        return record, outcome(admit, record)
    try:
        wanted = identity.permissions(config["app"], config["needs"], [kind for _, kind, _ in asked])
        transport, revoke = mint(wanted)
    except identity.Refused as err:
        record = applied(admit, result, [], role, refused=str(err))
        return record, outcome(admit, record, ("environment", str(err)))
    written = []
    try:
        for effect_id, kind, req in asked:
            # A draft opens from the commit the push landed: a push that did not leaves the opening refused, unsent.
            if kind == OPENED and any(k == PUSHED and back.get("state") not in LANDED for _, k, back in written):
                written.append((effect_id, kind, {"state": "refused", "reason": NOT_APPLIED}))
                continue
            # A credential GitHub would not take ends every later write on it.
            if any(back.get("reason") == TOKEN_REFUSED for _, _, back in written):
                written.append((effect_id, kind, {"state": "refused", "reason": TOKEN_REFUSED}))
                continue
            # A comment on the item is recovered by its place, so none is sent after one that was not written.
            if kind == "comment" and req["on"] == "item" and any(
                    k == "comment" and r["on"] == "item" and back.get("state") not in ("applied", "already_applied")
                    for (e, k, back), (_, _, r) in zip(written, asked)):
                written.append((effect_id, kind, {"state": "failed", "reason": "earlier_comment_unwritten"}))
                continue
            try:
                written.append((effect_id, kind, _sent(work, transport, kind, req, written, write)))
            except (github.Unanswered, OSError, ValueError, KeyError, TypeError):
                # A write that raised is a failed Effect, never a claim.
                written.append((effect_id, kind, {"state": "failed", "reason": "effect_raised"}))
    finally:
        revoked = revoke()
    record = applied(admit, result, written, role, ruled=ruled)
    # A token GitHub did not confirm revoked may still write: the Run is the Factory's to look at.
    if revoked is not True:
        return record, outcome(admit, record, ("environment", "token_not_revoked"))
    # The first push or opening that did not land names the outcome: refused, as its code's owner's, a person's never as
    # another fault; failed, an Effect that failed (decision 0054). A later refusal follows from it.
    stop = next((back for _, k, back in written if k in (PUSHED, OPENED) and back.get("state") not in LANDED), None)
    refused = stop is not None and stop.get("state") == "refused"
    return record, outcome(admit, record, _owned(stop.get("reason")) if refused else None)


def _ended(admit: dict, why: tuple) -> dict:
    return {"schema": "outcome/1", "run": admit["run"], "release": admit["release"], "outcome": why[0],
            "reason": why[1]}
