"""The release workflow's steps (rulings 4′ and 5′): a step's plan from what was read, and the step itself.

    python3 -m release.move plan < READS
    python3 -m release.move

`plan`: READS, on standard input, is one JSON object: `step`, the step asked (`release/cut.py`'s), `refs`, the refs
`adapters/tags.py` read, and `facts`, the facts of the commit asked about. It opens no path it is given (SonarCloud's
S2083 and S8707). It prints `{"writes": [...]}` and exits 0, or `{"refused": code}` and exits 1, and writes nothing.
Reads that cannot be read are refused, `step_unreadable`.

The step, with no argument, is the release job's one step after the token's mint and the checkout. It is given its
inputs by its environment: `RELEASE_COMMAND` (`cut`, `move`, `rollback`, `promote` or `rollback-stable`),
`RELEASE_VERSION` and `RELEASE_CUT_COMMIT` for a cut (one asked with no version is of the next patch of `next`'s
major; the schedule's, of the newest scheduled eval's commit), `RELEASE_TO` for the rest, and `RELEASE_TOKEN`, the
release App's token. Through that token alone it reads the `factory/` tags, and, but for a rollback, the commit's
facts (`adapters/candidate.py`), and for a promotion `next`'s evidence (`adapters/evidence.py`); plans; sends each
write and reads the tags again after it, once more if need be, stopping at the first not read back on its commit as
the one Release planned. Just before it moves a Channel it reads the tags once more, and stops, `channel_moved`, where
the Channel is no longer where the plan read it: another step, or a person, moved it (decision 0080). A hand move
between that read and the write is not seen, since a ref's update compares nothing; and records a Deployment of each
move of a Channel once read back, in its environment. A rollback reads no fact and passes no gate, so it works while
the Factory is broken. It prints what it did, by codes alone, and exits 0, or 1 with the code that stopped it. Nothing
here reads a file at any tag. Where `RELEASE_EXCHANGES` names a folder, it keeps each exchange in it as
`release/exchanges.py` says, whatever stopped the step, and prints none of it (issue 531).

A promotion and a `rollback-stable` move `stable`, any other step `next`, of the Channels `release/rings.json` declares.
"""
from __future__ import annotations

import json
import pathlib
import sys

from release import current, cut, exchanges, notes, promote

ROOT = pathlib.Path(__file__).resolve().parent.parent
RINGS = ROOT / "release" / "rings.json"
CONTROLLER = ROOT / "config" / "controller.json"
USAGE = "usage: python3 -m release.move plan < READS, or python3 -m release.move"
COMMANDS = ("cut", "move", "rollback", "promote", "rollback-stable")
ON_STABLE = ("promote", "rollback-stable")
READ = object()       # read the Release's own file
ANOTHER = object()    # the checkout's index is another commit's
BODY_MOST = 125000    # the characters GitHub keeps of a Release's body
INDEX = "## Decision records"


