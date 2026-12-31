"""The eval job, `factory / eval` (design §4.9 and §3.14, issue 309): the review Intent's held-out set, run on the commit
it judges and scored against its rubric, so that what is measured is what runs. Its steps are modules of their own,
each a `run:` line of `.github/workflows/eval.yml`, in this order:

- `plan` reads the manifest of the set the dispatch names, `evals/<set>/cases.json`, at the commit, and the Release it
  names; a set of no case ends the run here, `eval_set_empty`, before any credential is used (ruling 8);
- `fetch` reads each case from the private home through `adapters/heldout.py`, with the Maintainer's read-only token, into
  a scratch directory outside the workspace, on a runner thrown away when the job ends, and each case's head, the
  commit its diff was taken at, as its tarball with no credential, unpacked by hand beside it (decision 0138);
- `run` gives each case to the review Intent, its Task built and its Engine called by the functions a live Run's are
  (`harness/task.from_admission`, `harness/run.answer`), and scores its Result with `tools/eval_result.py`; for a gate
  set, the development cases its manifest names as its preflight first, scored apart (issue 613);
- `seal`, for a gate set alone, encrypts the ledger `run` left in the scratch to the Maintainer's certificates (issue 612);
- `judge` fails the run unless the report passes `verdict`, the gate's own test, which the Release's gate reads too: each
  kind's bar of decision 0150, and no fault of the Engine or the run (decision 0120).

Nothing a step prints is of a case, a Result or the home: counts and codes alone. A step that fails ends on one code and
exits 1, the judge's count of the report's codes before it, and no traceback, which could quote a case, reaches the
log. Results and cases stay in the scratch directory;
only `eval-report.json`, of hashes, verdicts, codes and each unanswered case's cause, held to a shape with no words
(decision 0131), is written where the upload finds it.

A set's manifest says whether it is a gate set (issue 612). A development set's report is `eval-report/1`, each case
by its id. A gate set's is `eval-aggregate/1`, of counts alone, with no case id, per-case verdict or a case's code,
since per-case outcomes under stable ids are what a prompt could be fitted to; each case's outcome, with its Result, is
the ledger, kept in the scratch for `seal` and never uploaded but sealed."""
from __future__ import annotations

import copy
import hashlib
import json
import os
import pathlib
import re
import sys
import time

from tools import eval_result
from tools.jsonschema_lite import SchemaError, validate

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
# The sets a dispatch may name: `evals/<set>/cases.json`, the name one part (issue 612). The Release's gate reads the
# review Intent's, SET.
SETS, DEFAULT_SET = pathlib.Path("evals"), "pr-review"
SET_NAME = re.compile(r"[a-z0-9][a-z0-9-]*")
SET = SETS / DEFAULT_SET / "cases.json"
REPORT = "eval-report.json"
AGGREGATE = "eval-aggregate/1"
LEDGER = "ledger.json"
Z = 1.959964                # a Wilson interval's, at 95%
# The fewest cases a gate set may mark natural, or not, where it marks any: a group of one would tell its case's verdict
# by its count, under the case's public id (issue 612, the security read).
ORIGIN_LEAST = 10
# The fewest cases expecting a Finding on a criterion a gate set floors: as many as a group of natural cases or others
# needs, so that no published count is one case's verdict (the Factory Builder's ruling on issue 692).
FLOOR_LEAST = ORIGIN_LEAST
RELEASE = re.compile(r"factory/v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")
COMMIT = re.compile(r"[0-9a-f]{40}")
RUN_ID = re.compile(r"[1-9][0-9]{0,19}")
SHA256 = re.compile(r"[0-9a-f]{64}")
PASS = "pass"
# The bar each kind's cases must clear, as whole fractions so that a boundary is exact: those of a criterion met, the clean
# cases, and those that expect a Finding. A guard against regression, set under the measured recall so that a run's noise
# alone does not close it, and raised as recall rises. The set's own share has no bar but the fewest passes these imply,
# `least_passed` (decision 0150, in place of 0120's bar). A case not passed is not passed, whatever it reads as.
BAR_OF_A_KIND = {"met": (9, 10), "finding": (3, 10)}
# How many cases of each kind a set must hold, those that expect a Finding and those of a criterion met: issue 183's split,
# held here, where the cases are, since the repo cannot hold a count of them true (decision 0120).
KIND_LEAST = 20
KINDS = ("finding", "met")
BLOCKING = "blocking"       # whether every case that expects a Finding of this severity passed is said, and closes nothing
BLOCKING_LEAST = 1          # by itself (decision 0150); a development set holds one, or a true word could mean none exist
# How many dispatches on one commit a gate set's gate pools, every one of them counted, so that no run is the best of
# several (issue 613).
POOL_LEAST = 3
OWN = ("bars", "kind_least", "record", "preflight")     # what a gate set's manifest gives of its own, and no other set's does
# The scratch's folder of the development cases a gate set's dispatch asks first, apart from the set's own (issue 613).
PREFLIGHT = "preflight"
# What a case's `cause` may say, each held to a shape that holds no words: an exception's class, the last line of this
# repo's own code it passed, a code, and the CLI's subtype and exit. Never a message, which could quote a case.
CLASS = re.compile(r"[A-Z][A-Za-z0-9_]{0,63}")
AT = re.compile(r"(?:adapters|controller|harness|kernel|release|tools)/[a-z0-9_/]+\.py:[1-9][0-9]{0,5}")
WORD = re.compile(r"[a-z][a-z_]{0,63}")
# What a stop may print beside its code: statuses and counts alone (the Solution Architect's ruling of 2026-12-08).
TALLY = re.compile(r"( status=([1-5][0-9]{2}|none) [0-9]+)*")
# The subtypes a cause may name, as the CLI gives them at the pin (`trials/P-13.ended.json`, and the vendor's error of a
# run that failed): any other is `other`, so that whatever a later pin echoes there is never words (the security pass).
SUBTYPES = ("success", "error_during_execution", "error_max_turns", "error_max_structured_output_retries",
            "error_max_budget_usd")
# How the CLI says a run ended, as a cause may name it: `api_error` where the vendor's API or the way to it failed,
# whatever its status (a local probe at 2.1.322, issue 615), and P-13's for a structured output it could not give. Any
# other is `other`.
TERMINALS = ("api_error", "structured_output_retry_exhausted")
MODEL = re.compile(r"[a-z0-9.-]{1,64}")     # a model's id as result/1 holds it, and no longer than a name is
# What a case the CLI was never asked used: no turn or cost it could report, and no time (issue 616).
NOT_ASKED = {"turns": None, "cost_usd": None, "seconds": 0}


class Stop(Exception):
    """A step that cannot go on, by its code, and a tally that `main` prints beside it only as TALLY holds."""

    def __init__(self, code: str, tally: str = ""):
        super().__init__(code)
        self.code = code
        self.tally = tally


def _errors(document, kind: str) -> list:
    known = eval_result.schemas(ROOT)
    try:
        return validate(document, known[kind], schemas=known)
    except (SchemaError, KeyError):
        return ["no schema"]


def manifest(root: pathlib.Path, name: str = DEFAULT_SET) -> tuple:
    """`(manifest, sha256 of its bytes)`, the set `name` at the commit checked out, held to `eval-set/1`; Stop otherwise,
    as for a name of more than one part."""
    if not (isinstance(name, str) and SET_NAME.fullmatch(name)):
        raise Stop("eval_set_unreadable")
    try:
        data = (root / SETS / name / "cases.json").read_bytes()
    except OSError:
        raise Stop("eval_set_unreadable") from None
    return held(data)


def held(data: bytes) -> tuple:
    """`(manifest, sha256 of its bytes)` from the set's bytes, however they were read: the Release's gate reads them at
    the commit it judges, through the transport. Held to `eval-set/1`, and a gate set to saying of each case whether it
    is natural; Stop otherwise."""
    try:
        found = json.loads(data.decode("utf-8"))
    except (ValueError, AttributeError, RecursionError):
        raise Stop("eval_set_unreadable") from None
    if _errors(found, "eval-set") or found["count"] != len(found["cases"]) or \
            len({c["id"] for c in found["cases"]}) != len(found["cases"]) or \
            (gate_set(found) and not all("natural" in c for c in found["cases"])):
        raise Stop("eval_set_unreadable")
    # A gate set gives its own bars, its least of a kind and the record that states them; no other set gives any, its
    # being BAR_OF_A_KIND and KIND_LEAST (issue 613). Neither is under the development set's, so that a manifest, which
    # no person need approve, cannot lower the gate (the security read).
    if [key for key in OWN if key in found] != (list(OWN) if gate_set(found) else []):
        raise Stop("eval_set_unreadable")
    # A floor per criterion is a gate set's alone, each a whole fraction of the case-runs that expect it, of one case-run
    # at least, of a criterion its Role's rubric names, so that no floor stands on one no case can cite or asks nothing
    # (issue 692; lane d's build of it; Argon's read).
    floors, named = found.get("criterion_bars", {}), eval_result._criteria(found["role"]) or set()
    if ("criterion_bars" in found and not gate_set(found)) or any(
            name not in named or not 1 <= bar[0] <= bar[1] for name, bar in floors.items()):
        raise Stop("eval_set_unreadable")
    if gate_set(found) and (found["kind_least"] < KIND_LEAST or any(
            not found["bars"][kind][0] <= found["bars"][kind][1] or found["bars"][kind][1] < 1
            or found["bars"][kind][0] * BAR_OF_A_KIND[kind][1] < BAR_OF_A_KIND[kind][0] * found["bars"][kind][1]
            for kind in KINDS)):
        raise Stop("eval_set_unreadable")
    natural = len([c for c in found["cases"] if c.get("natural") is True])
    if gate_set(found) and any(0 < group < ORIGIN_LEAST for group in (natural, found["count"] - natural)):
        raise Stop("eval_set_unreadable")
    # A case of the set's own is never one it asks first: `preflight_of` holds the rest, every gate set's.
    if gate_set(found) and set(found["preflight"]) & {c["id"] for c in found["cases"]}:
        raise Stop("eval_set_unreadable")
    return found, hashlib.sha256(data).hexdigest()


