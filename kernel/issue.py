"""Derive the State of an issue from its facts and run records, and decide what happens next on it (design §4.1).

State is never stored. `derive` is the only definition of an issue's, as derive.py's is of a pull request's,
and it reads only the issue's own facts. Its rows are tried in order and the first that holds gives the State, so
no two States overlap (I-44). It imports the calendar, the run records' readers, the reading of control labels and
`stale`, the one test of a wait against its Lifecycle's limit, from derive.py, and who is a person from gate.py, and
changes none of them (decision 0028).

`decide` is the issue's Admission: the Controller's acts, and the one Run admitted, with its own schema,
`issue-decision/1`. It asks the brakes before every act and Run, as decide.py does, and edits neither (decision 0031).
It wraps `_decide` as decide.py does: a wait past its State's limit in lifecycle/issue.json shows `stale`, counted
from when the issue last moved, which `moved_at` reads from the issue's own facts (decision 0034).
"""
from __future__ import annotations

from kernel import brakes
from kernel import terms as t
from kernel.derive import (acted_since_writer, in_progress, is_time, lasting, needs_person, run_deferral, runs_on, seconds,
                           since_writer, stale, standing_labels, unnamed_past, unnamed_within)
from kernel.gate import is_person

# The States of lifecycle/issue.json that a pull request's do not share. `held` and `not_served` are terms.py's.
NEW = "new"
TRIAGE = "triage"
READY = "ready"
IN_PROGRESS = "in_progress"
IN_REVIEW = "in_review"
DONE = "done"
DECLINED = "declined"

# The labels that let work go. Each counts from its latest add, and any removal at or after it ends it.
LABEL_TRIAGE = "factory:triage"
LABEL_READY = "factory:ready"
# What the issue's facts say was read in full: the flags `complete` requires in schemas/issue-facts.schema.json.
ISSUE_READ_IN_FULL = ("linked", "runs", "timeline")
# Who last reopened the issue: a person with write access, anyone else, or nobody.
REOPENED_BY = ("writer", "other", "never")
# The classes of a pull request, as the port gives them.
CLASSES = ("agent", "maintainer", "dependency", "outside")
# A pull request's timeline events that change its draft flag (trials/P-33.json), as the facts name them.
DRAFTED = "converted_to_draft"
READIED = "ready_for_review"
DRAFT_ACTIONS = ("converted_to_draft", "ready_for_review")
# The issue's timeline events that link a pull request to it by hand and unlink it (trial P-61), as the facts name them.
CONNECTED = "connected"
LINK_ACTIONS = ("connected", "disconnected")
# A pull request's closes and reopenings on its own timeline, a merge's close among them (trials/P-48.json, issue 672).
CLOSED = "closed"
CLOSE_ACTIONS = ("closed", "reopened")
# The kinds a declared Factory App may be read as: the Bot account of an App, or a Lens's. The queue App's is never
# read as one, whatever its name (issue 1033), as no issue is decided with its name declared (decision 0218).
APP_KINDS = ("app", "lens")
# What GitHub says of an issue: open, or closed.
ISSUE_STATES = ("open", "closed")
# The fewest and the most digits of a content id after its prefix, as schemas/issue-facts.schema.json gives them,
# written as shapes, as terms.py writes a time's: a length is no limit anyone chooses, and so is not configuration.
CONTENT_FEWEST = "ffff"
CONTENT_MOST = "ffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff"
# A commit's name is as long as this, of hexadecimal digits in lower case, as schemas/issue-facts.schema.json has it.
COMMIT_SHAPE = "ffffffffffffffffffffffffffffffffffffffff"
# The Intents of an issue's Runs that its State reads, as their run records name them. The issue's decision, which
# admits them, uses these codes. The readiness Run judges whether the issue is ready for this content, and its `apply`
# adds factory:ready. The opening Run creates the work's branch and its draft pull request.
JUDGE_READINESS = "judge-readiness"
OPENING = "open-pull-request"
# The investigating Run, which reads the issue and comments what it found, for this content.
INVESTIGATE = "investigate-issue"
# The three Intents above, each mapped in the configuration's `issues.intents` to its Role and App. A module holds
# only constants, so they are written out again. The decision admits `implement` too, the author Role's, below.
INTENTS = ("investigate-issue", "judge-readiness", "open-pull-request")
# The implementing Run (slice 2's S9, issue 825): the author Role's, `author_role`, on the draft the Factory opened for
# the issue, while that draft's required checks fail. No configuration names the author Role yet.
IMPLEMENT = "implement"     # terms.IMPLEMENT, the code the brakes count its rounds by
# How a linked pull request's head's required checks stand, as the facts give it (issue 825). A head whose required
# check GitHub has not listed yet, as for a few seconds after a push (trial P-42), is pending, never failing.
CHECKS = ("passing", "failing", "pending")
# How that draft's acceptance contract stands, as the facts give it (I-29).
CONTRACTS = ("approved", "none", "not_approved", "changed")

# The work item lifecycle/issue.json names: an issue's limits are read from that Lifecycle and no other.
WORK_ITEM = "issue"
# The classes of linked pull request whose opening or close moves the issue: the Factory's and a writer's.
MOVING_CLASSES = ("agent", "maintainer")
# The issue's Decision, and the Controller's acts on an issue: accept it, remove a label that no longer counts, and
# place a Hold when unmerged closes pass their bound.
SCHEMA = "issue-decision/1"
ACCEPT = "accept"
REMOVE_LABEL = "remove_label"
PLACE_HOLD = "place_hold"
# And the author Role's App marks the Factory's draft ready, at the head its checks passed on (decision 2646).
MARK_READY = "mark_ready"
# The States in which an issue admits nothing at all: its two ends, and not served.
ADMITS_NOTHING = frozenset({DONE, DECLINED, t.NOT_SERVED})
# The States whose labels the Controller keeps to what the Kernel reads (I-17).
KEPT = frozenset({NEW, TRIAGE, READY})
# The reasons that need a person: a Hold, a lapse, the brakes, a configuration or a fact that does not mend itself,
# and the end of what the Factory may do on its own. One to a line, so that each has a mutant. A Hold the Controller
# places for unmerged closes calls a person whatever its reason, the Pause's deferral of it too, and is not listed.
NEEDS_YOU_REASONS = frozenset({
    "human_hold",
    "timeline_bounded",
    "spans_broken",
    "merged_while_held",
    "merged_while_hands_off",
    "merged_while_declined",
    "closed_by_outsider_merge",
    "linked_twice",
    "contract_not_approved",
    "contract_changed",
    "acceptance_lapsed",
    "attempts_exhausted",
    "run_needs_person",
    "run_ceiling",
    "environment_ceiling",
    "act_ceiling",
    "triage_stands",
    "judged",
    "ready_removed",
    "no_statement",
    "intent_undeclared",
    "label_unreadable",
    "issues_unreadable",
    "limits_unreadable",
    "branch_not_pushed",
    "intents_unreadable",
    "intents_share_a_role",
    "intents_share_an_app",
    "facts_incomplete_lasting",
})
# The States and reasons that call nobody: an end, not served, the pull request's own Lifecycle, an issue nobody
# accepted (I-32), a person's own decline of the investigation, and a draft a person took back.
QUIET_STATES = frozenset({
    DONE,
    DECLINED,
    t.NOT_SERVED,
    IN_REVIEW,
})
QUIET_REASONS = frozenset({
    "not_accepted",
    "triage_removed",
    "returned_to_draft",
})


def states() -> tuple:
    """Every State this module derives, each a code: lifecycle/issue.json declares the same nine."""
    return (NEW, TRIAGE, READY, IN_PROGRESS, IN_REVIEW, t.HELD, t.NOT_SERVED, DONE, DECLINED)


def issue_labels() -> tuple:
    """The control labels the Kernel reads on an issue: the pull request's, as terms.py lists them, so that one added
    there is read here too, and factory:triage and factory:ready. A module holds only constants, so it is worked out."""
    return tuple(t.CONTROL_LABELS) + (LABEL_TRIAGE, LABEL_READY)


def unread_lists(facts: dict) -> list:
    """Names of the issue's lists that were not read in full. A flag is whole only if it is exactly true."""
    flags = facts.get("complete")
    flags = flags if isinstance(flags, dict) else {}
    return [name for name in ISSUE_READ_IN_FULL if flags.get(name) is not True]


def whole_actor(actor, config: dict) -> bool:
    """Who acted, read whole: a kind the Kernel knows, a name, and write access exactly true or false. The machine user
    is the approver the configuration names, and nobody else is; a person is never named like an App's bot (L-57)."""
    if not (isinstance(actor, dict) and actor.get("kind") in t.ACTOR_KINDS
            and isinstance(actor.get("name"), str) and actor["name"] != ""
            and type(actor.get("can_write")) is bool):
        return False
    if (actor["kind"] == t.MACHINE_USER) != (actor["name"] == config["approver"]):
        return False
    return not (actor["kind"] == "human" and actor["name"].endswith(t.BOT_SUFFIX))


def readable_events(events, config: dict) -> bool:
    """Whether every event of a control label can be read whole: what was done, by whom, and when. Another label's
    event is not read, but its label must be: it could be a control label's."""
    if not isinstance(events, list):
        return False
    for ev in events:
        if not isinstance(ev, dict) or not isinstance(ev.get("label"), str):
            return False
        if ev["label"] not in issue_labels():
            continue
        if ev.get("action") not in t.LABEL_ACTIONS or not is_time(ev.get("at")) or not whole_actor(ev.get("by"), config):
            return False
    return True


