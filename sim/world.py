"""One pull request, a fake GitHub around it, and things that go wrong.

The simulator drives the real Kernel. It plays the poller, the three jobs of a
Run and the people, picks what happens next from a seeded generator, and
checks the invariants after every step. A failure prints its seed.
"""
from __future__ import annotations

import copy
import datetime
import json
import pathlib
import random

from controller import configuration
from kernel import terms as t
from kernel.decide import decide, stuck_runs
from kernel.gate import closed
from tools import check_lifecycle
from tools.hooks import protected
from tools.jsonschema_lite import validate

# The categories whose thread a later review may drop, as the Kernel reads them: each it knows but security's (0212).
DROPPABLE = tuple(c for c in t.CATEGORIES if c != "security")

ROOT = pathlib.Path(__file__).resolve().parent.parent
# The Kernel is given the defaults, the Lifecycle whose staleness limits it reads, and the protected paths and Lenses'
# inputs from config/hooks.json, and which of them only a person decides, as the Controller gives it them.
CONFIG = dict(json.loads((ROOT / "config" / "defaults.json").read_text()), lifecycle=check_lifecycle.load(),
              protected_paths=protected.protected_paths())
CONFIG["model_lens_inputs"] = protected.model_lens_inputs(CONFIG["required_lenses"]["model"])
CONFIG["person_only_paths"] = configuration.person_only(protected.load(), CONFIG["required_lenses"]["model"])
CONFIG["pushers"] = configuration.pushers(ROOT)
# The world models the Factory once its author Role exists, as the authority table names it: the live configuration
# names none until roles/dev-lead.json does, and defers each fix to a person meanwhile (issue 675).
CONFIG["author_role"] = json.loads((ROOT / "config" / "authority.json").read_text())["author_role"]
DECISION_SCHEMA = json.loads((ROOT / "schemas" / "decision.schema.json").read_text())
FACTS_SCHEMA = json.loads((ROOT / "schemas" / "facts.schema.json").read_text())
DECLARED = check_lifecycle.declared(check_lifecycle.load())
ITEM = {"repo": "combsmith/software-factory", "type": "pull_request", "number": 1}
# Each required check, by its Lens's name, and the App that reports it: here, always that Lens's own.
APPS = {lens["lens"]: lens["app_id"] for lens in CONFIG["required_lenses"]["deterministic"]}
# The name GitHub gives each required check run, by its Lens's name.
CHECKS = {lens["lens"]: lens["check"] for lens in CONFIG["required_lenses"]["deterministic"]}
# The workflow file that runs each required check, by its Lens's name: null for a Lens no workflow runs.
WORKFLOWS = {lens["lens"]: lens["workflow"] for lens in CONFIG["required_lenses"]["deterministic"]}
# An App no Lens is read from, which can write checks: the Controller's own can post a check under any name.
IMPOSTOR_APP = 1000001
# A workflow file no Lens is read from: GitHub Actions, a Lens's own App, runs any job in the repo under any name, one a
# pull request adds on its own branch among them.
IMPOSTOR_WORKFLOW = ".github/workflows/impostor.yml"
# The Lens whose check an upload can change, by anyone holding security_events: write, and the seeds that serve one.
SCANNING = "code-scanning"
UPLOAD_EVERY, UPLOAD = 11, 6
# On one seed in four another run of a Lens a workflow runs starts on the head, by a push back to it, a reopening or a
# re-run of an earlier run, and the run in progress is cancelled (trials/P-65.json, issue 749).
RERUNS_EVERY, RERUNS = 4, 3
# The suite conclusions of a run stopped before or after it judged, in the world's own words (trials/P-65.json, P-42).
STOPPED = ("cancelled", "timed_out")
# Who posts it, in the Lifecycle's words: the facts give only its App's id, and no Run or act of the Factory's posts a
# check under a Lens's name, so the change is the platform's (by_of).
IMPOSTOR = {"kind": "app", "name": "another-app[bot]", "can_write": True}
START = datetime.datetime(2026, 10, 11, 12, 0, 0)
# On an even seed the pull request is an agent's, and the Maintainer reviews it as a colleague's (UJ-4). On an odd
# seed it is the Maintainer's own, as the simulator has always served, and GitHub refuses a review by its author.
AUTHOR = "combsmith-sf-dev-lead[bot]"
ISSUE = 7     # the issue the Factory opened an agent's pull request for; the Maintainer's and the bot's name none (824)
# What a fix answers in addressing (kernel/decide.py). On a pull request the Factory did not open, the author Role
# pushes nothing to a branch that is not the Factory's: its author, a person, mends it, or it waits (decision 0216).
MENDS = ("check_failed", "findings_open", "human_finding", "conflict", "acceptance_failed")
# How many times a person mends what waits for its author once the faults stop, in the check that drives such a world
# on (issue 861): each time a push as a writer and the Lens's threads resolved by that person's hand, and then the
# contract approved again at the mended head by its person.
MEND_BOUND = 3
MAINTAINER = {"kind": "human", "name": "don-petry", "can_write": True}
# The reviewer's App holds pull_requests: write, and GitHub cannot grant it less.
REVIEWER_APP = {"kind": "lens", "name": "pr-review", "can_write": True}
# The App that carries out the Kernel's acts on the merge queue and on a Lens's threads (decision 0081, issue 389).
QUEUE_APP = {"kind": "queue", "name": "combsmith-sf-queue[bot]", "can_write": False}
# The author's App: it pushes the agent's fixes, and can label and resolve threads, as any App with write access can.
AUTHOR_APP = {"kind": "app", "name": AUTHOR, "can_write": True}
# Someone with no write access, who can comment and nothing more.
STRANGER = {"kind": "human", "name": "stranger", "can_write": False}
# The machine user, which only approves.
MACHINE = {"kind": "machine_user", "name": CONFIG["approver"], "can_write": True}
# Invariants of rules the Kernel does not hold yet, each named by its test in tests/test_decide.py, which is marked
# @pending there. A breach of one is noted in `unheld`, not raised, until the mark comes off in both places.
NOT_YET_HELD = ()
# A Pause, on a span of minutes, on one seed in five; on another in five the Pause cannot be read for that span. Drawn
# from the seed alone, so the rest of each world stays as it was.
PAUSES = {0: True, 3: None}
PAUSE_FOR = 80
# Whether the ruleset dismisses stale approvals on a push, by the seed alone: on one seed in three it does, as the
# canary's did when P-7 ran, and on the rest it does not, as main's does until the ruleset switch (issue 198). Drawn
# from the seed alone, so the rest of each world stays as it was.
DISMISSES_STALE = (3, 1)
# The Holds the brakes place at a ceiling. Under a Pause each shows as it would with no Pause, with a Run in flight or
# none: a Hold is a reading and no act (decision 0003).
CEILINGS = ("attempts_exhausted", "run_ceiling", "environment_ceiling", "max_rounds", "act_ceiling")
# On three seeds in seven the item has an acceptance contract (design §3.13), of this many criteria, by the seed alone.
# Seeds 1 and 2, which the tests set worlds up from by hand, have none. On an agent's pull request the last of two or
# more is of kind human, which only a person passes, by approving the content; every other is of kind test.
CONTRACTS = {0: 3, 3: 1, 5: 2}
# The check that alone reports a criterion of kind test, by the Lens the configuration names for it, and the person who
# approves the contract on the Maintainer's own pull request, which GitHub refuses them a review of.
REPORTER = {"name": CHECKS[CONFIG["acceptance_reporters"]["test"]], "app_id": APPS[CONFIG["acceptance_reporters"]["test"]],
            "workflow": WORKFLOWS[CONFIG["acceptance_reporters"]["test"]]}
COLLEAGUE = {"kind": "human", "name": "a-colleague", "can_write": True}
# Each person's permission on the repo, the machine user's among them, as the collaborator permission endpoint answers
# it, and the permissions that are write access (decision 0048, issue 299). Both worlds serve the one and build every
# person's write access from it, as the port does, with their own copy of its rule and never the port's.
PERMISSIONS = {MAINTAINER["name"]: "admin", COLLEAGUE["name"]: "write", STRANGER["name"]: "read",
               MACHINE["name"]: "write"}
WRITE_ACCESS = ("admin", "maintain", "write")


def told(value):
    """`value` with every person's write access, and the machine user's, read from the permission the world serves
    for their login, none for a login it serves none for; an App's is left as the world made it. Lists and objects
    are walked."""
    if isinstance(value, dict):
        if value.get("kind") in ("human", "machine_user") and "can_write" in value:
            # GitHub: a_logins_permission_is_read_from_the_collaborator_endpoint
            return dict(value, can_write=PERMISSIONS.get(value.get("name"), "none") in WRITE_ACCESS)
        return {k: told(v) for k, v in value.items()}
    if isinstance(value, list):
        return [told(v) for v in value]
    return value
# On one seed in ten the item is a dependency bot's update, of class `dependency`, that the bot opened and pushed: on
# every other such seed it edits the pin in the workflow file the verify Lens is read from. By the seed alone.
DEPENDENCY_SEED = 4
DEPENDABOT = "dependabot[bot]"
# What each who changes the item may touch, in the world's own words: a path on the list, a protected path or a Lens's
# input, or one on neither. A Role's fix Run touches the tests, the dependency bot a workflow's pin, the Maintainer the
# feed's table. None is a model Lens's own input, which waits for a person's approval no world gives (issue 140). What
# a change touches draws from its own generator, so that the rest of each world stays as it was.
ON_THE_LIST = {"role": "tests/test_decide.py", "dependency": ".github/workflows/verify.yml",
               "maintainer": "config/feed.json"}
OFF_THE_LIST = {"role": "docs/lessons.md", "dependency": "docs/requirements.txt", "maintainer": "docs/glossary.md"}
# On every seed, under faults, a review's Result leaves a criterion of its rubric uncovered half the time, which `apply`
# refuses before any Effect: the Run fails by a fault of the item (decision 0029). The Factory's own behaviour, not
# GitHub's, so it carries no marker. Every seed, so that any world can find what it breaks, as seed 297 once found a
# Pause hiding a spent count (issue 158); and half the time, so that a review is held at its attempts within the first
# 40. A review retried that often ends each world late, so what comes at the end is served by design and not by timing
# (issue 168): a Pause falls due with an approval or a spent count, and a result expires as an approval falls due.
UNCOVERED_SEEDS, UNCOVERED = 1, 0.5
# On one seed in eight, by the seed alone, a Run admitted in one pass is listed at the next under its workflow's name,
# not its run-name, while it has not completed (P-17): the pass reads its GitHub id among the unidentified Runs, and not
# among the Runs it can name. One that has completed by then is listed by its name. So is an approval: on such a seed
# its run stays in progress until that next pass has read the list, as on GitHub it is still in flight seconds later,
# and only then is its end recorded, so one that failed is not yet counted in that pass. The window never meets a spent
# count here; the boundary cases hold that the brakes come first.
# Seeds 3, 11, 19, 27 and 35 are among the first 40; every other seed stays as it was.
UNNAMED_EVERY, UNNAMED = 8, 3
# On one other seed in eight a run that is no Run on the item, one whose run-name never resolves, is listed unnamed from
# minute NEVER_FROM on, as long as GitHub keeps its record (issue 270). Inside max_unnamed_run_seconds of its creation it
# defers every admission, as any unnamed Run does; past it, it defers nothing, and the pass names it as one alert.
NEVER_NAMED_EVERY, NEVER_NAMED, NEVER_FROM = 8, 7, 10
NEVER_RUN = "9000000001"
# On one seed in nine the push that left the head is now and then missing from the branch's activity for a pass, and
# the last pusher reads null (a_push_is_missing_from_the_activity).
MISSING_PUSH_EVERY, MISSING_PUSH = 9, 5
# On one seed in five a Run killed past its limit may end on a code only a person can mend, as most do there. It is drawn
# from the seed's own generator, so every other seed stays as it was (issue 1223).
PERSON_EVERY, PERSON = 5, 4
PERSON_SHARE = 0.6
# GitHub's id of a run, as P-17 listed one, for the first Run on an item; each Run after it is one more.
FIRST_RUN_ID = 39086879694
# On every seed a reviewer App edits the description seconds after the pull request opens, before any approval, so it
# holds nothing (trials/P-58.json). On one seed in seven, under faults, the description is edited again now and then, by
# that App or by the Maintainer, most often while an approval stands: an edit after the first approval since a person
# looked holds the item until a person approves after it (decision 0140). What concerns the description draws from its own generator, so that every other
# seed stays as it was.
EDITS_EVERY, EDITS = 7, 1
# On one seed in thirteen, under faults, the threads stay read short from minute LASTING_FROM for LASTING_FOR minutes,
# longer than the Lifecycle's `deferred_after_minutes`: each pass defers on facts read short, and once that has lasted
# past both of the Lifecycle's bounds it calls a person (issues 1313 and 1457). It draws nothing, so every other seed
# stays as it was. It leaves out the seeds RERUNS names: of the first 40, which the mutant run reads, seed 35 alone
# starts a re-run of an earlier run, and the span would take that from it. Seeds 9 and 22 are among the first 40.
LASTING_EVERY, LASTING, LASTING_FROM, LASTING_FOR = 13, 9, 5, 60
# The deferrals on facts read short whose count the pass carries, as `controller/pass_.py`'s `deferral` reads them.
DEFERRING = ("facts_incomplete", "facts_incomplete_lasting")
SUMMARY_APP = {"kind": "app", "name": "cubic-dev-ai[bot]", "can_write": True}


class Broken(AssertionError):
    """An invariant did not hold."""


def queue_in_lane(runs: list, run: dict, note) -> None:
    """Queue `run` in its item's concurrency group, in either world. The group's first Run holds it, in progress or
    waiting for a runner; a Run waiting behind that one is cancelled as a newer one queues, and never starts: one Run
    holds the group and at most one waits (trials/P-44.json). The records port reads the cancelled one as superseded,
    since its job had no runner and no step, so it is no attempt."""
    # GitHub: a_run_waits_its_turn
    live = [r for r in runs if r["status"] in ("in_progress", "queued")]
    holder = next((r for r in live if r["status"] == "in_progress"), live[0] if live else None)
    for older in [r for r in live if r["status"] == "queued" and r is not holder]:
        older.update(status="completed", conclusion="cancelled", outcome="superseded")
        note("run %s: cancelled by its concurrency group" % older["run"])
    runs.append(run)


