"""The `run` job: one Task, one call of the Engine, one Result (design sections 2.3 and 3.10, issue 194).

    python3 -m harness.run RECORD RUN FACTS DIFF TEXTS ROLE FINDINGS OUT [HEAD [ADVICE]]
    python3 -m harness.run TASK OUT [ADVICE]

The second form is the workflow's: TASK is the folder `python3 -m harness.read` wrote, holding each of the first
form's files by its name, the Run id among them in `run`, and the head it unpacked, `head/`, which a review reads as
the folder the CLI starts in (decision 0138); a review given no head is never asked. A Run that writes code, one
whose Task permits a push, reads that folder the same way, as the commit its patch is applied to (decision 0219).

RECORD is the pass record the Run was admitted in, RUN its Run id, FACTS the item's facts as the Run reads them, DIFF the
bytes of the pull request's diff as GitHub served them, empty for an issue, TEXTS
the texts read for it, each with who wrote it, ROLE the Role's manifest, FINDINGS the Finding ids the Task names, as
JSON files, and OUT a new directory. The job writes OUT/result.json and OUT/result.sha256, and
for a Result that pushes OUT/bundle.patch, the patch's text taken out of the Result and handed over beside it by the
digest the Result names (issue 880), and nothing else of the model: the log carries the digest alone, never a field of the Result, since nothing is handed from
job to job through the log (section 3.10). The CLI is the one at the path the job's environment names, CLAUDE_CLI, and
the credential the one under CLAUDE_CODE_OAUTH_TOKEN. A Run whose Task cannot be built writes no Result and fails.
"""
from __future__ import annotations

import hashlib
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import time
import uuid

from adapters import advice
from harness import engine, passes, reach, shared, steps, structure, task
from kernel.coverage import readable_rubric

ROOT = pathlib.Path(__file__).resolve().parent.parent
CLI = "CLAUDE_CLI"
# What a review handed the advisory reads is told after its instructions, a model Lens's input; and ADVICE, the advise
# step's folder, a tenth path. Its Results are read only where the hand-over is on; one missing is unread (decision 0224).
HANDED = "advisory-handed.md"
DIGEST = 128
ADVICE = "advice"


def configuration(root: pathlib.Path = ROOT) -> dict:
    """What the Task and the Engine are told beside the pass record: the Maintainer, the names the Factory's Roles act
    under, config/harness.json, and the longest diff a Task carries, the Kernel's own limit, so the bound the Kernel
    holds a pull request to and the one a Task is cut at are one (issue 327). The Release is the pass record's: one
    Release, one path (decision 0006)."""
    hooks = json.loads((root / "config" / "hooks.json").read_text())
    apps = json.loads((root / "config" / "apps.json").read_text())
    defaults = json.loads((root / "config" / "defaults.json").read_text())
    roles = sorted({app["name"] + "[bot]" for app in apps["apps"].values()} | set(defaults["required_lenses"]["model"]))
    return {"maintainer": hooks["maintainer"]["login"], "roles": roles, "approver": defaults["approver"],
            "harness": json.loads((root / "config" / "harness.json").read_text()),
            # The one bound on the change a Task carries, the Kernel's own (issue 327).
            "max_diff_characters": defaults["limits"]["max_diff_characters"]}


# The Intents whose Result covers a rubric (design section 3.14, decision 0049): a Run of one is never asked without it.
REVIEWING = ("review-change",)


class RubricUnreadable(task.Refused):
    """A reviewing Intent's rubric is missing, names another Role or Intent, or cannot be read."""