def readable_link(entry, config: dict) -> bool:
    """Whether a pull request that closes the issue can be read whole. Each says when it opened. An open one has neither
    closed nor merged; one that is not open says when it closed, and a merge closes it too: it opened, merged and
    closed in that order."""
    if not (isinstance(entry, dict) and type(entry.get("number")) is int and entry["number"] >= 1
            and entry.get("class") in CLASSES and whole_actor(entry.get("opener"), config)
            and all(type(entry.get(flag)) is bool for flag in ("open", "draft", "empty"))):
        return False
    if not is_time(entry.get("opened_at")):
        return False
    if not all(entry.get(when, "") is None or is_time(entry.get(when)) for when in ("merged_at", "closed_at")):
        return False
    if entry["open"] != (entry["closed_at"] is None) or (entry["open"] and entry["merged_at"] is not None):
        return False
    # The opening, the merge and the close, each that is there, in that order: a merge closes it, so it comes no later
    # than the close, and in the same second as it as a rule. Out of order is no chronology: its opening, read as the
    # newest movement, would hold off staleness, and its merge would make the issue done. A merge is there only with a
    # close, as read above.
    opened_on, merged_on, closed_on = entry["opened_at"], entry["merged_at"], entry["closed_at"]
    if closed_on is not None and closed_on < opened_on:
        return False
    if merged_on is not None and not (opened_on <= merged_on and merged_on <= closed_on):
        return False
    # The close of the issue the timeline names it the closer of: a pull request closes an issue only by merging, so
    # there is one only with a merge, and no earlier than it (P-33, issue 267).
    closer = entry.get("closed_issue_at", "")
    if closer is not None and not (is_time(closer) and merged_on is not None and merged_on <= closer):
        return False
    return (readable_draft_events(entry, config) and readable_link_events(entry) and readable_keyword(entry)
            and readable_close_events(entry, config) and readable_events(entry.get("label_events"), config))


def readable_keyword(entry: dict) -> bool:
    """Whether a pull request's closing keyword can be read: whether its references name the issue by one now, and each
    time it stood as the passes saw it, a span from when it was first seen to when it was first seen gone, or open while
    it stands: in order, none before the pull request opened, each ending no earlier than it began and before the next
    began, and only the last open: a keyword standing now with every span ended was put back since the last pass that saw
    it, and one taken out with its last span open was taken out since. And that it is
    listed for something, a keyword now or once seen, a link by hand or a close it made, so that none linked by nothing
    is read (issue 552)."""
    spans = entry.get("keyword_spans")
    if not (type(entry.get("keyword")) is bool and isinstance(spans, list)):
        return False
    if not all(isinstance(span, dict) and is_time(span.get("seen_at")) and "gone_at" in span
               and (span["gone_at"] is None or is_time(span["gone_at"]) and span["gone_at"] >= span["seen_at"]) for span in spans):
        return False
    if spans and entry["opened_at"] > spans[0]["seen_at"]:
        return False
    if any(span["gone_at"] is None or later["seen_at"] <= span["gone_at"] for span, later in zip(spans, spans[1:])):
        return False
    # Listed for something: a keyword now or once seen, a link by hand, or the close of the issue it made.
    return entry["keyword"] or bool(spans) or bool(entry["link_events"]) or entry["closed_issue_at"] is not None


def linked_now(entry: dict) -> bool:
    """Whether a pull request is linked to the issue now: by a closing keyword its references hold, or by hand."""
    return entry["keyword"] or bool(entry["link_events"]) and entry["link_events"][-1]["action"] == CONNECTED


def keyword_stood(entry: dict, when: str) -> bool:
    """Whether a pull request's closing keyword stood at `when`'s second, as the passes saw it: one span of it began
    before that second and had not been seen gone before it (issue 552). A keyword first seen in that second carries no
    order against it; one seen gone in that second or after still stood. A keyword taken out before the merge and put
    back after it began a span after it, which reaches back to nothing."""
    return any(span["seen_at"] < when and (span["gone_at"] is None or span["gone_at"] >= when) for span in entry["keyword_spans"])


def readable_link_events(entry: dict) -> bool:
    """Whether a pull request's links to the issue by hand and unlinkings can be read: each one or the other, with its
    time, in the order the issue's timeline lists them, two in one second among them; each a change of the link, so the
    two alternate and the first is a link; none before the pull request opened, which nothing can link. None at all is
    a link by a closing keyword, which raises no event (trials/P-33.json), and is read as carrying no time (issue 551)."""
    events = entry.get("link_events")
    if not isinstance(events, list):
        return False
    if not all(isinstance(ev, dict) and ev.get("action") in LINK_ACTIONS and is_time(ev.get("at")) for ev in events):
        return False
    if events and (events[0]["action"] != CONNECTED or entry["opened_at"] > events[0]["at"]):
        return False
    return not any(later["at"] < ev["at"] or later["action"] == ev["action"] for ev, later in zip(events, events[1:]))


def readable_close_events(entry: dict, config: dict) -> bool:
    """Whether a pull request's closes and reopenings can be read: each one or the other, by whom, read whole as a label
    event's actor is, which a hold a person's close releases needs (issue 552), and with its time, in the order its
    timeline lists them, two in one second among them; each a change, so the two alternate and the first is a close; none
    before it opened; and the last its close now, closed at its closed_at, or none and open (issue 672). A merge closes
    it too, at the merge (trials/P-48.json)."""
    events = entry.get("close_events")
    if not isinstance(events, list):
        return False
    if not all(isinstance(ev, dict) and ev.get("action") in CLOSE_ACTIONS and is_time(ev.get("at"))
               and whole_actor(ev.get("by"), config) for ev in events):
        return False
    if events and (events[0]["action"] != CLOSED or not entry["opened_at"] <= events[0]["at"]):
        return False
    if any(b["at"] < a["at"] or b["action"] == a["action"] for a, b in zip(events, events[1:])):
        return False
    # A merge closes a pull request for good: nothing from its merge's second on but the merge's own close, which with
    # the order above leaves it open until that second (trials/P-48.json; Astra).
    merged = entry["merged_at"]
    if merged is not None and len([ev for ev in events if ev["at"] >= merged]) != 1:
        return False
    last = events[-1] if events else None
    if entry["closed_at"] is None:
        return last is None or last["action"] != CLOSED
    # Its last close no earlier than closed_at, and within max_close_lag_seconds of it: GitHub dates the event a second
    # after closedAt at times, as it did an issue's in trials/P-48.json (the Claude review).
    # With no limit that can be read, only a close in closed_at's own second is read; the limit itself defers where the
    # wait is asked (row 1).
    lag = config.get("limits", {}).get("max_close_lag_seconds") if isinstance(config.get("limits"), dict) else None
    bound = lag if type(lag) is int and 1 <= lag else 1
    return (last is not None and last["action"] == CLOSED
            and 0 <= seconds(last["at"]) - seconds(entry["closed_at"]) < bound)


def closed_before(entry: dict, when: str) -> bool:
    """Whether a pull request stood closed before `when`'s second: its last close or reopening before it is a close. GitHub
    clears closed_at on a reopening, so a reopening after `when` leaves it closed then (issue 672)."""
    before = [ev for ev in entry["close_events"] if ev["at"] < when]
    return bool(before) and before[-1]["action"] == CLOSED


def closed_by_a_person_after(entry: dict, when: str, config: dict) -> bool:
    """Whether a person closed a pull request after `when`'s second, by a close that was not its merge's: a person's
    close of a rival after the first merge releases the hold its link made, for good, as an unlinking does, so a
    reopening since, by anyone, moves nothing (issue 552, ruling (2) (a)). A close in that second carries no order
    against it, and the merge's own close, the one in or after its merge's second, is no release, whoever enqueued it
    (trials/P-48.json). GitHub may date a close's event up to max_close_lag_seconds after the close
    (readable_close_events), so a close counts only with its event that long after `when`, no close in that second
    reading as after it (Muse). Its event is its one time that no later fact changes: closed_at, which a reopening
    clears, would let a reopening undo a release (Astra). With no limit that can be read, no close releases."""
    lag = config.get("limits", {}).get("max_close_lag_seconds") if isinstance(config.get("limits"), dict) else None
    if not (type(lag) is int and 1 <= lag):
        return False
    merged = entry["merged_at"]
    return any(ev["action"] == CLOSED and is_person(ev["by"]) and (merged is None or ev["at"] < merged)
               and seconds(ev["at"]) - seconds(when) >= lag for ev in entry["close_events"])


def linked_by_hand_before(entry: dict, when: str) -> bool:
    """Whether a pull request stood linked to the issue by hand before `when`'s second: its last link or unlinking
    before it is a link. One linked in that second, or by a closing keyword alone, carries no order against it."""
    before = [ev for ev in entry["link_events"] if ev["at"] < when]
    return bool(before) and before[-1]["action"] == CONNECTED


def readable_draft_events(entry: dict, config: dict) -> bool:
    """Whether a pull request's conversions to a draft and markings ready can be read: each one or the other, by whom, with its
    time, in the order the timeline lists them, which is the order they happened, two in one second among them; each
    changing the flag, so a conversion follows a marking ready and the other way round; and the last of them its flag
    now, since a timeline that ends on a conversion leaves a draft (P-33); none before it opened, which no pull request can
    have. One after it closed is read: no trial says GitHub refuses it, and refusing it would let its author stall the
    issue by toggling a closed pull request, while undoing it costs nothing."""
    events = entry.get("draft_events")
    if not isinstance(events, list):
        return False
    if not all(isinstance(ev, dict) and ev.get("action") in DRAFT_ACTIONS and is_time(ev.get("at")) for ev in events):
        return False
    if not all(whole_actor(ev.get("by"), config) for ev in events):
        return False
    if events and events[0]["at"] < entry["opened_at"]:
        return False
    if any(later["at"] < ev["at"] or later["action"] == ev["action"] for ev, later in zip(events, events[1:])):
        return False
    return not events or (events[-1]["action"] == DRAFTED) == entry["draft"]


def readable_content(facts: dict) -> bool:
    """A content id in its one form, `sha256:` and as many lower-case hexadecimal digits as the schema allows, no
    fewer than CONTENT_FEWEST has and no more than CONTENT_MOST; and when the content last changed."""
    cid = facts.get("content_id")
    if not (isinstance(cid, str) and cid.startswith(t.CONTENT_PREFIX)):
        return False
    digits = cid[len(t.CONTENT_PREFIX):]
    return (len(CONTENT_FEWEST) <= len(digits) <= len(CONTENT_MOST) and all(c in t.HEX_DIGITS for c in digits)
            and is_time(facts.get("content_changed_at")))