def held_for_a_person(runs: list, role: str, last_writer) -> bool:
    """Whether `role`'s last Run on the item, in either world, of those that ran since a writer acted, ended on a code
    only a person can mend: none of that Role's Runs may start until a person acts (issue 1223). A Run superseded, or
    cancelled with no outcome, ran nothing; of two started in one minute, either that ended so holds."""
    ran = [r for r in runs if r["role"] == role and r["status"] == "completed" and r.get("outcome") != "superseded"
           and not (r.get("outcome") is None and r["conclusion"] == "cancelled")
           and (last_writer is None or r["started_at"] > last_writer)]
    latest = max((r["started_at"] for r in ran), default=None)
    return any(r.get("outcome") == t.ENDED_PERSON for r in ran if r["started_at"] == latest)


def ended_person(persons) -> str:
    """`person` for a killed Run on a seed whose Runs may end on a person's code, in either world, drawn from that
    seed's own generator `persons` (issue 1223); None on every other seed and draw, which then draw as they did."""
    return t.ENDED_PERSON if persons is not None and persons.random() < PERSON_SHARE else None


def spent_no_model(run: dict, count: int) -> None:
    """Mark a killed Run, in either world, as one that spent no model on every other count of Runs, so that no seed
    draws differently: one failed for the environment failed before its Engine step, which GitHub then skipped
    (decisions 0201 and 0202), and one cancelled is a job GitHub never started (decision 0116)."""
    if count % 2 == 0 and run["outcome"] == "environment":
        run["engine_started"] = False
    elif count % 2 == 0 and run["conclusion"] == "cancelled":
        run["never_ran"] = "startup_failure"


def has_lasted(facts: dict, minute: int, chain: int, lifecycle: dict) -> tuple:
    """`(whether, minutes)`: whether a deferral on facts read short has lasted, in the world's own count, at least
    `deferred_after_passes` passes in a row and more than `deferred_after_minutes` since it began, the last push or the
    chain of passes, whichever is latest, at `minute`; and those minutes (issue 1457). A push the read gives as the
    read's own time is none, and an issue has none."""
    pushed = facts.get("last_push_at") if facts.get("last_push_at") != facts["read_at"] else None
    began = max(x for x in (facts["deferred_since"], pushed, World.at(chain)) if x is not None)
    minutes = (START + datetime.timedelta(minutes=minute) - datetime.datetime.strptime(
        began, "%Y-%m-%dT%H:%M:%SZ")).total_seconds() / 60
    return (facts["deferred_passes"] >= lifecycle["deferred_after_passes"]
            and minutes > lifecycle["deferred_after_minutes"]), minutes