def instructions(root: pathlib.Path, the_task: dict) -> str:
    """What the model is told before the Task, from the Release's own files by the admitted Role's name and never from
    the item: the Role's instructions, `roles/<role>/prompt.md`, and the rubric its Intent's Result covers,
    `config/rubric-<role>.json`, where one names this Intent (decision 0059). Both are a model Lens's inputs (decision
    0052). A Role with no instructions in the Release has no Task, and a reviewing Intent whose rubric is missing, names
    another Role or Intent, or cannot be read is RubricUnreadable, before anything is asked."""
    prompt = root / "roles" / the_task["role"] / "prompt.md"
    if not prompt.is_file():
        raise task.Refused("the Role has no instructions in the Release")
    told = engine.ROLE + prompt.read_text(encoding="utf-8")
    rubric = root / "config" / ("rubric-%s.json" % the_task["role"])
    try:
        held = json.loads(rubric.read_text(encoding="utf-8")) if rubric.is_file() else None
    except (OSError, ValueError):
        held = None
    if (isinstance(held, dict) and (held.get("role"), held.get("intent")) == (the_task["role"], the_task["intent"])
            and readable_rubric(held)):
        told += engine.RUBRIC + json.dumps(held, sort_keys=True)
    elif the_task["intent"] in REVIEWING:
        raise RubricUnreadable("rubric_unreadable")
    return told


def checklist(root: pathlib.Path, role: str, intent: str) -> str:
    """The fault kinds each criterion of the Role's rubric covers, `roles/<role>/checklist.json`, among the Role's own
    files and so a model Lens's input as they are, as the model is told them when its configuration asks for the
    checklist (issue 581); RubricUnreadable where it is missing, names another Role or Intent, or does not hold to
    checklist/1."""
    path = root / "roles" / role / "checklist.json"
    try:
        held = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise RubricUnreadable("rubric_unreadable") from None
    # Each criterion it names is one of the rubric's, so that no stale one is told.
    try:
        criteria = {c["id"] for c in json.loads((root / "config" / ("rubric-%s.json" % role)).read_text())["criteria"]}
    except (OSError, ValueError, KeyError, TypeError):
        criteria = set()
    if shared.errors(held, "checklist") or (held["role"], held["intent"]) != (role, intent) or not set(held["criteria"]) <= criteria:
        raise RubricUnreadable("rubric_unreadable")
    return engine.CHECKLIST + json.dumps(held["criteria"], sort_keys=True)