def readable_names(names) -> bool:
    """Every label's name the issue carries, as a list of names: the Consumer entry may leave any of them out."""
    return isinstance(names, list) and all(isinstance(name, str) and name != "" for name in names)


def readable_type(facts: dict) -> bool:
    """The issue's type, a name or null where it has none, given and never defaulted: the Consumer entry may leave it
    out."""
    if not ("type" in facts and (facts["type"] is None or (isinstance(facts["type"], str) and facts["type"] != ""))):
        return False
    return readable_type_events(facts)


def readable_type_events(facts: dict) -> bool:
    """Whether the changes of the issue's type can be read: each the type before and after, a name or null for none,
    and a change, with its time, in the order the timeline lists them; each from the type the last left, and the last
    leaving the type as it is now (issue 551). Row 1 does not read them at the merge while the Consumer entry has no history."""
    events = facts.get("type_events")
    if not isinstance(events, list):
        return False
    names = ("from", "to")
    if not all(isinstance(ev, dict) and is_time(ev.get("at")) and all(
            name in ev and (ev[name] is None or (isinstance(ev[name], str) and ev[name] != "")) for name in names)
               for ev in events):
        return False
    if any(later["at"] < ev["at"] or later["from"] != ev["to"] for ev, later in zip(events, events[1:])):
        return False
    if any(ev["from"] == ev["to"] for ev in events):     # each changes the type, as a link event changes the link
        return False
    return not events or events[-1]["to"] == facts["type"]


def readable_issues(config: dict) -> bool:
    """Whether the configuration's `issues` block can be read whole: a date or null, two lists of names, and for each
    label that lets work go an App's name or null. Null serves nothing and declares nobody; anything else could."""
    issues = config.get("issues")
    if not (isinstance(issues, dict) and (issues.get("served_from") is None or is_time(issues.get("served_from")))
            and readable_names(issues.get("left_out_labels")) and readable_names(issues.get("left_out_types"))):
        return False
    apps = issues.get("label_apps")
    return isinstance(apps, dict) and all(
        name in apps and (apps[name] is None or (isinstance(apps[name], str) and apps[name] != ""))
        for name in (LABEL_TRIAGE, LABEL_READY))


def latest_adds(events: list, name: str) -> list:
    """The events that added `name`, factory:triage or factory:ready, in the latest second any did; none if none did, or
    if any removal came at or after them: these labels let work go, so a removal in the same second stops it. Which of
    two adds in one second came last cannot be told, so every one of them is read, and each must count."""
    adds = [ev for ev in events if ev["label"] == name and ev["action"] == "labeled"]
    if not adds:
        return []
    last = max(ev["at"] for ev in adds)
    if any(ev["label"] == name and ev["action"] == "unlabeled" and ev["at"] >= last for ev in events):
        return []
    return [ev for ev in adds if ev["at"] == last]


def declared(by: dict, name: str, config: dict) -> bool:
    """Whether `by` is the one Factory App the configuration declares for the label `name`. None is declared until
    the Apps are registered, and then only a person's label counts."""
    app = config["issues"]["label_apps"].get(name)
    return app is not None and by["kind"] in APP_KINDS and by["name"] == app


def judged_here(at: str, facts: dict, runs: list) -> bool:
    """Whether the readiness Run behind a factory:ready the Factory added at `at` judged the issue's present content:
    the latest readiness Run on the issue that started no later than the label completed, for this content. Runs that
    started in that one second must all have. One still running has judged nothing, and with no record, as once it has
    expired, nothing shows the content was judged: the label does not count, and the issue stays in triage."""
    mine = [r for r in runs_on(runs, facts) if r["intent"] == JUDGE_READINESS and r["started_at"] <= at]
    if not mine:
        return False
    last = max(r["started_at"] for r in mine)
    return all(r["status"] == "completed" and r["content_id"] == facts["content_id"]
               for r in mine if r["started_at"] == last)


def counts(facts: dict, runs: list, config: dict, name: str) -> bool:
    """Whether the label `name` counts (I-41): factory:triage, factory:ready or factory:admit.

    It was added by a person with write access, or by the Factory App declared for it. factory:triage and
    factory:ready were added in the issue's present life; a person's admission outlasts a reopening. factory:ready and
    factory:admit were added after the content last changed. A factory:ready the Factory added counts only for the
    content its readiness Run judged. A label added in the same second as an edit or a reopening does not count.
    """
    if name == t.LABEL_ADMIT:
        standing = standing_labels(facts).get(name)
        placed = [] if standing is None else [standing]
    else:
        placed = latest_adds(facts["label_events"], name)
    if not placed:
        return False
    at = placed[0]["at"]
    if not all(is_person(ev["by"]) or declared(ev["by"], name, config) for ev in placed):
        return False
    if name != t.LABEL_ADMIT and at <= facts["life_started_at"]:
        return False
    if name != LABEL_TRIAGE and at <= facts["content_changed_at"]:
        return False
    if name == LABEL_READY and not all(is_person(ev["by"]) for ev in placed) and not judged_here(at, facts, runs):
        return False
    return True


def added_in_this_life(facts: dict, config: dict, name: str) -> bool:
    """Whether factory:triage or factory:ready stands as added in the present life by a person with write access or the
    App declared for it, whatever else it needs to count."""
    placed = latest_adds(facts["label_events"], name)
    return (bool(placed) and placed[0]["at"] > facts["life_started_at"]
            and all(is_person(ev["by"]) or declared(ev["by"], name, config) for ev in placed))


def admitted_once(entry: dict) -> bool:
    """Whether a person with write access has ever admitted this outsider's pull request. It stays linked when its
    author pushes again, though no Run is admitted on it then (I-36)."""
    return any(ev["label"] == t.LABEL_ADMIT and ev["action"] == "labeled" and is_person(ev["by"])
               for ev in entry["label_events"])


def is_linked(entry: dict) -> bool:
    """Whether a pull request that closes the issue moves it (I-39): a Factory App opened it, or a person with write
    access, or it is an outsider's the Maintainer once admitted. A dependency bot's moves nothing here."""
    if entry["class"] == "agent":
        return True
    if entry["class"] == "maintainer":
        return True
    return entry["class"] == "outside" and admitted_once(entry)


def served(facts: dict, config: dict) -> bool:
    """Whether the Consumer entry serves the issue: its present life began on or after the date issues are served from,
    and neither its type nor any of its labels is left out. With no date, which is the default, none is served."""
    issues = config["issues"]
    start = issues["served_from"]
    if not is_time(start) or facts["life_started_at"] < start:
        return False
    if facts["type"] in issues["left_out_types"]:
        return False
    return not any(label in issues["left_out_labels"] for label in facts["label_names"])


def accepted(facts: dict, runs: list, config: dict) -> bool:
    """Accepted: served, and opened by a person with write access, or factory:admit counts on it (I-42). Whether the
    Consumer entry serves it is row 3, read before this; so rows 6 to 9 are reached only by an accepted issue."""
    return is_person(facts["author"]) or counts(facts, runs, config, t.LABEL_ADMIT)


def work_began(facts: dict, links: list, config: dict) -> bool:
    """Whether acceptance lapsed after work began, which the Maintainer is told: a person once admitted the issue, so
    acceptance held, and it has a linked pull request, or carries factory:triage or factory:ready added in this life by
    a person or the App declared for it. An issue never accepted only waits."""
    if not admitted_once(facts):
        return False
    # An open linked pull request counts in any life; a closed one only in the life it closed in.
    here = [p for p in links if p["open"] or p["closed_at"] >= facts["life_started_at"]]
    return bool(here) or any(added_in_this_life(facts, config, name) for name in (LABEL_TRIAGE, LABEL_READY))


def placed_by_a_person(labels: dict, facts: dict) -> bool:
    """Whether hands-off binds as a person's: a person placed it, and no person removed it in that same second. Placed
    by anyone else, or so removed, it is read as a Hold, as on a pull request."""
    placed = labels.get(t.LABEL_HANDS_OFF)
    if placed is None or not is_person(placed["by"]):
        return False
    return not any(ev["label"] == t.LABEL_HANDS_OFF and ev["action"] == "unlabeled" and ev["at"] == placed["at"]
                   and is_person(ev["by"]) for ev in facts["label_events"])


def out(state, reason: str, evidence: list) -> dict:
    return {"state": state, "reason": reason, "evidence": evidence}


def readable_close(facts: dict) -> bool:
    """Whether the first close of the issue's present life can be read whole: a time no earlier than the life began
    while the issue is closed; while it is open, null unless anyone but a writer reopened it last, which undid a close
    of this life, no earlier than the life began and no later than that reopening. A writer's reopening began the life,
    so the close it undid is the earlier life's."""
    when, began = facts.get("closed_first_at", ""), facts.get("life_started_at")
    if facts["state"] == "open" and facts.get("reopened_last_by") != "other":
        return when is None
    # The life's start is the life's to read; where it reads, the close came no earlier.
    return is_time(when) and (not is_time(began) or began <= when)


def readable_reopening(facts: dict) -> bool:
    """Whether when the issue was last reopened can be read whole: null when it never was; the start of the present
    life when a person with write access reopened it last, since that reopening began the life; and a time no earlier
    than that start when anyone else did, since a writer's later reopening would have begun a life of its own."""
    who, when, undone = facts["reopened_last_by"], facts.get("reopened_last_at", ""), facts.get("closed_first_at")
    if who == "never":
        return when is None
    if not is_time(when):
        return False
    if who == "writer":
        return when == facts["life_started_at"]
    # Anyone else's reopening undid the first close of this life, which came no later than it; that close is a time
    # no earlier than the life began, since the state was read first (readable_close), so the reopening is in the life.
    return undone <= when