def _json(path: pathlib.Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def channels(rings) -> frozenset:
    """The Channels the ring file declares, by tag; none when it cannot be read."""
    found = rings.get("channels") if isinstance(rings, dict) else None
    if not isinstance(found, dict) or not all(isinstance(c, dict) for c in found.values()):
        return frozenset()
    return frozenset(c.get("tag") for c in found.values())


def next_channel(rings, name="next"):
    """The tag of `next`, or of the Channel `name`, as the ring file declares it, or None."""
    found = rings.get("channels") if isinstance(rings, dict) else None
    tag = (found.get(name) or {}).get("tag") if isinstance(found, dict) and isinstance(found.get(name), dict) else None
    return tag if current.channel(tag) else None


def release_account(controller):
    """The release App's account, `(id, "Bot")`, from the Controller's `accounts.release`, or None where it names none."""
    found = controller.get("accounts") if isinstance(controller, dict) else None
    found = found.get("release") if isinstance(found, dict) else None
    if not isinstance(found, dict) or type(found.get("id")) is not int or found["id"] < 1 \
            or found.get("type") != "Bot":
        return None
    return found["id"], "Bot"


def _home(controller):
    """The Controller's home, or None where there is no object to read it from."""
    found = controller.get("home") if isinstance(controller, dict) else None
    return found if isinstance(found, dict) else None


def home(controller):
    """The repo the Factory's own Releases are tags of: the Controller's home."""
    found = (_home(controller) or {}).get("repo")
    return found if isinstance(found, str) else None


def asked(environ: dict, channel) -> dict:
    """The step `RELEASE_COMMAND` asks for, from the job's environment; a command not known is asked as given."""
    command = environ.get("RELEASE_COMMAND")
    if command == "cut":
        return {"command": "cut", "channel": channel, "version": environ.get("RELEASE_VERSION"),
                "commit": environ.get("RELEASE_CUT_COMMIT")}
    command = "rollback" if command == "rollback-stable" else command
    return {"command": command, "channel": channel, "to": environ.get("RELEASE_TO") or None}


def branch(controller):
    """The branch a Release is cut from: the Controller's home branch, or None where the home names none, which
    `schemas/controller.schema.json` requires it to."""
    found = (_home(controller) or {}).get("branch")
    return found if isinstance(found, str) and found else None


def _named(after, write, released) -> bool:
    """Whether the refs read after `write` hold it: its name on its commit, and that commit one Release's, `released`."""
    return after is not None and after.get(write[1]) == write[2] and current.resolve(write[2], after) == released


def _index() -> str:
    """The index of the decision records, as the checkout holds them, under the body's own heading."""
    from tools import records
    return records.render(ROOT).split("\n", 1)[1]


def published(transport, repo: str, released: str, commit: str, refs: dict, index=READ) -> dict:
    """`{"published": id}` for the notes of `released`, cut at `commit`, published as its GitHub Release, with
    `index_left_out` where the index is not under them; or `{"unpublished": code}`. It never raises (decision 2728)."""
    try:
        from adapters import releases      # inside the guard: a module that cannot load leaves the cut standing
        below = [v for v in cut.releases(refs) if v < current.version(released)]
        if not below:
            return {"unpublished": "no_previous"}
        previous = cut.releases(refs)[max(below)]
        subjects = releases.subjects(transport, repo, refs[previous], commit)      # by commit: a branch may share a name
        if subjects is None:
            return {"unpublished": "subjects_unread"}
        try:
            body = notes.notes(subjects, released, previous)
        except ValueError:
            return {"unpublished": "notes_refused"}
        left = "index_of_another_commit" if index is ANOTHER else None
        try:
            whole = body if left else "\n".join(
                (body, INDEX, notes.MENTION.sub("@\u2060", _index() if index is READ else index)))
        except Exception:      # an index that cannot be printed leaves the notes to stand alone
            whole, left = body, "index_unreadable"
        if len(whole) > BODY_MOST:
            whole, left = body, left or "index_too_large"
        if len(whole) > BODY_MOST:
            return {"unpublished": "notes_too_large"}
        ident = releases.publish(transport, repo, released, commit, whole)
        if ident is None:
            return {"unpublished": "publish_unanswered"}
        return {"published": ident, "index_left_out": left} if left else {"published": ident}
    except Exception:      # the cut stands whatever went wrong here, and no traceback says what GitHub answered
        return {"unpublished": "notes_failed"}


def kept(transport, repo: str, environment: str, ident: int, off) -> None:
    """Read the moved Channel's newest Deployments and the statuses of `ident` and of the one of `off` it moved off,
    into the run's exchanges, as they stood (issue 2659). What is read, or a fault, never changes the step."""
    try:
        from adapters import deployments
        deployments.page(transport, repo, environment, ident, off)
    except Exception:      # the move stands whatever went wrong here
        return


def run(environ: dict, connect, rings=READ, controller=READ, index=READ) -> tuple:
    """`(done, None)` for the step the environment asks, sent and read back, or `(done, code)` with what was done before
    the code that stopped it, and a cut's notes once read back. `connect` makes the transport from the token."""
    from adapters import candidate, deployments, evidence, facts as facts_, tags
    rings = _json(RINGS) if rings is READ else rings
    controller = _json(CONTROLLER) if controller is READ else controller
    promoting = environ.get("RELEASE_COMMAND") == "promote"
    on = "stable" if environ.get("RELEASE_COMMAND") in ON_STABLE else "next"
    repo, channel = home(controller), next_channel(rings, on)
    token = environ.get("RELEASE_TOKEN")
    done = {"writes": [], "deployments": []}
    # A home that is no object names no repo (`_home`), and one that names no branch names none: the step stops here,
    # and never reads a default for either.
    if environ.get("RELEASE_COMMAND") not in COMMANDS or repo is None or branch(controller) is None or channel is None:
        return done, cut.STEP_UNREADABLE
    if not isinstance(token, str) or not token:
        return done, "token_unreadable"
    try:
        transport = connect(token)
    except Exception:      # a token the transport refuses: nothing was asked, and nothing of it is said
        return done, "token_unreadable"
    refs = tags.read(transport, repo)
    if refs is None:
        return done, "refs_unreadable"
    step = asked(environ, channel)
    if step["command"] == "cut" and not step["version"]:
        step["version"] = cut.next_version(channel, refs)      # the schedule's cut, which names no version
    if step["command"] == "cut" and environ.get("GITHUB_EVENT_NAME") == "schedule":
        # main's head, which the job is of, may be one no eval judged (issue 2657).
        step["commit"] = candidate.timed_head(transport, repo)
        if step["commit"] is None:
            return done, cut.STEP_UNREADABLE
        if not step["commit"]:
            return done, cut.EVAL_GATE_CLOSED
    if step["command"] == "rollback":
        facts = {}
    else:
        name = step["version"] if step["command"] == "cut" else step["to"]
        commit = step["commit"] if step["command"] == "cut" else refs.get(step["to"])
        facts = candidate.facts(transport, repo, commit, name, branch(controller))
    bar = promote.bar(rings) if promoting else None
    account = release_account(controller)
    if bar is not None and account is not None and cut.sha(facts.get("commit")):
        # Nothing is asked of a commit that is not one. One gate read: the evidence takes each family's word from the facts' own.
        facts["evidence"] = evidence.read(transport, repo, branch(controller), [controller["workflows"]["run"]],
                                          facts_.dispatcher_of(controller), account,
                                          deployments.ENVIRONMENTS[rings["promotion"]["from"]], facts, step["to"], bar)
    writes, refused = cut.plan(step, refs, facts, channels(rings), bar)
    if refused:
        return done, refused
    # The Release every write is of: the version cut, or the one the Channel moves to, by the refs read before.
    released = writes[0][1] if writes[0][0] == "create" else current.resolve(writes[0][2], refs)
    planned = refs        # the refs the plan was made of, which a move's Channel is held to, whatever was written since
    stopped = None
    for write in writes:
        if write[0] == "move":
            now = tags.read(transport, repo)
            if now is None:
                return done, "refs_unreadable"
            if now.get(write[1]) != planned.get(write[1]):
                return done, "channel_moved"
        if not tags.write(transport, repo, write, refs):
            return done, "write_unanswered"
        after = tags.read(transport, repo)
        if not _named(after, write, released):
            after = tags.read(transport, repo)      # once more, for a read that had not yet caught up with the write
        if not _named(after, write, released):
            done["sent"] = list(write)
            return done, "not_read_back"
        refs = after
        done["writes"].append(list(write))
        if write[0] == "move":
            environment = deployments.ENVIRONMENTS[current.channel(write[1])[1]]
            ident = deployments.record(transport, repo, write[2], released, environment)
            if ident is None:
                stopped = "deployment_unrecorded"      # every write is read back, so a cut still publishes its notes
                break
            done["deployments"].append(ident)
            kept(transport, repo, environment, ident, planned.get(write[1]))
    # The schedule's checkout may be past the commit cut (issue 2657).
    if index is READ and environ.get("GITHUB_SHA") != writes[0][2]:
        index = ANOTHER
    if step["command"] == "cut":
        done.update(published(transport, repo, released, writes[0][2], refs, index))
    return done, stopped


def main(argv, stdin=None, rings=RINGS, environ=None, connect=None, index=READ) -> int:
    if list(argv) in ([], ["step"]):
        if connect is None:
            from adapters.github import Live
            connect = Live
        environ = dict(environ if environ is not None else {})
        # Where RELEASE_EXCHANGES names a folder, each exchange is kept in it for the run's artifact (issue 531),
        # whatever stopped the step: kept as release/exchanges.py says, and never printed.
        # One recording for the step, however many transports it makes, written even where it made none.
        recording = exchanges.Recording(None) if environ.get("RELEASE_EXCHANGES") else None

        def made(token):
            transport = connect(token)
            if recording is None:
                return transport
            recording.inner = transport
            return recording
        try:
            done, refused = run(environ, made, _json(rings), index=index)
        except Exception:      # one code, and no traceback, which could quote what GitHub answered
            done, refused = {"writes": [], "deployments": []}, "step_failed"
        finally:
            if recording is not None:
                recording.write(environ["RELEASE_EXCHANGES"])
        print(json.dumps(dict(done, refused=refused) if refused else done))
        return 1 if refused else 0
    if list(argv) != ["plan"]:
        print(USAGE, file=sys.stderr)
        return 2
    try:
        reads = json.loads((sys.stdin if stdin is None else stdin).read())
    except ValueError:
        reads = None
    reads = reads if isinstance(reads, dict) else {}
    writes, refused = cut.plan(reads.get("step"), reads.get("refs"), reads.get("facts"), channels(_json(rings)))
    if refused:
        print(json.dumps({"refused": refused}))
        return 1
    print(json.dumps({"writes": [list(write) for write in writes]}))
    return 0


if __name__ == "__main__":
    import os
    sys.exit(main(sys.argv[1:], environ=dict(os.environ)))
