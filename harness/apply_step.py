"""The `apply` job's step: one Result written, or refused, through the Role App's own token (#196's ruling 7; decision
0054). `harness/apply.py` decides; this step reads and writes for it.

    python3 -m harness.apply_step NAME ITEM PASS RESULT OUT [ADVICE]

NAME, ITEM and PASS are the Run's three inputs, RESULT the folder its Result was downloaded into, OUT a new folder,
ADVICE the advisory Lenses' Results. The job runs whether `run` and `verify` succeeded or not, so a Run always
leaves its outcome; `NEEDS` is their results; unless both succeeded nothing is read with a key, minted or written,
and the Run ends `environment`, `run_failed` or `verify_failed`. Otherwise, with its Role's App's key, it
mints a token of reads alone for the home repo, finds the pass record by PASS, holds the Result
to the Decision of the Run the run-name names and to the digest `run` reported, `RUN_DIGEST`, and hands `apply` the
item read again through that token (`harness/reread.py`, diffed at the head read; an opening's, undiffed,
`harness/work.py` at its admitted commit), and a mint of the write token its Effects need, and a third to show
advice. Each is revoked before the step ends.
OUT holds `applied.json` and `outcome.json`, which the job's last step uploads."""
from __future__ import annotations

import json
import os
import re
import sys
import time

from adapters import advice as advice_, effects, identity, linked, passes, pull
from adapters.facts import Moved
from adapters.github import Live, Unanswered
from controller import configuration, pass_
from guards import contracted
from harness import apply, bundle, read as read_, reread, run as run_, shared, steps, task, work
from harness.steps import Stop
from kernel.issue import IMPLEMENT, WORK_ITEM as ISSUE

ENVIRONMENT = "factory-apply"     # the one environment the apply job holds keys of (decision 0035)
REVIEWING = "review-change"   # the one Intent whose Run the advisory Lenses read (decision 0224)
LENS = re.compile(r"[a-z]{1,31}")   # a Lens advice/1 can name: no other has a Result
LENSES = 8      # the most applied/1 records
REGULAR = (0o170000, 0o100000)  # a mode's file type, and a regular file's, as `stat.S_ISREG` reads them
DIGESTS = 4096  # the most of `ADVICE_DIGESTS` read: LENSES digests by Lens come to under 1,000
# The seconds of the step after which no advisory check run is begun: one more, three reads of 20 s and the
# revocation still end inside the step's four minutes, so the records are written (decision 0224).
SHOWING = 120


def _ended(run: str, release: str, why: tuple) -> tuple:
    return ({"schema": "applied/1", "run": run, "release": release, "effects": [], "findings": [], "rulings": []},
            {"schema": "outcome/1", "run": run, "release": release, "outcome": why[0], "reason": why[1]})


def change_at(transport, repo: str, number: int, head: str) -> bytes:
    """The bytes of pull request `number`'s diff, read again as the read step reads them, at `head`, the commit its facts
    were read at, or Moved: `apply` builds the Task's diff again from them, and holds a posted Finding to its lines
    (decision 0146)."""
    first = pull.read(transport, repo, number)
    if str(first["head"]["sha"]) != head:
        raise Moved("the pull request moved between its facts and its diff")
    return pull.change(transport, first, pull.base(transport, first)["head"])


def base_at(transport, repo: str, number: int, head: str, draft=False, ready=False) -> str:
    """The base commit of pull request `number`, read at `head`, open on the default branch as a draft with `draft` and
    marked ready with `ready`, or Moved: what a push may not touch is read there (issues 139, 2572)."""
    first = pull.read(transport, repo, number)
    if str(first["head"]["sha"]) != head or draft and not (linked.on_default(first) and first.get("state") == "open"
                                                           and first.get("draft") is True):
        raise Moved("the pull request moved between its facts and its base")
    if ready and not (first.get("state") == "open" and first.get("draft") is False and linked.on_default(first)):
        raise Moved("the pull request moved between its facts and its base")
    return str((first.get("base") or {}).get("sha"))


def needs_met(needs) -> tuple:
    """Why nothing may be written, by what the workflow's `needs` says of `run` and `verify`, or None."""
    try:
        said = json.loads(needs) if isinstance(needs, str) else None
    except ValueError:
        said = None
    if not isinstance(said, dict):
        return "environment", "needs_unreadable"
    for job in ("run", "verify"):
        if not isinstance(said.get(job), dict) or said[job].get("result") != "success":
            return "environment", "%s_failed" % job
    return None


