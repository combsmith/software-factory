"""Builders for facts, run records and context, so each test states only what differs."""
from __future__ import annotations

import ast
import contextlib
import copy
import json
import os
import pathlib
import sys
import time
import unittest
from unittest import mock

from controller import configuration
from tools import walk
from tools.hooks import protected

ROOT = pathlib.Path(__file__).resolve().parent.parent
# The configuration the Kernel is given: the defaults, the Lifecycle whose staleness limits it reads, and the protected
# paths and Lenses' inputs, from the one list the session hooks read too.
CONFIG = dict(json.loads((ROOT / "config" / "defaults.json").read_text()),
              lifecycle=json.loads((ROOT / "lifecycle" / "pull_request.json").read_text()),
              protected_paths=protected.protected_paths())
# The author Role the authority table names, so that the Kernel's fix path is held with a Role in place: the
# configuration names none until that Role has its manifest under roles/ (issue 675).
CONFIG["author_role"] = json.loads((ROOT / "config" / "authority.json").read_text())["author_role"]
CONFIG["model_lens_inputs"] = protected.model_lens_inputs(CONFIG["required_lenses"]["model"])
# Which of them only a person decides and no model Lens reads, by which the wait is named, as the Controller gives them.
CONFIG["person_only_paths"] = configuration.person_only(protected.load(), CONFIG["required_lenses"]["model"])
# The Roles that push, as the Controller gives them from roles/: none until a Role is granted the push.
CONFIG["pushers"] = configuration.pushers(ROOT)
ITEM = {"repo": "combsmith/software-factory", "type": "pull_request", "number": 42}
NOW = "2026-10-11T13:00:00Z"
# Every required check passing, each under its check run's name as GitHub gives it, from its Lens's own App.
# A check GitHub Actions runs carries the workflow file that ran it; one no workflow ran carries null.
GREEN = [{"name": lens["check"], "app_id": lens["app_id"], "workflow": lens["workflow"], "conclusion": "success",
          "completed_at": "2026-10-11T12:05:00Z"} for lens in CONFIG["required_lenses"]["deterministic"]]
# The Lens each required check reports for, by the check run's name: the name a Decision gives as evidence.
LENS_OF = {lens["check"]: lens["lens"] for lens in CONFIG["required_lenses"]["deterministic"]}
# An App no required Lens is read from: any App with checks: write, the Controller's among them, can post a check.
OTHER_APP = 1000001
# A workflow file no required Lens is read from: GitHub Actions runs every job in the repo, under any name, one a pull
# request adds on its own branch among them.
OTHER_WORKFLOW = ".github/workflows/impostor.yml"
# What a pull request changes by default: neither a protected path nor any Lens's input.
PATHS = ("docs/notes.md", "docs/glossary.md")
# The Maintainer: a person, which is an actor of kind human with write access, and nobody else is.
MAINTAINER = {"kind": "human", "name": "don-petry", "can_write": True}


class Spent:
    """What a block of a test spent: `cpu`, the CPU time of this process and of every child it waited for, and `wall`,
    the time by the clock (issue 253). A busy machine stretches `wall`, and raises `cpu` less (issue 484)."""

    def __enter__(self):
        self._times, self._started = os.times(), time.monotonic()
        return self

    def __exit__(self, *exc):
        now, then = os.times(), self._times
        self.cpu = sum(getattr(now, f) - getattr(then, f) for f in ("user", "system", "children_user", "children_system"))
        self.wall = time.monotonic() - self._started
        return False


def cores() -> int:
    """The CPUs this process may run on: its affinity where the system says, as a container's or a quota's runner
    does, else the machine's count; at least one (Codex on PR 257)."""
    try:
        return max(1, len(os.sched_getaffinity(0)))
    except (AttributeError, OSError):
        return max(1, os.cpu_count() or 1)


def slack() -> float:
    """How many times its CPU budget a block may take by the clock on this machine now: twice, and more by as much as
    the load is above the cores, so a loaded machine is not read as a slow hook (issue 253)."""
    try:
        load = os.getloadavg()[0]
    except (AttributeError, OSError):
        load = 0.0
    return 2.0 * max(1.0, load / cores())


