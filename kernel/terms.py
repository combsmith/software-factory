"""Enumerated codes used in facts and decisions. A code is never a sentence."""
from __future__ import annotations

# Lifecycle states of a pull request (lifecycle/pull_request.json declares them).
DRAFT = "draft"
VERIFYING = "verifying"
ADDRESSING = "addressing"
ADJUDICATING = "adjudicating"
CONVERGED = "converged"
QUEUED = "queued"
HELD = "held"
MERGED = "merged"
CLOSED = "closed"
NOT_SERVED = "not_served"

# The States that admit nothing: no Run, and no act, not even a dequeue. The Factory leaves the item alone. Merged
# and closed end the Lifecycle; not served does not, as GitHub serves the item again when it retargets it. The
# Lifecycle's `terminal` names the ends.
ADMITS_NOTHING = frozenset({MERGED, CLOSED, NOT_SERVED})

# Decision outcomes.
NOTHING = "nothing"
DEFER = "defer"
HOLD = "hold"
ACT = "act"      # a change the Harness makes with no model Run
ADMIT = "admit"  # start one Run

# The Intent of the Run with no Engine that issues an approval: only its `apply` holds the machine user's token.
ISSUE_APPROVAL = "issue-approval"
# The Intent of the queue App's job that resolves a Lens's thread as the Kernel's act (decision 0086, issue 381).
RESOLVE_THREAD = "resolve-thread"
# The Intents of the queue App's jobs that enqueue and dequeue an item (issue 381).
ENQUEUE_MERGE, DEQUEUE_MERGE = "enqueue-merge", "dequeue-merge"
# The Intent of the author Role's implementing Run on an issue's draft, whose rounds the brakes bound (issue 874).
IMPLEMENT = "implement"
# The Intent of the author Role's App's job that marks the issue's draft ready, braked as an approval is (decision 2646).
MARK_READY = "mark-ready"

# Attention classes, in the order the control room lists them.
NEEDS_YOU = "needs_you"
FAILED = "failed"
REVIEW = "review"
READY = "ready"
WORKING = "working"
STALE = "stale"
NONE = "none"
# The classes a wait past its State's limit turns stale. A person is already called to `needs_you`, and a Run holds
# a `working` item, so neither ever is.
MAY_GO_STALE = frozenset({REVIEW, READY})
# Deferrals that hold the whole scope, each one cause that health reports once (§4.6), so an item they defer is never
# stale: a Pause, read or not, the model provider's deferral (`capacity`), capacity unread, the org's limit on Runs, and
# a Run listed before its run-name, which may be on any item (decision 0036).
SCOPE_DEFERRALS = frozenset({"paused", "pause_unreadable", "capacity", "capacity_unreadable", "concurrency",
                             "run_unidentified", "runs_unnamed"})

# A Finding's categories, as the authority table names them, and its severities: schemas/facts.schema.json names
# them too, and a thread from a required Lens with any other, or none, cannot be read.
CATEGORIES = ("functional", "security", "architecture", "delivery", "reliability", "requirements", "mechanical",
              "uncategorised", "human")
SEVERITIES = ("blocking", "major", "minor", "info")
# The reasons an open gate gives, whoever's turn it is. On a queued item each is the one reason `gate_open`.
GATE_REASONS = ("human_finding", "findings_open", "awaiting_human", "adjudication_needs_person",
                "security_thread_needs_person")