def gate_set(found: dict) -> bool:
    """Whether a manifest is a gate set's, whose report is of counts alone (issue 612): one that says so. A set that does
    not is a development set, as every set was before."""
    return found.get("gate") is True


def bars_of(found: dict) -> dict:
    """The bar each kind of the set is held to: a gate set's own, as its manifest gives them and its record states them
    (issue 613); BAR_OF_A_KIND for every other set."""
    return {kind: tuple(found["bars"][kind]) for kind in KINDS} if gate_set(found) else dict(BAR_OF_A_KIND)


def criterion_bars_of(found: dict) -> dict:
    """The floor each criterion a gate set's manifest names is held to, `{criterion: (n, d)}`: of the case-runs of its
    cases that expect that criterion, at least n/d pass (issue 692). A criterion it does not name has none, and no
    other set gives any."""
    return {name: tuple(bar) for name, bar in found.get("criterion_bars", {}).items()} if gate_set(found) else {}


def kind_least_of(found: dict) -> int:
    """How many cases of each kind the set must hold: a gate set's own, as its manifest gives it (issue 613); KIND_LEAST
    for every other set."""
    return found["kind_least"] if gate_set(found) else KIND_LEAST


def bars_said(found: dict) -> str:
    """The sentence a gate set's record holds of its bars and its least of a kind, word for word, so that a check can hold
    the record to the manifest and nothing reads a record at run time (issue 613)."""
    bars, floors = bars_of(found), criterion_bars_of(found)
    said = "Its bars: %s; at least %d cases of each kind" % (
        ", ".join("%s %d of %d" % (kind, bars[kind][0], bars[kind][1]) for kind in KINDS), kind_least_of(found))
    if floors:
        said += "; its floors: %s" % ", ".join("%s %d of %d" % (name, n, d) for name, (n, d) in sorted(floors.items()))
    return said + "."


def preflight_of(root: pathlib.Path, found: dict) -> list:
    """The cases a gate set's dispatch asks first, each `{id, sha256}` as the review Intent's development set,
    DEFAULT_SET, names it, in the order the gate set does; none for any other set (issue 613). A development set that
    cannot be read, is a gate set or is of another Role or Intent, or an id it does not name, is `eval_set_unreadable`;
    a case any gate set under `evals/` names, by its id or its hash, is `eval_set_overlaps_a_gate_set`: its outcome would
    be told, by its count, beside the gate set's."""
    if not gate_set(found):
        return []
    named, _ = manifest(root, DEFAULT_SET)
    if gate_set(named) or (named["role"], named["intent"]) != (found["role"], found["intent"]):
        raise Stop("eval_set_unreadable")
    entries = {c["id"]: {"id": c["id"], "sha256": c["sha256"]} for c in named["cases"]}
    if not set(found["preflight"]) <= set(entries):
        raise Stop("eval_set_unreadable")
    ahead = [entries[ident] for ident in found["preflight"]]
    # Every manifest under `evals/`, the dispatched set's own among them, as `found` is always read from there.
    gated = [m for m in (manifest(root, other.parent.name)[0] for other in sorted((root / SETS).glob("*/cases.json")))
             if gate_set(m)]
    held_back = {c[key] for m in gated for c in m["cases"] for key in ("id", "sha256")}
    if held_back & {e[key] for e in ahead for key in ("id", "sha256")}:
        raise Stop("eval_set_overlaps_a_gate_set")
    return ahead


def scratch(env: dict, workspace: pathlib.Path) -> pathlib.Path:
    """The directory the cases and Results are kept in: `heldout` under the runner's own temporary directory, which
    must be outside the workspace, so that nothing the upload or a checkout reads can hold a case."""
    temp = env.get("RUNNER_TEMP")
    if not isinstance(temp, str) or not os.path.isabs(temp):
        raise Stop("scratch_unreadable")
    inside, place = os.path.realpath(str(workspace)), os.path.realpath(os.path.join(temp, "heldout"))
    # Read part by part, as `heads_place` reads, so that the root, whose own path ends in its separator, holds every other.
    if os.path.commonpath([place, inside]) in (place, inside):
        raise Stop("scratch_in_workspace")
    return pathlib.Path(place)


def heads_place(env: dict, workspace: pathlib.Path) -> pathlib.Path:
    """The directory each case's head is unpacked in, whose folder of a case the CLI starts in: `heads` under the
    runner's own temporary directory, beside the scratch, never inside it nor holding it, and outside the workspace. No
    case file is in it or under a folder above it but the runner's temporary directory, so the read tools' confinement
    (decision 0138) is not the only thing between the model and the answers (issue 623)."""
    place = scratch(env, workspace)
    given = os.path.join(os.path.realpath(env["RUNNER_TEMP"]), "heads")
    # Read part by part, so that the root, whose own path ends in its separator, holds every other. The folder returned is
    # not resolved: one swapped for a link is the link, which the steps refuse to hold (issue 1735).
    for heads in (given, os.path.realpath(given)):
        for other in (os.path.realpath(str(workspace)), str(place)):
            if os.path.commonpath([heads, other]) in (heads, other):
                raise Stop("scratch_in_workspace")
    return pathlib.Path(given)


NAME = re.compile(r"[a-z0-9][a-z0-9-]*(\.json)?")


def within(directory, name: str) -> str:
    """The path of the file `name` in `directory`, held there: a name of one part, no dot but its extension and no
    slash, that resolves inside the directory itself. Anything else is no file the job reads or writes."""
    base = os.path.realpath(str(directory))
    path = os.path.realpath(os.path.join(base, name)) if isinstance(name, str) and NAME.fullmatch(name) else None
    if path is None or not path.startswith(base + os.sep):
        raise Stop("path_outside")
    return path


def _read(directory, name: str):
    path = within(directory, name)
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError, RecursionError):
        raise Stop("scratch_unreadable") from None