def closed_at(facts: dict, when: str) -> bool:
    """Whether the issue stood closed at `when`, so that a merge then could not close it: its present life was first
    closed no later than that second, and no one but a writer had reopened it before that second, which would have
    left it open. A close or a reopening in that second leaves it read as closed, the reading that names the
    contradiction. Where an outsider's reopening came before it and the issue is closed again now, the facts carry no
    time for that second close: it is read as standing at `when`, the reading that names the contradiction."""
    if facts["closed_first_at"] is None or not facts["closed_first_at"] <= when:
        return False
    if facts["reopened_last_by"] == "other" and facts["reopened_last_at"] < when:
        return facts["state"] == "closed"
    return True


def as_of(item: dict, when: str) -> dict:
    """`item`, an issue or a linked pull request, with its control label events up to `when` alone: its labels as they
    stood then. An event of another label is not read, so its time is not either."""
    return dict(item, label_events=[ev for ev in item["label_events"]
                                    if ev["label"] in t.CONTROL_LABELS and ev["at"] <= when])


def released_since(item: dict, name: str, when: str) -> bool:
    """Whether a person removed the label `name` from `item` after `when`: only a person ends what a label holds,
    and a removal in the second of `when` is read as before it."""
    return any(ev["label"] == name and ev["action"] == "unlabeled" and ev["at"] > when and is_person(ev["by"])
               for ev in item["label_events"])


def stopped_before(facts: dict, when: str) -> list:
    """The labels that held the issue itself when the merge at `when` landed and that no person has released since: a
    Hold, whoever placed it, and hands-off anyone but a person placed. Placed later, a label does not touch what the
    merge did; placed in the merge's second, the reading that stops work wins; released by a person since, it was
    answered, and placed again after that it is a Hold of its own; an App's removal releases nothing. A linked draft's
    labels are not read here (decision 0141)."""
    past = as_of(facts, when)
    return [name for name in (t.LABEL_HOLD, t.LABEL_HANDS_OFF)
            if name in standing_labels(past) and not released_since(facts, name, when)]


def a_persons_hands_off(labels: dict, facts: dict, drafts: list) -> bool:
    """Whether a person's hands-off stands on the issue or on its linked draft: the Factory never acts on it, and leaves
    a queued item to merge under it."""
    return any(placed_by_a_person(each, item)
               for each, item in [(labels, facts)] + [(standing_labels(p), p) for p in drafts])


def hands_off_stood(facts: dict, when: str) -> bool:
    """Whether a person's hands-off stood on the issue itself at `when`, by its label events' times, and no person has
    removed it since: only a person ends it, and an App's removal ends nothing. A linked draft's is not read here
    (decision 0141)."""
    past = as_of(facts, when)
    return placed_by_a_person(standing_labels(past), past) and not released_since(facts, t.LABEL_HANDS_OFF, when)


def held_by(labels: dict, drafts: list) -> list:
    """The labels that hold the issue: a Hold, whoever placed it, and hands-off anyone but a person placed, on the issue
    or on its linked draft."""
    on_drafts = [standing_labels(p) for p in drafts]
    return [name for name in (t.LABEL_HOLD, t.LABEL_HANDS_OFF) if name in labels or any(name in d for d in on_drafts)]


def stands(facts, config: dict):
    """How the issue stands for the pull request the Factory opened for it (decision 0232): `closed` while GitHub says
    so; `held` while a Hold stands on the issue, or hands-off anyone but a person placed; `open` else, a person's
    hands-off among them (the Factory never acts under it, and a dequeue is an act); None where it cannot be read.
    Only the issue's state and own label events are read, never the rows of `derive`."""
    if not isinstance(facts, dict) or facts.get("state") not in ISSUE_STATES:
        return None
    if facts["state"] == "closed":
        return "closed"
    flags = facts.get("complete")
    if not (isinstance(flags, dict) and flags.get("timeline") is True and readable_events(facts.get("label_events"), config)):
        return None
    labels = standing_labels(facts)
    if placed_by_a_person(labels, facts):
        return t.ISSUE_OPEN
    return t.HELD if t.LABEL_HOLD in labels or t.LABEL_HANDS_OFF in labels else t.ISSUE_OPEN


def derive(facts: dict, runs: list, config: dict) -> dict:
    """Return {'state', 'reason', 'evidence'} for one issue. `state` is None when a fact cannot be read.

    What was read short or cannot be read is read first, a closed issue's too: rows 1 and 2 read the linked pull
    requests and the timeline, and neither terminal State admits anything.
    """
    # A read the port cut at its bound, the issue's timeline or its linked pull requests', defers on its own code, before
    # any list read short, and calls a person: more comments never bring it back under the bound (decision 0234). A flag not exactly true or false is a
    # gap in the timeline, never read as within it.
    bounded = facts.get("timeline_bounded")
    if bounded is True:
        return out(None, "timeline_bounded", ["timeline"])
    # A chain of keyword spans the pass records broke, while something names the issue, defers on its own code and calls
    # a person: no later pass mends it (decision 0253). Anything but exact true is read as not broken, since the
    # linked list it leaves read short defers the issue all the same.
    if facts.get("spans_broken") is True:
        return out(None, "spans_broken", ["linked"])
    gaps = [name for name in ISSUE_READ_IN_FULL if name in unread_lists(facts) or (name == "timeline" and bounded is not False)]
    if gaps:
        return out(None, "facts_incomplete", gaps)
    if facts.get("state") not in ISSUE_STATES or not readable_close(facts):
        return out(None, "state_unreadable", [])
    # Who opened the issue, of what kind: only a person who opened it accepts it by authorship.
    if not whole_actor(facts.get("author"), config):
        return out(None, "author_unreadable", [])
    if not readable_events(facts.get("label_events"), config):
        return out(None, "label_unreadable", [])
    if not readable_names(facts.get("label_names")):
        return out(None, "label_unreadable", [])
    if not (isinstance(facts.get("linked"), list) and all(readable_link(p, config) for p in facts["linked"])):
        return out(None, "linked_unreadable", [])
    # Each pull request once: one listed twice would count as two links (issue 551).
    if len({p["number"] for p in facts["linked"]}) != len(facts["linked"]):
        return out(None, "linked_unreadable", [])
    if not (is_time(facts.get("life_started_at")) and facts.get("reopened_last_by") in REOPENED_BY
            and readable_reopening(facts)):
        return out(None, "life_unreadable", [])
    if not readable_content(facts):
        return out(None, "content_unreadable", [])
    if not readable_type(facts):
        return out(None, "type_unreadable", [])
    # What the Consumer entry says of issues is read whole too: a block that cannot be read could serve any issue.
    if not readable_issues(config):
        return out(None, "issues_unreadable", [])

    links = [p for p in facts["linked"] if is_linked(p)]
    # Rows 4 to 7 read the links as they stand: a pull request whose keyword an edit took out, which the port keeps
    # listing for row 1, and which no link by hand holds, opens nothing (issue 552).
    open_links = [p for p in links if p["open"] and linked_now(p)]
    drafts = [p for p in open_links if p["draft"]]
    labels = standing_labels(facts)
    # Row 1. A merge at the start of a life is in it: the reading that stops work wins. A merge that landed after a
    # person had closed the issue, after anyone but a person with write access had reopened it, which begins no life
    # (I-41), or while a Hold stood, is the platform doing what the Controller should have prevented, a dequeue on
    # that close or hold (issue 227, the Maintainer's ruling): it is never done. The State the person put the issue in
    # stays, and the reason names the contradiction, so that a person sees it. Each is read against the first such
    # merge, by the times the facts carry: the first close of this life before the merge's second is a person's,
    # since the merge's own close comes no earlier than the merge, and no later close or reopening by anyone moves it;
    # a reopening or a Hold in that second stops work, so it wins. A person's hands-off is no Hold: the Factory
    # leaves a queued item to merge under it, so a Hold beside it is no contradiction; the hands-off itself stays.
    # A merge is read as it stood at the merge, never from the pull request's references as they stand now, which an
    # edit after the merge can change (P-46, issue 267): it closed the issue, as the issue's timeline names it the
    # closer, or it landed while the issue stood closed, when it could close nothing.
    # An admitted outsider's merge never makes the issue done: its author may edit its description after the
    # approval, and GitHub then closes every issue the description names, with the pull request the closer (P-48,
    # issue 280). Only its author and those with write access can edit it, so the Factory's own and a person's stay.
    # The contradictions are read first, an outsider's merge among the rest, so a person's close or Hold still wins.
    in_life = [p for p in links
               if p["merged_at"] is not None and not p["empty"] and p["merged_at"] >= facts["life_started_at"]]
    merged = [p for p in in_life if p["closed_issue_at"] is not None or closed_at(facts, p["merged_at"])]
    merges = [str(p["number"]) for p in merged]
    if merged:
        first = min(p["merged_at"] for p in merged)
        if facts["closed_first_at"] is not None and facts["closed_first_at"] < first:
            return out(DECLINED, "merged_while_declined", merges)
        # The first merge closed nothing: it is here because the issue stood closed at it, in its second (issue 267).
        if all(p["closed_issue_at"] is None for p in merged if p["merged_at"] == first):
            return out(DECLINED, "merged_while_declined", merges)
        if facts["reopened_last_by"] == "other" and facts["reopened_last_at"] <= first:
            return out(DECLINED, "merged_while_declined", merges)
        # A State only a person ends, as it stood at the first merge, stays: the platform's close is no person's
        # (issue 522). Row 3 is read before row 4, as below. Only what the facts place at the merge is read, so that no
        # terminal State is left by a fact with no time: the issue's own label events, and the Hold. A person's
        # hands-off on the issue stands until a person removes it, and the merge then reads on; one removed since still
        # lets a Hold beside it pass, as the Factory leaves a queued item to merge under it. A linked draft's labels are
        # not read: its flag at the merge can be read from its timeline, but when it became linked by a keyword cannot,
        # so neither its Hold nor its hands-off is placed at the merge (decision 0141). The Consumer entry, whose
        # configuration has no history, and a left-out label or type carry no time that row 1 reads, and read as
        # before: "Facts: a closing keyword's link timed by the first pass that saw it, and the Consumer entry at the
        # merge (after the first cut)" (issue 552).
        past = as_of(facts, first)
        if hands_off_stood(facts, first):
            return out(t.NOT_SERVED, "merged_while_hands_off", merges)
        if stopped_before(facts, first) and not placed_by_a_person(standing_labels(past), past):
            return out(t.HELD, "merged_while_held", merges)
        # Two pull requests linked by hand before the first merge's second, neither closed before it, were two links at
        # it: the issue stood held (row 4), and the merge leaves it so (issue 551). Each is read as it stood at the
        # merge: an outsider's only where a person had admitted it by then, so no admission after the merge moves a
        # done issue; and open or closed by its closes and reopenings, so no reopening after the merge does (issue
        # 672). One unlinked at or after the merge lets the merge read on for good, as a Hold's removal does: a
        # link made again since moves nothing. Who unlinked it carries no actor until trial P-61 shows who can. A closing
        # keyword's link stood where one span of it, as the passes saw it, began before the merge's second and was not
        # seen gone before it (issue 552): the port keeps listing a pull request once a pass saw its keyword, so no edit
        # after the merge moves the issue, and a keyword first seen after it, or taken out before it and put back after,
        # reaches back to nothing. A link in the merge's second, or one no pass timed, reads as before: the Factory's merge
        # beside another in its second is done (decision 0132). A person's close of a rival, its event at least
        # max_close_lag_seconds after the merge's second, releases it for good, as an unlinking does; anyone else's close,
        # one that may have been in that second, and a merge, release nothing (ruling (2) (a)).
        stood = [str(p["number"]) for p in facts["linked"] if is_linked(as_of(p, first))
                 and (linked_by_hand_before(p, first)
                      and not any(ev["action"] != CONNECTED and ev["at"] >= first for ev in p["link_events"])
                      or keyword_stood(p, first))
                 and not closed_by_a_person_after(p, first, config)
                 and not closed_before(p, first)]
        # A person's hands-off that stood beside them excuses them, as it excuses a Hold: the issue stood not served then
        # (row 3 before row 4), and the hands-off, removed since, lets the merge read on.
        if len(stood) > 1 and not placed_by_a_person(standing_labels(past), past):
            return out(t.HELD, "merged_while_held", stood)
        # Done only where the Factory's merge or a person's, in the first merge's second, closed the issue; where
        # only an outsider's did, a person decides whether the work is done (issue 280).
        closers = [p for p in merged if p["merged_at"] == first and p["closed_issue_at"] is not None]
        if any(p["class"] != "outside" for p in closers):
            return out(DONE, "merged", [str(p["number"]) for p in merged if p["class"] != "outside"])
        return out(DECLINED, "closed_by_outsider_merge", [str(p["number"]) for p in merged if p["class"] == "outside"])
    # Any other merge in this life closed nothing and landed while the issue stood open. While the issue is still
    # open and the merge was read within max_close_lag_seconds of it, GitHub may not have closed the issue yet, a
    # second or two after the merge (P-33): the issue waits, quietly, for a read after the close, and admits nothing,
    # which could open a second pull request. Read later, the merge closed nothing and never will, as an edit after
    # the merge that added the reference (P-46): it is no merge of this issue, and the rows below read the issue.
    if in_life and facts["state"] == "open":
        lag = config.get("limits", {}).get("max_close_lag_seconds") if isinstance(config.get("limits"), dict) else None
        if not (type(lag) is int and lag >= 1):
            return out(None, "limits_unreadable", [])
        if not is_time(facts.get("read_at")):
            return out(None, "linked_unreadable", [])
        closing = [str(p["number"]) for p in in_life if seconds(facts["read_at"]) - seconds(p["merged_at"]) < lag]
        if closing:
            return out(None, "merge_closing", closing)
    # Row 2.
    if facts["state"] != "open":
        return out(DECLINED, "closed", [])
    if facts["reopened_last_by"] == "other":
        return out(DECLINED, "reopened_by_other", [])
    # Row 3.
    if not served(facts, config):
        return out(t.NOT_SERVED, "left_out", [])
    if a_persons_hands_off(labels, facts, drafts):
        return out(t.NOT_SERVED, "hands_off", [t.LABEL_HANDS_OFF])
    # Row 4. A Hold, whoever placed it, and hands-off anyone but a person placed, on the issue or its linked draft.
    stops = held_by(labels, drafts)
    if stops:
        return out(t.HELD, "human_hold", stops)
    if len(open_links) > 1:
        return out(t.HELD, "linked_twice", [str(p["number"]) for p in open_links])
    # Row 5. If acceptance lapsed after work began, the Maintainer is told.
    if not accepted(facts, runs, config):
        return out(NEW, "acceptance_lapsed" if work_began(facts, links, config) else "not_accepted", [])
    # Rows 6 and 7.
    if open_links and not open_links[0]["draft"]:
        return out(IN_REVIEW, "linked_ready", [str(open_links[0]["number"])])
    if open_links:
        return out(IN_PROGRESS, "linked_draft", [str(open_links[0]["number"])])
    if any(r["intent"] == OPENING for r in in_progress(runs_on(runs, facts))):
        return out(IN_PROGRESS, "opening_run", [])
    # Rows 8 to 10.
    if counts(facts, runs, config, LABEL_READY):
        return out(READY, "ready", [])
    if counts(facts, runs, config, LABEL_TRIAGE):
        return out(TRIAGE, "triage", [])
    return out(NEW, "acceptance_due", [])