def engine_started(needs):
    """Whether the `run` job's Engine step started, by the outcome the job hands on for it (issue 757), or None.

    GitHub skips the step once a step before it failed, as the CLI's install or the read did: then the Run spent no
    model, and this is False. True for an outcome it gives a step that ran. Anything else, an output missing or not
    one of these, says nothing, and the Run is read as one that may have reached the model."""
    try:
        said = json.loads(needs) if isinstance(needs, str) else None
    except ValueError:
        said = None
    run = said.get("run") if isinstance(said, dict) else None
    outputs = run.get("outputs") if isinstance(run, dict) else None
    engine = outputs.get("engine") if isinstance(outputs, dict) else None
    if engine == "skipped":
        return False
    if engine in ("success", "failure", "cancelled"):
        return True
    return None


def _bytes(base, path: str, most: int):
    """At most `most` bytes of the regular file at `path` inside `base`, itself no link and never waited on, or None."""
    try:
        fd = os.open(steps.inside(base, path), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as f:
            return f.read(most) if os.fstat(fd).st_mode & REGULAR[0] == REGULAR[1] else None
    except (OSError, Stop):
        return None


def _constant(name: str):
    raise ValueError("%s is no value of JSON's" % name)


def digests(said) -> dict:
    """`ADVICE_DIGESTS`: each Lens's digest as the advise step handed it on through the `run` job's outputs, out of reach
    of the Engine's step, which could write the folder; {} for anything else (issue 934)."""
    try:
        given = json.loads(said, parse_constant=_constant) if isinstance(said, str) and len(said) <= DIGESTS else None
    except (ValueError, RecursionError):
        return {}
    return given if isinstance(given, dict) else {}


def advised(base, folder: str, admit: dict, lenses: list, schemas: dict, digest: dict, kept=None):
    """`[{lens, code}]`: each Lens's Result in `folder` `held`, by its digest in `digest`, never a file beside it, or
    why not; None with no folder and no digest (decision 0224, issue 934). A Result held goes in `kept` by Lens."""
    try:
        there = os.path.isdir(steps.inside(base, folder))
    except Stop:
        there = False
    handed = [lens for lens in lenses if isinstance(digest.get(lens), str)]
    # A digest handed on says a reader wrote, so no folder is then advice not delivered, never none asked (issue 1848).
    if not there and not handed:
        return None
    shown = []
    for lens in lenses:
        data = _bytes(base, os.path.join(folder, "advice.%s.json" % lens), advice_.LARGEST + 1)
        try:
            if data is not None and lens not in handed:
                taken, code = None, "advice_no_digest"
            elif data is None and lens in handed:
                taken, code = None, "advice_not_delivered"
            else:
                taken, code = advice_.held(data, digest.get(lens), lens, admit, schemas)
        except Exception:   # NOSONAR whatever one Result raises is that Lens's alone, and the Run's record stands
            taken, code = None, "advice_invalid"
        if taken is not None and kept is not None:
            kept[lens] = taken
        shown.append({"lens": lens, "code": code or "held"})
    return shown


def _read_back(write, transport, lens: str) -> dict:
    """`{code, key}` of one Lens's check run, `shown` only with a key read back that a record can hold, or why not."""
    try:
        back = write(transport, lens)
    except Exception:   # NOSONAR whatever one show raises is that Lens's alone, and the Run's record stands
        return {"code": "not_written"}
    back = back if isinstance(back, dict) else {}
    key = back.get("key")
    if back.get("state") in ("applied", "already_applied") and isinstance(key, str) and effects.STATUS_KEY.fullmatch(key):
        return {"code": "shown", "key": key}
    return {"code": "not_read_back" if back.get("state") in ("sent", "applied", "already_applied") else "not_written"}


def show(advisory: list, why, mint, write, clock, ends) -> list:
    """`advisory` again, each Result held shown through a third token, `mint()`, by `write(transport, lens)`: `shown`
    with its key, or why not (`why`, if given). None is begun past `ends`. An unconfirmed revocation is each Lens's,
    `token_not_revoked`, keys kept (decision 0224)."""
    held = [a["lens"] for a in advisory if a["code"] == "held"]
    if held and why is None and clock() > ends:
        why = "out_of_time"
    if held and why is None:
        try:
            transport, revoke = mint()
        except Exception:   # NOSONAR a token not minted, whatever the reason, is the Lenses' alone
            why = "token_not_minted"
    done = {lens: {"code": why} for lens in held if why}
    if held and why is None:
        try:
            for lens in held:
                done[lens] = {"code": "out_of_time"} if clock() > ends else _read_back(write, transport, lens)
        finally:
            try:
                revoked = revoke()
            except Exception:   # NOSONAR a revocation that raised was not confirmed
                revoked = False
        if revoked is not True:
            done = {lens: dict(d, code="token_not_revoked") for lens, d in done.items()}
    return [dict(a, **done.get(a["lens"], {})) for a in advisory]


def asked_of(config: dict, item) -> dict:
    """The Kernel's configuration `apply` asks again with, as `controller/pass_.py` asks it of the item's type."""
    if isinstance(item, dict) and item.get("type") == ISSUE:
        return dict(pass_.issue_config(config["kernel"]), lifecycle=config["lifecycles"][ISSUE])
    return dict(config["kernel"], lifecycle=config["lifecycles"]["pull_request"])


def _lenses(harness: dict) -> list:
    """The advisory Lenses a record names: each with a reader, as advice/1 can name it, in the configuration's order."""
    readers = harness.get("readers", {})
    return list(dict.fromkeys(lens for lens in harness["advisory"]
                              if lens in readers and LENS.fullmatch(lens)))[:LENSES]


def written(argv: list, environ: dict, base, clock, connect) -> tuple:
    """`(applied/1, outcome/1)` of the Run."""
    name, item, pass_id, found = argv[:4]
    release = steps.release()
    # Loaded for the home repo alone: the Run's App is its Role's.
    config = configuration.load(steps.ROOT, release, "controller")
    home = config["controller"]["home"]["repo"]
    parts = read_.asked(name, item, pass_id, home, config["kernel"].get("author_role"))
    # The issue's Runs `read_.asked` passes: an opening (issue 838), and an implementing one.
    issue_run = parts["item"]["type"] == ISSUE
    implementing = issue_run and parts["intent"] == IMPLEMENT
    # The author Role's fix on a pull request the Factory opened, as `harness/read.py` reads its Task (issue 2572).
    fixing = not issue_run and parts["intent"] == work.FIX and parts["role"] == config["kernel"].get("author_role")
    why = needs_met(environ.get("NEEDS"))
    if why is not None:
        done = _ended(parts["run"], release, why)
        if parts["intent"] == REVIEWING and len(argv) > 5:
            # Nothing is read, held or shown after a job that failed: each Lens's code says so (issue 1848).
            harness = steps.read_json(steps.ROOT, os.path.join("config", "harness.json"))
            failed = [{"lens": lens, "code": "dependency_failed"} for lens in _lenses(harness)]
            done = (dict(done[0], advisory=failed), done[1])
        return done
    # Only a Role App whose key the apply job holds mints (issue 838).
    app = config["apps"].get(parts["role"])
    held_key = app.get("key") if isinstance(app, dict) else None
    if not isinstance(held_key, dict) or held_key.get("environment") != ENVIRONMENT \
            or not isinstance(held_key.get("secret"), str):
        return _ended(parts["run"], release, ("environment", "app_not_in_apply"))
    config = dict(config, app=app)
    key, now = environ.get(held_key["secret"]), int(clock())
    utc = lambda: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(int(clock())))
    # A fix's push reads the grant; `work.fixing` gives the contract writer's no work, so it pushes nothing (issue 2755).
    grants = fixing and parts["role"] != contracted.ROLE
    try:
        reading, revoke = identity.from_key(config["app"], home,
                                            identity.granted(config["app"], config["needs"],
                                                             apply.FIX_READS if grants else
                                                             apply.ISSUE_READS if issue_run else apply.READS, "read"),
                                            key, now, connect)
    except identity.Refused as err:
        return _ended(parts["run"], release, ("environment", str(err)))
    revoked = False
    try:
        try:
            record = passes.find(reading, home, config["controller"]["home"]["branch"],
                                 config["controller"]["workflows"]["poller"], pass_id)
        except Unanswered:
            record = False
        role = steps.read_json(steps.ROOT, os.path.join("roles", "%s.json" % parts["role"]))
        admit = None
        if record is False:
            done = _ended(parts["run"], release, ("environment", "record_unreadable"))
        elif record is None:
            done = _ended(parts["run"], release, ("superseded", "no_decision"))
        elif record.get("release") != release:
            # A Run of another Release than the pass that admitted it: its files are not the ones it was decided under.
            done = _ended(parts["run"], release, ("environment", "release_differs"))
        else:
            try:
                read_.decided(record, parts, config["kernel"]["owner_role"])
                admit = apply.admitted(record, parts["run"], role, [])
            except Stop as stop:
                # A record that is no pass record is the environment's; a Decision of another item, Intent or
                # content than the run-name's is no Decision of this Run.
                why = ("environment", stop.code) if stop.code == "record_unreadable" else ("superseded", "no_decision")
                done = _ended(parts["run"], release, why)
            except task.Refused:
                done = _ended(parts["run"], release, ("superseded", "no_decision"))
        # No more of the Result's file than `verify` reads, through no link (decision 1953).
        data = steps.bounded(base, found, "result.json", shared.RESULT_LARGEST + 1)
        fits = data is not None and len(data) <= shared.RESULT_LARGEST
        result = apply.taken(data, environ.get("RUN_DIGEST")) if fits else None
        held = {}
        fetch = bundle.fetched_from(base, found)

        def read():
            if "item" in held:
                return held["item"]
            if issue_run:
                facts, runs, context, told_ = work.issue(reading, config, parts["item"]["number"], utc(), utc,
                                                         record=record)
                held["told"], head = told_, work.admitted_at(admit)
                if implementing:
                    # Its parent and its contract from that one read, so they agree; none for a draft it did not choose,
                    # which `job` refuses `work_not_given`, as an opening's (decision 2625).
                    held["work"] = work.work(told_, admit, role, config, reading)
                    head = head if held["work"] is None else held["work"]["branch_head"]
                held["item"] = (facts, head, runs, context, lambda: b"")
                return held["item"]
            # A fix's branch, contract and Runs come from this one read, so they agree with the facts (decision 2708).
            if fixing:
                held["told"] = {}
                again = reread.item(reading, config, parts["item"]["number"], utc(), utc, record=record,
                                    told=held["told"])
                facts, head, runs, context = again
            else:
                facts, head, runs, context = reread.item(reading, config, parts["item"]["number"], utc(), utc, record=record)
            # The diff is read when `apply` asks, once every check that needs no diff let the Result through (decision
            # 0146).
            diff = lambda: change_at(reading, config["controller"]["home"]["repo"], parts["item"]["number"], head)
            held["item"] = (facts, head, runs, context, diff)
            return held["item"]

        def mint(wanted):
            return identity.from_key(config["app"], home, wanted, key, int(clock()), connect)

        def holding(asked):
            # A push is held to the base's list, read through the read token, before anything is minted (issue 139); an
            # opening's at the commit admitted, its bundle from its own folder (decision 2533).
            if implementing:
                # At its draft's base, never at that head, which a Role pushed, nor at a branch it was retargeted to
                # since it was listed (decision 0188).
                at = base_at(reading, home, admit["pull_request"], held["item"][1], draft=True)
                return bundle.held(asked, at, reading, home, fetch)
            if issue_run:
                return bundle.held(asked, work.admitted_at(admit), reading, home, fetch)
            if fixing:
                # At its base, an open pull request on the default branch and ready, never at the head a Role pushed.
                return bundle.held(asked, base_at(reading, home, parts["item"]["number"], held["item"][1], ready=True),
                                   reading, home, fetch)
            at = base_at(reading, home, parts["item"]["number"], held["item"][1])
            return bundle.held(asked, at, reading, home)

        harness = steps.read_json(steps.ROOT, os.path.join("config", "harness.json"))
        # Each Lens's Result is held once, before the Result is checked: a review handed the reads may adopt one of
        # their Findings by its id, and the Results it may adopt from are those held, shown or not (issue 1931).
        kept, shown = {}, None
        if admit is not None and admit["intent"] == REVIEWING and len(argv) > 5:
            shown = advised(base, argv[5], admit, _lenses(harness), shared.SCHEMAS,
                            digests(environ.get("ADVICE_DIGESTS")), kept)
        handed = harness.get(task.HAND_OVER) is True

        def write(transport, kind, req):
            head = held["item"][1]
            login = config["app"]["name"] + "[bot]"
            allowed = effects.Allowed(transport, *effects.role_permits(admit["item"], head, "factory / " + parts["role"]))
            return effects.role_write(allowed, admit["item"], kind, req, login)
        # Only an Intent the run job tells a rubric covers one; any other Run is told none (decision 0062, issue 2575).
        reviewing = admit is not None and admit["intent"] in run_.REVIEWING
        told = {"kernel": asked_of(config, admit["item"] if admit is not None else None),
                "rubric": steps.read_json(steps.ROOT, os.path.join("config", "rubric-%s.json" % parts["role"]))
                if reviewing else None,
                "authority": steps.read_json(steps.ROOT, os.path.join("config", "authority.json")),
                "advisory": harness["advisory"],
                "github_run": environ.get("GITHUB_RUN_ID"), "app": config["app"], "needs": config["needs"],
                "adoptable": {lens: {f["id"] for f in r["findings"]} for lens, r in kept.items()} if handed else {},
                # The bound the Task's diff was cut at, so that it is built again as the Run was given it (issue 327).
                "max_diff_characters": config["kernel"]["limits"]["max_diff_characters"]}
        if admit is not None:
            try:
                given = None
                if issue_run and result is not None:
                    # The branch its issue's one read told (issue 838).
                    read()
                    given = held["work"] if implementing else work.work(held["told"], admit, role, config, reading)
                    given = given if given is None else dict(given, fetch=fetch)
                elif fixing and result is not None:
                    # At the head its pass read the facts at, which the Decision was made on (issue 1313), or moved.
                    read()
                    if held["item"][1] != (task.decision_of(record, parts["run"]) or {}).get("read_head"):
                        raise Moved("the pull request moved since its Decision")
                    given = work.fixing(held["told"], admit, role, config, reading)
                    given = None if given is None else dict(given, fetch=fetch)
                done = apply.job(admit, result, read, write, mint, role, told, utc(), held=holding, work=given)
            except Moved:
                # The item changed while it was read again: a change under the Run, never the environment's.
                # A draft read again at another head or base than its issue's one read told is a head that moved.
                moved = "issue_moved" if issue_run and not (implementing and "told" in held) else "head_moved"
                done = _ended(parts["run"], release, ("superseded", moved))
            except Unanswered as err:
                done = _ended(parts["run"], release, ("environment", shared.unread(err)))
            if shown is not None:
                # Shown only on the content admitted, read again, of a Run not superseded (decision 0224).
                why = "item_not_read" if "item" not in held else "superseded" \
                    if held["item"][0]["content_id"] != admit["content_id"] or done[1]["outcome"] == "superseded" \
                    else None
                login = config["app"]["name"] + "[bot]"
                # The third token could write the gating check run too: it reaches GitHub only inside
                # advisory_write's allowlist, and goes nowhere else.
                shown = show(shown, why, lambda: mint(identity.permissions(config["app"], config["needs"],
                                                                           ["create_check_run"])),
                             lambda transport, lens: effects.advisory_write(
                                 transport, admit["item"], held["item"][1], admit["run"], lens, kept[lens],
                                 login), clock, now + SHOWING)
                done = (dict(done[0], advisory=shown), done[1])
    finally:
        revoked = revoke()
    # A read token GitHub did not confirm revoked may still read: the Run is the Factory's to look at.
    if revoked is not True:
        return done[0], dict(done[1], outcome="environment", reason="token_not_revoked")
    return done


def step(argv: list, environ: dict, base, clock=time.time, connect=Live) -> str:
    argv = steps.given(argv, environ, steps.INPUTS, ("result", "applied", "advice"))
    if len(argv) not in (5, 6):
        raise Stop("usage: python3 -m harness.apply_step NAME ITEM PASS RESULT OUT [ADVICE]")
    folder = steps.new_folder(base, argv[4])
    done, ended = written(argv, environ, base, clock, connect)
    started = engine_started(environ.get("NEEDS"))
    if started is not None:
        ended = dict(ended, engine_started=started)
    if shared.errors(done, "applied") or shared.errors(ended, "outcome"):
        raise Stop("records_unreadable")
    steps.write(folder, "applied.json", done)
    steps.write(folder, "outcome.json", ended)
    # The Kernel's reason for not admitting the Run again, a code, is printed with it (issue 2316).
    return "applied, outcome %s" % (ended["outcome"] or "none") + (", reasked %s" % done["reasked"]
                                                                   if "reasked" in done else "")


if __name__ == "__main__":
    steps.exit_with(step, sys.argv[1:], dict(os.environ), os.getcwd())