def _write(directory, name: str, document) -> None:
    path = within(directory, name)
    text = json.dumps(document, indent=2, sort_keys=True, allow_nan=False) + "\n"    # a raise leaves no empty file behind
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def timed(env: dict, root: pathlib.Path, connect) -> str:
    """A scheduled run's Release, the next patch, as a scheduled cut names it; it stops before any credential on a
    commit that is a Release or has another eval run (decision 2676). `connect` takes the job's token."""
    from adapters import candidate, github, tags
    from release import cut, move
    repo, commit, own = env.get("GITHUB_REPOSITORY"), env.get("GITHUB_SHA"), env.get("GITHUB_RUN_ID")
    if not isinstance(commit, str) or not COMMIT.fullmatch(commit):
        raise Stop("commit_unreadable")
    if not (isinstance(own, str) and RUN_ID.fullmatch(own)):
        raise Stop("run_unreadable")
    # A gate set's pool counts dispatches alone (decision 9999).
    try:
        config = json.loads((root / "config" / "harness.json").read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        config = None
    if not isinstance(config, dict):
        raise Stop("config_unreadable")
    if "gate_set" in config:
        raise Stop("gate_set_named")
    try:
        transport = connect(env.get("EVAL_TOKEN"))
    except github.Unanswered:
        raise Stop("token_unreadable") from None
    refs = tags.read(transport, repo)
    if refs is None:
        raise Stop("refs_unreadable")
    if commit in {refs[name] for name in cut.releases(refs).values()}:
        raise Stop("commit_released")
    beside = candidate.runs_beside(transport, repo, commit, int(own))
    if beside is None:
        raise Stop("runs_unreadable")
    if beside:
        raise Stop("commit_evaluated")
    try:
        rings = json.loads((root / "release" / "rings.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        rings = None
    release = cut.next_version(move.next_channel(rings), refs)
    if release is None:
        raise Stop("release_unreadable")
    return release


def plan(env: dict, root: pathlib.Path, workspace: pathlib.Path, connect=None) -> str:
    """What the run judges, kept for the steps after it: the Release the dispatch names, the commit checked out, and
    the set it names, `EVAL_SET`, the review Intent's where none is given, by its name, count and hash. A set of no case
    is `eval_set_empty`, and the run ends before anything is read."""
    scheduled = env.get("GITHUB_EVENT_NAME") == "schedule"
    release = timed(env, root, connect) if scheduled else env.get("RELEASE")
    commit, name = env.get("GITHUB_SHA"), DEFAULT_SET if scheduled else env.get("EVAL_SET", DEFAULT_SET)
    if not (isinstance(release, str) and RELEASE.fullmatch(release)):
        raise Stop("release_unreadable")
    if not (isinstance(commit, str) and COMMIT.fullmatch(commit)):
        raise Stop("commit_unreadable")
    found, digest = manifest(root, name)
    if found["count"] == 0:
        raise Stop("eval_set_empty")
    held_out(root, name, found)
    ahead = preflight_of(root, found)
    # The heads beside the scratch, made new as it is: a folder an earlier job left is no head of this run. Both are
    # placed first, and the heads made first, so that a heads folder left behind stops the plan before any scratch is
    # made; a scratch left behind stops it with the new heads beside it, and either stops the next (issue 626).
    place, heads = scratch(env, workspace), heads_place(env, workspace)
    try:
        heads.mkdir(mode=0o700)
        place.mkdir(mode=0o700)
        (place / "cases").mkdir(mode=0o700)
        if ahead:
            (place / PREFLIGHT).mkdir(mode=0o700)
            (place / PREFLIGHT / "cases").mkdir(mode=0o700)
    except OSError:
        raise Stop("scratch_unreadable") from None
    # When the plan was made, the job's own start to within its checkout: the run step's time is counted from it, so
    # that the fetch and the install spend it too (the run step's BUDGET).
    _write(place, "plan.json", {"release": release, "commit": commit, "role": found["role"], "intent": found["intent"],
                                 "name": name, "set": {"count": found["count"], "sha256": digest}, "preflight": ahead,
                                 "planned_at": now()})
    return "planned %d cases" % found["count"] + (" after %d to preflight" % len(ahead) if ahead else "")


def held_out(root: pathlib.Path, name: str, found: dict) -> None:
    """Stop, `eval_set_overlaps_a_gate_set`, where a set other than a gate set names a case of one, by its id or its
    hash: its report, case by case, would tell what the gate set's keeps back. Every other manifest under `evals/` is
    read, and one that cannot be read stops the run too."""
    if gate_set(found):
        return
    mine = {c["id"] for c in found["cases"]} | {c["sha256"] for c in found["cases"]}
    for other in sorted((root / SETS).glob("*/cases.json")):
        if other.parent.name == name:
            continue
        theirs, _ = manifest(root, other.parent.name)
        if gate_set(theirs) and mine & ({c["id"] for c in theirs["cases"]} | {c["sha256"] for c in theirs["cases"]}):
            raise Stop("eval_set_overlaps_a_gate_set")


def now() -> int:
    """The runner's clock, in whole seconds since the epoch: the one clock every step of the job reads alike."""
    return int(time.time())


def _planned(env: dict, root: pathlib.Path, workspace: pathlib.Path) -> tuple:
    """`(plan, manifest, scratch)`, the set as `plan` hashed it, and the cases it asks first as `plan` read them: a set
    changed since is no set of this run."""
    place = scratch(env, workspace)
    kept = _read(place, "plan.json")
    if not isinstance(kept, dict):
        raise Stop("eval_set_changed")
    found, digest = manifest(root, kept.get("name"))
    if kept.get("set") != {"count": found["count"], "sha256": digest} or kept.get("preflight") != preflight_of(root, found):
        raise Stop("eval_set_changed")
    return kept, found, place


def cause_of(err: BaseException) -> dict:
    """Why a case raised, as `eval-report/1`'s `cause` holds it: the exception's class, and the last line of this repo's
    code outside its tests that it passed through. Never its message, which could quote a case or the model (issue 309)."""
    said, at = {}, None
    if CLASS.fullmatch(type(err).__name__):
        said["exception"] = type(err).__name__
    step = err.__traceback__
    while step is not None:
        try:
            place = "%s:%d" % (pathlib.Path(step.tb_frame.f_code.co_filename).resolve().relative_to(ROOT).as_posix(),
                               step.tb_lineno)
        except ValueError:
            place = ""
        at = place if AT.fullmatch(place) else at
        step = step.tb_next
    if at is not None:
        said["at"] = at
    return said


def transient(result, seen) -> bool:
    """Whether a case's Result failed by the vendor or the network, a fault a later call may not meet: the Engine's
    `engine_failed`, with the CLI ending at `api_error` and the vendor's status a 5xx, an overload's 529 among them, or
    none, as a connection that failed gives. A 4xx is not, nor a 429, now `engine_rate_limited`: asking again would meet
    it again (issue 615)."""
    if not (isinstance(result, dict) and result.get("status") == "failed" and result.get("reason") == "engine_failed"
            and isinstance(seen, dict) and seen.get("terminal_reason") == "api_error"):
        return False
    status = seen.get("api_error_status")
    return status is None or (type(status) is int and 500 <= status <= 599)


def seen_of(review) -> dict:
    """What the CLI said of the last case `review` asked, where it watched the call: its subtype, how it says it ended
    and the vendor's status, and its exit, or that it timed out; each held to its shape, or left out."""
    seen = getattr(review, "seen", None)
    if not isinstance(seen, dict):
        return {}
    said = {}
    if isinstance(seen.get("subtype"), str):
        said["subtype"] = seen["subtype"] if seen["subtype"] in SUBTYPES else "other"
    if isinstance(seen.get("terminal_reason"), str):
        said["terminal_reason"] = seen["terminal_reason"] if seen["terminal_reason"] in TERMINALS else "other"
    if type(seen.get("api_error_status")) is int and 100 <= seen["api_error_status"] <= 599:
        said["api_error_status"] = seen["api_error_status"]
    # A call that could not be made says the class of what it raised.
    if isinstance(seen.get("raised"), str) and CLASS.fullmatch(seen["raised"]):
        said["exception"] = seen["raised"]
    if type(seen.get("exit")) is int and -255 <= seen["exit"] <= 255:
        said["exit"] = seen["exit"]
    if seen.get("timed_out") is True:
        said["timed_out"] = True
    return said


def head_of(data: bytes, folder: pathlib.Path, ident: str, transport):
    """The head a case names, its tarball read through `transport` and unpacked into `folder` under its id, or the code
    `head_unreadable` when it cannot be read or unpacked whole; None, and nothing read, for a case with no head to read,
    which its schema refuses after (decision 0138). Nothing of the head is printed or kept but its files there."""
    from harness import head, steps
    try:
        case = json.loads(data)
        repo, sha = case["facts"]["item"]["repo"], case["head"]
    except (ValueError, TypeError, KeyError, RecursionError):
        return None
    if not (isinstance(sha, str) and COMMIT.fullmatch(sha) and isinstance(repo, str)):
        return None
    if not (isinstance(ident, str) and NAME.fullmatch(ident)):
        return "head_unreadable"
    # Unpacked and removed through the folder the plan made, held here as the reader's head is (issue 1509): a folder
    # swapped for a link before it is held is refused, and one swapped after moves nothing outside it.
    try:
        held = steps.held(str(folder))
    except steps.Stop:
        return "head_unreadable"
    try:
        os.lstat(ident, dir_fd=held.fd)
        return "head_unreadable"    # a head already there is not this case's to remove
    except FileNotFoundError:
        pass
    except OSError:
        return "head_unreadable"
    try:
        tarred = head.fetch(transport, repo, sha)
    except (head.Refused, OSError):
        return "head_unreadable"    # nothing unpacked, so nothing to remove
    try:
        head.unpack(tarred, sha, ident, dir_fd=held.fd)
    except (head.Refused, OSError):
        head.remove(ident, held.fd)
        return "head_unreadable"
    return None


def fetch(env: dict, root: pathlib.Path, workspace: pathlib.Path, transport, heads=None) -> str:
    """Each case the set names, read from the home into the scratch directory as the bytes its manifest hashed, and
    why each that is not there is not: `fetched.json`, by id, a code or null, and `fetch-causes.json`, by id, what a read
    that raised raised, by its class and place alone. Each case's head is read through `heads`, with no credential, and
    a case whose head cannot be read whole is not there either, `head_unreadable`. Heads are unpacked in `heads_place`,
    apart from the cases (issue 623). A gate set's preflight is read first, the same way, into the scratch's own folder
    of it, PREFLIGHT; its heads beside the set's, by their ids, which `preflight_of` holds apart (issue 613)."""
    kept, found, place = _planned(env, root, workspace)
    said = ""
    if kept["preflight"]:
        ahead, _ = _fetched(env, workspace, transport, heads, dict(found, cases=kept["preflight"]), place / PREFLIGHT)
        said = ", %d of %d to preflight" % (ahead, len(kept["preflight"]))
    fetched, refused = _fetched(env, workspace, transport, heads, found, place)
    # A set the home gave no case of stops, its statuses told (the Solution Architect's ruling of 2026-12-08); plan
    # refuses a set of none.
    if len(refused) == len(found["cases"]):
        raise Stop("home_unreadable", "".join(" status=%s %d" % (s, refused.count(s)) for s in sorted(set(refused))))
    if floor_short(found, place):
        raise Stop("eval_floor_short")
    return "fetched %d of %d cases" % (fetched, found["count"]) + said


def _fetched(env: dict, workspace: pathlib.Path, transport, heads, found: dict, place: pathlib.Path) -> tuple:
    """How many of `found`'s cases `fetch` read into `place`, writing why each other was not; and the status, or
    `none`, of each the home sent no file for."""
    from adapters import heldout
    why, causes, refused = {}, {}, []
    # Each case is written as it is read, so that no more than one is held at a time, whatever the set's count.
    for entry in found["cases"]:
        try:
            data, code, status = heldout.case(transport, env.get("HELDOUT_OWNER"), env.get("HELDOUT_REPO"), found["role"],
                                              entry)
        except Exception as err:
            data, code, status = None, "unanswered", None
            causes[entry["id"]] = cause_of(err)
        # The status GitHub refused a read with is its cause, a number alone (issue 1486); a file that came is no refusal.
        status = heldout.held(status)
        if status is not None:
            causes[entry["id"]] = {"status": status}
        if code in ("unanswered", "not_found"):
            refused.append("none" if status is None else str(status))
        if data is not None and heads is not None:
            code = head_of(data, heads_place(env, workspace), entry["id"], heads)
        why[entry["id"]] = code
        if data is not None and code is None:
            path = within(place / "cases", "%s.json" % entry["id"])
            with open(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as out:
                out.write(data)
    _write(place, "fetched.json", why)
    _write(place, "fetch-causes.json", causes)
    return len([c for c in why.values() if c is None]), refused


# The reasons of a failed Result that say the model gave no answer, by the Engine's fault or the Factory's: never the
# reviewer's. `result_invalid` stays the reviewer's: an answer that could not be held to its schema (decision 0121).
ENGINE_FAULTS = ("credential_missing", "engine_version", "engine_model", "engine_failed", "engine_rate_limited",
                 "engine_timeout", "task_too_large",
                 "rubric_unreadable", "no_answer", "head_unreadable", "vendor_unavailable")
# What stops a run reaching or trusting a case, whatever the rest of the set read: no bar can be held over it. A case's own
# fault is another matter, one case not passed, which is the bar's to weigh (decision 0120).
RUN_FAULTS = ("schema", "not_found", "hash_differs", "too_large", "unanswered")


# What facts/1 has required since the review Intent's set was made, at d556992, each with what the job gives a case that
# lacks it, and what that means. The set stays as it is, and a case cannot exercise one of these until it is issued again
# with it. Applied to a case's facts alone, in this job alone, before anything reads them; the live path never fills.
# A field made required later fails tests/test_evals.py::test_the_facts_the_set_was_made_with_read_as_todays_once_filled
# until it has a row here, or the set is issued again (decision 0105).
FACTS_THE_SET_PREDATES = (
    ("last_reopened_at", None, "never reopened: a case cannot exercise an approval from before a reopening"),
    ("expired_reviews", [], "no Lens review past retention: a case cannot exercise one being asked for again"),
    ("description_edited_at", None, "never edited: a case cannot exercise an edit of the description after the approval"),
)
THREAD_FIELDS_THE_SET_PREDATES = (
    ("ruling", None, "the Lens decided nothing of its Finding: a case cannot exercise a ruling on a thread"),
)


def current_facts(facts):
    """A copy of a case's `facts`, each field the set predates filled by its row where it is absent, and a field the case
    gives kept as it is. What is no facts, or nested past what can be copied, is handed back for the schema to refuse."""
    if not isinstance(facts, dict):
        return facts
    try:
        filled = copy.deepcopy(facts)
    except RecursionError:
        return facts
    for field, default, _ in FACTS_THE_SET_PREDATES:
        filled.setdefault(field, copy.deepcopy(default))
    threads = filled.get("threads")
    for thread in threads if isinstance(threads, list) else []:
        for field, default, _ in THREAD_FIELDS_THE_SET_PREDATES:
            if isinstance(thread, dict):
                thread.setdefault(field, copy.deepcopy(default))
    return filled


def facts_of_an_issue(facts) -> bool:
    """Whether a case's facts are of an issue, as their item's type says: `issue-facts/1`, or else `facts/1`."""
    return isinstance(facts, dict) and isinstance(facts.get("item"), dict) and facts["item"].get("type") == "issue"


def case_fault(case: dict):
    """The code of what would refuse this case's Task, read before it is built, or None: `harness/task.py` refuses each of
    these too, in words a live Run's report needs and this job may not print. Held here so that a set that fails says
    why by a code alone, each its owner's to mend in the home (decision 0105). `case` is a current `eval-case/1`."""
    facts = case["facts"]
    if not all(v is True for v in facts["complete"].values()):
        return "facts_read_short"
    # An issue's Run is given no diff, and its content is the issue's, which no diff is (issue 2253).
    if facts_of_an_issue(facts):
        return "diff_not_content" if case["diff"] else None
    try:
        diff = case["diff"].encode("utf-8")
    except UnicodeEncodeError:
        return "diff_unreadable"
    if not diff:
        return "diff_unreadable"
    if "sha256:" + hashlib.sha256(diff).hexdigest() != facts["content_id"]:
        return "diff_not_content"
    # The Task's text names who pushed it, a login, where facts/1 also allows null or any string.
    source = eval_result.schemas(ROOT)["task"]["properties"]["texts"]["items"]["properties"]["source"]["pattern"]
    if not (isinstance(facts["last_pusher"], str) and re.fullmatch(source, facts["last_pusher"])):
        return "pusher_unnamed"
    # So does the issue's, where the case holds one.
    if "issue" in case and not re.fullmatch(source, case["issue"]["by"]["name"]):
        return "issue_unreadable"
    return None


def assess(found: dict, why: dict, place: pathlib.Path, review, causes: dict = None, alternates: set = None,
           surplus: dict = None, usages: dict = None, results: dict = None) -> dict:
    """`{id: (verdict, reasons)}` for every case the set names: one not fetched is `unreadable` by its fetch's code;
    each one's facts are filled as `current_facts` says, for all that reads it after; one whose facts are not its
    Intent's kind is `unreadable`, `facts_not_current`; one that is no `eval-case/1` of this set's Role and Intent is
    `unreadable`, `not_this_set`; one `case_fault` finds a fault in is `unreadable` by that code; one whose expected Finding
    is off its rubric is `unreadable`, `answer_off_rubric`; every other is given to `review`, which returns its `result/1`,
    and scored against the case by `tools/eval_result.py`. What `cause_of` and `seen_of` say of a case unanswered, or
    stopped by the Engine, goes in `causes`, by id, where one is given; the id of each pass the scorer marks
    `at_alternate`, in `alternates` (decision 0143); how many gating Findings the scorer counts away from every
    place a case gives, in `surplus`, by id (issue 610); the `usage` of each Result `review` returned, in `usages`, by
    id, where one is given (issue 616); and each Result itself, in `results`, by id, where one is given, for a gate set's
    ledger (issue 612)."""
    assessed, interrupted = {}, False
    causes = {} if causes is None else causes
    alternates = set() if alternates is None else alternates
    surplus = {} if surplus is None else surplus
    usages = {} if usages is None else usages
    for entry in found["cases"]:
        code = why.get(entry["id"], "not_found") if isinstance(why, dict) else "not_found"
        if interrupted:
            # An interrupt asks nothing more of the model: every case after it is unanswered, and the report is written.
            code = "unanswered"
        if code is not None:
            assessed[entry["id"]] = ("unreadable", [code if code in eval_result_codes() else "unanswered"])
            continue
        try:
            with open(within(place / "cases", "%s.json" % entry["id"]), encoding="utf-8") as f:
                case = json.load(f)
        except (OSError, ValueError, RecursionError, Stop):
            assessed[entry["id"]] = ("unreadable", ["schema"])
            continue
        # A pull request's facts are filled as the set predates them; an opening's, `issue-facts/1` by its Intent as in the
        # schema, are as they are, the kind `harness/task.from_admission` holds them to (issue 2253).
        if isinstance(case, dict) and "facts" in case:
            kind = "issue-facts" if case.get("intent") == "open-pull-request" else "facts"
            case = dict(case, facts=current_facts(case["facts"]) if kind == "facts" else case["facts"])
            if _errors(case["facts"], kind):
                assessed[entry["id"]] = ("unreadable", ["facts_not_current"])
                continue
        if _errors(case, "eval-case") or case["id"] != entry["id"] or \
                (case["role"], case["intent"]) != (found["role"], found["intent"]):
            assessed[entry["id"]] = ("unreadable", ["not_this_set"])
            continue
        fault = case_fault(case)
        if fault is not None:
            assessed[entry["id"]] = ("unreadable", [fault])
            continue
        # A case whose answer the rubric refuses would reward a Result `apply` refuses: it asks nothing of the model, and
        # says so by a code alone, for its owner to mend in the home (issue 421).
        if eval_result.off_rubric(case):
            assessed[entry["id"]] = ("unreadable", ["answer_off_rubric"])
            continue
        # A case the review cannot be asked of, or not in time, is unreadable by its code; whatever else the review
        # raised is unanswered, so that one case's fault leaves the report whole, for `verdict` to weigh.
        try:
            result = review(case)
        except Stop as stop:
            assessed[entry["id"]] = ("unreadable", [stop.code if stop.code in eval_result_codes() else "unanswered"])
            if stop.code not in eval_result_codes() and isinstance(stop.code, str) and WORD.fullmatch(stop.code):
                causes[entry["id"]] = {"stop": stop.code}
            continue
        except Exception as err:
            assessed[entry["id"]] = ("unreadable", ["unanswered"])
            causes[entry["id"]] = dict(cause_of(err), **seen_of(review))
            continue
        except BaseException as err:
            interrupted = True
            assessed[entry["id"]] = ("unreadable", ["unanswered"])
            causes[entry["id"]] = cause_of(err)
            continue
        if isinstance(result, dict) and isinstance(result.get("usage"), dict):
            usages[entry["id"]] = result["usage"]
        if results is not None:
            results[entry["id"]] = result
        if isinstance(result, dict) and result.get("status") == "failed" and result.get("reason") in ENGINE_FAULTS:
            # One the vendor or the network failed, still after its retries, is told from the Engine's other faults and
            # from a model that ran out (issue 615); it is the Engine's, and no answer of the reviewer's, all the same.
            code = "vendor_unavailable" if transient(result, getattr(review, "seen", None)) else result["reason"]
            assessed[entry["id"]] = ("unreadable", [code])
            causes[entry["id"]] = seen_of(review)
            continue
        said = eval_result.score(case, result)
        # What the scorer says is codes of the report's enum: nothing of a case's content, and no word of the model's. A
        # case's kind is not worth hiding, and a run cannot be read without them (decision 0120). On a development set
        # the surplus bound is told and fails no case, until its bar is measured again under the bound (issue 582); a
        # gate set's fails as the scorer says (issue 610).
        told = said["verdict"]
        if told == "fail" and said["reasons"] and set(said["reasons"]) <= set(eval_result.SURPLUS) and not gate_set(found):
            told = PASS
        assessed[entry["id"]] = (told, said["reasons"])
        if said.get("at_alternate") is True:
            alternates.add(entry["id"])
        if said.get("surplus_gating"):
            surplus[entry["id"]] = said["surplus_gating"]
    return assessed


def eval_result_codes() -> set:
    """Every reason `eval-report/1` may carry, read from its schema."""
    known = eval_result.schemas(ROOT)
    return set(known["eval-report"]["properties"]["cases"]["items"]["properties"]["reasons"]["items"]["enum"])


def _expected(found: dict, place: pathlib.Path):
    """`{id: what it expects}` of the set's cases, as fetched into the scratch, or None where a case was not read, or its
    answer is no kind: such a run fails by that case."""
    expected = {}
    for entry in found["cases"]:
        try:
            case = _read(place / "cases", "%s.json" % entry["id"])
        except Stop:
            return None
        said = case.get("expected") if isinstance(case, dict) else None
        kind = kind_of(said.get("verdict")) if isinstance(said, dict) else None
        # An opening's verdict counts in a set of openings alone, and a review's in a review's (issue 2535).
        if kind is None or (said["verdict"] in OPENINGS) != (found.get("intent") == "open-pull-request"):
            return None
        expected[entry["id"]] = said
    return expected


OPENINGS = ("contract", "refused")   # the verdicts an opening's case may expect (schemas/eval-case.schema.json)


def kind_of(verdict):
    """The kind a case counts under, by the verdict it expects, or None for any other. A criterion set aside for a
    standing Finding, `not_applicable`, and an opening's contract count on the recall side, `finding`; an opening's
    refusal is `met` (decision 0228, issue 2535). None expects a Finding, so no floored criterion or blocking rule reads it."""
    if not isinstance(verdict, str):
        return None
    if verdict in OPENINGS:
        return "finding" if verdict == "contract" else "met"
    return verdict if verdict in KINDS else "finding" if verdict == eval_result.ASIDE else None


def kinds_of(found: dict, place: pathlib.Path):
    """`{id: kind}` of the set's cases, or None where `_expected` can say nothing."""
    expected = _expected(found, place)
    return None if expected is None else {case: kind_of(said["verdict"]) for case, said in expected.items()}


def criteria_of(found: dict, place: pathlib.Path):
    """`{criterion: [id, ...]}` of each criterion the gate set floors, `criterion_bars_of`, with the cases that expect a
    Finding on it, read from each fetched case as `kinds_of` reads each kind (issue 692): its recall, so that a reviewer
    blind to it cannot clear it by raising nothing on the cases that expect none. No criterion the set does not floor is
    counted, and no case's text names one. None where `_expected` can say nothing."""
    expected = _expected(found, place)
    if expected is None:
        return None
    return {name: [case for case, said in expected.items() if said["verdict"] == "finding" and said.get("criterion") == name]
            for name in sorted(criterion_bars_of(found))}


def floor_short(found: dict, place: pathlib.Path) -> bool:
    """Whether a criterion the set floors has fewer than FLOOR_LEAST cases that expect a Finding on it, or the cases that
    expect a Finding on no floored criterion, which the kind's count less the floors' tells, are some but fewer: either
    count would tell a case's verdict, so the dispatch stops before anything is asked (issue 692; the security read).
    False where the cases cannot be read, as that run fails by them, and for a set that floors nothing."""
    floored, expected = criteria_of(found, place), _expected(found, place)
    if not floored:
        return False
    # The rest is of the kind as the report counts it, a case set aside for a standing Finding among them (decision
    # 0228): the count published is the kind's, so a few of those beside the floors would tell their verdicts too.
    rest = len([s for s in expected.values() if kind_of(s["verdict"]) == "finding"]) - sum(len(c) for c in floored.values())
    return any(len(cases) < FLOOR_LEAST for cases in floored.values()) or 0 < rest < FLOOR_LEAST


def cells_of(found: dict, place: pathlib.Path):
    """The cells of the groups a gate set's report counts, for its sealed ledger alone: each a kind, for the cases that
    expect a Finding the criterion the set floors or none of them, natural or not, how many cases it holds, and whether
    those are a few, some but fewer than ORIGIN_LEAST. Where two groups overlap in a cell of a few cases, their counts'
    difference tells those few (issue 695). Nothing of it is public: a word that every cell is whole, beside the counts
    a report gives and the manifest's marks by id, can tell which cases a floored criterion's are (decision 0220). Nor
    does its length tell anything, since a sealed ledger's size is public: every cell the manifest's shape allows is
    listed, one of no case among them, each count at the width of the set's own and each flag one digit. It stops
    nothing. None where `_expected` can say nothing, and for a set that is no gate set's, which counts no group."""
    expected = _expected(found, place) if gate_set(found) else None
    if expected is None:
        return None
    floors, natural, cells = criterion_bars_of(found), {e["id"] for e in found["cases"] if e.get("natural") is True}, {}
    for case, said in expected.items():
        floored = next((name for name in floors if said["verdict"] == "finding" and said.get("criterion") == name), None)
        cell = (kind_of(said["verdict"]), floored, case in natural)
        cells[cell] = cells.get(cell, 0) + 1
    width, listed = len(str(found["count"])), []
    for kind, floored in [("finding", None)] + [("finding", name) for name in sorted(floors)] + [("met", None)]:
        for marked in (False, True):
            many = cells.get((kind, floored, marked), 0)
            listed.append({"kind": kind, "criterion": floored, "natural": marked, "cases": "%0*d" % (width, many),
                           "few": int(0 < many < ORIGIN_LEAST)})
    return listed


def split_ok(found: dict, place: pathlib.Path):
    """Whether the set's cases hold `kind_least_of` of each kind and, but for a gate set, BLOCKING_LEAST that expect a
    blocking Finding: one word of the whole set, never how many of any: the gate needs no more (decision 0120). None where
    `kinds_of` can say nothing."""
    kinds = kinds_of(found, place)
    if kinds is None:
        return None
    # A gate set brings its own least of each kind, and the blocking word closes nothing (decision 0150): one grading only
    # what no check holds may hold no blocking case, and would otherwise be short on every run (issue 691).
    return min(list(kinds.values()).count(kind) for kind in KINDS) >= kind_least_of(found) \
        and (gate_set(found) or len(blocking_cases(found, _expected(found, place))) >= BLOCKING_LEAST)


def _clears(passed: int, of: int, bar: tuple) -> bool:
    """Whether `passed` of `of` is at least the fraction `bar`, in whole numbers, so that exactly on it clears."""
    return passed * bar[1] >= of * bar[0]


def least_passed(count: int, least: int, bars: dict = None) -> int:
    """The fewest of `count` cases a set can have passed with each kind on its bar, `bars` or BAR_OF_A_KIND, and holding
    `least` cases at least, over every split of the cases between the two kinds that does (decision 0150): as each
    kind's fewest is rounded up, a split between the ends can ask fewer than either end (Codex's read of issue 613). A
    set too small to hold `least` of each kind is read with no least."""
    bars = BAR_OF_A_KIND if bars is None else bars
    least = least if count >= least * len(KINDS) else 0
    on = lambda bar, cases: -(-cases * bar[0] // bar[1])        # the fewest of `cases` that clear `bar`, in whole numbers
    finding, met = KINDS
    return min(on(bars[finding], cases) + on(bars[met], count - cases) for cases in range(least, count - least + 1))


def is_pass(said: tuple) -> bool:
    """Whether a case's `(verdict, codes)` is a pass: its verdict, and no code but the surplus bound's, which on a
    development set is told and fails no case (issue 582)."""
    return said[0] == PASS and set(said[1]) <= set(eval_result.SURPLUS)


def kinds_pass(found: dict, place: pathlib.Path, assessed: dict):
    """`{kind: whether at least its bar, `bars_of`, of its cases passed}`, read where the cases are: one word for each, never
    how many (decisions 0120 and 0150). None where `kinds_of` can say nothing. A kind with no case has nothing to fail: `split_ok`
    holds that."""
    kinds = kinds_of(found, place)
    if kinds is None:
        return None
    said = {}
    for kind in KINDS:
        cases = [case for case, its in kinds.items() if its == kind]
        passed = [case for case in cases if is_pass(assessed[case])]
        said[kind] = _clears(len(passed), len(cases), bars_of(found)[kind])
    return said


def _blocking_criteria(role) -> set:
    """The criteria of the rubric `role` reviews by whose Finding is blocking; none where it cannot be read, as a case is
    then off it and is not asked."""
    try:
        rubric = json.loads((ROOT / "config" / ("rubric-%s.json" % role)).read_text())
        return {c["id"] for c in rubric["criteria"] if c["severity_if_violated"] == BLOCKING}
    except (OSError, ValueError, KeyError, TypeError):
        return set()


def blocking_cases(found: dict, expected: dict) -> list:
    """The cases that expect a blocking Finding: by what a case states or by what the rubric gives its criterion, so that
    one off its rubric cannot leave the rule by stating less (decision 0120)."""
    criteria = _blocking_criteria(found.get("role"))
    return [case for case, said in expected.items() if isinstance(said.get("finding"), dict)
            and (said["finding"].get("severity") == BLOCKING or said.get("criterion") in criteria)]


def blocking_pass(found: dict, place: pathlib.Path, assessed: dict):
    """Whether every case that expects a blocking Finding passed, read where the cases are: one word, never how many, which
    the judge's line says and which closes nothing by itself (decision 0150). True of a set with none, which `split_ok`
    closes on for a development set and not for a gate set (issue 691). None where `_expected` can say nothing."""
    expected = _expected(found, place)
    if expected is None:
        return None
    return all(is_pass(assessed[case]) for case in blocking_cases(found, expected))


def used(usage) -> dict:
    """What a Result's `usage` says a case used, as the report holds it: its turns, its cost in USD and its seconds, each
    a number or, for the first two, none where the CLI reported none; NOT_ASKED where it is no usage (issue 616)."""
    if not isinstance(usage, dict):
        return dict(NOT_ASKED)
    turns, cost, seconds = usage.get("turns"), usage.get("cost_usd"), usage.get("seconds")
    number = lambda value: isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= value < float("inf")
    return {"turns": turns if type(turns) is int and turns >= 0 else None, "cost_usd": cost if number(cost) else None,
            "seconds": seconds if number(seconds) else 0}


def models(usages: dict) -> list:
    """Each model a case's CLI said answered it, by the id it gave, not the configured name: one, where the run is
    whole (issue 616)."""
    named = [u.get("answering_model") for u in usages.values() if isinstance(u, dict)]
    # Held to an id before any is compared, so that one of another shape is left out, not raised on (Astra).
    return sorted({m for m in named if isinstance(m, str) and MODEL.fullmatch(m)})


def identity(root: pathlib.Path, role: str) -> dict:
    """The sha256 of the Role's prompt and of its rubric at the commit checked out, the files `harness/run.instructions`
    tells the model, or None of one that is not there (issue 616)."""
    def digest(path: pathlib.Path):
        try:
            return hashlib.sha256(path.read_bytes()).hexdigest()
        except OSError:
            return None
    return {"prompt_sha256": digest(root / "roles" / role / "prompt.md"),
            "rubric_sha256": digest(root / "config" / ("rubric-%s.json" % role))}


def report(kept: dict, found: dict, assessed: dict, held: bool = None, kinds: dict = None, blocking: bool = None,
           causes: dict = None, alternates: set = None, surplus: dict = None, usages: dict = None,
           ran: dict = None, retried: dict = None) -> dict:
    """The `eval-report/1` of this run: the plan's Release, commit and set, the models the CLI said answered and the
    prompt and rubric by `ran`, `identity`'s, each case by id and hash, in the manifest's order, with its verdict and
    codes, what it used and, where one was found, its cause, its mark where it passed at an alternate place alone
    (decision 0143), how many gating Findings it drew away from every place (issue 610), and how many times it was asked
    again after the vendor or the network failed it, where it was (issue 615); whether the set holds
    `split_ok`'s kinds, whether each cleared its bar, and whether every case that expects a blocking Finding passed."""
    causes, alternates, surplus, usages, retried = causes or {}, alternates or set(), surplus or {}, usages or {}, retried or {}
    ran = ran or {"prompt_sha256": None, "rubric_sha256": None}
    cases = [dict({"id": e["id"], "sha256": e["sha256"], "verdict": assessed[e["id"]][0], "reasons": assessed[e["id"]][1],
                   "usage": used(usages.get(e["id"]))},
                  **({"cause": causes[e["id"]]} if causes.get(e["id"]) else {}),
                  **({"at_alternate": True} if e["id"] in alternates and assessed[e["id"]] == (PASS, []) else {}),
                  **({"surplus_gating": surplus[e["id"]]} if surplus.get(e["id"]) else {}),
                  **({"retried": retried[e["id"]]} if retried.get(e["id"]) else {}))
             for e in found["cases"]]
    return {"schema": "eval-report/1", "release": kept["release"], "commit": kept["commit"], "role": found["role"],
            "intent": found["intent"], "set": dict(kept["set"]), "models": models(usages),
            "prompt_sha256": ran["prompt_sha256"], "rubric_sha256": ran["rubric_sha256"], "cases": cases,
            "passed": len([c for c in cases if c["verdict"] == PASS]), "split_ok": held, "kinds_pass": kinds, "blocking_pass": blocking}


def wilson(passed: int, of: int) -> dict:
    """The Wilson interval at 95% of `passed` of `of`, each end to four places, so that a report's can be held to its
    counts exactly; the whole of [0, 1] for no case."""
    if of == 0:
        return {"low": 0.0, "high": 1.0}
    share, z2 = passed / of, Z * Z
    centre, spread = share + z2 / (2 * of), Z * (share * (1 - share) / of + z2 / (4 * of * of)) ** 0.5
    return {"low": round(max(0.0, (centre - spread) / (1 + z2 / of)), 4),
            "high": round(min(1.0, (centre + spread) / (1 + z2 / of)), 4)}


def ledger_of(kept: dict, found: dict, assessed: dict, causes: dict, alternates: set, results: dict,
              surplus: dict = None, usages: dict = None, ahead: tuple = None, retried: dict = None,
              cells: list = None) -> dict:
    """The `eval-ledger/1` of a gate set's run: each case as `report` would list it, whether it is natural, and the Result
    the review returned for it, under a salt drawn for this run alone, so that its hash in the report tells nothing of
    what it holds; and each case asked first the same way, but for whether it is natural, from `ahead`, `(assessed,
    causes, usages, results, alternates, surplus)` of them (issue 613); each marked where it was asked again, by `retried`
    (issue 615). And `cells`, what `cells_of` says of the set, which is told here and nowhere public (decision 0220). It
    stays in the scratch for `seal`, and is never uploaded but sealed (issue 612)."""
    # Each case asked first with its marks, at an alternate place alone or drawing gating Findings away (Muse's read of
    # #646), as the set's are listed.
    asked, told, spent, answers, beside, away = ahead or ({}, {}, {}, {}, set(), {})
    first = [dict(case, **({"result": answers[case["id"]]} if case["id"] in answers else {}))
             for case in report(kept, dict(found, cases=kept.get("preflight", [])), asked, causes=told,
                                alternates=beside, surplus=away, usages=spent, retried=retried)["cases"]]
    natural = {e["id"]: e.get("natural") is True for e in found["cases"]}
    cases = [dict(case, natural=natural[case["id"]], **({"result": results[case["id"]]} if case["id"] in results else {}))
             for case in report(kept, found, assessed, causes=causes, alternates=alternates, surplus=surplus,
                                   usages=usages, retried=retried)["cases"]]
    return {"schema": "eval-ledger/1", "salt": os.urandom(16).hex(), "release": kept["release"], "commit": kept["commit"],
            "role": found["role"], "intent": found["intent"], "set": dict(kept["set"]), "cases": cases, "preflight": first,
            "cells": cells}


# What a gate set's report sums of its Results' usage: each a count, and the cost in dollars.
SUMMED = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens", "turns")


def usage_of(results: dict) -> dict:
    """What the Results the review returned spent, summed: how many said, each count, the cost and the seconds. A Result
    whose usage is not whole is left out of every sum, and of the count."""
    said = dict({field: 0 for field in SUMMED}, answered=0, cost_usd=0.0, seconds=0.0)
    for result in results.values():
        usage = result.get("usage") if isinstance(result, dict) else None
        if not isinstance(usage, dict) or not all(type(usage.get(f)) is int and usage[f] >= 0 for f in SUMMED) or \
                not all(type(usage.get(f)) in (int, float) and usage[f] >= 0 for f in ("cost_usd", "seconds")):
            continue
        said["answered"] += 1
        for field in SUMMED + ("cost_usd", "seconds"):
            said[field] += usage[field]
    return dict(said, cost_usd=round(said["cost_usd"], 6), seconds=round(said["seconds"], 3))


def engine_of(role: str) -> dict:
    """What answered, as the checkout pins it: the Engine and its model, and the sha256 of the Role's instructions and of
    its rubric, each null where it cannot be read."""
    try:
        pinned = json.loads((ROOT / "config" / "harness.json").read_text())["engine"]
        name, version, model = pinned["name"], pinned["version"], pinned["model"]
    except (OSError, ValueError, KeyError, TypeError):
        name = version = model = None
    return dict({"name": name, "version": version, "model": model}, **identity(ROOT, role))


def faults_of(assessed: dict) -> list:
    """Each code of a case not read, by how many cases gave it: never which."""
    codes = [code for verdict_of, reasons in assessed.values() if verdict_of == "unreadable" for code in reasons]
    return [{"code": code, "count": codes.count(code)} for code in sorted(set(codes))]


def preflight_stops(ahead: dict) -> bool:
    """Whether the cases a gate set's dispatch asked first stop it before any of the set's own is asked: one of them
    stopped by the Engine or the run, or none passed, as a scorer that fails every case would have it (issue 613). One
    the reviewer missed, beside others it passed, is the reviewer's, and the preflight weighs no reviewer."""
    return any(set(reasons) & set(ENGINE_FAULTS + RUN_FAULTS) for _, reasons in ahead.values()) \
        or not any(said == (PASS, []) for said in ahead.values())


def aggregate(kept: dict, found: dict, assessed: dict, place: pathlib.Path, results: dict, ledger: bytes,
              usages: dict = None, ahead: dict = None, retried: dict = None) -> dict:
    """The `eval-aggregate/1` of a gate set's run: counts alone, with no case id, per-case verdict or a case's code (issue
    612). How many passed; of each kind, its cases, its passes and their Wilson interval, null where `kinds_of` can say
    nothing; the natural cases and those that are not, apart; each code of a case not read, by how many; the usage
    summed; what answered, as the checkout pins it and as `models` says of `usages` (issue 616); the bars applied; the
    words `verdict` reads; the cases asked first, `ahead`, counted apart; how many of the set's cases were asked again
    after the vendor or the network failed them (issue 615); and the ledger's salted sha256, beside which `seal` writes
    its ciphertext's. Raw counts, so that reports on one commit can be pooled (issue 613)."""
    ahead, retried = ahead or {}, retried or {}
    passed = {case for case, said in assessed.items() if said == (PASS, [])}
    kinds = kinds_of(found, place)
    counted = None if kinds is None else {
        kind: {"cases": n, "passed": p, "interval": wilson(p, n)}
        for kind, n, p in ((k, list(kinds.values()).count(k), len([c for c in passed if kinds[c] == k])) for k in KINDS)}
    floored = None if counted is None else criteria_of(found, place)
    by_criterion = None if floored is None else {
        name: {"cases": len(cases), "passed": len(set(cases) & passed), "interval": wilson(len(set(cases) & passed), len(cases))}
        for name, cases in floored.items()}
    natural = {e["id"] for e in found["cases"] if e.get("natural") is True}
    origin = {"natural": natural, "constructed": {e["id"] for e in found["cases"]} - natural}
    return {"schema": AGGREGATE, "release": kept["release"], "commit": kept["commit"], "role": found["role"],
            "intent": found["intent"], "set": dict(kept["set"]), "passed": len(passed), "kinds": counted,
            "criteria": by_criterion,
            "origin": {name: {"cases": len(ids), "passed": len(ids & passed)} for name, ids in origin.items()},
            "faults": faults_of(assessed), "retried": len([e for e in found["cases"] if retried.get(e["id"])]),
            "preflight": {"cases": len(ahead), "passed": len([s for s in ahead.values() if s == (PASS, [])]),
                          "faults": faults_of(ahead)},
            "usage": usage_of(results), "engine": engine_of(found["role"]), "models": models(usages or {}),
            "bars": {kind: list(bars_of(found)[kind]) for kind in KINDS}, "kind_least": kind_least_of(found),
            "criterion_bars": {name: list(bar) for name, bar in criterion_bars_of(found).items()},
            "split_ok": split_ok(found, place), "kinds_pass": kinds_pass(found, place, assessed),
            "blocking_pass": blocking_pass(found, place, assessed),
            "ledger": {"salted_sha256": hashlib.sha256(ledger).hexdigest()}}


def _judged(document: dict, found: dict, digest: str, commit: str, release: str):
    """The code that says a report is of another commit, Release or set than the one judged, or None."""
    if document["commit"] != commit:
        return "another_commit"
    if document["release"] != release:
        return "another_release"
    if (document["role"], document["intent"], document["set"]) != \
            (found["role"], found["intent"], {"count": found["count"], "sha256": digest}):
        return "another_set"
    if found["count"] == 0:
        return "eval_set_empty"
    return None


def aggregate_verdict(document, found: dict, digest: str, commit: str, release: str) -> str:
    """`verdict`'s word on a gate set's report: `pass` only for an `eval-aggregate/1` of this set on this commit for
    this Release, sealed, with no fault of the Engine or the run, whose counts add up to the set's and to its own words,
    held to the set's bars, `bars_of`, and each kind's bar cleared (decision 0150); otherwise the one code that says why not.
    Its preflight is counted to the set's, and one that `preflight_stops` is `preflight_failed`, whatever came after it
    (issue 613)."""
    if _errors(document, "eval-aggregate"):
        return "report_unreadable"
    judged = _judged(document, found, digest, commit, release)
    if judged is not None:
        return judged
    codes, ahead = [fault["code"] for fault in document["faults"]], document["preflight"]
    first = [fault["code"] for fault in ahead["faults"]]
    if any(len(set(said)) != len(said) or not set(said) <= eval_result_codes() for said in (codes, first)):
        return "count_differs"
    if ahead["cases"] != len(found["preflight"]) or ahead["passed"] + sum(f["count"] for f in ahead["faults"]) > ahead["cases"]:
        return "count_differs"
    if set(first) & set(ENGINE_FAULTS + RUN_FAULTS) or ahead["passed"] == 0:
        return "preflight_failed"
    if set(codes) & set(ENGINE_FAULTS):
        return "engine_fault"
    if set(codes) & set(RUN_FAULTS):
        return "run_fault"
    # Each count is the job's: the natural cases are the manifest's, the passes are the report's own, and no case is
    # both passed and not read. A report whose counts do not add up is not the job's.
    natural, origin, passed = len([e for e in found["cases"] if e.get("natural") is True]), document["origin"], document["passed"]
    if (origin["natural"]["cases"], origin["constructed"]["cases"]) != (natural, found["count"] - natural) \
            or origin["natural"]["passed"] + origin["constructed"]["passed"] != passed \
            or any(o["passed"] > o["cases"] for o in origin.values()) \
            or passed + sum(fault["count"] for fault in document["faults"]) > found["count"] \
            or document["retried"] > found["count"]:
        return "count_differs"
    kinds, words, bars, least = document["kinds"], document["kinds_pass"], bars_of(found), kind_least_of(found)
    if (kinds is None) != (words is None):
        return "count_differs"
    # Where no kind could be read, the job says nothing of the split or of the blocking cases either.
    if kinds is None and (document["split_ok"] is not None or document["blocking_pass"] is not None):
        return "count_differs"
    if kinds is not None and (
            sum(kinds[k]["cases"] for k in KINDS) != found["count"] or sum(kinds[k]["passed"] for k in KINDS) != passed
            or any(kinds[k]["passed"] > kinds[k]["cases"] or kinds[k]["interval"] != wilson(kinds[k]["passed"], kinds[k]["cases"])
                   for k in KINDS)
            or words != {k: _clears(kinds[k]["passed"], kinds[k]["cases"], bars[k]) for k in KINDS}
            or (document["split_ok"] is True and min(kinds[k]["cases"] for k in KINDS) < least)):
        return "count_differs"
    # The criteria counted are the ones the set floors, each of FLOOR_LEAST cases that expect a Finding at least, within
    # the cases, passes and failures of that kind, as each case expects one criterion; where no kind could be read, none could be
    # counted (issue 692).
    criteria, floors = document["criteria"], criterion_bars_of(found)
    if (criteria is None) != (kinds is None) or criteria is not None and (
            set(criteria) != set(floors)
            or sum(c["passed"] for c in criteria.values()) > kinds["finding"]["passed"]
            # Nor do the floors fail more than the kind: what passes beyond them is held within what lies beyond them.
            or sum(c["cases"] - c["passed"] for c in criteria.values()) > kinds["finding"]["cases"] - kinds["finding"]["passed"]
            or any(c["cases"] < FLOOR_LEAST or c["passed"] > c["cases"] or c["interval"] != wilson(c["passed"], c["cases"])
                   for c in criteria.values())
            # What the kind holds beyond the floors is published too, by subtraction: none, or FLOOR_LEAST at least.
            or criteria and 0 < kinds["finding"]["cases"] - sum(c["cases"] for c in criteria.values()) < FLOOR_LEAST):
        return "count_differs"
    if document["bars"] != {kind: list(bars[kind]) for kind in KINDS} or document["kind_least"] != least \
            or document["criterion_bars"] != {name: list(bar) for name, bar in floors.items()}:
        return "bars_differ"
    if passed < least_passed(found["count"], least if document["split_ok"] is True else 0, bars) \
            or (words is not None and not all(words.values())):
        return "case_failed"
    if document["split_ok"] is not True or kinds is None or document["blocking_pass"] is None:
        return "eval_split_short"
    return PASS


def pooled(documents: list) -> dict:
    """What the gate set's reports on one commit say together: each kind's cases and passes summed over every report,
    the passes summed, and the blocking word true only where every report's is (issue 613). Each must be one
    `aggregate_verdict` has held whole, with its kinds read."""
    return {"kinds": {kind: {field: sum(d["kinds"][kind][field] for d in documents) for field in ("cases", "passed")}
                      for kind in KINDS},
            "passed": sum(d["passed"] for d in documents),
            "criteria": {name: {field: sum(d["criteria"][name][field] for d in documents) for field in ("cases", "passed")}
                         for name in documents[0]["criteria"]} if documents else {},
            "blocking_pass": all(d["blocking_pass"] is True for d in documents)}


def pooled_verdict(documents: list, found: dict, digest: str, commit: str, release: str) -> str:
    """The gate's word on a gate set from every dispatch on the commit that the gate counted, each report in
    `documents` (issue 613): `pass` only where there are POOL_LEAST at least, each is this set's report on this commit
    for this Release held whole by `aggregate_verdict`, and each kind's cases, summed over all of them, clear its bar.
    A report the job could not read, or one of a run the Engine or the Factory stopped, or its preflight did, closes the
    gate as a faulted dispatch, `eval_dispatch_faulted`; one whose own run fell under the bar is pooled, as the bar is the pool's. The
    blocking word closes nothing (decision 0150)."""
    if len(documents) < POOL_LEAST:
        return "eval_pool_short"
    said = [aggregate_verdict(document, found, digest, commit, release) for document in documents]
    if set(said) & {"report_unreadable", "engine_fault", "run_fault", "preflight_failed"}:
        return "eval_dispatch_faulted"
    closed = [code for code in said if code not in (PASS, "case_failed")]
    if closed:
        return closed[0]
    # The split held in each, and so each kind was read (`aggregate_verdict` holds that), or the pool has no kinds to sum.
    if any(d["split_ok"] is not True or d["blocking_pass"] is None for d in documents):
        return "eval_split_short"
    # Every report is of one set, so each counts the same criteria, each with the same cases (issue 692).
    if any({n: c["cases"] for n, c in d["criteria"].items()} != {n: c["cases"] for n, c in documents[0]["criteria"].items()}
           for d in documents):
        return "count_differs"
    together, bars = pooled(documents), bars_of(found)
    if not all(_clears(together["kinds"][k]["passed"], together["kinds"][k]["cases"], bars[k]) for k in KINDS):
        return "case_failed"
    # Each criterion the set has a floor for clears it, summed over the pool, whatever the kinds' bars say.
    if not all(_clears(together["criteria"][name]["passed"], together["criteria"][name]["cases"], bar)
               for name, bar in criterion_bars_of(found).items()):
        return "criterion_failed"
    return PASS


def verdict(document, found: dict, digest: str, commit: str, release: str) -> str:
    """`pass` only for the report of this set on this commit for this Release, with a case at least, every case the
    manifest names once by its id and hash, no case stopped by a fault of the Engine or the run, and each kind's
    BAR_OF_A_KIND of its cases passed (decision 0150); otherwise the one code that says why not.
    The Release's gate reads the report it downloads with this function too (the ruling on issue 197, 4″). A gate set's
    report is `aggregate_verdict`'s to judge, and a report of the other kind than its set's is `report_of_another_kind`."""
    said = document.get("schema") if isinstance(document, dict) else None
    if said in (AGGREGATE, "eval-report/1") and (said == AGGREGATE) != gate_set(found):
        return "report_of_another_kind"
    if gate_set(found):
        return aggregate_verdict(document, found, digest, commit, release)
    if _errors(document, "eval-report"):
        return "report_unreadable"
    judged = _judged(document, found, digest, commit, release)
    if judged is not None:
        return judged
    named = sorted((c["id"], c["sha256"]) for c in found["cases"])
    if sorted((c["id"], c["sha256"]) for c in document["cases"]) != named:
        return "cases_differ"
    if any(set(c["reasons"]) & set(ENGINE_FAULTS) for c in document["cases"]):
        return "engine_fault"
    if any(set(c["reasons"]) & set(RUN_FAULTS) for c in document["cases"]):
        return "run_fault"
    # A case is passed by its verdict and no code but the surplus bound's (issue 582), and any other names what became of
    # it, as the job writes them; the report's own count must agree, or it is not the job's.
    passed = len([c for c in document["cases"] if c["verdict"] == PASS])
    if any((c["verdict"] == PASS) == bool(set(c["reasons"]) - set(eval_result.SURPLUS)) for c in document["cases"]) \
            or document["passed"] != passed:
        return "count_differs"
    # A case marked as passed at an alternate place alone is a pass (decision 0143).
    if any(c.get("at_alternate") and c["verdict"] != PASS for c in document["cases"]):
        return "count_differs"
    # Each kind is held to its own bar, where the cases are. The set's share is held only to the fewest passes a set
    # whose kinds each cleared could hold, of KIND_LEAST each where the report says the split held, so that a report
    # whose words its own cases cannot bear is not passed. A blocking case not passed closes nothing by itself (decision
    # 0150).
    kinds, blocking = document["kinds_pass"], document["blocking_pass"]
    if passed < least_passed(found["count"], KIND_LEAST if document["split_ok"] is True else 0) \
            or (kinds is not None and not all(kinds.values())):
        return "case_failed"
    if document["split_ok"] is not True or kinds is None or blocking is None:
        return "eval_split_short"
    return PASS


def score(env: dict, root: pathlib.Path, workspace: pathlib.Path, review) -> str:
    """The `run` step's work, given the review Intent as `review`: every case assessed, and the report written where
    the upload finds it, whatever the verdicts, so that a set that fails is uploaded too and `judge` fails the run."""
    kept, found, place = _planned(env, root, workspace)
    try:
        causes = _read(place, "fetch-causes.json")
    except Stop:
        causes = {}
    causes = dict(causes) if isinstance(causes, dict) else {}
    alternates, surplus, usages = set(), {}, {}
    if gate_set(found):
        review = unhanded(review)
        return written_out(workspace, found,
                           *gate_scored(kept, found, place, review, causes, alternates, surplus, usages))
    assessed = assess(found, _read(place, "fetched.json"), place, review, causes, alternates, surplus, usages)
    written = report(kept, found, assessed, split_ok(found, place), kinds_pass(found, place, assessed),
                     blocking_pass(found, place, assessed), causes, alternates, surplus, usages,
                     identity(root, found["role"]), getattr(review, "retried", None))
    return written_out(workspace, found, assessed, written)


def unhanded(review):
    """`review` for a gate set, which measures a review with the hand-over off: a case that carries recorded reads is
    not its case, and is not asked (issue 948)."""
    def gated(case):
        if isinstance(case, dict) and "advisory" in case:
            raise Stop("not_this_set")
        return review(case)
    gated.seen, gated.retried = getattr(review, "seen", None), getattr(review, "retried", None)
    return gated


def written_out(workspace: pathlib.Path, found: dict, assessed: dict, written: dict) -> str:
    """The report written where the upload finds it, and the step's line of counts."""
    _write(workspace, REPORT, written)
    return "scored %d of %d cases, %d passed" % (len(assessed), found["count"], written["passed"])


def gate_scored(kept: dict, found: dict, place: pathlib.Path, review, causes: dict, alternates: set, surplus: dict,
                usages: dict) -> tuple:
    """`(assessed, report)` of a gate set's run: each case, with its Result, written to the ledger in the scratch, and the
    report of counts alone that binds it (issue 612). The cases its preflight names are asked first, scored apart; where
    `preflight_stops`, none of the set's own is asked, and each is `unanswered` (issue 613)."""
    results, first, spent, answers, beside, away = {}, dict(found, cases=kept["preflight"]), {}, {}, set(), {}
    # What a preflight case's read raised, as `score` reads the set's own, so that the ledger says why it was not read.
    try:
        told = _read(place / PREFLIGHT, "fetch-causes.json")
    except Stop:
        told = {}
    told = dict(told) if isinstance(told, dict) else {}
    ahead = assess(first, _read(place / PREFLIGHT, "fetched.json"), place / PREFLIGHT, review, told, beside, away,
                   usages=spent, results=answers)
    why = {e["id"]: "unanswered" for e in found["cases"]} if preflight_stops(ahead) else _read(place, "fetched.json")
    assessed = assess(found, why, place, review, causes, alternates, surplus, usages, results)
    ledger = (json.dumps(ledger_of(kept, found, assessed, causes, alternates, results, surplus, usages,
                                   (ahead, told, spent, answers, beside, away), getattr(review, "retried", None),
                                   cells_of(found, place)),
                         indent=2, sort_keys=True, allow_nan=False) + "\n").encode("utf-8")
    with open(os.open(within(place, LEDGER), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as out:
        out.write(ledger)
    return assessed, aggregate(kept, found, assessed, place, results, ledger, usages, ahead, getattr(review, "retried", None))


def closed_of(document: dict) -> list:
    """What a report says closed the gate, each kind under its bar, and a blocking case not passed, which does not by
    itself (decision 0150)."""
    closed = ["%s under its bar" % kind for kind, ok in sorted((document["kinds_pass"] or {}).items()) if not ok]
    closed += ["a blocking case not passed"] if document["blocking_pass"] is False else []
    return closed


def answered_by(document: dict, configured: str = None) -> list:
    """The models that answered, where they are not the `configured` one alone (issue 616)."""
    # A run no model answered says so by its codes; one another did names it (the Claude review).
    return (["answered by %s, not the configured %s" % (", ".join(document["models"]), configured)]
            if configured is not None and document.get("models") not in ([], [configured]) else [])


def tally_of_aggregate(document: dict, configured: str = None) -> str:
    """One line of a gate set's report that holds to its schema: how many passed, each code of a case not read by how
    many, how many of its preflight passed and each of their codes (issue 613), what `closed_of` says and what
    `answered_by` does. Counts and codes alone, as the report is."""
    ahead = document["preflight"]
    return "; ".join(["%d of %d passed" % (document["passed"], document["set"]["count"]),
                      ", ".join("%s %d" % (f["code"], f["count"]) for f in document["faults"]) or "no code",
                      ", ".join(["preflight %d of %d passed" % (ahead["passed"], ahead["cases"])]
                                + ["%s %d" % (f["code"], f["count"]) for f in ahead["faults"]])]
                     + closed_of(document) + answered_by(document, configured))


def tally(document: dict, configured: str = None) -> str:
    """One line of a report that holds to its schema: how many cases passed, how many carry each code, each kind under
    its bar, which closes the gate, and a blocking case not passed, which does not by itself (decision 0150), as a share
    alone may not say why, how many passed at an alternate place alone (decision 0143), how many gating Findings
    were put away from every place a case gives (issue 610), and what `answered_by` says (issue 616). A gate set's
    report says as much by its counts (`tally_of_aggregate`)."""
    if document.get("schema") == AGGREGATE:
        return tally_of_aggregate(document, configured)
    codes = [code for case in document["cases"] for code in case["reasons"]]
    alternate = len([case for case in document["cases"] if case.get("at_alternate") and case["verdict"] == PASS])
    away = sum(case.get("surplus_gating", 0) for case in document["cases"])
    closed = closed_of(document)
    # Each cause by what it says, held to its schema like the rest, with how many cases gave it.
    causes = [" ".join("%s=%s" % (k, v) for k, v in sorted(case["cause"].items())) for case in document["cases"] if case.get("cause")]
    return "; ".join(["%d of %d passed" % (document["passed"], len(document["cases"]))
                      + (", %d at an alternate place" % alternate if alternate else "")
                      + (", %d gating away from the place" % away if away else ""),
                      ", ".join("%s %d" % (code, codes.count(code)) for code in sorted(set(codes))) or "no code"] + closed
                     + ["%s %d" % (c, causes.count(c)) for c in sorted(set(causes))] + answered_by(document, configured))


def configured_model(root: pathlib.Path):
    """The model the Release's configuration names, `config/harness.json`'s, or None where it cannot be read."""
    try:
        model = json.loads((root / "config" / "harness.json").read_text(encoding="utf-8"))["engine"]["model"]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return model if isinstance(model, str) and MODEL.fullmatch(model) else None


def judge(env: dict, root: pathlib.Path, workspace: pathlib.Path) -> str:
    """The run's verdict on its own report: `verdict`'s, which must be `pass`."""
    kept, found, _ = _planned(env, root, workspace)
    try:
        with open(within(workspace, REPORT), encoding="utf-8") as f:
            written = json.load(f)
    except (OSError, ValueError):
        raise Stop("report_unreadable") from None
    said = verdict(written, found, kept["set"]["sha256"], env.get("GITHUB_SHA"), kept["release"])
    if said != PASS:
        # Either comes only once `verdict` has held the report to its schema, so what is printed is the enum's codes,
        # whatever wrote the report. A run that clears the bar says the same line, as its cases not passed still count.
        if said in ("engine_fault", "run_fault", "case_failed", "preflight_failed"):
            print(tally(written, configured_model(root)))
        raise Stop(said)
    return tally(written, configured_model(root))


def main(step, *given) -> int:
    """One step of the job, run in the workspace: what it says on success, or its one code on failure, and nothing
    else of its own. Whatever it raised is never printed, since its message could quote a case."""
    try:
        said = step(dict(os.environ), ROOT, pathlib.Path.cwd(), *given)
    except Stop as stop:
        print(stop.code + stop.tally if isinstance(stop.tally, str) and TALLY.fullmatch(stop.tally) else stop.code)
        return 1
    except BaseException:   # a message or a traceback could quote a case or name the home: a code alone, even for an
        print("eval_step_failed")   # interrupt, whose default report would print what it was chained to
        return 1
    print(said)
    return 0


def exit_with(step, *given) -> None:
    sys.exit(main(step, *given))