# The waits that end on their own, and that a queued item is read past: they never take it out of the merge queue.
QUEUE_WAITS = ("mergeable_unreadable", "awaiting_checks", "awaiting_review", "resolve_due")
# Every reason a Decision can carry, in two sets that no rule reads (decision 0248). The first holds a pull request's,
# decision/1's: a reason an issue's Decision gives too, from the brakes or a reading both share, is here. The second
# holds the reasons only an issue's Decision gives, issue-decision/1's. Each reason the Kernel writes or compares is in
# one, and each member is given by a Decision of its kind (tests/test_reasons.py). A new reason goes in one of them.
REASONS = frozenset({
    "acceptance_bounded", "acceptance_evidence_missing", "acceptance_failed", "acceptance_reporters_unreadable",
    "acceptance_needs_person", "acceptance_no_reporter",
    "acceptance_unreadable", "act_ceiling", "acts_unreadable", "adjudication_needs_person", "approval_due",
    "approval_lost", "approved", "approver_is_author_or_last_pusher",
    "attempts_exhausted", "awaiting_checks", "awaiting_human", "awaiting_review", "base_not_protected", "capacity",
    "capacity_unreadable", "check_failed", "check_unreadable", "closed", "closes_another_issue", "concurrency",
    "conflict", "contract_changed", "contract_not_approved", "description_edited_after_approval",
    "description_unreadable", "draft", "empty_diff",
    "environment_ceiling", "facts_incomplete", "facts_incomplete_lasting", "findings_open", "gate_open", "github_capacity",
    "github_capacity_unreadable", "hands_off", "human_finding",
    "human_hold", "in_merge_queue", "issue_stands_unreadable", "issue_stopped", "label_unreadable",
    "last_pusher_unreadable", "max_rounds", "mergeable_unreadable", "merged", "model_lens_input_needs_person",
    "outside_not_admitted", "path_needs_person", "paths_unreadable", "pause_unreadable", "paused",
    "protected_paths_unreadable", "resolve_due", "review_unreadable", "run_ceiling",
    "run_needs_person", "security_thread_needs_person",
    "timeline_bounded",
    "run_unidentified", "run_unreadable", "runs_unnamed", "thread_unreadable", "too_large",
})
ISSUE_REASONS = frozenset({
    "acceptance_due", "acceptance_lapsed", "author_unreadable", "base_unreadable", "branch_not_pushed",
    "branch_unreadable",
    "closed_by_outsider_merge", "comments_unreadable", "content_unreadable", "draft_checks_unreadable",
    "draft_contract_unreadable",
    "intent_undeclared", "intents_share_a_role", "intents_share_an_app", "intents_unreadable", "issues_unreadable",
    "judged", "label_not_counted", "left_out", "life_unreadable", "limits_unreadable", "linked_draft", "linked_ready",
    "linked_twice", "linked_unreadable", "merge_closing", "merged_while_declined", "merged_while_hands_off",
    "merged_while_held", "no_statement", "not_accepted", "opening_run", "ready", "ready_due", "ready_removed",
    "reopened_by_other", "returned_to_draft",
    "spans_broken",
    "state_unreadable", "triage", "triage_removed", "triage_stands", "type_unreadable",
    "unmerged_closes", "writer_unreadable",
})

# The kinds of actor, and the states of a review: schemas/facts.schema.json names them too. The port tells them apart
# from GitHub's account type and the configuration, never from a name's spelling: a person (`human`), the App of a
# Lens (`lens`), any other App (`app`), and the machine user, the approver the configuration names (`machine_user`).
ACTOR_KINDS = ("human", "lens", "queue", "app", "machine_user")
# What the Lens that opened a thread last decided of its Finding, joined from its own record (issue 389).
RULINGS = ("accepted", "rejected")
MACHINE_USER = "machine_user"
APP = "app"
# How GitHub ends the login of an App's bot account. No User's login can: it only ever refuses a person.
BOT_SUFFIX = "[bot]"
REVIEW_STATES = ("approved", "changes_requested", "commented", "dismissed")
# What a dismissed review was before, as the timeline records it.
DISMISSED_FROM = ("approved", "changes_requested", "commented")
# What one result for a criterion of an acceptance contract says: schemas/facts.schema.json names them too. Any other
# word, or none, cannot be read.
EVIDENCE_RESULTS = ("passing", "failing")
# The kinds of a criterion's check, as schemas/acceptance.schema.json names them, and the one only a person passes, by
# an approving review of the content: no check reports it. Any other word, or none, cannot be read.
CRITERION_KINDS = ("test", "scenario", "mutation", "static", "role", "human")
HUMAN_KIND = "human"
# The forms of a criterion's id and of a content id, as schemas/facts.schema.json gives them: a prefix, then digits.
CRITERION_PREFIX = "AC-"
CONTENT_PREFIX = "sha256:"
HEX_DIGITS = "0123456789abcdef"
# The one form of an acceptance contract's digest: the prefix, then a whole SHA-256 in lower-case hexadecimal, one
# character for each digit. Shorter or longer, it is no digest (schemas/facts.schema.json).
DIGEST_SHAPE = "sha256:ffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff"
# The one form in which a Decision's evidence shows a workflow file's path, the form a Lens's workflow takes in
# schemas/config.schema.json: this directory, a name of these characters alone, and one of these endings.
WORKFLOW_DIR = ".github/workflows/"
WORKFLOW_ENDINGS = (".yml", ".yaml")
FILE_NAME_CHARS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789._-"
# Classes of pull request whose author is an App: an agent's, or a dependency update's.
BOT_CLASSES = ("agent", "dependency")