def over(spent: Spent, budget: float) -> str:
    """Why `spent` did not keep to `budget`, or "": its CPU time must be under the budget, so a hook that takes the time
    itself fails on any machine, and its time by the clock under the budget times `slack()`, so a hook that waits fails
    too."""
    if spent.cpu >= budget:
        return "spent %.2f s of CPU, past its budget of %s s" % (spent.cpu, budget)
    if spent.wall >= budget * slack():
        return "took %.2f s by the clock, past %s s times the slack %.1f" % (spent.wall, budget, slack())
    return ""


def faster_than_linear(quarter: Spent, half: Spent, whole: Spent) -> str:
    """Why a reading grew faster than linearly over its `sizes`, or "": what the whole costs past the quarter may be four
    times what the half costs past it, and a tenth of a second over for the noise of a measure. Past the quarter, linear
    growth gives three times and quadratic five, and what does not grow, such as the git the hook runs, falls away. The
    line was at four and a half while the hook read escaped backticks in double quotes as n to the 1.6 ("Identity hook:
    escaped backticks in double quotes are read in more than linear time", issue 260); a quarter, not size 0, because a reading of nothing may take another path, as an arithmetic the hook refuses
    does not at size 0. Load can change between the three, and `measured` takes them again when one reads as growth (issue 484)."""
    if half.cpu < quarter.cpu:    # the measures disagree, as a warm-up the quarter paid makes them: no growth is told
        return ""
    grew, grew_half = whole.cpu - quarter.cpu, half.cpu - quarter.cpu
    if grew >= 4 * grew_half + 0.1:
        return "cost %.2f s of CPU at its size, against %.2f s at half and %.2f s at a quarter" % (whole.cpu, half.cpu,
                                                                                                 quarter.cpu)
    return ""


MEASURES = 3


def sizes(size: int) -> tuple:
    """The sizes a reading is run at to tell how it grows: a quarter, half and whole."""
    return size // 4, size // 2, size


def within(test, spent: Spent, budget: float, what: str = "") -> None:
    """Fail `test` unless `spent` kept to `budget`, as `over` reads it."""
    test.assertEqual(over(spent, budget), "", what)


def grows_linearly(test, quarter: Spent, half: Spent, whole: Spent, what: str = "") -> None:
    """Fail `test` unless the reading grew linearly, as `faster_than_linear` reads it."""
    test.assertEqual(faster_than_linear(quarter, half, whole), "", what)


def _least(a: Spent, b: Spent) -> Spent:
    """`a` with the least CPU and the least time by the clock of the two, each apart: one measure may be the quieter by CPU and
    have stalled by the clock."""
    a.cpu, a.wall = min(a.cpu, b.cpu), min(a.wall, b.wall)
    return a


def measured(run, size: int, problem) -> tuple:
    """What `run` spends at each of the `sizes` of `size`, and its last result. One pass is enough when `problem` finds
    none. Otherwise it is measured again, up to `MEASURES` in all, and each size keeps the least it spent: CPU time rises under
    load too, and one noisy measure reads as growth. What is faster than linear on a quiet machine is so on each pass. A
    reading that kept its answers between passes would hide that, as nothing it reads does today (issue 484)."""
    least = None
    for _ in range(MEASURES):
        spent = []
        for n in sizes(size):
            with Spent() as one:
                result = run(n)
            spent.append(one)
        least = spent if least is None else [_least(a, b) for a, b in zip(least, spent)]
        if not problem(least):
            break
    return least, result


def linear_problem(spent: list, budget: float) -> str:
    """Why three `sizes`' spends did not keep to `budget` at the whole or grew faster than linearly, or ""."""
    return over(spent[-1], budget) or faster_than_linear(*spent)


def scripted_spends(values):
    """A stand-in for `Spent` whose measures spend each of `values` in turn: a number for both, or (cpu, wall). No clock is read."""
    left = iter(values)

    class Scripted:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            value = next(left)
            self.cpu, self.wall = value if isinstance(value, tuple) else (value, value)
            return False
    return Scripted