# What is admitted on an issue, and when `apply` refuses (design §4.1, decision 0031).


def _attention(state, reason, working: bool) -> str:
    # An unreadable fact that does not mend itself needs a person even with no State.
    if state is None and reason not in NEEDS_YOU_REASONS:
        return t.NONE
    if working:
        return t.WORKING
    if reason in NEEDS_YOU_REASONS:
        return t.NEEDS_YOU
    if state in QUIET_STATES or reason in QUIET_REASONS:
        return t.NONE
    return t.READY


def _decision(facts, state, reason, evidence, outcome, working=False, **extra) -> dict:
    d = {
        "schema": SCHEMA,
        "item": facts["item"],
        "state": state,
        "reason": reason,
        "evidence": list(evidence),
        "attention": _attention(state, reason, working),
        "outcome": outcome,
    }
    d.update(extra)
    return d


def readable_comments(comments) -> bool:
    """The latest comment of each Factory App that commented: its App's name, and when."""
    return isinstance(comments, list) and all(
        isinstance(c, dict) and isinstance(c.get("by"), str) and c["by"] != "" and is_time(c.get("at"))
        for c in comments)


def readable_writer(facts: dict) -> bool:
    """When a person with write access last acted, and last commented: a time, or null where none has. Never
    defaulted: a time left out could renew nothing, or everything."""
    return all(facts.get(name, "") is None or is_time(facts.get(name))
               for name in ("last_writer_action_at", "last_writer_comment_at"))


def branch_told(facts: dict) -> bool:
    """Whether the issues port told the next opening's branch: `complete.branch` exactly true. Not one of the lists every
    rule reads (`ISSUE_READ_IN_FULL`): a branch not told defers an opening alone (decision 0242)."""
    flags = facts.get("complete")
    return isinstance(flags, dict) and flags.get("branch") is True


def readable_head(facts: dict) -> bool:
    """The head of the branch the next opening Run would push to, told: a commit's whole sha, or null while that branch
    does not exist. Where the port did not tell it, `complete.branch` not exactly true, a null is unread too (issue 1059).
    A commit is told only with `branch_pushed`, whether an earlier opening Run of the issue recorded pushing it, exactly
    true or false; with no branch there is nothing to tell, and a push told of no branch contradicts it."""
    return branch_told(facts) and "branch_head" in facts and (
        facts["branch_head"] is None and facts.get("branch_pushed") is None
        or is_commit(facts["branch_head"]) and type(facts.get("branch_pushed")) is bool)


def draft_head(draft: dict, number) -> bool:
    """Whether the Factory's draft's own head was told: its commit's whole sha, on a work branch of issue `number`, read
    with the draft from this repo (`adapters/draft_checks.head`); anything else is not (issue 1059)."""
    head = draft.get("head")
    return isinstance(head, dict) and is_commit(head.get("sha")) and work_branch_of(head.get("ref"), number)


def work_branch_of(ref, number) -> bool:
    """Whether `ref` is a work branch of issue `number`, as terms.py's WORK_BRANCH spells one: the prefix, the issue, a
    dash and the count, each a whole number from 1 with no leading zero (decision 0068)."""
    if not (isinstance(ref, str) and ref.startswith(t.WORK_PREFIX)):
        return False
    issue, _, count = ref[len(t.WORK_PREFIX):].partition("-")
    return issue == str(number) and all(p != "" and p[0] != "0" and all(c in t.DIGITS for c in p) for p in (issue, count))


def is_commit(value) -> bool:
    """A commit's whole name, as GitHub writes it: forty lowercase hex digits, and no branch's or tag's name."""
    return isinstance(value, str) and len(value) == len(COMMIT_SHAPE) and all(c in t.HEX_DIGITS for c in value)


def readable_base(facts: dict) -> bool:
    """The default branch's head as the pass read it, the commit an opening Run reads and lands its one commit on: a
    commit's whole name, and no branch's or tag's, which would name another commit tomorrow. Never null, and never
    defaulted: the default branch always has a head, and a guess would be another commit."""
    base = facts.get("base_head")
    return isinstance(base, str) and len(base) == len(COMMIT_SHAPE) and all(c in t.HEX_DIGITS for c in base)