class World:
    def __init__(self, seed: int, faults: bool = True, people: bool = True,
                 approval_fails: str = None, queue_merges: bool = True):
        self.rng = random.Random(seed)
        # What an App does out of turn draws from its own generator, so that the rest of a seed's world stays as it was.
        self.meddler = random.Random(-seed)
        self.seed, self.faults, self.people = seed, faults, people
        self.dismisses_stale = seed % DISMISSES_STALE[0] == DISMISSES_STALE[1]
        # Worlds that never end on their own: an approval that never lands, failing every time with the
        # fault `approval_fails` names ("item", "environment", or "killed", which leaves no outcome), and a queue
        # that ejects every time.
        self.approval_fails, self.queue_merges = approval_fails, queue_merges
        self.minute = 0
        self.content = 1
        self.pr_state = "open"
        self.cls = "maintainer" if seed % 2 else "agent"
        self.author = self.last_pusher = AUTHOR if self.cls == "agent" else MAINTAINER["name"]
        # The paths the pull request changes, and who has touched one on the list (ON_THE_LIST), from its own generator.
        self.paths = random.Random("paths %d" % seed)
        # Whether a person's push leaves the diff as it was, and whether a Lens's later review drops a thread, from a
        # generator of their own, so that the other draws stay as they were (issue 855).
        self.keeps = random.Random("keeps %d" % seed)
        self.listed_by = set()
        if seed % 10 == DEPENDENCY_SEED:
            # GitHub: a_dependency_bot_updates_a_workflow_pin
            # GitHub: a_dependency_bot_updates_a_lens_pin
            self.cls, self.author = "dependency", DEPENDABOT
            self.last_pusher = self.author
            self.changed = {self.touched_by("dependency", on=seed // 10 % 2 == 0)}
        else:
            self.changed = {self.touched_by("role" if self.cls == "agent" else "maintainer")}
        self.opened_for = ISSUE if self.cls == "agent" else None
        self.asked = False         # the Maintainer's request for changes stands, as the world keeps it
        self.unheld = []           # breaches of invariants the Kernel does not hold yet (NOT_YET_HELD)
        self.mended_at, self.mends = None, 0   # when a person last mended it, and how many times (issue 861)
        self.labels = set()        # the labels on the pull request, as GitHub shows them
        self.events = []           # the timeline's labeled and unlabeled events
        # What binds, in the world's own words: a Hold stands until a person removes it, whoever placed it or took the
        # label off since; hands-off stands as it was placed, by a person or by an App, until a person removes it.
        self.hold, self.hands_off = False, None
        self.threads, self.reviews, self.runs = [], [], []
        self.checks = dict.fromkeys(APPS, "pending")
        self.completed = dict.fromkeys(self.checks)   # when each check completed, or None
        # GitHub: a_check_names_its_run_and_suite
        # Each Lens a workflow runs reports from a workflow run, told by its id, whose check suite concludes as its check
        # does, and none while it has not; a Lens no workflow runs reports from no run, and its App's suite concludes as
        # its check does (trials/P-65.json). The ids rise by two, so a re-run of an earlier run is told from every other.
        self.next_run = 1
        self.run_ids, self.suites = {}, {}
        self.start_runs()
        self.earlier = []          # the checks earlier runs of a Lens left on this head, each with its run's id
        # Whether another run of a Lens starts on the head draws from its own generator, so every other seed stays as it was.
        self.reruns = random.Random("reruns %d" % seed) if seed % RERUNS_EVERY == RERUNS else None
        self.impostors = []        # checks another App posted under a required Lens's name, on this head
        self.rerun = set()         # the checks a person ran again on this head, whose verdicts are that person's
        self.queue = False
        self.last_push = self.now()
        # On one seed in three no person with write access has acted on the item yet: GitHub gives no time for it.
        self.last_writer = None if seed % 3 == 0 else self.now()
        # The Pause: on some seeds, from a minute the seed gives, for PAUSE_FOR minutes; True, or None if unreadable.
        self.pause_from = 10 + seed * 37 % 200 if seed % 5 in PAUSES else None
        self.pause_reading = PAUSES.get(seed % 5)
        self.paused_passes = 0     # passes made while paused, or while the Pause could not be read
        self.stopped = []          # what each of those passes would have done with no Pause, when it was to act
        # The world's own clock for staleness, in minutes, kept apart from the facts the Kernel reads: when a writer,
        # a Lens or the Factory last moved the item, and when the current unbroken chain of passes began.
        self.moved = self.chain = self.minute
        self.gap = False                 # a tick was lost since the last pass, which breaks the chain
        self.acts = 0              # acts that landed since a person with write access acted
        self.last_act = None       # the action of the last act that landed: an act that stops work is never refused
        self.stale = None          # an older snapshot, served when facts go stale
        self.unnamed = None        # the Run the next pass lists unnamed, its GitHub id and, for an approval still in
                                   # flight, how it ends (UNNAMED); or None
        self.unnamed_passes = 0    # passes that listed a Run unnamed
        self.never = None          # the run that never takes its name, once listed: its id and creation (NEVER_NAMED)
        self.alerted = []          # the passes that named it as an alert, by minute
        # Whether this seed's activity can miss a push, drawn from its own generator, so every other seed stays as it was.
        self.activity = random.Random("activity %d" % seed) if seed % MISSING_PUSH_EVERY == MISSING_PUSH else None
        self.missing_passes = 0    # passes that read the last pusher null
        self.person_holds = 0      # passes that held the item for a person, on a Run that ended on their code
        self.persons = random.Random("persons %d" % seed) if seed % PERSON_EVERY == PERSON else None
        # GitHub: an_app_edits_a_description
        # When the description was last edited: the reviewer App's summary, seconds after the pull request opened, which
        # was before the world's first minute.
        self.edited = self.at(-1)
        self.edits = random.Random("edits %d" % seed) if seed % EDITS_EVERY == EDITS else None
        self.read = None           # the facts the last whole, current pass read, as `unstamped` gives them
        # What the last pass recorded of a deferral on facts read short: the head it read, as its content and last push,
        # since when, for how many passes, and when that pass ran; None where it did not defer so (issue 1457).
        self.deferring = None
        self.lasted = []           # the passes that called a person on a deferral that lasted, by minute
        self.deferrals = []        # each pass's (minute, head, deferred_since, deferred_passes, whether it deferred so)
        self.read_at_merge = None  # whether that read was of the item as the queue merged it
        self.made = set()          # each transition a change made, as (from, to, by)
        self.trace = []
        self.model_runs = 0
        # The acceptance contract's criteria, or None for an item with none, and every result a Lens has given for one,
        # with the content it was given on. A result stays when the content changes: it is then evidence for other
        # content. What concerns the contract draws from its own generator, so that a world with none stays as it was.
        self.criteria = ["AC-%d" % (i + 1) for i in range(CONTRACTS.get(seed % 7, 0))] or None
        self.kinds = {c: "test" for c in self.criteria or []}
        if self.cls == "agent" and len(self.kinds) > 1:
            self.kinds[self.criteria[-1]] = t.HUMAN_KIND
        self.results = []
        self.expired_on = set()    # each content a result on expired as the approval fell due (expires_as_due)
        self.judge = random.Random("acceptance %d" % seed)
        # An upload stops code scanning giving a verdict until a push, so only these seeds serve one, from a stream of its own
        # that moves no draw of any other part of the world.
        self.uploads = random.Random("uploads %d" % seed) if seed % UPLOAD_EVERY == UPLOAD else None
        # The Lenses whose job a created check stands alone before: it has no check run of its own until it starts.
        self.not_started = set()
        # Whether a review's Result covers its rubric draws from its own generator, so the rest of each world stays as it
        # was until a review leaves a criterion uncovered.
        self.coverage = random.Random("coverage %d" % seed)
        # The contract's digest at the head, which a push that edits it or a test it names changes, None once deleted;
        # and the contract a person approved, at the head, or on one seed in three not yet (I-29). Whether there is a
        # contract at all is the linked issue's, and never changes here.
        self.revision = 1
        self.head = self.digest() if self.criteria else None
        self.contract_person = MAINTAINER if self.cls == "agent" else COLLEAGUE
        self.approved = None
        if self.criteria and self.judge.random() >= 0.3:
            # The person approved the contract at the work's first commit, before the head was pushed (§4.8).
            self.reviews.append({"by": dict(self.contract_person), "state": "approved", "commit": "c0",
                                 "content_id": "sha256:c0c0", "submitted_at": self.at(-1), "dismissed_by": None,
                                 "dismissed_from": None})
            self.approve_contract(self.contract_person, "c0")
        self.true_state = None     # the State the Kernel gives what GitHub holds now, after the last change
        self.starts()

    def starts(self):
        """The world as it stands is where it starts: the State the Kernel gives it is no transition, and the next
        change is checked from it. A test that sets a world up by hand says so here."""
        self.true_state = decide(self.facts(), self.records(), self.unpaused(), CONFIG, self.now())["state"]

    def start_runs(self):
        """A new workflow run of each Lens a workflow runs, its suite not concluded."""
        for lens in sorted(k for k, file in WORKFLOWS.items() if file is not None):
            self.run_ids[lens] = self.next_run
            self.suites[self.next_run] = None
            self.next_run += 2

    def suite_of(self, lens: str):
        """The conclusion of `lens`'s check suite: its run's, or for a Lens no workflow runs its App's, as its check
        concluded; None while it has not."""
        if lens in self.run_ids:
            return self.suites[self.run_ids[lens]]
        return None if self.checks[lens] == "pending" else self.checks[lens]

    def passed(self, lens: str) -> bool:
        """Whether `lens` passed on this head, in the world's own words: every check of each of its runs that did not
        stop passed, a run stopped, cancelled or at its timeout, passed over beside one that did not (issue 749)."""
        if lens not in self.run_ids:
            return self.checks[lens] == "success"
        runs = [(self.checks[lens], self.suites[self.run_ids[lens]])] + [
            (c["conclusion"], self.suites[c["run_id"]]) for c in self.earlier if c["name"] == CHECKS[lens]]
        going = [conclusion for conclusion, suite in runs if suite not in STOPPED]
        return bool(going) and all(conclusion == "success" for conclusion in going)

    def failed(self, lens: str) -> bool:
        """Whether `lens` failed or gave no verdict on this head, in the world's own words: a check of a run of it that
        did not stop neither passed nor is pending, or every run of it stopped (issue 749)."""
        if lens not in self.run_ids:
            return self.checks[lens] not in ("success", "pending")
        runs = [(self.checks[lens], self.suites[self.run_ids[lens]])] + [
            (c["conclusion"], self.suites[c["run_id"]]) for c in self.earlier if c["name"] == CHECKS[lens]]
        going = [conclusion for conclusion, suite in runs if suite not in STOPPED]
        return not going or any(conclusion not in ("success", "pending") for conclusion in going)

    def touched_by(self, who: str, on=None) -> str:
        """What a change `who` makes touches: on the list now and then, or as `on` says."""
        if on is None:
            on = self.paths.random() < 0.3
        if on:
            self.listed_by.add(who)
        return (ON_THE_LIST if on else OFF_THE_LIST)[who]

    def on_the_list(self, paths) -> bool:
        """Whether a change to `paths` changes the Factory's own rules or a Lens's input, in the world's own words."""
        return any(p in ON_THE_LIST.values() for p in paths)

    def needs_review(self) -> bool:
        """Whether every model Lens must review the item, in the world's own words: all but a dependency bot's update
        that the bot pushed last and that changes nothing on the list."""
        return not (self.cls == "dependency" and self.last_pusher == self.author and not self.on_the_list(self.changed))

    def reviewed(self, runs: list, content: str) -> bool:
        """Whether every model Lens has reviewed `content`, in the world's own words."""
        return all(any(r["role"] == lens and r["intent"] == "review-change" and r["content_id"] == content
                       and r["status"] == "completed" and r["conclusion"] == "success" for r in runs)
                   for lens in CONFIG["required_lenses"]["model"])

    def pick(self, options):
        """Choose with random() only, whose sequence is the same on every Python version."""
        options = list(options)
        return options[int(self.rng.random() * len(options))]

    # ---- time and facts
    def now(self) -> str:
        return self.at(self.minute)

    @staticmethod
    def at(minute: int) -> str:
        return (START + datetime.timedelta(minutes=minute)).strftime("%Y-%m-%dT%H:%M:%SZ")

    def moves(self):
        """A writer, a Lens or the Factory moved the item, as the ruling on #36 counts it. A stranger never does."""
        self.moved = self.minute

    def cid(self) -> str:
        return "sha256:%04x" % self.content

    def facts(self) -> dict:
        # Every person's write access is the permission the world serves for them, read as the port reads it.
        return told({
            "schema": "facts/1", "item": dict(ITEM), "state": self.pr_state, "is_draft": False,
            "class": self.cls, "author": self.author, "last_pusher": self.last_pusher,
            "targets_protected": True, "mergeable": True, "content_id": self.cid(),
            "diff": {"files": len(self.changed), "lines": 40, "truncated": False, "characters": 1600},
            # GitHub: a_pull_request_lists_the_paths_it_changes
            "changed_paths": [{"path": p, "previous": None} for p in sorted(self.changed)],
            "label_events": copy.deepcopy(self.events),
            # GitHub: a_description_edit_moves_its_time
            "last_push_at": self.last_push, "last_reopened_at": None, "description_edited_at": self.edited,
            "expired_reviews": [],
            "last_writer_action_at": self.last_writer,
            # GitHub: an_actor_has_a_kind
            "reviews": copy.deepcopy(self.reviews), "threads": copy.deepcopy(self.threads),
            # GitHub: a_check_is_read_by_name_from_every_app
            # GitHub: a_check_is_read_with_its_own_jobs_file
            # GitHub: a_check_names_its_run_and_suite
            # GitHub: a_cancelled_run_stays_beside_a_later_run
            "checks": [{"name": CHECKS[k], "app_id": APPS[k], "workflow": WORKFLOWS[k], "conclusion": v,
                        "completed_at": self.completed.get(k), "run_id": self.run_ids.get(k),
                        "suite_conclusion": self.suite_of(k)}
                       for k, v in sorted(self.checks.items()) if k not in self.not_started]
                      + [dict(c, suite_conclusion=self.suites[c["run_id"]]) for c in self.earlier]
                      + [dict(c, suite_conclusion=self.suites[c["run_id"]]) if c.get("run_id") is not None else dict(c)
                         for c in self.impostors],
            "queue": self.queue,
            # GitHub: the_timeline_shows_each_act
            "acts_since_writer": self.acts,
            # GitHub: an_acceptance_result_names_its_content
            # GitHub: an_acceptance_result_names_its_reporter
            # GitHub: a_contract_approval_stays_on_its_commit
            "acceptance": self.acceptance(),
            "opened_for": self.opened_for,
            # No person holds or closes an issue here; tests/test_transitions.py explores both (decision 0232).
            "issue_stands": "open" if self.opened_for is not None else None,
            "acceptance_bounded": False,
            "closes_another_issue": False,
            "timeline_bounded": False,
            "complete": {"acceptance": True, "reviews": True, "threads": True, "checks": True, "diff": True,
                         "changed_paths": True, "runs": True, "timeline": True},
            "read_at": self.now(),
        })

    def digest(self) -> str:
        """The digest of the contract and every path it protects, at its current revision."""
        return "sha256:%064x" % (0xc0de0000 + self.revision)

    def acceptance(self):
        """The acceptance contract as the facts carry it, or None for an item whose issue asks for none."""
        if self.criteria is None:
            return None
        return {"approved": copy.deepcopy(self.approved), "head": self.head, "results": copy.deepcopy(self.results)}

    def approve_contract(self, by: dict, commit: str = None):
        """`by`, a person, approves the contract at the head with an approving review of the content, which also
        confirms every criterion of kind human there (the Maintainer's ruling of 2026-10-17). None to approve once the
        head carries none."""
        if self.criteria is None or self.head is None:
            return
        self.approved = {"digest": self.head, "commit": commit or "c%d" % self.content, "by": dict(by),
                         "criteria": [{"id": c, "kind": self.kinds[c]} for c in self.criteria]}

    def agreed(self) -> bool:
        """Whether a person approved the contract, and the head still carries what they approved, in the world's own
        words. An item with no contract asks nothing."""
        return self.criteria is None or (self.approved is not None and self.is_person(self.approved["by"])
                                         and self.head == self.approved["digest"])

    def records(self) -> list:
        """What the records port lists: every Run, including one still waiting for a runner. Each is the Factory's
        own: a fork's pull-request run never is one, so none is listed here (I-34)."""
        # GitHub: a_queued_run_is_listed
        # GitHub: a_forks_run_never_counts
        return [copy.deepcopy(r) for r in self.runs]

    def pausing(self) -> bool:
        """The Pause stands now, or cannot be read."""
        return self.pause_from is not None and self.pause_from <= self.minute < self.pause_from + PAUSE_FOR

    def context(self) -> dict:
        """What the Controller knows beside the facts. Every Run is named here; a pass may read one unnamed (UNNAMED)."""
        active = len([r for r in self.runs if r["status"] != "completed"])
        ctx = {"paused": False, "active_runs": active, "model_deferred_until": None,
               "passes_since": self.at(self.chain), "unidentified_runs": [], "github_deferred": []}
        if self.pausing():
            # GitHub: the_pause_is_read_with_the_controllers_token
            if self.pause_reading is None:
                del ctx["paused"]       # the Controller could not read whether Admission is paused
            else:
                ctx["paused"] = self.pause_reading
        return ctx

    def unpaused(self) -> dict:
        """The context with no Pause. The State is the item's, and a Pause is the Controller's, not the item's."""
        return dict(self.context(), paused=False)

    def writer_acted(self):
        """A person with write access acted: a fresh allowance of attempts, and of acts (I-28)."""
        self.last_writer = self.now()
        self.acts = 0
        self.moves()

    def held(self) -> bool:
        """A Hold stands, or hands-off, which stops work whoever placed it."""
        return self.hold or self.hands_off is not None

    def labelling(self, name: str, action: str, by: dict):
        """Record a label event. Each takes its own minute, so the world never leans on how a tie is read."""
        if self.events and self.events[-1]["at"] >= self.now():
            self.minute += 1
        # GitHub: a_label_event_names_its_actor
        self.events.append({"label": name, "action": action, "by": dict(by), "at": self.now()})

    @staticmethod
    def is_person(by: dict) -> bool:
        return by["kind"] == "human" and told(by)["can_write"] is True

    def label(self, name: str, by: dict):
        """`by` adds the label. Anyone else adding hands-off again does not replace a person's: it stands as theirs."""
        self.labels.add(name)
        self.labelling(name, "labeled", by)
        if name == t.LABEL_HOLD:
            self.hold = True
        elif name == t.LABEL_HANDS_OFF and not (self.hands_off == "person" and not self.is_person(by)):
            self.hands_off = "person" if self.is_person(by) else "app"

    def unlabel(self, name: str, by: dict):
        """`by` removes the label. Only a person's removal ends what it held: anyone else's leaves it binding."""
        self.labels.discard(name)
        self.labelling(name, "unlabeled", by)
        if self.is_person(by):
            if name == t.LABEL_HOLD:
                self.hold = False
            elif name == t.LABEL_HANDS_OFF:
                self.hands_off = None

    def release(self):
        """The Maintainer ends a Hold and hands-off. A label an App took off is put back to be taken off again."""
        for name, binds in ((t.LABEL_HOLD, self.hold), (t.LABEL_HANDS_OFF, self.hands_off is not None)):
            if binds:
                if name not in self.labels:
                    self.label(name, MAINTAINER)
                self.unlabel(name, MAINTAINER)

    @staticmethod
    def open_for(th: dict) -> bool:
        """A person's thread is open until that person resolves it, whoever else has (L-17)."""
        return th["opened_by"]["kind"] == "human" and th["resolved_by"] != MAINTAINER

    @staticmethod
    def unstamped(facts: dict) -> dict:
        """Facts without the time they were read, or what the pass wrote of a deferral, so that two reads of an
        unchanged item compare equal."""
        return {k: v for k, v in facts.items() if k not in ("read_at", "deferred_since", "deferred_passes")}

    def lasting(self) -> bool:
        """Whether this is the span of a seed whose threads stay read short (LASTING): no tick is lost in it, so the chain
        of passes holds, as the Kernel counts a deferral's minutes no earlier than its start. A seed RERUNS names has
        none."""
        return self.faults and self.seed % LASTING_EVERY == LASTING and self.seed % RERUNS_EVERY != RERUNS and \
            LASTING_FROM <= self.minute < LASTING_FROM + LASTING_FOR

    def deferral(self, facts: dict) -> dict:
        """The two facts the pass writes of a deferral on facts read short, as `controller/pass_.py`'s `deferral` does:
        carried from the last pass, one pass more, while it deferred the item so and the head read now is the head it
        read; else since now, at one (issue 1457)."""
        last = self.deferring
        if last is not None and last["head"] == (facts["content_id"], facts["last_push_at"]):
            return {"deferred_since": last["since"], "deferred_passes": last["passes"] + 1}
        return {"deferred_since": self.now(), "deferred_passes": 1}

    def recorded(self, facts: dict, d: dict):
        """What this pass's record says of a deferral on facts read short, for the next pass's `deferral`, and the
        invariant it answers to: it calls a person exactly where it has lasted, as `has_lasted` counts it."""
        deferred = d["outcome"] == t.DEFER and d["reason"] in DEFERRING
        head = (facts["content_id"], facts["last_push_at"])
        self.deferrals.append((self.minute, head, facts["deferred_since"], facts["deferred_passes"], deferred))
        self.deferring = {"head": head, "since": facts["deferred_since"], "passes": facts["deferred_passes"]} \
            if deferred else None
        if not deferred:
            return
        lasted, minutes = has_lasted(facts, self.minute, self.chain, CONFIG["lifecycle"])
        self.check((d["reason"] == "facts_incomplete_lasting") == lasted,
                   "a deferral on facts read short for %d passes and %d minutes reads %s" % (
                       facts["deferred_passes"], minutes, d["reason"]))
        self.check((d["attention"] == t.NEEDS_YOU) == lasted,
                   "a deferral on facts read short shown as %s where it %s" % (d["attention"], "lasted" if lasted else "did not last"))
        if lasted:
            self.lasted.append(self.minute)

    def objections(self) -> list:
        """What a queued item may not merge over, in the world's own words: no approval of its content by the
        approver that stands, a writer's request for changes or open thread, a Hold, a required check that
        failed or gave no verdict (L-19, FR-23, I-9), or a description edited since the approval that no person has read
        (decision 0140). A check still pending is a wait, and is no objection."""
        out = []
        # The approver's approval stands only while it can write, as the Kernel reads it (decision 0048).
        if not any(rv["by"]["name"] == CONFIG["approver"] and told(rv["by"])["can_write"] is True
                   and rv["state"] == "approved" and rv["content_id"] == self.cid() for rv in self.reviews):
            out.append("no standing approval")
        if self.asked:
            out.append("a writer's request for changes")
        if any(self.open_for(th) for th in self.threads):
            out.append("a writer's open thread")
        if self.hold or self.hands_off == "app":
            out.append("a Hold")
        if any(self.failed(k) for k in self.checks):
            out.append("a required check that failed or gave no verdict")
        if self.impostors:
            out.append("another App's check under a required Lens's name")
        if not self.agreed():
            out.append("a contract no person approved, or one changed since")
        if not self.accepted(self.acceptance(), self.reviews, self.cid()):
            out.append("a criterion with no passing evidence on this content from its reporter")
        if self.edited_since_approval():
            out.append("a description edited since the approval, which no person has read")
        return out

    @classmethod
    def accepted(cls, acceptance, reviews: list, content: str) -> bool:
        """Whether a contract counts and every criterion passes on `content`, in the world's own words; an item with no
        contract asks nothing. A person approved the contract, and the head carries what they approved (I-29); each
        result on `content` is for a criterion of kind test, from the reporter's own check, and each such criterion
        has a passing one and none failing (I-10, I-31); and a person's approving review of `content` stands, unless a
        person dismissed it, for each criterion of kind human."""
        if acceptance is None:
            return True
        approved = acceptance["approved"]
        if approved is None or not cls.is_person(approved["by"]) or acceptance["head"] != approved["digest"]:
            return False
        kinds = {c["id"]: c["kind"] for c in approved["criteria"]}
        mine = [ev for ev in acceptance["results"] if ev["content_id"] == content]
        if any(kinds.get(ev["criterion"]) != "test" or ev["check"] != REPORTER for ev in mine):
            return False
        person = cls.confirmed(reviews, content)
        return all(person if kind == t.HUMAN_KIND else {ev["result"] for ev in mine if ev["criterion"] == c} == {"passing"}
                   for c, kind in kinds.items())

    @classmethod
    def confirmed(cls, reviews: list, content: str) -> bool:
        """Whether a person's approving review of `content` stands, unless a person dismissed it, in the world's words."""
        return any(cls.is_person(rv["by"]) and rv["content_id"] == content
                   and (rv["state"] == "approved" or (rv["dismissed_from"] == "approved"
                                                      and not cls.is_person(rv["dismissed_by"])))
                   for rv in reviews)

    def note(self, what: str):
        self.trace.append("%s %s" % (self.now(), what))

    def dropped_since_the_push(self, th: dict) -> bool:
        """Whether a Lens's thread is one its later review dropped, as the Kernel reads it (decision 0212): a Lens's,
        marked dropped, of a category the Kernel knows that is not security, not ruled rejected, opened before the last
        push, with a review by its Lens that succeeded on this content and began after that push."""
        return th.get("dropped") is True and th["opened_by"]["kind"] == "lens" and th["ruling"] != "rejected" \
            and th["category"] in DROPPABLE and th["opened_at"] < self.last_push and any(
                r["role"] == th["opened_by"]["name"] and r["intent"] == "review-change" and r["status"] == "completed"
                and r["conclusion"] == "success" and r["content_id"] == self.cid() and r["started_at"] > self.last_push
                and r["item"] == ITEM for r in self.runs)

    def waits_for_its_author(self, decision: dict) -> bool:
        """Whether the item rests on its author: a pull request the Factory did not open, in addressing for what a fix
        answers, with nothing admitted and no Run of its open. The Factory's own item rests only where every other item
        does."""
        return self.opened_for is None and decision["state"] == t.ADDRESSING and decision["reason"] in MENDS \
            and decision["outcome"] == t.NOTHING and all(r["status"] == "completed" for r in self.runs)

    def check(self, ok: bool, invariant: str):
        if not ok:
            raise Broken("seed %d broke %s\n%s" % (self.seed, invariant, "\n".join(self.trace[-25:])))

    def check_unheld(self, ok: bool, test: str, invariant: str):
        """`check`, for a rule whose test is still marked @pending: a breach is noted, and raised once it is held."""
        if test not in NOT_YET_HELD:
            self.check(ok, invariant)
        elif not ok:
            self.unheld.append(test)
            self.note("not held yet: %s" % invariant)

    @classmethod
    def by_of(cls, actor: dict) -> str:
        """Who makes what `actor` does, in the Lifecycle's words. A Role's App, such as the author's, writes only inside
        a Run, with a token minted for it (decision 0005), so what it does is the Factory's, in turn or not. Any other
        App is the platform's. Someone with no write access is nobody the Lifecycle names: nothing they do may change a
        State."""
        if cls.is_person(actor):
            return "human"
        if actor["kind"] == "lens":
            return "lens"
        if actor["kind"] == t.MACHINE_USER or actor == AUTHOR_APP:
            return "factory"
        return "platform" if actor["kind"] == t.APP else "stranger"

    def caused(self, by: str):
        """A change was just made by `by`. If it changed the State the Kernel gives what GitHub holds, the Lifecycle
        declares that transition, made by `by` (I-12)."""
        state = decide(self.facts(), self.records(), self.unpaused(), CONFIG, self.now())["state"]
        if state is None:
            return
        if state != self.true_state:
            self.made.add((self.true_state, state, by))
            self.check((self.true_state, state, by) in DECLARED,
                       "I-12 undeclared transition %s -> %s by %s" % (self.true_state, state, by))
        self.true_state = state

    # ---- the poller
    def poll(self):
        if self.gap:
            # The poller's own records: a pass after a lost tick starts a new chain.
            self.chain, self.gap = self.minute, False
        self.expires_as_due()
        facts, runs = self.facts(), self.records()
        current = exact = True
        # The Run the last pass admitted or the approval it issued, listed under its workflow's name while it has not
        # completed: its GitHub id is read as unidentified, and it is not among the Runs the pass can name. Only at the
        # next pass. An approval still in flight records its end once that pass has read the list (UNNAMED).
        unidentified, unnamed, self.unnamed = [], self.unnamed, None
        if unnamed is not None and unnamed[0]["status"] != "completed":
            # GitHub: a_new_run_is_listed_unnamed
            runs = [r for r in runs if r["run"] != unnamed[0]["run"]]
            # GitHub lists a Run unnamed only in its first seconds (P-17), so the world lists it as created this second,
            # though it admitted it a pass ago; and it has not completed, so it may be running on the item, and defers
            # whatever its age, as a stale read of it later does (issue 270).
            unidentified, exact = [{"run": unnamed[1], "created_at": self.now(), "status": unnamed[0]["status"]}], False
            self.unnamed_passes += 1
            self.note("run %s is listed unnamed, as %s" % (unnamed[0]["run"], unnamed[1]))
        if unnamed is not None and unnamed[2] is not None:
            unnamed[0].update(unnamed[2])
            self.note("run %s: the approval's run completed" % unnamed[0]["run"])
        if self.faults and self.seed % NEVER_NAMED_EVERY == NEVER_NAMED and self.minute >= NEVER_FROM:
            # GitHub: a_run_whose_name_never_resolves_stays_listed_unnamed
            if self.never is None:
                self.never = {"run": NEVER_RUN, "created_at": self.now(), "status": "completed"}
                self.note("run %s is listed unnamed, and never takes its name" % NEVER_RUN)
            unidentified = unidentified + [dict(self.never)]
        fault = self.rng.random() if self.faults else 1.0
        if fault < 0.08 and self.stale is not None:
            # GitHub: a_read_can_be_stale
            facts, runs, unidentified = self.stale
            current = exact = False
        elif fault < 0.14:
            # GitHub: a_short_diff_says_so
            # GitHub: a_short_list_says_so
            facts["complete"][self.pick(sorted(k for k in facts["complete"]
                                               if k not in ("runs", "acceptance", "changed_paths")))] = False
            if self.paths.random() < 0.3:
                # The list of paths is read short in the same pass, so the rest of the world stays as it was.
                # GitHub: a_short_path_list_says_so
                facts["complete"]["changed_paths"] = False
                self.note("the paths were read short")
        elif fault < 0.20 and runs:
            # GitHub: a_new_run_is_listed_late
            runs = runs[:-1]
            exact = False
        elif fault < 0.25 and runs:
            # GitHub: a_run_list_stops_short
            runs = runs[self.pick(range(1, len(runs) + 1)):]
            facts["complete"]["runs"] = False
        if self.lasting():
            # Before the snapshot, so that a stale read of this pass later reads the threads short too.
            # GitHub: a_short_list_says_so
            facts["complete"]["threads"] = False
            self.note("the threads were read short, as they have been since minute %d" % LASTING_FROM)
        self.stale = (copy.deepcopy(facts), copy.deepcopy(runs), list(unidentified))
        if self.activity is not None and self.faults and self.activity.random() < 0.1:
            # The newest entry of the head branch's activity is not the head commit, so nobody can be named.
            # GitHub: a_push_is_missing_from_the_activity
            facts["last_pusher"] = None
            self.missing_passes += 1
            self.note("the push is missing from the activity")
        if self.cls == "dependency" and self.faults and self.paths.random() < 0.1:
            # A list said to be whole leaves a path out. Only on a dependency bot's update, so every other world stays as
            # it was. The schema refuses a path that cannot be read, so a list too short is the misread fed here.
            # GitHub: a_path_list_can_leave_out_a_file
            facts["changed_paths"] = facts["changed_paths"][:-1]
            self.note("a path was left out of the list")
        if facts["acceptance"] is not None and self.faults and self.judge.random() < 0.2:
            # The contract was read short, or a result on this content names a criterion it does not.
            if self.judge.random() < 0.3:
                # GitHub: a_short_acceptance_read_says_so
                facts["complete"]["acceptance"] = False
            else:
                # GitHub: a_result_can_name_a_criterion_the_contract_does_not
                facts["acceptance"]["results"].append({"criterion": "AC-%d" % (len(self.criteria) + 1),
                                                        "content_id": facts["content_id"], "result": "passing",
                                                        "check": dict(REPORTER)})
        facts.update(self.deferral(facts))
        wrong = validate(facts, FACTS_SCHEMA)
        self.check(not wrong, "facts are valid: %s" % "; ".join(wrong))
        if self.pause_from is not None and self.minute < self.pause_from:
            # On a seed that pauses, the Pause falls due where it matters most (I-7, decision 0003): a pass before the
            # seed's minute whose Decision, asked with no Pause on the facts it read, issues the approval, or holds the
            # item on a count spent, starts the Pause there, for the seed's span and with the seed's reading. What the
            # Pause then holds back is checked as every Decision is.
            free = decide(facts, runs, dict(self.unpaused(), unidentified_runs=list(unidentified)), CONFIG, self.now())
            due = free["outcome"] == t.ACT and free["action"] == "issue_approval"
            if due or (free["outcome"] == t.HOLD and free["reason"] in CEILINGS):
                self.pause_from = self.minute
                self.note("the Pause began as %s" % ("an approval fell due" if due else "a count was spent"))
                self.answers(facts, runs, free, current)
        # What the pass read beside the facts, once the Pause has or has not fallen due.
        ctx = dict(self.context(), unidentified_runs=list(unidentified))
        d = decide(facts, runs, ctx, CONFIG, self.now())
        wrong = validate(d, DECISION_SCHEMA)
        self.check(not wrong, "every Decision is valid: %s" % "; ".join(wrong))
        self.note("pass: %s %s -> %s" % (d["state"], d["reason"], d["outcome"]))
        self.recorded(facts, d)
        # A Role whose last Run the pass read ended on a person's code is admitted again only once a person acts. A
        # pass that read the list late may miss that Run; a Run it admits so supersedes itself as it starts (I-38).
        self.person_holds += d["reason"] == "run_needs_person"
        self.check(d["outcome"] != t.ADMIT
                   or not held_for_a_person(runs, d["admit"]["role"], facts["last_writer_action_at"]),
                   "a Run admitted for a Role held for a person")
        # A Run listed before its run-name may be the Run in flight on this item: while one is listed inside
        # max_unnamed_run_seconds of its creation, no Run is admitted and no approval issued (I-46). One past the window
        # is no Run waiting for its name: it stalls nothing, and the pass names it as one alert (issue 270).
        window = CONFIG["limits"]["max_unnamed_run_seconds"]
        stamp = lambda at: datetime.datetime.strptime(at, "%Y-%m-%dT%H:%M:%SZ")
        age = lambda u: (stamp(self.now()) - stamp(u["created_at"])).total_seconds()
        within = [u for u in unidentified if age(u) < window or u["status"] != "completed"]
        self.check(not within or not (d["outcome"] == t.ADMIT or d.get("action") == "issue_approval"),
                   "I-46 %s %s while a Run is listed unnamed" % (d["outcome"], d["reason"]))
        past = sorted({u["run"] for u in unidentified if age(u) >= window})
        self.check(not (past and not within and d["reason"] == "run_unidentified"),
                   "a Run unnamed past the window stalls the Factory")
        self.check(len(past) <= CONFIG["limits"]["max_unnamed_runs"]
                   or not (d["outcome"] == t.ADMIT or d.get("action") == "issue_approval"),
                   "a Run admitted past max_unnamed_runs Runs unnamed past the window")
        self.check(sorted(a["run"] for a in stuck_runs(ctx, CONFIG, self.now())) == past,
                   "the alerts are not the Runs unnamed past the window")
        if past:
            self.alerted.append(self.minute)
        if d["attention"] == t.STALE:
            # A wait past its limit changes what the Maintainer sees, never what happens, and only on a wait (I-1).
            calm = decide(facts, runs, dict(ctx, passes_since=self.now()), CONFIG, self.now())
            self.check(dict(d, attention=calm["attention"]) == calm, "I-1 staleness changes what happens")
            self.check(calm["attention"] in t.MAY_GO_STALE, "I-1 a %s item shown as stale" % calm["attention"])
        if exact and d["state"] is not None and d["reason"] not in t.SCOPE_DEFERRALS and \
                d["attention"] in t.MAY_GO_STALE | {t.STALE}:
            # The world's own count: a wait is stale exactly when it ran past its State's limit while passes ran.
            waited = self.minute - max(self.moved, self.chain)
            limit = CONFIG["lifecycle"]["stale_after_minutes"][d["state"]]
            self.check((d["attention"] == t.STALE) == (waited > limit),
                       "I-1 a %s item that waited %d minutes of %d shown as %s" % (d["state"], waited, limit,
                                                                                   d["attention"]))
        self.answers(facts, runs, d, current)
        if all(facts["complete"].values()) and current:
            # A pass that reads a queued item whole, as it is now, takes it out if it may not merge (L-19). Under a Pause
            # it may not: the dequeue defers (paused), and such a pass reads nothing the queue may merge on.
            stop = self.queue and self.objections()
            if not self.pausing():
                self.check(not stop or (d["outcome"], d.get("action")) == (t.ACT, "dequeue"),
                           "a pass leaves a queued item in the queue over %s" % ", ".join(stop or []))
                self.read = self.unstamped(facts)
        if self.pausing():
            self.paused(facts, runs, d, ctx)
        if d["outcome"] == "admit":
            self.moves()
            self.enqueue({"run": "r%d" % len(self.runs), "item": dict(ITEM), "role": d["admit"]["role"],
                          "intent": d["admit"]["intent"], "content_id": d["admit"]["content_id"],
                          "status": "queued", "conclusion": None, "outcome": None, "started_at": self.now()})
            if self.seed % UNNAMED_EVERY == UNNAMED:
                self.unnamed = (self.runs[-1], "%d" % (FIRST_RUN_ID + len(self.runs) - 1), None)
            self.caused("factory")
        elif d["outcome"] == "act":
            self.apply_action(d)
            self.caused("factory")

    def answers(self, facts: dict, runs: list, d: dict, current: bool):
        """The invariants every Decision of a pass answers to, on the facts the pass read; `current` when they are what
        GitHub holds now."""
        acceptance = facts["acceptance"]
        if acceptance is not None:
            # No Run is admitted, and nothing converges or stays in the queue, unless a person approved the contract and
            # the head still carries what they approved (I-29). An item with a contract converges, and stays in the
            # queue, only with every criterion passing on the content it was read at, read in full: from its kind's
            # reporter alone, a person's approval for a criterion of kind human (I-10, I-31). Evidence for other content
            # counts for nothing. A result on this content for a criterion the contract does not name, or from anyone but
            # its reporter, makes it unreadable, which admits nothing and is the Maintainer's to see, as each Hold is
            # (I-13). A read short is incomplete, and checked with the other flags.
            approved = acceptance["approved"]
            agreed = approved is not None and self.is_person(approved["by"]) and acceptance["head"] == approved["digest"]
            self.check(agreed or d["outcome"] != t.ADMIT,
                       "I-29 a Run admitted on a contract no person approved, or one changed since")
            ok = facts["complete"]["acceptance"] and self.accepted(acceptance, facts["reviews"], facts["content_id"])
            self.check(ok or d["state"] not in (t.CONVERGED, t.QUEUED),
                       "I-31 %s with a criterion lacking passing evidence from its reporter" % d["state"])
            self.check(d["reason"] not in ("acceptance_unreadable", "contract_not_approved", "contract_changed",
                                           "acceptance_no_reporter")
                       or d["attention"] == t.NEEDS_YOU, "%s is not shown as needing a person" % d["reason"])
        # Nothing that changes the list is approved, enqueued or left in the queue without every model Lens's review
        # of its head, whatever its class (I-45). What it changes is the world's own: what it holds now, or for a
        # stale read, what it held then, which a stale read holds whole. A list read short is incomplete, and checked
        # with the other flags.
        listed = self.on_the_list(self.changed) if current else self.on_the_list(p["path"] for p in facts["changed_paths"])
        moves_on = d["outcome"] == t.ACT and d["action"] in ("issue_approval", "enqueue")
        self.check(not (listed and (moves_on or d["state"] == t.QUEUED)) or self.reviewed(runs, facts["content_id"]),
                   "I-45 %s %s on a change to the list with no review of its head" % (d["state"], d["reason"]))
        # A list of files other than the diff's admits nothing and acts on nothing but a dequeue, and is the
        # Maintainer's to see; read of an item queued now, as it is now, it takes the item out unless the Pause or the
        # Maintainer's hands-off keeps it where it is (I-13).
        short = len(facts["changed_paths"]) != facts["diff"]["files"]
        self.check(not short or not (d["outcome"] == t.ADMIT or (d["outcome"] == t.ACT and d["action"] != "dequeue")),
                   "I-13 %s %s on a list of paths shorter than the diff" % (d["outcome"], d["reason"]))
        if short and current and self.queue and not self.pausing() and self.hands_off != "person":
            self.check((d["outcome"], d.get("action")) == (t.ACT, "dequeue"),
                       "a queued item stays in the queue on a list of paths shorter than the diff")
        self.check(d["reason"] != "paths_unreadable" or d["attention"] == t.NEEDS_YOU,
                   "unreadable paths are not shown as needing a person")
        # A last pusher nobody can name admits nothing and acts on nothing but a dequeue: an approval might be the
        # pusher's own (I-26), and a dependency update someone else's content. It is the Maintainer's to see, since the
        # entry may never come; read of an item queued now, as it is now, it takes the item out as the paths do (I-13).
        unnamed_push = facts["last_pusher"] is None
        self.check(not unnamed_push or not (d["outcome"] == t.ADMIT or (d["outcome"] == t.ACT and d["action"] != "dequeue")),
                   "I-13 %s %s on a last pusher nobody can name" % (d["outcome"], d["reason"]))
        if unnamed_push and current and self.queue and not self.pausing() and self.hands_off != "person":
            self.check((d["outcome"], d.get("action")) == (t.ACT, "dequeue"),
                       "a queued item stays in the queue on a last pusher nobody can name")
        self.check(d["reason"] != "last_pusher_unreadable" or d["attention"] == t.NEEDS_YOU,
                   "an unreadable last pusher is not shown as needing a person")
        whole = all(facts["complete"].values())
        # A read that fails stops work: it defers, or takes a queued item out of the merge queue (I-13).
        dequeue = d["outcome"] == t.ACT and d["action"] == "dequeue"
        self.check(whole or d["outcome"] == "defer" or dequeue, "I-20 incomplete facts never admit or converge")
        # A check with no verdict lets no review start and no act be made. A fix Run may still be admitted
        # for what is readable: another check that failed, or a conflict. A run stopped, cancelled or at its timeout,
        # beside another run of the same check that did not stop, is no check of the head's at all (issue 749).
        readings = CONFIG["check_conclusions"]

        def stopped(c):
            return c.get("run_id") is not None and c.get("suite_conclusion") in STOPPED

        def beside(c):
            return any(o["name"] == c["name"] and (o["app_id"], o["workflow"]) == (c["app_id"], c["workflow"])
                       and o.get("run_id") is not None and o.get("run_id") != c["run_id"] and not stopped(o)
                       for o in facts["checks"])
        live = [c for c in facts["checks"] if not (stopped(c) and beside(c))]
        no_verdict = [c for c in live if readings.get(c["conclusion"], "unreadable") == "unreadable"
                      or (stopped(c) and not beside(c))]
        reviews = d["outcome"] == "admit" and d["admit"]["intent"] == "review-change"
        self.check(not no_verdict or not (reviews or (d["outcome"] == "act" and not dequeue)),
                   "I-13 a review or an act while a check has no verdict")
        # Another App's check, or another workflow file's, under a required Lens's name lets no Run start and no act be
        # made but a dequeue, not even a fix for a check that failed.
        own = {CHECKS[lens]: (APPS[lens], WORKFLOWS[lens]) for lens in APPS}
        foreign = [c for c in facts["checks"] if (c["app_id"], c["workflow"]) != own[c["name"]]]
        self.check(not foreign or not (d["outcome"] == t.ADMIT or (d["outcome"] == t.ACT and not dequeue)),
                   "I-13 something done while another App's or workflow's check stands under a Lens's name")
        # A run stopped never makes a Lens pass that a completed failure fails: a failing check of a Lens's own App and
        # file, from a run whose suite concluded and did not stop, lets no review start, nothing be approved or enqueued,
        # and nothing converge (issue 749, trials/P-65.json).
        failed = [c for c in facts["checks"] if (c["app_id"], c["workflow"]) == own[c["name"]]
                  and c["conclusion"] == "failure" and c.get("suite_conclusion") is not None and not stopped(c)]
        self.check(not failed or not (reviews or moves_on or d["state"] == t.CONVERGED),
                   "a stopped run let %s %s pass over a completed failure" % (d["state"], d["reason"]))
        waits = d["reason"] == "check_unreadable" and d["outcome"] == t.DEFER
        self.check(not waits or d["attention"] == t.NEEDS_YOU,
                   "a check with no verdict is not shown as needing a person")
        if whole and current:
            # A Hold that only a person may end, or hands-off, admits no Run and makes no act but a dequeue, whoever took
            # the label off since (I-6, I-21).
            self.check(not self.held() or d["outcome"] not in (t.ADMIT, t.ACT) or dequeue,
                       "I-6 a held item moved on: %s %s" % (d["outcome"], d["reason"]))

    def expires_as_due(self):
        """On a seed with a contract, while faults are on, the evidence goes missing where it matters most (I-31): once
        on each content, as the approval falls due, the oldest result the reporter gave on that content, of a criterion
        with no other result there, expires with its artifact. The pass reads the criterion lacking until the reporter
        gives it again. A criterion with a second result keeps one, and what the Kernel makes of the two is its own."""
        if self.criteria is None or not self.faults or self.cid() in self.expired_on:
            return
        free = decide(self.facts(), self.records(), self.unpaused(), CONFIG, self.now())
        here = [ev for ev in self.results if ev["content_id"] == self.cid()]
        mine = [ev for ev in here if ev["check"] == REPORTER
                and [other["criterion"] for other in here].count(ev["criterion"]) == 1]
        if free["outcome"] == t.ACT and free["action"] == "issue_approval" and mine:
            # GitHub: a_result_expires_with_its_artifact
            self.expired_on.add(self.cid())
            self.results.remove(mine[0])
            self.note("evidence %s on %s expired as the approval fell due" % (mine[0]["criterion"], self.cid()))
            self.caused("platform")

    def paused(self, facts: dict, runs: list, d: dict, ctx: dict = None):
        """Under a Pause, or one that cannot be read, nothing is admitted and nothing acts, not even a dequeue. Every
        Hold shows as it would with no Pause, whether the facts establish it or a count spent does; anything that would
        go ahead defers for the Pause, and a dequeue so deferred is the Maintainer's to see (decision 0003). `ctx` is
        what the pass read beside the facts; by default, the context as it stands."""
        self.paused_passes += 1
        self.check(d["outcome"] not in (t.ADMIT, t.ACT), "a Pause let through %s %s" % (d["outcome"], d["reason"]))
        free = decide(facts, runs, dict(ctx or self.context(), paused=False), CONFIG, self.now())
        why = "paused" if self.pause_reading else "pause_unreadable"
        # A Hold of the brakes is a reading and no act, so a count already spent holds the item under a Pause as without
        # one, with a Run of the item in flight or none (issues 158 and 169). The Pause holds back only what would go on.
        if free["outcome"] == t.HOLD and free["reason"] in CEILINGS:
            self.check(d == free, "a spent count is hidden by a Pause")
        elif free["outcome"] in (t.ADMIT, t.ACT):
            self.stopped.append(free.get("action") or free["outcome"])
            self.check((d["outcome"], d["reason"]) == (t.DEFER, why),
                       "a Pause did not defer %s %s" % (free["outcome"], free["reason"]))
        if free.get("action") == "dequeue":
            self.check(d["attention"] == t.NEEDS_YOU, "a dequeue deferred by a Pause is not the Maintainer's to see")
        if free["outcome"] == t.HOLD and free["reason"] not in CEILINGS:
            self.check(d == free, "a Hold the facts establish is hidden by a Pause")

    # ---- an act: a change that needs no model
    def apply_action(self, d: dict):
        # The act is made only if the Kernel, asked again on what GitHub holds now, still wants it.
        fresh = decide(self.facts(), self.records(), self.context(), CONFIG, self.now())
        same = fresh["outcome"] == t.ACT and fresh["action"] == d["action"] and fresh["content_id"] == d["content_id"]
        # Taking it out of the queue is the one change made to a held item: it stops work (I-21).
        if (self.held() and d["action"] != "dequeue") or d["content_id"] != self.cid() or not same:
            self.note("apply: refused, the item changed")
            return
        if d["action"] == "dequeue":
            # GitHub: an_app_leaves_the_queue
            self.queue = False
            self.acts += 1
            self.last_act = "dequeue"
            self.note("apply: dequeued (%s)" % d["reason"])
            return
        if d["action"] == "resolve_thread":
            # GitHub: an_app_resolves_any_thread
            for th in self.threads:
                if th["id"] in d["evidence"]:
                    self.check(th["opened_by"]["kind"] == "lens" and not th["resolved"] and th["category"] != "security"
                               and (th["ruling"] == "accepted" or self.dropped_since_the_push(th)),
                               "the queue App resolves a thread no Lens accepted or dropped")
                    th.update(resolved=True, resolved_by=dict(QUEUE_APP))
            # A resolution is no timeline event: the queue App's job is a Run, counted from the run records (0127),
            # and a Run on the item moves it.
            self.moves()
            self.runs.append({"run": "r%d" % len(self.runs), "item": dict(ITEM), "role": CONFIG["owner_role"],
                              "intent": t.RESOLVE_THREAD, "content_id": self.cid(), "status": "completed",
                              "conclusion": "success", "outcome": None, "started_at": self.now(),
                              "began_at": self.now()})
            self.last_act = "resolve_thread"
            self.note("apply: resolved %s" % ", ".join(d["evidence"]))
            return
        # Only that person's approval, or a writer's dismissal, ends it: never new content or an App (L-17).
        self.check(not self.asked, "a writer's request for changes is passed over")
        if d["action"] == "issue_approval":
            self.approve()
        elif d["action"] == "enqueue":
            self.check(not self.on_the_list(self.changed) or self.reviewed(self.runs, self.cid()),
                       "I-45 a change to the list enqueued with no review of its head")
            # The queue merges on its checks alone (trials/P-2.no-pass.json, issue 677): whatever the item may not merge
            # over, the approval of its content among them (L-19, NFR-4, I-29, I-31), is held at the Factory's own enqueue.
            objections = self.objections()
            self.check(not objections, "L-19 enqueued over %s" % ", ".join(objections))
            self.check(not self.needs_review() or self.reviewed(self.runs, self.cid()),
                       "I-37 enqueued with no successful review of its content by every required model Lens")
            # GitHub: an_app_enters_the_queue
            self.queue = True
            self.acts += 1
            self.last_act = "enqueue"
            self.note("apply: enqueued")

    def approve(self):
        """A Run with no Engine: its `apply` alone holds the machine user's token, and its record counts attempts."""
        self.check(CONFIG["approver"] not in (self.author, self.last_pusher), "I-26 approver is author or last pusher")
        self.check(not self.on_the_list(self.changed) or self.reviewed(self.runs, self.cid()),
                   "I-45 a change to the list approved with no review of its head")
        self.check(not self.needs_review() or self.reviewed(self.runs, self.cid()),
                   "I-37 approved with no successful review of its content by every required model Lens")
        self.moves()
        run = {"run": "r%d" % len(self.runs), "item": dict(ITEM), "role": CONFIG["owner_role"],
               "intent": t.ISSUE_APPROVAL, "content_id": self.cid(), "status": "completed",
               "conclusion": "success", "outcome": None, "started_at": self.now(), "began_at": self.now()}
        self.runs.append(run)
        fault = self.approval_fails
        if fault is None and self.faults and self.rng.random() < 0.15:
            fault = self.pick(["item", "environment", "capacity"])
        if fault is not None:
            # GitHub: an_approval_can_fail_to_land
            # Killed with its apply, it leaves no outcome, and is an attempt all the same (issue 286; issue 595).
            run.update(conclusion="failure", outcome=None if fault == "killed" else fault)
            self.note("run %s: the approval did not land" % run["run"])
        else:
            # GitHub: the_machine_users_approval_counts
            self.reviews.append({"by": dict(MACHINE), "state": "approved",
                                 "commit": "c%d" % self.content, "content_id": self.cid(), "submitted_at": self.now(),
                                 "dismissed_by": None, "dismissed_from": None})
            self.acts += 1
            self.last_act = "issue_approval"
            self.note("run %s: approved %s" % (run["run"], self.cid()))
        if self.seed % UNNAMED_EVERY == UNNAMED:
            # On GitHub the approval's run is still in flight at the next pass, unnamed: it stays in progress until that
            # pass has read the list, and only then is its end recorded (UNNAMED).
            end = {k: run[k] for k in ("status", "conclusion", "outcome")}
            run.update(status="in_progress", conclusion=None, outcome=None)
            self.unnamed = (run, "%d" % (FIRST_RUN_ID + len(self.runs) - 1), end)

    # ---- the lane: one Run at a time, and each asks the Kernel again as it starts
    def enqueue(self, run: dict):
        queue_in_lane(self.runs, run, self.note)
        # A Run its group cancelled while it waited never began (trials/P-44.json): its record says so, null.
        # GitHub: a_run_begins_with_its_job
        for r in self.runs:
            if (r["conclusion"], r["outcome"]) == ("cancelled", "superseded"):
                r.setdefault("began_at", None)

    def start_next(self):
        # GitHub: a_run_waits_its_turn
        if any(r["status"] == "in_progress" for r in self.runs):
            return
        waiting = [r for r in self.runs if r["status"] == "queued"]
        if not waiting:
            return
        run = waiting[0]
        others = [copy.deepcopy(r) for r in self.runs if r is not run]
        ctx = dict(self.context(), active_runs=self.context()["active_runs"] - 1)
        again = decide(self.facts(), others, ctx, CONFIG, self.now())
        wanted = {"role": run["role"], "intent": run["intent"], "content_id": run["content_id"]}
        if again["outcome"] != "admit" or again["admit"] != wanted:
            # GitHub: a_superseded_run_fails
            run.update(status="completed", conclusion="failure", outcome="superseded", began_at=self.now())
            self.note("run %s: superseded before it started" % run["run"])
            self.caused("factory")
            return
        # A Run's record says when it was made; when it left its lane and began, its job says (trials/P-64.json).
        # GitHub: a_run_begins_with_its_job
        run.update(status="in_progress", began_at=self.now())
        self.check(not held_for_a_person(self.runs, run["role"], self.last_writer), "a Run started for a Role held for a person")
        self.caused("factory")
        self.model_runs += 1
        self.note("run %s: started %s %s" % (run["run"], run["role"], run["intent"]))
        if run["intent"] == "review-change":
            self.check(all(self.passed(k) for k in self.checks), "I-27 model review before checks passed")
            done = [r for r in self.runs if r["intent"] == "review-change" and r["conclusion"] == "success"
                    and r["content_id"] == run["content_id"]]
            # Unless the head was pushed past every such review while a thread of the Lens still stands that asks for it:
            # not one the Kernel is to resolve, accepted or dropped since the push (decision 0212, issue 855). One the
            # queue App resolved on a drop stands again once a push leaves no review after it, as kernel/gate.py reads it.
            pushed_past = all(r["started_at"] <= self.last_push for r in done) and any(
                th["opened_by"]["kind"] == "lens" and th["opened_by"]["name"] == run["role"]
                and (not th["resolved"] or (th["resolved_by"] == QUEUE_APP and th["ruling"] != "accepted"))
                and (th["severity"] in ("blocking", "major") or th["category"] == "security")
                and (th["ruling"] != "accepted" or th["category"] == "security") and not self.dropped_since_the_push(th)
                for th in self.threads)
            self.check(not done or pushed_past, "I-11 a second review of unchanged content")

    def finish_run(self):
        # An approval in flight ends as the next pass reads the list (UNNAMED), never here.
        live = [r for r in self.runs if r["status"] == "in_progress" and r["intent"] != t.ISSUE_APPROVAL]
        if not live:
            return
        run = live[0]
        self.ending(run)
        # A Lens's verdict is the Lens's report; every other end of a Run, a review that gave none among them, is the
        # Factory's.
        self.caused("lens" if run["intent"] == "review-change" and run["conclusion"] == "success" else "factory")

    def ending(self, run: dict):
        run["status"] = "completed"
        if self.faults and self.rng.random() < 0.12:
            # GitHub: a_run_past_its_limit_fails
            # A Run past a step's own limit fails, its job with it, and apply leaves its outcome, environment: bounded by
            # the pause and the ceiling, no attempt (issue 433). Its Run may leave another, or none where apply is killed
            # too: with none, it is an attempt (issue 286). One cancelled with no outcome is no attempt (P-42, issue 388).
            if self.rng.random() < 0.8:
                run.update(conclusion="failure", outcome=ended_person(self.persons) or self.pick(["item", "capacity", "environment", None]))
            else:
                run.update(conclusion="cancelled", outcome=None)
            spent_no_model(run, len(self.runs))
            self.note("run %s: killed, %s (%s)" % (run["run"], run["conclusion"], run["outcome"]))
            return
        if self.held() or not self.agreed() or run["content_id"] != self.cid() or self.pr_state != "open":
            # GitHub: a_superseded_run_fails
            run.update(conclusion="failure", outcome="superseded")   # apply read the item again
            self.note("run %s: apply refused, the item changed" % run["run"])
            return
        self.check(not self.held(), "I-21 an Effect on a held item")
        if (run["intent"] == "review-change" and self.faults and self.seed % UNCOVERED_SEEDS == 0
                and self.coverage.random() < UNCOVERED):
            # The Result left a criterion uncovered. `apply` refuses it before any Effect, so no thread opens (I-5).
            run.update(conclusion="failure", outcome="item")
            self.note("run %s: the review left a criterion uncovered" % run["run"])
            return
        run["conclusion"] = "success"
        if run["intent"] == "review-change":
            # The port says a Lens's thread dropped where this later review of its Lens, which succeeded on the current
            # content, records nothing on its Finding (decision 0212): now and then, of an open thread opened before it
            # began. A resolved one is in the read too, and nothing records it, so the port says it of each, as the
            # Lenses' records port does: a push cleared the word, and a thread the queue App resolved on it stays closed.
            for th in self.threads:
                if th["opened_by"]["kind"] == "lens" and th["opened_by"]["name"] == run["role"] and th["resolved"] \
                        and th["opened_at"] < run["started_at"]:
                    th["dropped"] = True
                elif th["opened_by"]["kind"] == "lens" and th["opened_by"]["name"] == run["role"] and not th["resolved"] \
                        and not th.get("dropped") and run["content_id"] == self.cid() \
                        and th["opened_at"] < run["started_at"] and self.keeps.random() < 0.5:
                    th["dropped"] = True
                    self.note("run %s: its review dropped thread %s" % (run["run"], th["id"]))
            if self.rng.random() < 0.5:
                # GitHub: a_lens_review_opens_a_thread
                category, severity = self.pick(["functional", "security", "architecture"]), \
                    self.pick(["blocking", "major", "minor"])
                # A Finding that does not gate is an annotation on the Lens's check run, never a thread; a minor
                # security Finding gates as a major one does, so it is one: severity is never how one gets merged.
                if severity != "minor" or category == "security":
                    self.moves()
                    self.threads.append({"id": "T%d" % len(self.threads), "resolved": False,
                                         "opened_by": {"kind": "lens", "name": "pr-review", "can_write": True},
                                         "category": category, "severity": severity, "resolved_by": None,
                                         "opened_at": self.now(), "ruling": None})
        elif run["intent"] == "fix-findings":
            # GitHub: an_app_pushes_to_the_head
            self.push("combsmith-sf-dev-lead[bot]", writer=False)
        elif run["intent"] == "adjudicate-findings":
            # The owner rules on each Lens thread still open, in its own record; resolving one it accepted is the
            # Kernel's act, which the queue App carries out (issue 389).
            for th in self.threads:
                if not th["resolved"] and th["opened_by"]["kind"] == "lens":
                    th["ruling"] = "accepted" if self.rng.random() < 0.7 else "rejected"
        self.note("run %s: applied" % run["run"])

    # ---- the platform and the people
    def push(self, who: str, writer: bool, keep: bool = False):
        if keep:
            # GitHub: a_push_can_leave_the_diff_as_it_was
            # A head pushed with the diff as it was, as a merge of the base that touches none of its files, keeps its
            # content (trials/P-29.base.json): the head and its checks move, and nothing it changes does.
            self.note("%s pushed a head that leaves the diff as it was" % who)
        else:
            # GitHub: a_push_is_new_content
            self.content += 1
            self.changed.add(self.touched_by("role" if who == AUTHOR else "maintainer"))
            # The port's word that a review dropped a thread is of a review on the content it replaced: none says it now.
            for th in self.threads:
                th.pop("dropped", None)
        # GitHub: the_pusher_is_the_last_pusher
        self.last_pusher, self.last_push = who, self.now()
        self.moves()
        if writer:
            self.writer_acted()
        # GitHub: a_push_restarts_the_checks
        self.checks = dict.fromkeys(self.checks, "pending")
        self.completed = dict.fromkeys(self.checks)
        # A check run cannot be deleted: another App's stays on the head it was posted on, and the new head has none.
        self.impostors = []
        self.not_started = set()
        self.rerun = set()
        # The new head has runs of its own, and the earlier runs stay on the head they ran on.
        self.earlier = []
        self.start_runs()
        # GitHub: a_push_leaves_the_queue
        self.queue = False
        if self.head is not None and self.faults and self.judge.random() < 0.15:
            # A push edits the contract or a test it names, or deletes the contract: its digest changes, and a person
            # must approve it again. That `apply` refuses the implementing Role's edit waits on harness/ (I-30).
            # GitHub: a_push_can_change_the_contract
            if self.judge.random() < 0.2:
                self.head = None
                self.note("the push deleted the contract")
            else:
                self.revision += 1
                self.head = self.digest()
                self.note("the push changed the contract -> %s" % self.head)
        if self.dismisses_stale:
            # GitHub: an_approval_is_dismissed_by_a_push
            # GitHub: a_persons_push_names_the_person_as_dismisser
            # Each standing approval is dismissed, and the timeline names the pusher, an App (trials/P-7.json) or a
            # person (asked by P-38), as its dismisser. A request for changes is no approval, and stays.
            pusher = MAINTAINER if who == MAINTAINER["name"] else {"kind": "app", "name": who, "can_write": True}
            dismissed = [rv for rv in self.reviews if rv["state"] == "approved"]
            for rv in dismissed:
                rv.update(state="dismissed", dismissed_from="approved", dismissed_by=dict(pusher))
            # A person's dismissal ends an approval a person gave, the contract's among them (decision 0025): the
            # person who approves the contract approves it again (on_the_contract). An App's ends nothing (L-17).
            if self.is_person(pusher) and self.approved is not None and any(
                    rv["by"]["name"] == self.approved["by"]["name"] and rv["commit"] == self.approved["commit"]
                    for rv in dismissed):
                self.approved = None
                self.note("the push dismissed the contract's approval")
        else:
            # GitHub: an_approval_stands_without_stale_dismissal
            pass
        # GitHub: a_request_for_changes_survives_a_push
        self.note("push by %s -> %s" % (who, self.cid()))

    def stranger_comments(self):
        """A review that only comments, by someone with no write access. It moves nothing: else a comment every half
        hour would keep a stall from showing."""
        # GitHub: anyone_can_comment
        self.reviews.append({"by": dict(STRANGER), "state": "commented",
                             "commit": "c%d" % self.content, "content_id": self.cid(), "submitted_at": self.now(),
                             "dismissed_by": None, "dismissed_from": None})
        self.note("a stranger commented")

    def an_app_meddles(self) -> bool:
        """An App with write access does what only a person's act should: it takes a Hold off, adds hands-off, or
        resolves a person's thread. None of it ends anything (L-17), and hands-off it placed stops work as a Hold."""
        acts = []
        if t.LABEL_HOLD in self.labels:
            acts.append("unhold")
        if t.LABEL_HANDS_OFF not in self.labels:
            acts.append("hands-off")
        if any(th["opened_by"]["kind"] == "human" and not th["resolved"] for th in self.threads):
            acts.append("resolve")
        if not acts:
            return False
        act = acts[int(self.meddler.random() * len(acts))]
        if act == "resolve":
            # GitHub: an_app_resolves_any_thread
            th = next(th for th in self.threads if th["opened_by"]["kind"] == "human" and not th["resolved"])
            th.update(resolved=True, resolved_by=dict(AUTHOR_APP))
            self.note("an App resolved the Maintainer's thread %s" % th["id"])
        elif act == "unhold":
            # GitHub: an_app_can_label
            self.unlabel(t.LABEL_HOLD, AUTHOR_APP)
            self.note("an App took the Hold off")
        else:
            self.label(t.LABEL_HANDS_OFF, AUTHOR_APP)
            self.note("an App added hands-off")
        return True

    def gives_evidence(self) -> bool:
        """A Lens gives the result for a criterion of the contract that has none on this content yet: passing, or, while
        faults are on, now and then failing, which sends the content back to its author. While faults are on, a second
        check suite's run can also give a criterion that passed a failing result beside it, and the oldest result can
        expire with its artifact. A result carries no time of its own, so it moves nothing: a wait for evidence counts
        from the check or the Run before it."""
        if self.faults and self.results and self.judge.random() < 0.1:
            # GitHub: a_result_expires_with_its_artifact
            gone = self.results.pop(0)
            self.note("evidence %s on %s expired" % (gone["criterion"], gone["content_id"]))
            self.caused("platform")
            return True
        tested = [c for c in self.criteria if self.kinds[c] == "test"]
        human = [c for c in self.criteria if self.kinds[c] == t.HUMAN_KIND]
        if self.faults and self.judge.random() < (0.15 if human else 0.06):
            # Another App, or another workflow file of the reporter's own App, gives a passing result for a criterion;
            # or the reporter's check gives one for a criterion only a person passes, as if confirming it.
            # GitHub: any_app_gives_a_result_for_any_criterion
            roll = self.judge.random()
            criterion = human[0] if human and roll < 0.5 else self.criteria[int(roll * len(self.criteria))]
            if self.kinds[criterion] == t.HUMAN_KIND:
                check, who, by = dict(REPORTER), "the reporter's check", "lens"
            elif self.judge.random() < 0.5:
                check, who, by = dict(REPORTER, app_id=IMPOSTOR_APP, workflow=None), "another App", "platform"
            else:
                check, who, by = dict(REPORTER, workflow=IMPOSTOR_WORKFLOW), "another workflow", "platform"
            self.results.append({"criterion": criterion, "content_id": self.cid(), "result": "passing", "check": check})
            self.note("evidence %s: %s gave a result on %s" % (criterion, who, self.cid()))
            self.caused(by)
            return True
        given = {ev["criterion"] for ev in self.results if ev["content_id"] == self.cid()}
        passed = [ev["criterion"] for ev in self.results if ev["content_id"] == self.cid() and ev["result"] == "passing"
                  and ev["criterion"] in tested]
        if self.faults and passed and self.judge.random() < 0.1:
            # GitHub: a_criterion_can_have_a_result_from_each_check_suite
            self.results.append({"criterion": passed[0], "content_id": self.cid(), "result": "failing",
                                 "check": dict(REPORTER)})
            self.note("evidence %s: a second result, failing, on %s" % (passed[0], self.cid()))
            self.caused("lens")
            return True
        lacking = [c for c in tested if c not in given]
        if not lacking:
            return False
        criterion = lacking[int(self.judge.random() * len(lacking))]
        result = "failing" if self.faults and self.judge.random() < 0.15 else "passing"
        self.results.append({"criterion": criterion, "content_id": self.cid(), "result": result, "check": dict(REPORTER)})
        self.note("evidence %s: %s on %s" % (criterion, result, self.cid()))
        self.caused("lens")
        return True

    def foreign_results(self) -> bool:
        """Whether a result on this content came from anyone but its criterion's reporter, in the world's own words."""
        return any(ev["content_id"] == self.cid() and (self.kinds.get(ev["criterion"]) != "test"
                                                         or ev["check"] != REPORTER) for ev in self.results)

    def on_the_contract(self) -> bool:
        """A person acts on the contract: approves it at the head, with an approving review of the content, where nobody
        has or it changed since; or, while faults are on, now and then withdraws an approval. False if neither."""
        if self.criteria is None:
            return False
        if not self.agreed() and self.head is not None:
            self.confirm()
            return True
        if self.faults and self.approved is not None and self.judge.random() < 0.2:
            self.approved = None
            self.writer_acted()
            self.note("%s withdrew the contract's approval" % self.contract_person["name"])
            return True
        return False

    def confirm(self):
        """The person who approves the contract approves the content: on an agent's pull request the Maintainer, with a
        review; on the Maintainer's own, a colleague. It approves the contract at the head, and confirms every criterion
        of kind human on this content."""
        if self.contract_person == MAINTAINER:
            self.review("approved")
        else:
            self.reviews.append({"by": dict(COLLEAGUE), "state": "approved", "commit": "c%d" % self.content,
                                 "content_id": self.cid(), "submitted_at": self.now(), "dismissed_by": None,
                                 "dismissed_from": None})
            self.writer_acted()
            self.note("a colleague approved %s" % self.cid())
        self.approve_contract(self.contract_person)

    def awaits_a_person(self) -> bool:
        """Whether a criterion of kind human waits for a person's approval of this content, or the contract for a
        person's approval at the head, in the world's own words."""
        if self.criteria is None or self.pr_state != "open":
            return False
        return not self.agreed() or (t.HUMAN_KIND in self.kinds.values()
                                     and not self.confirmed(self.reviews, self.cid()))

    def platform(self):
        if self.criteria is not None and self.judge.random() < 0.2 and self.gives_evidence():
            return
        if self.faults and self.meddler.random() < 0.03 and self.an_app_meddles():
            self.caused(self.by_of(AUTHOR_APP))
        # Most often while the machine user's approval stands, which is when an edit holds the item.
        approved = any(rv["by"]["name"] == CONFIG["approver"] and rv["state"] == "approved" for rv in self.reviews)
        if self.edits is not None and self.faults and self.edits.random() < (0.4 if approved else 0.05):
            # GitHub: an_app_edits_a_description
            # GitHub: a_description_edit_moves_its_time
            # An edit moves no writer's time: the timeline the port reads it from has no event for it (P-58).
            who = SUMMARY_APP if self.edits.random() < 0.5 else MAINTAINER
            self.edited = self.now()
            self.note("%s edited the description" % who["name"])
            self.caused(self.by_of(who))
            return
        live = [rv for rv in self.reviews if rv["by"]["name"] == MAINTAINER["name"] and rv["state"] != "dismissed"]
        if self.faults and live and self.rng.random() < 0.1:
            # GitHub: an_app_can_dismiss_a_review
            dismissed = live[-1]
            dismissed.update(state="dismissed", dismissed_from=dismissed["state"], dismissed_by=dict(REVIEWER_APP))
            # A dismissed request still stands; a dismissed approval still answered it; a dismissed comment changes nothing.
            latest = self.verdict()
            self.asked = latest is not None and "changes_requested" in (latest["state"], latest["dismissed_from"])
            self.note("the reviewer's App dismissed the Maintainer's review (%s)" % dismissed["dismissed_from"])
            self.caused(self.by_of(REVIEWER_APP))
            return
        if self.queue and (not self.queue_merges or (self.faults and self.rng.random() < 0.2)):
            # GitHub: the_queue_can_eject
            self.queue = False
            self.note("ejected from the queue")
            self.caused("platform")
            return
        # GitHub: the_queue_merges
        # GitHub: the_merge_group_is_not_checked
        # GitHub: the_queue_merges_on_its_required_checks
        if self.queue and self.rng.random() < 0.6 and all(self.passed(k) for k in self.checks):
            # The queue merges on its required checks alone, with no pass read between, whoever enqueued it
            # (trials/P-2.no-pass.json, trials/P-2.queue-app.json); the head's checks stand in for the merge group's.
            objections = self.objections()
            self.read_at_merge = self.read == self.unstamped(self.facts())
            if self.read_at_merge:
                # A pass has read it as it is, and would have taken it out (L-19): the Factory's own guarantee.
                self.check(not objections, "a merge over %s" % ", ".join(objections))
            elif objections:
                # What came after the last pass's read is merged over: read, never asserted (issue 677).
                self.note("merged before a pass read %s" % ", ".join(objections))
            self.pr_state = "merged"
            self.note("merged")
            self.caused("platform")
            return
        if self.reruns is not None and self.faults and self.reruns.random() < 0.04 and self.another_run():
            return
        if self.uploads and self.faults and self.checks.get(SCANNING) == "success" and self.uploads.random() < 0.05:
            # GitHub: an_upload_turns_codeqls_success_neutral
            # On the same check run, at any time after it passed, whatever else is pending.
            self.checks[SCANNING] = "neutral"
            self.note("check %s: success, and an upload under its tool turned it neutral" % SCANNING)
            self.caused(self.by_of(IMPOSTOR))
            return
        pending = [k for k, v in self.checks.items() if v == "pending"]
        if pending:
            # GitHub: a_check_reports_on_its_own
            lens, roll = self.pick(pending), self.rng.random()
            if self.faults and WORKFLOWS[lens] is not None and roll < 0.02:
                # GitHub: a_job_creates_a_check_in_another_suite
                # Before a job gated by needs starts it has no check run, so a created success stands alone. Its details are
                # not its own job's, so the port reads it with no file (decision 0104).
                self.not_started.add(lens)
                self.create(lens)
                self.note("check %s: pending, and a job created a passing one under its name, alone" % lens)
                self.caused(self.by_of(IMPOSTOR))
                return
            self.not_started.discard(lens)
            self.checks[lens] = "success" if roll < 0.85 else "failure"
            self.completed[lens] = self.now()
            self.moves()
            if self.faults and roll >= 0.92:
                # GitHub: a_check_can_time_out_or_give_no_verdict
                # GitHub: a_check_concludes_timed_out_or_stale
                self.checks[lens] = self.pick(["timed_out", "neutral", "skipped", "cancelled", "stale"])
                self.note("check %s: %s" % (lens, self.checks[lens]))
            if lens in self.run_ids:
                self.suites[self.run_ids[lens]] = self.checks[lens]
            self.caused("human" if lens in self.rerun else "lens")
            self.rerun.discard(lens)
            if self.faults and roll < 0.87 and self.checks[lens] == "failure":
                if WORKFLOWS[lens] is not None and roll < 0.855:
                    # GitHub: a_job_creates_a_check_in_another_suite
                    self.create(lens)
                    self.note("check %s: failure, and a job created a passing one under its name, in its suite" % lens)
                elif WORKFLOWS[lens] is not None and roll < 0.86:
                    # GitHub: actions_runs_a_job_under_any_name
                    # A run of its own, whose suite passed.
                    self.impostors.append({"name": CHECKS[lens], "app_id": APPS[lens], "workflow": IMPOSTOR_WORKFLOW,
                                           "conclusion": "success", "completed_at": self.now(), "run_id": self.next_run})
                    self.suites[self.next_run] = "success"
                    self.next_run += 2
                    self.note("check %s: failure, and another workflow posted a passing one under its name" % lens)
                else:
                    # GitHub: any_app_posts_a_check_under_any_name
                    # Never one from the Lens's own App and file, which the Kernel could not tell from the Lens's. An
                    # upload under CodeQL's tool does not post one: it changes CodeQL's own check run, below.
                    self.impostors.append({"name": CHECKS[lens], "app_id": IMPOSTOR_APP, "workflow": None,
                                           "conclusion": "success", "completed_at": self.now(), "run_id": None,
                                           "suite_conclusion": "success"})
                    self.note("check %s: failure, and another App posted a passing one under its name" % lens)
                # Neither is a Run or an act of the Factory's, nor the Lens's own: the change is the platform's.
                self.caused(self.by_of(IMPOSTOR))

    def another_run(self) -> bool:
        """Another run of a Lens a workflow runs starts on this head: by a push back to it or a reopening, a new run
        with a suite of its own, or by a person's re-run of an earlier run of it here, which keeps that run's id and
        suite and stands in the rollup for its earlier attempt. The run that was the Lens's stays on the head beside it:
        cancelled, if still in progress, its suite `cancelled` and its `if: always()` judging check `failure`; otherwise
        as it concluded (trials/P-65.json). Neither id says which run is later."""
        # GitHub: a_cancelled_run_stays_beside_a_later_run
        lenses = sorted(k for k in self.run_ids if k not in self.not_started)
        if not lenses:
            return False
        # Most often after a run failed, when a person pushes the head back or runs an earlier run again.
        failed = [k for k in lenses if self.checks[k] == "failure"]
        if failed and self.reruns.random() < 0.7:
            lenses = failed
        lens = lenses[int(self.reruns.random() * len(lenses))]
        left = self.run_ids[lens]
        if self.checks[lens] == "pending":
            self.checks[lens], self.completed[lens] = "failure", self.now()
            self.suites[left] = "cancelled"
        earlier = [c for c in self.earlier if c["name"] == CHECKS[lens]]
        if earlier and self.reruns.random() < 0.5:
            again = earlier[-1]
            self.earlier.remove(again)
            self.run_ids[lens], how = again["run_id"], "a re-run of run %d" % again["run_id"]
        else:
            self.run_ids[lens], how = self.next_run, self.pick(["a push back to the head", "a reopening"])
            self.next_run += 2
        self.earlier.append({"name": CHECKS[lens], "app_id": APPS[lens], "workflow": WORKFLOWS[lens],
                             "conclusion": self.checks[lens], "completed_at": self.completed[lens], "run_id": left})
        self.suites[self.run_ids[lens]] = None
        self.checks[lens], self.completed[lens] = "pending", None
        # A person's re-run is that person's, whatever it says; a run another event started is the Lens's own (the ruling
        # on #38).
        if how.startswith("a re-run"):
            self.rerun.add(lens)
        else:
            self.rerun.discard(lens)
        self.note("check %s: run %d left %s (%s), and %s started run %d"
                  % (lens, left, self.suites[left], self.earlier[-1]["conclusion"], how, self.run_ids[lens]))
        self.caused("human")
        return True

    def create(self, lens: str):
        """A passing check a job created under `lens`'s name. It stands beside the Lens's own run in any suite
        (trials/P-35.json), and replaces only a check a job created earlier under that name, in the suite they share,
        the head's first (trials/P-42.rollup.json)."""
        # GitHub: a_rerun_replaces_only_its_own_run
        self.impostors = [c for c in self.impostors
                          if not (c["name"] == CHECKS[lens] and c["app_id"] == APPS[lens] and c["workflow"] is None)]
        # GitHub: a_check_names_its_run_and_suite
        # The job that creates it runs in the Lens's own run, so it names that run and its suite.
        self.impostors.append({"name": CHECKS[lens], "app_id": APPS[lens], "workflow": None,
                               "conclusion": "success", "completed_at": self.now(), "run_id": self.run_ids[lens]})

    def person(self):
        """The Maintainer acts, or a stranger comments, and the State the Kernel gives may change."""
        self.caused(self.acting())

    def acting(self) -> str:
        """Who acted: the Maintainer, or a stranger, who is no person with write access."""
        if self.criteria is not None and self.judge.random() < 0.3 and self.on_the_contract():
            return "human"
        # On their own pull request, which no Role mends, the Maintainer mends what waits for its author, as a writer.
        if self.cls == "maintainer" and self.rng.random() < 0.5 and self.waits_for_its_author(
                decide(self.facts(), self.records(), self.unpaused(), CONFIG, self.now())):
            self.note("the author mends it")
            self.push(MAINTAINER["name"], writer=True)
            return "human"
        # GitHub refuses a review by the pull request's author: on the Maintainer's own, they do as they always did.
        reviews = self.cls == "agent"
        if self.queue and self.faults and self.rng.random() < 0.5:
            self.while_queued(self.pick(["dismiss", "thread", "hold"]))
            return "human"
        roll = self.rng.random()
        if roll < 0.25:
            # The Maintainer ends what holds the item, whoever took a label off since; or places a Hold.
            if self.held():
                self.release()
            else:
                self.label(t.LABEL_HOLD, MAINTAINER)
            self.writer_acted()
            self.note("maintainer toggled hold -> %s" % self.held())
        elif roll < 0.45:
            self.push("don-petry", writer=True, keep=self.keeps.random() < 0.25)
        elif roll < (0.55 if reviews else 0.60):
            self.open_thread()
        elif reviews and roll < 0.65:
            self.review(self.pick(["changes_requested", "commented", "approved"]))
        else:
            mine = [th for th in self.threads if self.open_for(th)]
            for th in mine:
                th.update(resolved=True, resolved_by=dict(MAINTAINER))
            if mine:     # resolving nothing is no action, and renews nothing (I-28)
                self.writer_acted()
                self.note("maintainer resolved %d threads" % len(mine))
            else:        # and in that time a stranger, who renews nothing either, comments
                self.stranger_comments()
                return self.by_of(STRANGER)
        return "human"

    def open_thread(self):
        self.threads.append({"id": "T%d" % len(self.threads), "resolved": False,
                             "opened_by": {"kind": "human", "name": "don-petry", "can_write": True},
                             "category": "human", "severity": None, "resolved_by": None, "opened_at": self.now(),
                             "ruling": None})
        self.writer_acted()
        self.note("maintainer opened a thread")

    def while_queued(self, fault: str):
        """The Maintainer acts after the item entered the merge queue, which read its reviews on the way in only."""
        if fault == "thread":
            self.open_thread()
        elif fault == "hold":
            if t.LABEL_HOLD not in self.labels:
                self.label(t.LABEL_HOLD, MAINTAINER)
            self.hold = True
            self.writer_acted()
            self.note("maintainer added a hold while queued")
        else:
            approvals = [rv for rv in self.reviews if rv["by"]["name"] == CONFIG["approver"] and rv["state"] == "approved"]
            if approvals:
                # GitHub: a_writer_can_dismiss_an_approval
                approvals[-1].update(state="dismissed", dismissed_from="approved", dismissed_by=dict(MAINTAINER))
                self.writer_acted()
                self.note("maintainer dismissed the approval while queued")

    def review(self, state: str):
        """The Maintainer reviews. A request for changes stands until they approve; a comment changes nothing."""
        self.reviews.append({"by": dict(MAINTAINER), "state": state, "commit": "c%d" % self.content,
                             "content_id": self.cid(), "submitted_at": self.now(), "dismissed_by": None,
                             "dismissed_from": None})
        if state != "commented":
            self.asked = state == "changes_requested"
        if state == "approved":
            # One approving review of the content by a person approves the contract at that commit too.
            self.approve_contract(MAINTAINER)
        self.writer_acted()
        self.note("maintainer reviewed: %s" % state)

    def edited_since_approval(self) -> bool:
        """Whether the description was edited at or after the machine user's first approval since the Maintainer last
        looked, or, where none has come since but one came before, the look itself, in the world's own words. A look is
        any person's approval, the Maintainer's or a colleague's; one a person dismissed since is taken back. Each
        approval is dated by when it read the description (`read_at`). As the Kernel reads it (`kernel/derive.py`'s
        `description_anchor`), a look after the edit clears it."""
        looks = [rv["submitted_at"] for rv in self.reviews if self.is_person(rv["by"])
                 and "approved" in (rv["state"], rv["dismissed_from"])
                 and not (rv["dismissed_by"] is not None and self.is_person(rv["dismissed_by"]))]
        machine = [rv for rv in self.reviews if rv["by"]["name"] == CONFIG["approver"]
                   and "approved" in (rv["state"], rv["dismissed_from"])]
        if any(look > self.edited for look in looks):
            return False
        # A look in the edit's second saw nothing of it: only a look before the edit moves the anchor.
        before = [look for look in looks if look < self.edited]
        look = max(before) if before else None
        since = [rv for rv in machine if look is None or rv["submitted_at"] >= look]
        anchor = min(self.read_at(rv) for rv in since) if since else (look if machine else None)
        return anchor is not None and self.edited >= anchor

    def read_at(self, review: dict) -> str:
        """When a machine approval last read the description, in the world's own words: the start of the latest approving
        act's Run on its content that started no later than it; else its own time, where a run of the item started no
        later, as a person approving in the browser reads as they approve; else "", before every time (issue 608). A
        run started when it was made and began when it left its lane: the act is dated by the one, as its Run is made
        before it reads, and a run of the item is as old as the approval by the other (decision 0204). The
        world's act starts in its approval's own second, so it reads its approval's own time. The Kernel's reading has
        branches the world needs none of, as it makes no such record: a dispatch, a re-run, another item, a start that is
        no time, a beginning that is no time. A run said to have begun before it was made is not as old as the approval,
        as the Kernel reads it."""
        at = review["submitted_at"]
        acts = [r["started_at"] for r in self.runs if r["intent"] == t.ISSUE_APPROVAL
                and r["content_id"] == review["content_id"] and r["started_at"] <= at]
        if acts:
            return max(acts)
        return at if any(r.get("began_at") is not None and r["started_at"] <= r["began_at"] <= at for r in self.runs) else ""

    def verdict(self):
        """The Maintainer's latest verdict, dismissed or not, or None. A comment is none, dismissed or not.

        A dismissed approval still answered what came before it; a dismissed request still stands.
        """
        mine = [rv for rv in self.reviews if rv["by"]["name"] == MAINTAINER["name"] and rv["state"] != "commented"
                and rv["dismissed_from"] != "commented"]
        return mine[-1] if mine else None

    # ---- one step, and the invariants that hold at every step
    def step(self):
        self.minute += 1
        if self.pr_state != "open":
            return
        roll = self.rng.random()
        if roll < 0.40:
            # A pass comes when a pass chains to the next, or a tick or the relay's nudge arrives. A tick can be lost;
            # the chain and the nudge are why passes keep coming as the clock steps, on two steps in five here.
            # GitHub: a_tick_can_be_lost
            # GitHub: a_pass_starts_its_successor
            # GitHub: a_public_event_starts_a_pass
            if not (self.faults and self.rng.random() < 0.3) or self.lasting():
                self.poll()
            else:
                self.gap = True
        elif roll < 0.60:
            self.start_next()
        elif roll < 0.78:
            self.finish_run()
        elif roll < 0.95 or not self.people:
            self.platform()
        else:
            self.person()
        self.invariants()

    def invariants(self):
        # GitHub: a_run_waits_its_turn
        self.check(len([r for r in self.runs if r["status"] in ("in_progress", "queued")]) <= 2,
                   "the lane holds more than one Run waiting behind the one that holds it")
        self.check(len([r for r in self.runs if r["status"] == "in_progress"]) <= 1, "I-2 one writer per item")
        self.check(self.opened_for is not None or all(r["intent"] != "fix-findings" for r in self.runs),
                   "a fix Run on a pull request whose facts name no issue")
        for rv in self.reviews:
            self.check(rv["by"]["name"] not in (self.author,), "I-26 the approver is the author")
        # A push takes the item out of the queue, and run records only grow: the reviews a merge carries are held always.
        if self.pr_state == "merged":
            self.check(not self.on_the_list(self.changed) or self.reviewed(self.runs, self.cid()),
                       "I-45 a change to the list merged with no review of the merged content")
            self.check(not self.needs_review() or self.reviewed(self.runs, self.cid()),
                       "I-37 merged with no successful review of the merged content by every required model Lens")
        # An approval or a contract can be withdrawn while queued, and the queue merges over it unless a pass reads it
        # first: they are the Factory's to hold at the merge only where a pass read the item as it was merged (issue 677).
        if self.pr_state == "merged" and self.read_at_merge:
            ok = any(rv["by"]["name"] == CONFIG["approver"] and rv["state"] == "approved"
                     and rv["content_id"] == self.cid() for rv in self.reviews)
            self.check(ok, "NFR-4 merged without an approval of the merged content")
            self.check(self.accepted(self.acceptance(), self.reviews, self.cid()),
                       "I-29, I-31 merged without a contract a person approved, unchanged, or with a criterion lacking "
                       "passing evidence from its reporter on the merged content")
        # A Lens's thread comes only from its review that succeeded: one that left a criterion uncovered applied nothing.
        for th in self.threads:
            if th["opened_by"]["kind"] == "lens":
                self.check(any(r["role"] == th["opened_by"]["name"] and r["intent"] == "review-change"
                               and r["conclusion"] == "success" and r["started_at"] <= th["opened_at"] for r in self.runs),
                           "I-5 a Lens's thread with no review of its that succeeded")
        since = [r for r in self.runs if (self.last_writer is None or r["started_at"] > self.last_writer)
                 and r["outcome"] != "superseded"]
        # A landed approval or resolution is an act, counted below; every other Run, a failed approval among them, is spent.
        landed = [r for r in since if r["intent"] in (t.ISSUE_APPROVAL, t.RESOLVE_THREAD) and r["conclusion"] == "success"]
        resolved = [r for r in landed if r["intent"] == t.RESOLVE_THREAD]
        # A Role's Run that spent no model, failing before its Engine step or never started, is counted apart (757).
        outside = [r for r in since if r["intent"] not in (t.ISSUE_APPROVAL, t.RESOLVE_THREAD, t.ENQUEUE_MERGE,
                                                           t.DEQUEUE_MERGE)
                   and ((r["outcome"] == "environment" and r.get("engine_started") is False)
                        or (r.get("never_ran") and r["outcome"] is None))]
        spent = [r for r in since if r not in landed and r not in outside]
        self.check(len(spent) <= CONFIG["limits"]["max_runs_per_item"] + 1, "run ceiling per item")
        self.check(len(outside) <= CONFIG["limits"]["max_environment_runs_per_item"] + 1,
                   "Runs that spent no model per item")
        # I-8: every automated action is inside a Run, bounded above, or is an act, bounded here.
        # Only a dequeue, an act that stops work, takes the count past the ceiling, and by one: once it is there, an
        # enqueue is refused, so nothing can enter the queue to be taken out again.
        ceiling = CONFIG["limits"]["max_acts_per_item"]
        acts = self.acts + len(resolved)
        self.check(acts <= ceiling or (acts == ceiling + 1 and self.last_act == "dequeue"),
                   "I-8 acts since a writer exceed the ceiling")
        unlanded = [r for r in spent if r["intent"] == t.ISSUE_APPROVAL]
        self.check(len([r for r in unlanded if r["outcome"] == "item" or (r["outcome"] is None and r["conclusion"]
                                                                            in ("failure", "timed_out"))])
                   <= CONFIG["limits"]["max_attempts"],
                   "I-8 an approval that does not land is issued again")
        self.check(len(unlanded) <= CONFIG["limits"]["max_runs_per_item"],
                   "I-8 an approval that fails for a cause outside the item is issued for ever")
        uncovered = [r for r in spent if r["intent"] == "review-change" and r["conclusion"] == "failure"
                     and r["outcome"] == "item"]
        self.check(len(uncovered) <= CONFIG["limits"]["max_attempts"],
                   "I-8 a review that leaves a criterion uncovered is admitted past its attempts")

    def settle(self, steps: int = 400, mend: bool = False):
        """Stop the faults and the people, and let the Factory finish."""
        self.faults = self.people = False
        # The Maintainer acts after the last step: a request and an approval in the same second leave the request
        # standing, and so does a label placed and removed in the same second.
        # Each act is the Maintainer's, and each change of State it makes is checked on its own.
        self.minute += 1
        self.release()
        self.caused("human")
        for th in self.threads:
            if self.open_for(th):
                th.update(resolved=True, resolved_by=dict(MAINTAINER))
        self.caused("human")
        # The Maintainer approves what they asked to be changed, and, on another's pull request, a description edited
        # since the first approval, having read it: on their own, GitHub refuses their approval, and it stays held.
        if self.asked or (self.cls != "maintainer" and self.edited_since_approval()):
            self.review("approved")
            self.caused("human")
        # The Maintainer puts back a contract a push deleted, and the person who approves the contract approves it at
        # the head, where nobody has or it changed since.
        if self.criteria is not None and self.head is None:
            self.push(MAINTAINER["name"], writer=True)
            self.revision += 1
            self.head = self.digest()
            self.note("the push restored the contract -> %s" % self.head)
            self.caused("human")
        if not self.agreed():
            self.confirm()
            self.caused("human")
        # The person runs again every check that did not pass, and the re-run replaces the run it repeats. What each
        # re-run then says is that person's: a Lens reports once for each run (the ruling on #38).
        # GitHub: a_rerun_replaces_only_its_own_run
        self.rerun = {k for k, v in self.checks.items() if v != "success"}
        self.checks = {k: ("pending" if v != "success" else v) for k, v in self.checks.items()}
        # GitHub: a_check_names_its_run_and_suite
        # A re-run keeps its run's id and its suite, which concludes again (trials/P-65.json).
        for k in self.rerun & set(self.run_ids):
            self.suites[self.run_ids[k]] = None
        self.completed = {k: (self.completed[k] if v == "success" else None) for k, v in self.checks.items()}
        self.writer_acted()
        self.caused("human")
        left = [c for c in self.earlier if c["conclusion"] != "success" and self.suites[c["run_id"]] not in STOPPED]
        if self.impostors or self.foreign_results() or left:
            # Another App's check, a result from anyone but its reporter, or an earlier run's check that did not pass and
            # did not stop, beside the run that followed it, cannot be run again or deleted: only a push leaves it behind.
            self.push(MAINTAINER["name"], writer=True)
            self.caused("human")
        for _ in range(steps):
            self.step()
        # The person who approves the contract approves it again at the head, and the content the Factory settled on,
        # which confirms each criterion of kind human, until neither waits for them; a deleted contract stays held.
        # Five rounds: each fix push needs a fresh confirmation, and a resolution held at the Run ceiling, as an approval
        # is, can take one more lap than three allowed (issue 381).
        for _ in range(5):
            if not self.awaits_a_person():
                break
            self.minute += 1
            self.confirm()
            self.caused("human")
            for _ in range(steps):
                self.step()
        last = decide(self.facts(), self.records(), self.context(), CONFIG, self.now())
        # Where the check asks it, a person mends what waits for its author, while it waits, up to MEND_BOUND times: a
        # person's act, never the author Role's, and outside the bounded tests, whose worlds no person moves (issue 861).
        for _ in range(MEND_BOUND if mend else 0):
            if not self.waits_for_its_author(last):
                break
            self.mend()
            for _ in range(steps):
                self.step()
            # The mend is a push, so the person who approves the contract approves it again at the head, as after each
            # fix push above: or the world would end held on the mend's own push, whatever the mend was for.
            for _ in range(5):
                if not self.awaits_a_person():
                    break
                self.minute += 1
                self.confirm()
                self.caused("human")
                for _ in range(steps):
                    self.step()
            last = decide(self.facts(), self.records(), self.context(), CONFIG, self.now())
        return last

    def mend(self):
        """A person with write access mends the pull request: a push for what failed, as a writer, and the Lens's threads
        answered and resolved by that person's hand, which the gate takes as closed (kernel/gate.py): each the gate does
        not take as closed, whoever resolved it, and one the queue App resolved on no accepted ruling, since its
        resolution of a thread a review dropped closes it only on the content that review read (decision 0212), and the
        mend's push replaced it."""
        self.mended_at, self.mends = self.now(), self.mends + 1
        self.note("a person mends it")
        self.push(MAINTAINER["name"], writer=True)
        self.caused("human")
        mine = [th for th in self.threads if th["opened_by"]["kind"] == "lens"
                and (not closed(th) or th["resolved_by"]["kind"] == "queue" and th["ruling"] != "accepted")]
        for th in mine:
            th.update(resolved=True, resolved_by=dict(MAINTAINER))
        if mine:
            self.caused("human")

    def waits_on_what_came_after_the_mend(self, decision: dict) -> bool:
        """Whether an item that waits for its author waits only on what failed after the last mend: a check that concluded
        failing since, or a Lens's thread opened since. Anything older, or of the mend's own minute, is what the mend was for,
        and so is any other reason to wait."""
        if self.mended_at is None or not self.waits_for_its_author(decision):
            return False
        # A wait that names nothing is excused by nothing.
        if not decision["evidence"]:
            return False
        if decision["reason"] == "check_failed":
            return all(self.completed.get(name) is not None and self.completed[name] > self.mended_at
                       for name in decision["evidence"])
        if decision["reason"] == "findings_open":
            opened = {th["id"]: th["opened_at"] for th in self.threads}
            return all(opened.get(tid) is not None and opened[tid] > self.mended_at for tid in decision["evidence"])
        return False