def linear(test, run, size: int, budget: float, what: str = ""):
    """`run(size)`'s result, failing `test` unless it kept to `budget` and grew linearly from `run(size // 4)` and
    `run(size // 2)`, the `sizes` of it."""
    run(sizes(size)[0])    # once, untimed, so what the first run warms is not counted to it (Codex on PR 257)
    spent, result = measured(run, size, lambda each: linear_problem(each, budget))
    within(test, spent[-1], budget, what)
    grows_linearly(test, *spent, what)
    return result


# tools/hooks/ as its modules were imported, which is how their code names its file however the tree is reached (Muse).
HOOKS = os.path.dirname(protected.__file__) + os.sep


def steps(run) -> tuple:
    """(how many lines of tools/hooks/ `run()` executes, its result): a count, which no runner's load changes as it
    changes the CPU a reading spends ("#693's and #706's CI"). Python's own lines are counted, not what a regex or a
    string method does in C, so a reading that searches the whole text once for each of many commands is held by
    counting its searches, as test_whether_a_command_defines_a_printers_name_is_searched_once_a_name does."""
    count, before = [0], sys.gettrace()

    def line(frame, event, arg):
        count[0] += event == "line"
        return line
    sys.settrace(lambda frame, event, arg: line if frame.f_code.co_filename.startswith(HOOKS) else None)
    try:
        result = run()
    finally:
        sys.settrace(before)
    return count[0], result


def faster_than_linear_in_steps(quarter: int, half: int, whole: int) -> str:
    """Why a reading's `steps` grew faster than linearly over its `sizes`, or "": past the quarter, the whole may add
    three and a half times what the half adds. Linear growth adds three exactly, n log n a little more, quadratic five,
    and n to the 1.6, as escaped backticks in double quotes were read (issue 260), four; what does not grow falls away.
    A count that falls or holds at the half, as a reading cut short at its limit gives, may not rise past the quarter's
    at the whole: a path dear only at the largest size is growth too (Astra). A quarter that counted no line is a
    problem: the count missed tools/hooks/, and would hold nothing (Muse)."""
    if quarter <= 0:
        return "counted no line of tools/hooks/ at a quarter of its size"
    if whole - quarter > 3.5 * max(half - quarter, 0):
        return "executed %d lines at its size, against %d at half and %d at a quarter" % (whole, half, quarter)
    return ""


def linear_in_steps(test, run, size: int, what: str = ""):
    """`run(size)`'s result, failing `test` unless the `steps` it takes grew linearly from `run(size // 4)` and
    `run(size // 2)`, as `faster_than_linear_in_steps` reads them. A count needs no second measure; the quarter is run
    once first, uncounted, so that what the first run warms is not counted to it."""
    run(sizes(size)[0])
    counted = [steps(lambda: run(n)) for n in sizes(size)]
    test.assertEqual(faster_than_linear_in_steps(*[n for n, _ in counted]), "", what)
    return counted[-1][1]


def wall_clock(test):
    """Mark a test whose verdict rests on how long something takes, against the wall clock.

    Under load it can fail for its own reasons, so it is not one that may notice a mutant: under the mutation check it
    is skipped, as `pending` is. It still runs in `make verify`, with its margins as they are.
    """
    if os.environ.get("MUTATING"):
        return unittest.skip("a test timed by the wall clock is not part of the mutation check")(test)
    return test


def pending(test):
    """Mark a rule that is decided and that the Kernel does not hold yet.

    Its test is written and expected to fail. When the rule is built the test passes, and that
    fails the run until this mark comes off and the rule gets its mutant. Under the mutation
    check these tests are skipped, so that none of them can be what notices a mutant.
    """
    if os.environ.get("MUTATING"):
        return unittest.skip("a pending rule is not part of the mutation check")(test)
    return unittest.expectedFailure(test)