def readable_intents(intents) -> bool:
    """Whether `issues.intents` can be read whole: each Intent named, and mapped to null, which admits nothing, or to a
    Role and its App, each a name."""
    if not (isinstance(intents, dict) and all(name in intents for name in INTENTS)):
        return False
    return all(intents[name] is None or (isinstance(intents[name], dict) and all(
        isinstance(intents[name].get(key), str) and intents[name][key] != "" for key in ("role", "app")))
        for name in INTENTS)


def shares_a_role(intents: dict) -> bool:
    """Whether two Intents name one Role: the readiness Role would judge its own investigation."""
    roles = [intents[name]["role"] for name in INTENTS if intents[name] is not None]
    return len(set(roles)) != len(roles)


def shares_an_app(intents: dict) -> bool:
    """Whether two Intents name one App: one Role's comment would then be read as another's, the investigation's as
    the verdict, or the opening Role's as the statement."""
    apps = [intents[name]["app"] for name in INTENTS if intents[name] is not None]
    return len(set(apps)) != len(apps)


def unmerged_closes(facts: dict) -> list:
    """The linked pull requests that closed in the issue's present life without being done, since a person last
    removed factory:hold from it: only that removal, or a new life, resets the count (I-43). A close in the same second
    as either is counted, the reading that stops work."""
    released = [ev["at"] for ev in facts["label_events"]
                if ev["label"] == t.LABEL_HOLD and ev["action"] == "unlabeled" and is_person(ev["by"])]
    since = max([facts["life_started_at"]] + released)
    return [str(p["number"]) for p in facts["linked"]
            if is_linked(p) and not p["open"] and p["closed_at"] >= since]


def not_counted(facts: dict, runs: list, config: dict, state: str, reason: str):
    """factory:ready or factory:triage, if it stands on an issue in new, triage or ready and does not count: what people
    see is then what the Kernel reads (I-17). Never a Hold, an admission or hands-off, and never a label a person added,
    alone or in the same second as another's: not counting it is enough, and what a person placed only a person ends
    (L-17). Not while acceptance has lapsed, whose labels are what tells the Maintainer that work began. None if no such
    label stands."""
    if state not in KEPT or reason == "acceptance_lapsed":
        return None
    for name in (LABEL_READY, LABEL_TRIAGE):
        adds = latest_adds(facts["label_events"], name)
        if adds and not any(is_person(ev["by"]) for ev in adds) and not counts(facts, runs, config, name):
            return name
    return None


def removed_by_a_person(facts: dict, name: str) -> bool:
    """Whether a person removed `name` since the content last changed: the Factory never adds it again for this
    content (I-40). A removal in the same second as the edit counts as after it, the reading that stops work."""
    return any(ev["label"] == name and ev["action"] == "unlabeled" and is_person(ev["by"])
               and ev["at"] >= facts["content_changed_at"] for ev in facts["label_events"])


def investigated_at(facts: dict, mine: list, who: dict):
    """When the investigation became current, or None if it is not. It is current once the investigating Role
    completed a Run for this content, successfully, since a person with write access last acted. Once that record has
    expired, its App's latest comment later than both the edit and that action stands in for it. A failed Run has not
    investigated: it is an attempt, which the brakes bound. While any record of the Role's investigating Runs is kept,
    the comment stands in for none of them: a Run that commented and failed has still not investigated."""
    mark = facts["last_writer_action_at"]
    kept = [r for r in mine if r["intent"] == INVESTIGATE and r["role"] == who["role"]]
    times = [r["started_at"] for r in kept
             if r["conclusion"] == "success" and r["content_id"] == facts["content_id"]]
    if not kept:
        times = [c["at"] for c in facts["role_comments"]
                 if c["by"] == who["app"] and c["at"] > facts["content_changed_at"]]
    times = [when for when in times if mark is None or when > mark]
    return min(times) if times else None


def judged(facts: dict, mine: list, who: dict, since: str) -> bool:
    """Whether the readiness Role has given its verdict on this content since the investigation: a Run that completed
    successfully, or once every record of its readiness Runs has expired, its App's factory:ready or its comment, from
    then or later."""
    kept = [r for r in mine if r["intent"] == JUDGE_READINESS and r["role"] == who["role"]]
    if kept:
        return any(r["conclusion"] == "success" and r["content_id"] == facts["content_id"] and r["started_at"] >= since
                   for r in kept)
    if any(ev["label"] == LABEL_READY and ev["action"] == "labeled" and ev["by"]["kind"] in APP_KINDS
           and ev["by"]["name"] == who["app"] and ev["at"] >= since for ev in facts["label_events"]):
        return True
    return any(c["by"] == who["app"] and c["at"] >= since for c in facts["role_comments"])


def stated(facts: dict, intents: dict, mine: list) -> bool:
    """Whether the work has a statement the opening Run may be given in place of an outsider's text: the investigating
    App's comment, or a comment by a person with write access, made after the content last changed. A person's own
    issue needs none. While a record of the investigating Role's Runs is kept, its App's comment is a statement only
    if one of them succeeded for this content: a Run that commented and failed has not investigated."""
    if is_person(facts["author"]):
        return True
    changed = facts["content_changed_at"]
    who = intents[INVESTIGATE]
    if who is not None and any(c["by"] == who["app"] and c["at"] > changed for c in facts["role_comments"]):
        kept = [r for r in mine if r["intent"] == INVESTIGATE and r["role"] == who["role"]]
        if not kept or any(r["conclusion"] == "success" and r["content_id"] == facts["content_id"] for r in kept):
            return True
    said = facts["last_writer_comment_at"]
    return said is not None and said > changed


def _stop(facts, state, reason, evidence, context, action, **extra) -> dict:
    """An act that stops work, or that takes back a label that lets none go. Of the brakes only the Pause stops it
    (decision 0003), and placing a Hold is not delayed by a Run in flight. `_decide` brakes a label's removal as any
    act first, and makes it wait under a Hold the Run wanted places (issues 1216, 1251)."""
    pause = brakes.paused(_decision, facts, state, evidence, context)
    if pause:
        return pause
    return _decision(facts, state, reason, evidence, t.ACT, action=action, content_id=facts["content_id"], **extra)


def _accept(facts, state, reason, evidence, mine, context, config) -> dict:
    """Row 10: the Controller accepts the issue by adding factory:triage, once its App is declared for it, so that the
    label it adds counts. Not once a person removed it for this content (I-40), and not while factory:triage stands,
    whoever placed it: a person's that does not count is never removed, and adding it again changes nothing. The act
    ceiling bounds it."""
    if reason != "acceptance_due":
        return _decision(facts, state, reason, evidence, t.NOTHING)
    if latest_adds(facts["label_events"], LABEL_TRIAGE):
        return _decision(facts, state, "triage_stands", [LABEL_TRIAGE], t.NOTHING)
    if config["issues"]["label_apps"][LABEL_TRIAGE] is None:
        return _decision(facts, state, reason, evidence, t.NOTHING)
    if removed_by_a_person(facts, LABEL_TRIAGE):
        return _decision(facts, state, "triage_removed", evidence, t.NOTHING)
    brake = brakes.on_act(_decision, facts, state, evidence, context, ACCEPT, since_writer(mine, facts),
                          config["limits"], acted_since_writer(mine, facts))
    if brake:
        return brake
    return _decision(facts, state, reason, evidence, t.ACT, action=ACCEPT, content_id=facts["content_id"])


def _wanted(facts, state, reason, evidence, mine, intents):
    """The Run the State calls for, as (role, intent, what else its admission carries), or the Decision that admits
    none. In triage one at a time: an investigation unless it is current, then a verdict unless one stands or a person
    overruled it, then nothing. In ready the opening Run, from a statement on an outsider's issue."""
    if state == TRIAGE:
        who = intents[INVESTIGATE]
        if who is None:
            return _decision(facts, state, "intent_undeclared", [INVESTIGATE], t.NOTHING)
        since = investigated_at(facts, mine, who)
        if since is None:
            return (who["role"], INVESTIGATE, {})
        if removed_by_a_person(facts, LABEL_READY):
            return _decision(facts, state, "ready_removed", evidence, t.NOTHING)
        who = intents[JUDGE_READINESS]
        if who is None:
            return _decision(facts, state, "intent_undeclared", [JUDGE_READINESS], t.NOTHING)
        if judged(facts, mine, who, since):
            return _decision(facts, state, "judged", evidence, t.NOTHING)
        return (who["role"], JUDGE_READINESS, {})
    who = intents[OPENING]
    if who is None:
        return _decision(facts, state, "intent_undeclared", [OPENING], t.NOTHING)
    if not stated(facts, intents, mine):
        return _decision(facts, state, "no_statement", evidence, t.NOTHING)
    if not readable_head(facts):
        return _decision(facts, state, "branch_unreadable", evidence, t.DEFER)
    if facts["branch_head"] is not None:
        # A commit no opening Run of the issue recorded pushing is none the Factory wrote: a person looks.
        if facts["branch_pushed"] is False:
            return _decision(facts, t.HELD, "branch_not_pushed", [facts["branch_head"]], t.HOLD)
        # An earlier Run's commit stands on the branch: this Run pushes none, and lands on nothing.
        return (who["role"], OPENING, {"branch_head": facts["branch_head"]})
    if not readable_base(facts):
        return _decision(facts, state, "base_unreadable", evidence, t.DEFER)
    return (who["role"], OPENING, {"branch_head": None, "base_head": facts["base_head"]})


def without_opening(runs: list) -> list:
    """The run records with every opening Run still in flight left out: row 7 is then read as if none were."""
    return [r for r in runs if r["status"] == "completed" or r["intent"] != OPENING]