def cli_call(args: list, env: dict, timeout: float, head: str = None):
    """The CLI, started in an empty directory of its own, or in the head it reviews where one is given (decision 0138),
    with nothing on its input and its answer captured."""
    with tempfile.TemporaryDirectory() as empty:
        return subprocess.run(args, env=env, timeout=timeout, cwd=empty if head is None else head,
                              stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace", check=False)


def job(paths: list, job_env: dict, config: dict, call=None, clock=time.monotonic, session=None, base=None) -> str:
    """Build the Task, run the Engine, and write the Result and its digest into OUT. Returns the digest.

    The job reads and writes only inside the directory it runs in, `base`, by default the working directory: each path
    is followed to where it really is, and one outside is refused before anything is opened, naming no path. OUT is
    made new, below folders that already stand: the workflow names one folder, `result`, in the directory it runs in.
    A ninth path, the workflow's form's, is the head the reader unpacked, which a review reads (decision 0138)."""
    inside = os.path.realpath(str(pathlib.Path.cwd() if base is None else base))
    record, run, facts, diff, texts, role, findings, out = paths[:8]
    if not (isinstance(run, str) and RUN_ID.fullmatch(run)):    # in every form, so a refusal prints only an id
        raise task.Refused("the Run id cannot be read")
    head = os.path.realpath(os.path.join(inside, paths[8])) if len(paths) > 8 else None
    if head is not None and not head.startswith(inside + os.sep):
        raise task.Refused("a path the job was given is outside the directory it runs in")
    # OUT is new, and not a link either: a link to nowhere would be followed and the Result written where it points.
    if os.path.lexists(os.path.join(inside, out)):
        raise task.Refused("OUT exists; the Result is written into a new directory")
    real = [os.path.realpath(os.path.join(inside, p)) for p in (record, facts, diff, texts, role, findings, out)]
    if not all(path.startswith(inside + os.sep) for path in real):
        raise task.Refused("a path the job was given is outside the directory it runs in")
    record, facts, diff, texts, role, findings, out = real

    def read(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    admitted = read(record)
    if not isinstance(admitted, dict) or not isinstance(admitted.get("release"), str):
        raise task.Refused("the pass record is no pass/1")
    config = dict(config, release=admitted["release"])
    with open(diff, "rb") as f:
        change = f.read()
    item = read(facts)
    advised = None
    if len(paths) > 9 and config["harness"].get(task.HAND_OVER) is True and \
            not (isinstance(item, dict) and item.get("class") == "dependency"):
        # Read before the Engine runs, so the digest beside each Result is the advise step's own.
        advised = {lens: (steps.bounded(inside, paths[9], "advice.%s.json" % lens, advice.LARGEST + 1),
                          digest_of(steps.bounded(inside, paths[9], "advice.%s.sha256" % lens, DIGEST + 1)))
                   for lens in config["harness"]["advisory"] if lens in config["harness"].get("readers", {})}
    the_task = task.build(admitted, run, item, read(texts), read(role), read(findings), config, change, advised)
    # OUT is made and held before the Engine runs, so nothing that moves a folder while the CLI runs moves the Result
    # (issue 1409). It is its own user's alone to read, as every step's files are (`harness/steps.py`).
    out = steps.new_folder(inside, os.path.relpath(out, inside))
    result, patch = handed_over(answer(the_task, job_env, config, call, clock, session or str(uuid.uuid4()), head))
    data = written(result)
    if len(data) > shared.RESULT_LARGEST:   # `verify` takes none larger, so the Run says why (decision 1953)
        patch, data = None, written(engine.failed(the_task, "result_invalid", result["usage"]))
    digest = "sha256:" + hashlib.sha256(data).hexdigest()
    steps.write(out, "result.json", data)
    steps.write(out, "result.sha256", (digest + "\n").encode())
    if patch is not None:
        steps.write(out, shared.BUNDLE_FILE, patch)
    return digest


def written(result: dict) -> bytes:
    return (json.dumps(result, indent=2, sort_keys=True, allow_nan=False) + "\n").encode()


def digest_of(data):
    """The digest the advise step wrote beside a Result, its newline aside, or None; a file longer than DIGEST bytes
    is none, so a file read cut short is never taken."""
    try:
        text = data.decode("ascii") if isinstance(data, bytes) and len(data) <= DIGEST else None
        return text[:-1] if text and text.endswith("\n") else text
    except UnicodeDecodeError:
        return None


def handed(root: pathlib.Path, role: str) -> str:
    """How a review handed the advisory reads takes them, `roles/<role>/advisory-handed.md`; RubricUnreadable where it
    cannot be read, so a review is never handed a reader's findings with no word of how to take them."""
    try:
        told = (root / "roles" / role / HANDED).read_text(encoding="utf-8")
    except (OSError, ValueError):
        raise RubricUnreadable("rubric_unreadable") from None
    if not told.strip():
        raise RubricUnreadable("rubric_unreadable")
    return told


def handed_over(result: dict) -> tuple:
    """`(result, patch)`: the Result as the job writes it, with no push's patch in it, and the bytes it hands over
    beside it, the patch's text as UTF-8, or None for a Result that pushes nothing. The job holds only that those bytes
    are the digest the push's bundle names, in the artifact it names; a push with no text to hand over, or a bundle
    that is not its text's, writes no Result (issue 880). What the patch says is `apply`'s to hold."""
    pushes = result["effects"].get(engine.PUSH) or []
    if not pushes:
        return result, None
    if len(pushes) != 1 or not isinstance(pushes[0].get("patch"), dict):
        raise task.Refused("a push hands over no patch")
    data = pushes[0]["patch"]["body"].encode("utf-8")
    if pushes[0]["bundle"] != {"artifact": shared.BUNDLE_ARTIFACT, "digest": "sha256:" + hashlib.sha256(data).hexdigest()}:
        raise task.Refused("a push's bundle is not its patch's")
    kept = {k: v for k, v in pushes[0].items() if k != "patch"}
    return dict(result, effects=dict(result["effects"], **{engine.PUSH: [kept]})), data


# A row of the Task's diff led by its number at the head and the separator (decision 0137). Git starts no row of its own
# with a digit, so taking the lead off each gives back the diff git wrote.
NUMBER = re.compile(r"^[0-9]+" + re.escape(task.SEPARATOR), re.M)
# The structure text's own room, as the Task carries it, apart from the texts' and the diff's, so that it never crowds
# them (issue 1677). structure.CHARS holds the text near it; one longer is left out whole and said.
STRUCTURE_ROOM = 13000


def head_files(head: str) -> dict:
    """{path: text} of each file of Python in the folder `head`, opened through no link and never waited on; one not
    a regular file or not UTF-8 is left out. harness/head.py bounds what the head holds."""
    files = {}
    for top, folders, names in os.walk(head):
        folders.sort()
        for name in sorted(n for n in names if n.endswith(".py")):
            path = os.path.join(top, name)
            try:
                with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as f:
                    if not os.path.isfile(f.fileno()):
                        continue
                    files[os.path.relpath(path, head).replace(os.sep, "/")] = f.read().decode("utf-8-sig")
            except (OSError, UnicodeDecodeError):
                continue
    return files


def with_structure(the_task: dict, head: str, told: str) -> dict:
    """The Task with one text more, kind `structure`: what its change touches in Python, `outside` and by the diff's
    pusher (SA-10). One past STRUCTURE_ROOM, or taking the CLI's argument past engine.LONGEST, is left out and said."""
    change = [t for t in the_task["texts"] if t["id"].startswith("diff:")]
    if len(change) != 1:
        return the_task
    if not (isinstance(head, str) and os.path.isdir(head)):
        # No head to read: left out and said, never a fault.
        return omitting(the_task, 0)
    try:
        body = structure.text(head_files(head), NUMBER.sub("", change[0]["body"]))
    except Exception:
        # Any fault while making the text, a deep tree's RecursionError or a MemoryError among them, leaves the text out
        # and said; it never fails the Run (issue 1725).
        return omitting(the_task, characters=0)
    if not body:
        return the_task
    shown = {"id": "structure:" + change[0]["id"].split(":", 1)[1], "trust": "outside", "source": change[0]["source"],
             "body": body}
    with_it = dict(the_task, texts=the_task["texts"] + [shown])
    if task.carried(body) <= STRUCTURE_ROOM and len(engine.argv("", with_it, "", "", told, True)[2].encode()) <= engine.LONGEST:
        return with_it
    return omitting(the_task, len(body))


def omitting(the_task: dict, characters: int) -> dict:
    """The Task with its structure text, of `characters`, left out and said."""
    left = {"kind": "structure", "texts": 1, "characters": characters}
    return dict(the_task, omitted=sorted(the_task["omitted"] + [left], key=lambda o: o["kind"]))


# The criteria a reach list bears on (issue 2310), and what a review shown one is told after its instructions.
REACH_CRITERIA = ("PR-3", "PR-6")
REACH_FIRST = ("\n\nThe text of kind reach lists, by path and lines, each test, mutant and check of the head that names a "
               "path the change touches. Before you judge %s, open each listed entry at the head with Read. Judge "
               "neither met while a listed entry is unread. Where the text says entries were dropped, say so; never "
               "guess what they hold." % " or ".join(REACH_CRITERIA))


def with_reach(the_task: dict, head: str, told: str) -> tuple:
    """(the Task with a text more, kind `reach`, by pointer, `outside`; the words). Its room is what the CLI's one
    argument leaves, an entry past it dropped and named. With no diff, room or selector, the Task as it was."""
    change = [t for t in the_task["texts"] if t["id"].startswith("diff:")]
    if len(change) != 1:
        return the_task, ""
    try:
        empty = reach.text([], [], the_task["content_id"], change[0]["source"])
        longest = len(engine.argv("", dict(the_task, texts=the_task["texts"] + [empty]), "", "", told + REACH_FIRST,
                                  True)[2].encode())
        kept, dropped = reach.select(head, NUMBER.sub("", change[0]["body"]), engine.LONGEST - longest)
        shown = reach.text(kept, dropped, the_task["content_id"], change[0]["source"])
    except Exception:       # NOSONAR any fault of the selector leaves the Task as it was, its text and room too
        kept, dropped, shown = [], [], {"body": ""}
    # The log's alone, for a replay to count.
    print("harness.run: reach given=%d dropped=%d" % (len(kept), sum(g.get("count", g.get("more", 0)) for g in dropped)),
          file=sys.stderr)
    if not shown["body"]:
        return the_task, ""
    return dict(the_task, texts=the_task["texts"] + [shown]), REACH_FIRST


def answer(the_task: dict, job_env: dict, config: dict, call=None, clock=time.monotonic, session: str = None,
           head: str = None) -> dict:
    """The Result of `the_task`: the Engine's, or a failed one for the Factory's own fault read before the CLI starts.
    A live Run and a held-out case are answered by this one function (issue 309, ruling 5). A reviewing Intent reads the
    pull request's head, the folder `head`, with the read tools alone; one with no head to read is never asked, by the
    Factory's fault `head_unreadable` (decision 0138). `call` is the CLI's, given the head as its folder."""
    session = session or str(uuid.uuid4())
    fault, told = None, None
    reviewing = the_task["intent"] in REVIEWING
    # A Run that reviews or writes code reads a commit: the pull request's head, or the one its patch is applied to.
    # Which is read from what the Task permits, so no writing Intent is named here (issue 880, decision 0219).
    reads = reviewing or engine.writes(the_task)
    # What a private replay may switch on, one approach at a time, in its own copy of the configuration (issue 581). The
    # committed configuration gives none of it, so a review is asked once, whole, and told what it always was.
    review = passes.settings(config["harness"]) if reviewing else dict(passes.DEFAULTS)
    if reviewing and any(o["kind"] == "diff" for o in the_task["omitted"]):
        # The Kernel holds a pull request whose diff no Task carries whole; one admitted all the same is never reviewed
        # in part (issue 327).
        fault = "diff_not_whole"
    elif len(engine.shown(the_task)) != len(the_task["findings"]):
        # A Run rules on a Finding only if it is shown what its Lens said. One listed with no text the Task keeps, its
        # words not the Lens's own or over the texts' room, is the item's own state: no model call is spent, the
        # Run ends as the item's, and the thread gates on (issue 856).
        fault = "findings_not_shown"
    elif the_task["findings"] and any(o["kind"] == "issue" for o in the_task["omitted"]):
        # Nor is it asked where the Findings' texts, kept first, left the issue's out: a review that rules Findings
        # accepted is not one that reads no issue. The item's own too, by the same code.
        fault = "findings_not_shown"
    elif engine.OPENING in the_task["permitted_effects"] and any(o["kind"] == "issue" for o in the_task["omitted"]):
        # An opening's draft, and its contract, are of the whole issue: the item's texts left it no room, so the Run is
        # never asked, the item's own fault. A push an earlier Run left stays on its branch (issue 2434).
        fault = "issue_not_whole"
    elif reads and not (isinstance(head, str) and os.path.isdir(head)):
        fault = "head_unreadable"
    else:
        try:
            told = instructions(ROOT, the_task)
            told += checklist(ROOT, the_task["role"], the_task["intent"]) if review["checklist"] is True else ""
            told += engine.READ_FIRST if review["read_head"] is True else ""
            # A review handed the advisory reads is told how to check them; one handed none is told nothing more.
            told += "\n\n" + handed(ROOT, the_task["role"]) if the_task.get("advisory") else ""
        except RubricUnreadable:
            fault = "rubric_unreadable"
    if fault:
        # A fault read before the CLI is started, the Factory's or the item's own (decisions 0227 and 2438):
        # a failed Result, and no model call spent (issue 330).
        return engine.failed(the_task, fault, engine.usage_of(the_task, config["harness"], session))
    if review["structure"] is True:
        # Made here, where a live Run and a held-out case meet with the head unpacked, so a replay measures what a live
        # Run would be shown (the Solution Architect's SA-9).
        the_task = with_structure(the_task, head, told)
    if review["reach"] is True:
        # The words come only with the text.
        the_task, more = with_reach(the_task, head, told)
        told += more
    asked = call or cli_call

    def called(args, env, timeout):
        # The commit read is the folder the CLI starts in, for a Run that reads one; any other's call is as it always was.
        return asked(args, env=env, timeout=timeout, head=head) if reads else asked(args, env=env, timeout=timeout)
    # A pass per changed file, or the whole Task more than once, each asked as the one call always was, and joined.
    # Each call after the first is a session of its own, as a CLI is never asked twice under one.
    results = [engine.run(one, job_env.get(CLI, ""), job_env, config["harness"], called, clock,
                          session if n == 0 else str(uuid.uuid4()), told + note, read=reads)
               for n, (one, note) in enumerate(passes.asked(the_task, review))]
    joined = passes.union(results)
    if len(results) > 1 and joined["status"] == "completed" and not engine.held(joined, the_task):
        return engine.failed(the_task, "result_invalid", joined["usage"])
    return joined


RUN_ID = re.compile(r"r_[0-9A-Z]{6,26}")


def from_folder(folder: str, out: str, base=None) -> list:
    """The first form's arguments from the folder `harness.read` wrote: its files by name, the Run id it holds, and the
    head it unpacked, `head`."""
    inside = os.path.realpath(str(pathlib.Path.cwd() if base is None else base))
    real = os.path.realpath(os.path.join(inside, folder))
    if not real.startswith(inside + os.sep):
        raise task.Refused("a path the job was given is outside the directory it runs in")
    with open(os.path.join(real, "run"), encoding="utf-8") as f:
        run = f.read().strip()
    if not RUN_ID.fullmatch(run):
        raise task.Refused("the Run id cannot be read")
    named = [os.path.join(folder, n) for n in ("record.json", "facts.json", "diff", "texts.json", "role.json",
                                               "findings.json")]
    return [named[0], run] + named[1:] + [out, os.path.join(folder, "head")]


# What a refusal may print: one short line of words and ids; anything else prints its class alone.
SAID = re.compile(r"[A-Za-z0-9_ ,.;/'-]{1,200}")


def why(err) -> str:
    """A refusal's or Stop's own words, the code's own text and ids (issue 1779); another fault's class alone."""
    if not isinstance(err, (task.Refused, steps.Stop)):
        return type(err).__name__
    said = str(err).partition(":")[0]   # a schema's complaints, after the colon, can quote a value read
    return "%s: %s" % (type(err).__name__, said) if SAID.fullmatch(said) else type(err).__name__


def main(argv: list, job_env: dict) -> int:
    argv = argv or ["task", "result", ADVICE]   # the workflow's form: the reader's folder, the Result's, the advise step's
    if len(argv) not in (2, 3, 8, 9, 10):
        print("usage: python3 -m harness.run RECORD RUN FACTS DIFF TEXTS ROLE FINDINGS OUT [HEAD [ADVICE]], or TASK OUT "
              "[ADVICE]", file=sys.stderr)
        return 2
    try:
        if len(argv) in (2, 3):
            argv = from_folder(argv[0], argv[1]) + (argv[2:] or [ADVICE])
        digest = job(argv, job_env, configuration())
    except (task.Refused, steps.Stop, OSError, ValueError) as err:
        print("harness.run: %s" % why(err), file=sys.stderr)
        return 1
    print("result.json %s" % digest)
    # The job's output, by the file GitHub names for a step's outputs: the digest alone, which `verify` and `apply`
    # take the Result by. Nothing else of the Result reaches it.
    if isinstance(job_env.get("GITHUB_OUTPUT"), str) and job_env["GITHUB_OUTPUT"]:
        with open(job_env["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            f.write("digest=%s\n" % digest)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:], dict(os.environ)))