def facts(armed=True, **over) -> dict:
    """Facts for one pull request, with `over` in place of the defaults. Where `acceptance` is a contract a person
    approved, the facts also hold that person's approving review on the commit it names (armed), as GitHub does, unless
    `armed` is False: an approval with no such review is the port's word alone."""
    f = {
        "schema": "facts/1", "item": dict(ITEM), "state": "open", "is_draft": False,
        "class": "maintainer", "author": "don-petry", "last_pusher": "don-petry",
        "targets_protected": True, "mergeable": True, "content_id": "sha256:aaaa",
        "diff": {"files": 2, "lines": 40, "truncated": False, "characters": 1600}, "changed_paths": [changed(p) for p in PATHS],
        "label_events": [],
        "last_push_at": "2026-10-11T12:00:00Z",
        "last_reopened_at": None,
        "deferred_since": None,
        "deferred_passes": 1,
        "description_edited_at": None,
        "expired_reviews": [],
        "last_writer_action_at": "2026-10-11T12:00:00Z", "reviews": [], "threads": [],
        "checks": copy.deepcopy(GREEN), "queue": False, "acts_since_writer": 0, "acceptance": None, "opened_for": None, "issue_stands": None,
        "acceptance_bounded": False,
        "closes_another_issue": False,
        "timeline_bounded": False,
        "complete": {"acceptance": True, "reviews": True, "threads": True, "checks": True, "diff": True,
                     "changed_paths": True, "runs": True, "timeline": True},
        "read_at": "2026-10-11T12:59:00Z",
    }
    f.update(over)
    approval = arming(f["acceptance"]) if armed else None
    if approval is not None:
        f["reviews"] = [approval] + list(f["reviews"])
    return f


def arming(acceptance):
    """The review a person gave the acceptance contract they approved, on the commit it names, before the head was
    pushed and of earlier content: or None where `acceptance` names no person's approval."""
    approved = acceptance.get("approved") if isinstance(acceptance, dict) else None
    if not (isinstance(approved, dict) and isinstance(approved.get("by"), dict) and approved["by"].get("kind") == "human"
            and approved["by"].get("can_write") is True and isinstance(approved.get("commit"), str)
            and approved["commit"] != ""
            and not str(approved["by"].get("name")).endswith("[bot]")):
        return None
    by = approved["by"]
    return review(kind=by["kind"], name=by["name"], content=ARMED_CONTENT, commit=approved["commit"],
                  at="2026-10-11T11:00:00Z")


def changed(path, previous=None) -> dict:
    """One file the pull request changes: its path, and the path it had before a rename or a copy, or null."""
    return {"path": path, "previous": previous}


def run(role="pr-review", intent="review-change", content="sha256:aaaa", status="completed",
        conclusion="success", outcome=None, at="2026-10-11T12:10:00Z", name="r1") -> dict:
    if status == "in_progress":
        conclusion = None
    # A completed Run began when it started here; one waiting or in progress says nothing of it but by its test.
    began = {"began_at": at} if status == "completed" else {}
    return dict({"run": name, "item": dict(ITEM), "role": role, "intent": intent, "content_id": content,
                 "status": status, "conclusion": conclusion, "outcome": outcome, "started_at": at}, **began)


def context(**over) -> dict:
    """What the Controller knows beside the facts. The chain of passes starts at NOW, so no wait here is stale."""
    c = {"paused": False, "active_runs": 0, "model_deferred_until": None, "passes_since": NOW,
         "unidentified_runs": [], "github_deferred": []}
    c.update(over)
    return c


# Said for a thread's category to mean the one its kind of opener gives, so that None stays None.
BY_KIND = "by kind"
# Said for who resolved a thread to mean whoever closes it: a person's, that person; a Lens's, the queue App.
BY_OPENER = "by opener"
# Said for a thread's ruling to mean the one its resolution needs: accepted on a Lens's the queue App resolved.
BY_RESOLUTION = "by resolution"
# The App that carries out the Kernel's acts on the merge queue and on a Lens's threads (decision 0081, issue 389).
QUEUE_APP = {"kind": "queue", "name": "combsmith-sf-queue[bot]", "can_write": False}