def _run_wanted(facts, state, reason, evidence, mine, config):
    """`_wanted`'s answer, read the same with a Run in flight or none: the Run the State calls for, as (role, intent,
    what else its admission carries), or the Decision that admits none. In review none is wanted, and with a linked
    draft only the implementing Run; nor while the Intents cannot be read whole, or two of them share a Role or an
    App."""
    if state == IN_REVIEW:
        return _decision(facts, state, reason, evidence, t.NOTHING)
    if reason == "linked_draft":
        return _implementing(facts, state, reason, evidence, mine, config)
    intents = config["issues"].get("intents")
    if not readable_intents(intents):
        return _decision(facts, state, "intents_unreadable", evidence, t.DEFER)
    if shares_a_role(intents):
        return _decision(facts, state, "intents_share_a_role", evidence, t.DEFER)
    if shares_an_app(intents):
        return _decision(facts, state, "intents_share_an_app", evidence, t.DEFER)
    return _wanted(facts, state, reason, evidence, mine, intents)


def _implementing(facts, state, reason, evidence, mine, config):
    """The implementing Run a linked draft calls for (slice 2's S9, issue 825), or the Decision that admits none: while
    the draft the Factory opened fails its required checks, another of the author Role's, for that draft. A person's or
    a stranger's draft waits for its author, and every draft does while no author Role is named. The draft's checks are
    read only where the rule would act on them, and checks that cannot be read defer. `max_implementing_rounds` bounds
    the rounds (decision 0242): every implementing Run that completed since a writer acted is one, whatever it concluded,
    since the checks it left failing are what admit the next, a brake the brakes keep (issue 874); the Run ceiling, and
    `max_attempts` for its Runs that failed by the item, bound it as they bound any Run."""
    draft = [p for p in facts["linked"] if str(p["number"]) == evidence[0]][0]
    if config["author_role"] is None or draft["class"] != "agent":
        return _decision(facts, state, reason, evidence, t.NOTHING)
    if draft.get("checks") not in CHECKS:
        return _decision(facts, state, "draft_checks_unreadable", evidence, t.DEFER)
    # A person who took the draft back has it in hand, whatever its checks once read: no one called (design §4.1).
    if taken_back(draft):
        return _decision(facts, state, "returned_to_draft", evidence, t.NOTHING)
    if draft["checks"] == "passing":
        return _ready(facts, state, evidence, draft)
    if draft["checks"] != "failing":
        return _decision(facts, state, reason, evidence, t.NOTHING)
    # The author Role's last Run ended on a code only a person can mend: held for a person before the rounds' brake, as
    # every Run wanted is before the brakes (issue 838).
    ended = needs_person(since_writer(mine, facts), config["author_role"])
    if ended:
        return _decision(facts, t.HELD, "run_needs_person", ended, t.HOLD)
    unreadable = _decision(facts, t.HELD, "limits_unreadable", [], t.HOLD)
    held = brakes.implementing_rounds(_decision, facts, since_writer(mine, facts), config["limits"], unreadable)
    if held:
        return held
    # The Run pushes to the draft it is admitted for (decision 0217), so its own head is what it is admitted at: one the
    # port could not tell defers it. The next opening's branch is no branch it touches (issue 1059).
    if not draft_head(draft, facts["item"]["number"]):
        return _decision(facts, state, "branch_unreadable", evidence, t.DEFER)
    # Nor on a contract no person approved, or changed since (I-29).
    unapproved = _unapproved(facts, state, evidence, draft)
    if unapproved:
        return unapproved
    return (config["author_role"], IMPLEMENT, {"pull_request": draft["number"], "branch_head": draft["head"]["sha"]})


def taken_back(draft: dict) -> bool:
    """Whether a person converted the Factory's draft back to a draft at any time on its timeline (design §4.1)."""
    return any(ev["action"] == DRAFTED and is_person(ev["by"]) for ev in draft["draft_events"])


def _unapproved(facts, state, evidence, draft):
    """The Hold or deferral a contract not approved, changed or unread gives, else None (I-29, decision 2632)."""
    if draft.get("contract") not in CONTRACTS:
        return _decision(facts, state, "draft_contract_unreadable", evidence, t.DEFER)
    if draft["contract"] == "not_approved":
        return _decision(facts, t.HELD, "contract_not_approved", evidence, t.HOLD)
    if draft["contract"] == "changed":
        return _decision(facts, t.HELD, "contract_changed", evidence, t.HOLD)
    return None


def _ready(facts, state, evidence, draft):
    """The mark ready passing checks call for (decision 2646), unbraked: at a told head, on a contract approved or none.
    A draft a person took back never reaches it."""
    if draft_head(draft, facts["item"]["number"]):
        return _unapproved(facts, state, evidence, draft) or _decision(
            facts, state, "ready_due", evidence, t.ACT, action=MARK_READY, content_id=facts["content_id"],
            pull_request=draft["number"], branch_head=draft["head"]["sha"])
    return _decision(facts, state, "branch_unreadable", evidence, t.DEFER)


def _marking(facts, state, d, mine, context, limits, now):
    """`d`, or the Decision the brakes make of it: a Run's ceilings, its jobs that never started among them, then an
    act's; last, as an approval's, a Run listed before its name (decision 0036)."""
    since = since_writer(mine, facts)
    held = brakes.run_ceilings(_decision, facts, d["evidence"], t.MARK_READY, since, limits)
    held = held or brakes.on_act(_decision, facts, state, d["evidence"], context, MARK_READY, since, limits,
                                 acted_since_writer(mine, facts))
    if held:
        return held
    if unnamed_within(context, now, limits) != []:
        return _decision(facts, state, "run_unidentified", d["evidence"], t.DEFER)
    past = unnamed_past(context, now, limits)
    if past and len(past) > limits["max_unnamed_runs"]:
        return _decision(facts, state, "runs_unnamed", d["evidence"], t.DEFER)
    return d


def moved_at(facts: dict, runs: list, config: dict, now: str):
    """When the issue last moved, or None if no time can be read (design §4.1, decision 0034).

    The newest time a writer, a named App or the Factory moved it, read from the issue's own facts: its present life
    began, its content changed, a person with write access acted or commented, a person or an App `issues.label_apps`
    names added or removed a control label, a Run on it started, or the Factory's or a writer's linked pull request
    opened or closed. Nothing else: not a Role's comment, whose Run is counted already, nor an App named nowhere, nor a
    label the Kernel does not read, nor a pull request of any other class, an admitted outsider's among them, which its
    author could close and reopen for ever, so that no stranger can keep an issue from showing. A time that is not a
    real moment no later than `now` is passed over, so the wait counts from earlier: that shows more, never less. A
    `now` that is no moment gives no time at all.
    """
    if not is_time(now):
        return None
    times = [facts["life_started_at"]]
    times += [facts["content_changed_at"]]
    times += [facts.get("last_writer_action_at")]
    times += [facts.get("last_writer_comment_at")]
    times += [ev["at"] for ev in facts["label_events"]
              if ev["label"] in issue_labels() and (is_person(ev["by"]) or named(ev["by"], config))]
    times += [r["started_at"] for r in runs_on(runs, facts)]
    linked = [p for p in facts["linked"] if p["class"] in MOVING_CLASSES]
    times += [p["opened_at"] for p in linked]
    times += [p["closed_at"] for p in linked]
    readable = [x for x in times if is_time(x) and x <= now]
    return max(readable) if readable else None


def named(by: dict, config: dict) -> bool:
    """Whether `by` is an App `issues.label_apps` names, for any label that lets work go."""
    return any(declared(by, name, config) for name in (LABEL_TRIAGE, LABEL_READY))


def overdue(lifecycle, state: str, moved, passes_since, now: str) -> bool:
    """Whether a wait in `state` has run past its limit in the issue's Lifecycle. The Controller gives each item its own
    type's (decision 0028); one that is not the issue's, or whose limit for `state` is not a finite number of minutes,
    cannot be read, and is read as past its limit: that shows more, never less, and a pure function does not crash on
    it. A negative limit needs no test of its own: every wait is past it. An end the Lifecycle declares never waits."""
    if not (isinstance(lifecycle, dict) and lifecycle.get("work_item") == WORK_ITEM):
        return True
    ends = lifecycle.get("terminal")
    if isinstance(ends, list) and state in ends:
        return False
    limits = lifecycle.get("stale_after_minutes")
    cap = limits.get(state) if isinstance(limits, dict) else None
    # A bool is no number of minutes; and NaN or an infinity is never less than infinity in size.
    if not (type(cap) in (int, float) and abs(cap) < float("inf")):
        return True
    return stale(lifecycle, state, moved, passes_since, now)


def decide(facts: dict, runs: list, context: dict, config: dict, now: str) -> dict:
    """Return the Decision for one issue: what, if anything, happens next on it. No I/O, no clock."""
    # A context that cannot be read says nothing: not whether the Pause holds, which the brakes then read as
    # unreadable and defer every act and Run, nor the passes, as an unreadable `passes_since` does not.
    known = context if isinstance(context, dict) else {}
    d = _decide(facts, runs, known, config, now)
    # A wait past its State's limit, while passes ran, is the Maintainer's to see. Only what they see changes (I-1).
    # A deferral that holds the whole scope is one cause, reported once (§4.6): the issue keeps the attention it had.
    if (d["attention"] in t.MAY_GO_STALE and d["reason"] not in t.SCOPE_DEFERRALS
            and overdue(config.get("lifecycle"), d["state"], moved_at(facts, runs, config, now),
                        known.get("passes_since"), now)):
        return dict(d, attention=t.STALE)
    return d