# The one text format of a time, YYYY-MM-DDTHH:MM:SSZ, with 9 for any digit. Times compare as text.
TIME_SHAPE = "9999-99-99T99:99:99Z"
DIGITS = "0123456789"
# The alert of the whole scope for a Run unnamed past max_unnamed_run_seconds (issue 270).
RUN_UNNAMED = "run_unnamed"
# What a run record's status is read as, and the one a Run that has ended has (issue 270).
RUN_STATUSES = ("queued", "in_progress", "completed")
RUN_COMPLETED = "completed"
# The calendar, which nobody chooses: the only numbers but 0 and 1 the Kernel writes. tools/check_purity.py pins each.
SECONDS_PER_MINUTE = 60
MINUTES_PER_HOUR = 60
HOURS_PER_DAY = 24
DAYS_PER_YEAR = 365
# A year divisible by the first is a leap year, unless by the second, unless by the third.
LEAP_YEARS = (4, 100, 400)
# The days of a year that is not a leap year before each month begins, and the month a leap day ends.
DAYS_BEFORE_MONTH = (0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334)
FEBRUARY = 2

# What the facts say was read in full: the flags `complete` requires in schemas/facts.schema.json.
READ_IN_FULL = ("acceptance", "changed_paths", "checks", "diff", "reviews", "runs", "threads", "timeline")

# A path the pull request changes, and a protected path or Lens's input in config/hooks.json, are names joined by this.
# In a pattern, the wildcard stands for any part of one name, two as a whole name for any run of names, none included,
# and a final separator for everything below it. A name that is one of these cannot be read: it would make a path
# empty, start or end it with the separator, or climb.
SEPARATOR = "/"
# The conclusions of a check suite whose run was stopped before it judged: cancelled by a person or a group, or at a
# job's own timeout, which GitHub concludes cancelled too (trials/P-42.json, trials/P-65.json, issue 681).
STOPPED_SUITES = ("cancelled", "timed_out")
# Every conclusion GitHub gives a check suite; any other word is no reading of one (issue 681).
SUITE_CONCLUSIONS = ("success", "failure", "neutral", "cancelled", "timed_out", "action_required", "stale", "skipped",
                     "startup_failure")
WILDCARD = "*"
ANY_NAMES = "**"
NOT_A_NAME = ("", ".", "..")

# What a reviewing Result says of each criterion of its rubric that applies (schemas/coverage.schema.json): met, a
# Finding that cites it, or not applicable with a reason that is a code. A criterion's id is capital letters, a hyphen
# and digits, as schemas/rubric.schema.json gives it, and a code is lower-case letters and underscores.
VERDICTS = ("met", "finding", "not_applicable")
FINDING = "finding"
NOT_APPLICABLE = "not_applicable"
CAPITALS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
HYPHEN = "-"
CODE_CHARS = "abcdefghijklmnopqrstuvwxyz_"

# Labels: the human's input vocabulary.
LABEL_HOLD = "factory:hold"
# How the issue a pull request was opened for stands (decision 0232).
ISSUE_OPEN = "open"
ISSUE_STANDS = ("open", "held", "closed")
LABEL_HANDS_OFF = "factory:hands-off"
LABEL_ADMIT = "factory:admit"
# The labels the Kernel reads on a pull request, and what the timeline records was done to one.
CONTROL_LABELS = ("factory:hold", "factory:hands-off", "factory:admit")
LABEL_ACTIONS = ("labeled", "unlabeled")
# The label a person adds to an issue to ask for an acceptance contract (decision 0047): the facts port reads it from the
# issue a pull request closes, as the Kernel reads a control label. No Lifecycle runs an Intent that asks yet.
LABEL_CONTRACT = "factory:contract"
# The branch a pull request the Factory opens is pushed to: the issue it serves and the count of pull requests the
# Factory has opened for that issue, each a whole number from 1 with no leading zero, and nothing after (issue 295). It
# binds the pull request to that issue, never its body. Not under `factory/`, the tags' namespace: a branch never shares
# a short name with a tag.
WORK_BRANCH = r"factory-work/issue-([1-9][0-9]*)-([1-9][0-9]*)"
# Its name up to the issue, for the Kernel, which reads no pattern: the issue and the count follow, joined by a dash.
WORK_PREFIX = "factory-work/issue-"

# The conclusions of a Run that ran and did not report: with no outcome, it is the item's, an attempt (issue 286).
RAN_AND_DIED = ("failure", "timed_out")
# The fault of a Run that ended on a code only a person can mend, such as a file the port will never be given: the same
# commit ends the same way again (issue 838). The code itself stays in the Run's outcome; the Kernel reads no code.
ENDED_PERSON = "person"