def thread(tid="T1", kind="lens", name="pr-review", can_write=True, severity="major", resolved=False,
           at="2026-10-11T12:15:00Z", category=BY_KIND, resolved_by=BY_OPENER, ruling=BY_RESOLUTION, dropped=None) -> dict:
    """A thread as GitHub holds it. A person's is a `human` Finding; by default a Lens's is a `functional` one.

    A resolved thread says who resolved it, by default whoever closes it: a person's, that person, and a Lens's, the
    queue App on that Lens's accepted ruling. An open one says nobody, and a Lens's has no ruling. `dropped`, where given,
    is the port's word that its Lens's later review dropped it (decision 0212); by default it says nothing.
    """
    if category == BY_KIND:
        category = "human" if kind == "human" else "functional"
    opener = {"kind": kind, "name": name, "can_write": can_write}
    if resolved_by == BY_OPENER:
        resolved_by = (dict(QUEUE_APP) if kind == "lens" else dict(opener)) if resolved else None
    if ruling == BY_RESOLUTION:
        ruling = "accepted" if kind == "lens" and resolved_by == QUEUE_APP else None
    found = {"id": tid, "resolved": resolved, "opened_by": opener, "category": category, "severity": severity,
             "resolved_by": resolved_by, "opened_at": at, "ruling": ruling}
    return found if dropped is None else dict(found, dropped=dropped)


def labelled(label: str, by=None, at="2026-10-11T12:01:00Z", action="labeled") -> dict:
    """A label event from the timeline. By default the Maintainer adds `label`, a minute after the push."""
    return {"label": label, "action": action, "by": dict(MAINTAINER if by is None else by), "at": at}


def unlabelled(label: str, by=None, at="2026-10-11T12:02:00Z") -> dict:
    """`label` removed. By default by the Maintainer, a minute after `labelled` adds it."""
    return labelled(label, by, at, "unlabeled")


def review(state="approved", kind="machine_user", name="donpetry-bot", can_write=True, content="sha256:aaaa",
           commit="c1", at="2026-10-11T12:15:00Z", dismissed_by=None, dismissed_from=None) -> dict:
    """A review as GitHub holds it. By default, the approver's approval of this content: the machine user's."""
    return {"by": {"kind": kind, "name": name, "can_write": can_write}, "state": state, "commit": commit,
            "content_id": content, "submitted_at": at, "dismissed_by": dismissed_by, "dismissed_from": dismissed_from}


# The digest of the acceptance contract and every path it protects (§3.13), in a content id's form: by default the one
# a person approved, and the one at the head.
DIGEST = "sha256:" + "c0de" * 16
# The commit a person approved the contract at, and its content: the first commit on the work's branch (§4.8).
COMMIT = "c0"
ARMED_CONTENT = "sha256:c0c0"
# The required deterministic Lens that reports a criterion of kind `test`, and its check, as a result carries it.
VERIFY = next(lens for lens in CONFIG["required_lenses"]["deterministic"]
              if lens["lens"] == CONFIG["acceptance_reporters"]["test"])
REPORTER = {"name": VERIFY["check"], "app_id": VERIFY["app_id"], "workflow": VERIFY["workflow"]}


def contract(criteria=("AC-1", "AC-2"), results=(), by=MAINTAINER, head=DIGEST) -> dict:
    """An item's acceptance contract as the facts carry it: the contract a person approved, its digest at the head, and
    each result read for a criterion. The approved contract gives each criterion by id and kind, never its statement: a
    criterion given by id alone is of kind `test`, and one given as (id, kind) is of that kind. By default, two
    criteria, which the Maintainer approved at DIGEST on COMMIT, unchanged at the head, and no results yet. `by` None: no person
    approved it. `head` None: the head carries none. Whether it was read in full is `complete.acceptance`."""
    listed = [{"id": c, "kind": "test"} if isinstance(c, str) else {"id": c[0], "kind": c[1]} for c in criteria]
    approved = None if by is None else {"digest": DIGEST, "commit": COMMIT, "by": dict(by), "criteria": listed}
    return {"approved": approved, "head": head, "results": [dict(e) for e in results]}