def _decide(facts: dict, runs: list, context: dict, config: dict, now: str) -> dict:
    d = derive(facts, runs, config)
    state, reason, evidence = d["state"], d["reason"], d["evidence"]
    # Fail to a deferral, never to an action. One on a list read short that has lasted past the issue's Lifecycle's bound,
    # by the passes the records count, is a person's, as a pull request's is (issue 1313).
    if state is None:
        if reason == "facts_incomplete" and lasting(config.get("lifecycle"), WORK_ITEM, facts, context.get("passes_since"),
                                                    now):
            return _decision(facts, None, "facts_incomplete_lasting", evidence, t.DEFER)
        return _decision(facts, None, reason, evidence, t.DEFER)
    if state in ADMITS_NOTHING:
        return _decision(facts, state, reason, evidence, t.NOTHING)
    if state == t.HELD:
        return _decision(facts, state, reason, evidence, t.HOLD)
    mine = runs_on(runs, facts)

    # The acts that stop work, read first. Unmerged closes past their bound place a Hold (I-43); a label that stands
    # and does not count is removed, though not while a Run is in flight, whose own label may not count until it ends,
    # nor under a Hold the Run wanted places: it waits for the release, as under a person's Hold, so a label nobody
    # counts never takes an issue out of held (issue 1216). Removing such a label stops no work, so it is braked as any
    # act: while the act count is spent or cannot be read, it waits, and the issue reads as it will once the label
    # is removed, but admits no Run that would add that same label (issue 1251).
    closes = unmerged_closes(facts)
    if len(closes) > config["limits"]["max_unmerged_closes"]:
        return dict(_stop(facts, state, "unmerged_closes", closes, context, PLACE_HOLD), attention=t.NEEDS_YOU)
    label = not_counted(facts, runs, config, state, reason)
    after = _after_labels(facts, runs, context, config, now, d, mine)
    if label is not None and not in_progress(mine):
        if _run_holds(after):
            return after
        # The acts since a writer acted cannot be counted while the writer's time cannot be read: the removal waits,
        # and the issue defers on that time, as `after` does (issue 1251).
        if not readable_writer(facts):
            return after
        brake = brakes.on_act(_decision, facts, state, [label], context, REMOVE_LABEL, since_writer(mine, facts),
                              config["limits"], acted_since_writer(mine, facts))
        if _waits(brake):
            then = _decide(_removed(facts, label), runs, context, config, now)
            if _adds(then, label):
                return _decision(facts, state, "act_ceiling" if brake["outcome"] == t.HOLD else "acts_unreadable",
                                 [label], t.DEFER)
            return then
        return _stop(facts, state, "label_not_counted", [label], context, REMOVE_LABEL, label=label)
    return after


def _waits(d) -> bool:
    """Whether the brakes' Decision `d` on removing a label that does not count makes the removal wait: the act count
    is spent or cannot be read (issue 1251). Under the Pause alone, the removal is stopped as any act that stops work."""
    return d is not None and (d["reason"] == "act_ceiling" or d["reason"] == "acts_unreadable")


def _adds(d: dict, label: str) -> bool:
    """Whether `d` admits a Run whose effect adds `label`: the readiness Run's adds factory:ready. It is admitted only
    in triage, where the waiting label is factory:ready, so the label's test is a guard. While another App's
    `label` waits for its removal, that add changes nothing on GitHub, so the verdict could not land: the issue defers
    instead, on the code of the brake that makes the removal wait: `act_ceiling` or `acts_unreadable` (issue 1251)."""
    return d["outcome"] == t.ADMIT and d["admit"]["intent"] == JUDGE_READINESS and label == LABEL_READY


def _removed(facts: dict, label: str) -> dict:
    """`facts` as they will be once `label`, which does not count, is removed: its App's removal in the second of its
    latest add. While the removal waits the issue reads so, and a label nobody counts starts nothing (issue 1251)."""
    gone = dict(latest_adds(facts["label_events"], label)[0], action="unlabeled")
    return dict(facts, label_events=facts["label_events"] + [gone])


def _run_holds(d: dict) -> bool:
    """Whether `d` holds the issue on the Run it wants: any Hold but the act ceiling's, which binds no act that stops
    work (issue 1216)."""
    return d["state"] == t.HELD and d["outcome"] == t.HOLD and d["reason"] != "act_ceiling"


def _after_labels(facts: dict, runs: list, context: dict, config: dict, now: str, d: dict, mine: list) -> dict:
    """What `_decide` decides past the acts that stop work: what steers what is admitted, the Run wanted, its Holds and
    brakes, and its admission. `d` is what derive read, and `mine` the issue's runs."""
    state, reason, evidence = d["state"], d["reason"], d["evidence"]
    # What steers what is admitted, read whole.
    if not readable_comments(facts.get("role_comments")):
        return _decision(facts, state, "comments_unreadable", evidence, t.DEFER)
    if not readable_writer(facts):
        return _decision(facts, state, "writer_unreadable", evidence, t.DEFER)

    # A Run in flight admits nothing, and nothing it has written is read until it completes: its comment or its label
    # would move the Intent on. The attempts and the Run ceiling are still asked, on their own and not the Pause, about
    # the Run the State wants, found as with none in flight; the completed Runs alone are counted, since the Run in
    # flight was admitted under the ceiling. Where no Run is wanted, none is asked (decision 0003). Row 7 is the one row
    # a Run in flight moves: an opening Run waiting shows the issue in progress, so the Run wanted is found from the
    # State it has with its opening Runs in flight left out, as `apply` reads it with its own Run left out (I-38).
    # Every other Run in flight is still read, so that nothing it wrote counts. The implementing rounds' Hold is the
    # Run wanted's own bound, and holds with a Run in flight as with none.
    limits = config["limits"]
    flight = in_progress(mine)
    bare = d if reason != "opening_run" else derive(facts, without_opening(runs), config)
    wanted = None if bare["state"] == NEW else _run_wanted(facts, bare["state"], bare["reason"], bare["evidence"],
                                                          mine, config)
    # A Run that ended on a person's code holds the issue before the ceilings with a Run in flight too, whatever Run
    # waits: one a pass that read the list late admitted among them (issue 1223).
    ended = needs_person(since_writer(mine, facts), wanted[0]) if flight and isinstance(wanted, tuple) else []
    if ended:
        return _decision(facts, t.HELD, "run_needs_person", ended, t.HOLD)
    if flight:
        held = None
        if isinstance(wanted, tuple):
            done = [r for r in since_writer(mine, facts) if r["status"] == "completed"]
            held = brakes.run_ceilings(_decision, facts, evidence, wanted[1], done, limits)
        elif isinstance(wanted, dict) and wanted["outcome"] == t.HOLD:
            held = wanted
        elif isinstance(wanted, dict) and wanted.get("action") == MARK_READY:
            completed = [r for r in since_writer(mine, facts) if r["status"] == "completed"]
            held = brakes.run_ceilings(_decision, facts, evidence, t.MARK_READY, completed, limits)
        if held:
            return held
        return _decision(facts, state, reason, evidence, t.NOTHING, working=True)
    if state == NEW:
        return _accept(facts, state, reason, evidence, mine, context, config)
    if isinstance(wanted, dict):
        return _marking(facts, state, wanted, mine, context, limits, now) if wanted.get("action") == MARK_READY else wanted
    role, intent, carried = wanted

    # The Role's last Run ended on a code only a person can mend: held for a person before the brakes (issue 838).
    ended = needs_person(since_writer(mine, facts), role)
    if ended:
        return _decision(facts, t.HELD, "run_needs_person", ended, t.HOLD)

    # The brakes on a Run (decision 0003): the Pause, the attempts and the Run ceiling.
    brake = brakes.on_run(_decision, facts, state, evidence, context, intent, since_writer(mine, facts), limits)
    if brake:
        return brake

    # Capacity and the org's concurrency are not brakes: they bound no cycle (§4.1), and only defer; a Run listed
    # before its run-name defers too (decision 0036). Each is read whole, for either kind of Work item, in one place.
    stop = run_deferral(_decision, facts, state, evidence, context, now, limits, role, config.get("pushers"))
    if stop:
        return stop

    admit = dict({"role": role, "intent": intent, "content_id": facts["content_id"]}, **carried)
    return _decision(facts, state, reason, evidence, t.ADMIT, admit=admit)


def still_admitted(admitted: dict, again: dict) -> bool:
    """Whether `apply` may write. Before any Effect it asks the Kernel again, leaving its own Run out of the records
    (I-38), and writes nothing unless that admits the same Run: the same Role and Intent, which only one State admits,
    for the same content, and the same branch head, the opening Run's or the implementing Run's draft's (I-21, issue
    1059). So a label removed, a Hold added, an edit made or a head moved while the Run was in flight each stop it. The default branch moving does not: the Run's
    commit lands on the commit it was admitted for, `base_head`, which is left out of the comparison, and nothing
    holds the default branch still meanwhile. A base stands on both admissions or on neither, and where it stands
    each is a commit's whole name: the commit lands on its own admission's base, never the second asking's. An
    admission that does not name its Role, Intent and content, each as text, admits no Run and matches nothing (issue
    1489)."""
    was, now = admitted.get("admit"), again.get("admit")
    if not isinstance(was, dict) or not isinstance(now, dict):
        return False
    if ("base_head" in now) != ("base_head" in was):
        return False
    if "base_head" in now and not (readable_base(was) and readable_base(now)):
        return False
    # A Run named in part is no Run, as `kernel.decide.still_wanted` reads a pull request's: it matches nothing.
    same = _but_base(now)
    whole = all(isinstance(same.get(part), str) and same.get(part) for part in ("role", "intent", "content_id"))
    return whole and same == _but_base(was)


def still_marked(decided: dict, again: dict) -> bool:
    """Whether the ready step may write (decision 2646): asked again without its own Run (I-38), the Kernel still marks
    the same draft ready at the same head, issue and content. One named in part, either side, matches none."""
    if not _a_whole_mark(decided) or not _a_whole_mark(again):
        return False
    return all(again[part] == decided[part]
               for part in ("item", "outcome", "action", "content_id", "pull_request", "branch_head"))


def _a_whole_mark(d) -> bool:
    if not isinstance(d, dict):
        return False
    item, number, content = d.get("item"), d.get("pull_request"), d.get("content_id")
    return (isinstance(item, dict) and item.get("type") == WORK_ITEM and isinstance(item.get("repo"), str)
            and bool(item.get("repo")) and type(item.get("number")) is int and item.get("number") > 0
            and d.get("outcome") == t.ACT and d.get("action") == MARK_READY
            and isinstance(content, str) and bool(content) and type(number) is int and number > 0
            and is_commit(d.get("branch_head")))


def _but_base(admit: dict) -> dict:
    return {part: admit[part] for part in admit if part != "base_head"}