def evidence(criterion="AC-1", result="passing", content="sha256:aaaa", check=None) -> dict:
    """One result for one criterion, with the check that reported it. By default, AC-1 passing on this content, from
    the check of the Lens that reports a criterion of kind `test`."""
    return {"criterion": criterion, "content_id": content, "result": result,
            "check": dict(REPORTER if check is None else check)}


def config(**over) -> dict:
    c = copy.deepcopy(CONFIG)
    c.update(over)
    return c


def releasing(environ):
    """`harness/steps.release` stood in for by the Release a test names as `RELEASE`, as the checkout's one Release tag
    would give it: a name that is no Release's tag is a checkout with none."""
    from unittest import mock
    from harness import steps
    from release import current
    value = environ.get("RELEASE") if isinstance(environ, dict) else None

    def release(*a, **k):
        if current.version(value):
            return value
        raise steps.Stop("release_untagged")
    return mock.patch.object(steps, "release", release)


def tar_member(name: str, kind: bytes = b"0", body: bytes = b"", raw_name: bytes = None) -> bytes:
    """One member of a tar archive as GitHub writes one (P-60), its header built by hand: ustar, the checksum its own."""
    header = bytearray(512)
    named = raw_name if raw_name is not None else name.encode()
    header[0:len(named)] = named
    for at, width, value in ((100, 8, 0o644 if kind != b"5" else 0o755), (108, 8, 0), (116, 8, 0), (124, 12, len(body)),
                             (136, 12, 0)):
        header[at:at + width] = b"%0*o\0" % (width - 1, value)
    header[148:156] = b" " * 8
    header[156:157] = kind
    header[257:265] = b"ustar\x0000"
    header[148:156] = b"%06o\0 " % sum(header)
    return bytes(header) + body + b"\0" * (-len(body) % 512)


def pax(records: dict) -> bytes:
    """A pax header's records, each `LENGTH KEY=VALUE\\n`, its length counting itself."""
    out = b""
    for key, value in records.items():
        line = (" %s=%s\n" % (key, value)).encode()
        length = len(line) + 1
        while len(str(length).encode() + line) != length:
            length += 1
        out += str(length).encode() + line
    return out


def tarball(sha: str, members=(("README.md", b"0", b"# a repo\n"),), comment: str = None, top: str = None,
            gzipped: bool = True) -> bytes:
    """A commit's tarball as codeload serves one (P-60): a pax global header naming the commit, one folder named for it,
    then each member `(name, kind, body)` under that folder, and the two end blocks; gzipped unless asked not to be."""
    import zlib
    folder = top if top is not None else "combsmith-software-factory-%s" % sha[:7]
    tar = tar_member("pax_global_header", b"g", pax({"comment": sha if comment is None else comment}))
    tar += tar_member(folder + "/", b"5")
    for name, kind, body in members:
        tar += tar_member(name if name.startswith(("/", "\0")) or top == "" else folder + "/" + name, kind, body)
    tar += b"\0" * 1024
    if not gzipped:
        return tar
    zipper = zlib.compressobj(9, zlib.DEFLATED, 16 + zlib.MAX_WBITS)
    return zipper.compress(tar) + zipper.flush()


# A text one past the bound tools/walk.py puts on a logical line before ast.parse is given it (issue 1537): `=` and
# DEEPEST `+`. Far too shallow to crash ast.parse, for which `unparsed` stands in.
DEEP = "x = " + "a + " * walk.DEEPEST + "a\n"


@contextlib.contextmanager
def unparsed(*texts):
    """ast.parse as it is, but failing the test where it is given any of `texts`: what a check bounds before it parses."""
    real = ast.parse

    def parse(source, *args, **kwargs):
        if source in texts:
            raise AssertionError("ast.parse was given a text past the bound")
        return real(source, *args, **kwargs)
    with mock.patch.object(ast, "parse", parse):
        yield
