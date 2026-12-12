"""`python3 -m tools.reach_early`: what a pull request's head breaks that the legs would fail on later (issue 1883).

It reads an export of the head and names each mutant whose text is not found once in its target (`stale_mutant`) and
each record row whose mutant the runner lacks or lists with a test the row does not name (`row_unheld`). It is
advisory and always exits 0: the legs stay the only enforcer. It says so three ways: a `::warning` on each line named,
the job's summary, and a last line `reach/1 {...}` of codes, paths and lines, with no sentence.

On a pull request it reads HEAD_SHA, as `tools/untested.py` does; with no event, HEAD, at a desk. It names only what
it reads, so its silence is never "clean".
"""
from __future__ import annotations

import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.append(str(ROOT))

from tools import check_decisions, decisions_later     # noqa: E402
from tools.check_decisions import Unreadable    # noqa: E402

SUMMARY = "reach/1"
# A child that imports the head's runner prints each mutant, by the file that holds it; the runner is never imported
# here (tools/check_writes.py). The tree is last on the child's path, so it shadows none of Python's own modules.
LISTED = ("import json, sys\nsys.path.append(sys.argv[1])\nfrom tools import mutants\n"
          "print(json.dumps([[owner, m[0], m[1], m[2]] for owner, held in mutants.GROUPS for m in held]))\n")
SECONDS = 300
# How `later` says the runner's list could not be read for a row: no row is judged then, so none is named.
UNLISTED = ", so no mutant it names can be read"
SILENCE = ("Silence is not clean: this job names only a mutant whose text is not in its target once and a record row "
           "the runner's mutants do not hold. The required checks still run every check and test.")


def export(root: pathlib.Path, head: str, to: pathlib.Path) -> None:
    """Write the tree of `head` to `to`, as git archive gives it, through the records' check's own reads. Raises
    Unreadable or ValueError where it cannot."""
    archive = to / "head.tar"
    check_decisions._git(root, "archive", "--format=tar", "-o", str(archive), head)
    try:
        untar = subprocess.run(["tar", "-x", "-C", str(to), "-f", str(archive)], capture_output=True, timeout=SECONDS)
    except (OSError, subprocess.TimeoutExpired) as err:
        raise ValueError("export: %s" % type(err).__name__) from None
    finally:
        archive.unlink()
    if untar.returncode:
        raise ValueError("export: tar %s" % untar.returncode)


def listed(head: pathlib.Path) -> list:
    """[[the file that holds it, description, target, the text it finds]] of each mutant the head's runner holds, read
    by a child from an empty folder of bytecode. Raises Unreadable where the child prints no such list."""
    head, cache = head.resolve(), tempfile.mkdtemp(prefix="reach-bytecode-")
    try:
        done = subprocess.run([sys.executable, "-I", "-S", "-B", "-X", "pycache_prefix=" + cache, "-c", LISTED, str(head)],
                              cwd=str(head), env={}, stdin=subprocess.DEVNULL, capture_output=True, timeout=SECONDS)
        lines = done.stdout.decode("utf-8").splitlines()
        found = json.loads(lines[-1]) if done.returncode == 0 and lines else None
    except (OSError, subprocess.SubprocessError, UnicodeDecodeError, ValueError, RecursionError, MemoryError) as err:
        raise Unreadable("mutants_unreadable:%s" % type(err).__name__)
    finally:
        shutil.rmtree(cache, ignore_errors=True)
    if not (isinstance(found, list) and found and all(
            isinstance(m, list) and len(m) == 4 and all(isinstance(part, str) for part in m) for m in found)):
        raise Unreadable("mutants_unreadable:no_list")
    return found


def _line(text: str, needle: str) -> int:
    """The first line of `text` that holds `needle`, counted from 1; 1 where none does."""
    at = text.find(needle)
    return text.count("\n", 0, at) + 1 if at >= 0 else 1


def _read(head: pathlib.Path, rel: str) -> str:
    try:
        return (head / rel).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return ""


def stale(head: pathlib.Path, mutants: list) -> list:
    """A finding for each of `mutants`, as `listed` gives them, whose text is not once in its target (the runner's
    STALE), on the line of its file that names it. A target that cannot be read holds none."""
    texts, found = {}, []
    for owner, name, target, old in mutants:
        if target not in texts:
            texts[target] = _read(head, target)
        if texts[target].count(old) != 1:
            if owner not in texts:
                texts[owner] = _read(head, owner)
            found.append({"code": "stale_mutant", "path": owner, "line": _line(texts[owner], json.dumps(name)[1:-1])})
    return found


def _row_line(text: str, at: int) -> int:
    """The line of row `at`, counted from 1, of the first table under Boundaries in a record's `text`; 1 if none."""
    lines = [line.rstrip() for line in text.splitlines()]
    heads = [i for i, line in enumerate(lines) if line == check_decisions.BOUNDARIES]
    if not heads:
        return 1
    body = check_decisions._body(lines[heads[0]:])
    return heads[0] + body[at - 1] + 1 if 0 < at <= len(body) else 1


def unheld(head: pathlib.Path, later=decisions_later.later) -> list:
    """A finding on the line of each record row `later` judges at `head`, each of whose lines starts "the record,
    boundary N". Raises Unreadable where the runner's list cannot be read."""
    found, seen = [], set()
    for said in later(head):
        if said.endswith(UNLISTED):
            raise Unreadable("rows_unreadable")
        rel, _, rest = said.partition(", boundary ")
        number = rest.partition(":")[0]
        at = int(number) if number.isdigit() else 0
        line = _row_line(_read(head, rel), at) if rel.startswith(check_decisions.FOLDER + "/") else 1
        if (rel, line) not in seen:
            seen.add((rel, line))
            found.append({"code": "row_unheld", "path": rel, "line": line})
    return found


def check(head: pathlib.Path, read=listed, later=decisions_later.later) -> dict:
    """{"findings": [...], "unread": [codes]} for the tree at `head`: a part that cannot be read is named, and the other
    judged all the same."""
    findings, unread = [], []
    try:
        findings += stale(head, read(head))
    except Unreadable as err:
        unread.append(str(err).partition(" ")[0])
    try:
        findings += unheld(head, later)
    except Unreadable:
        unread.append("rows_unreadable")
    return {"findings": findings, "unread": unread}


def report(found: dict, seconds: float) -> tuple:
    """(the log's lines, the job's summary) for `found`: a warning on each line named, and the last line SUMMARY."""
    findings = found["findings"]
    log = ["::warning file=%s,line=%d::%s" % (f["path"], f["line"], f["code"]) for f in findings]
    counts = {code: sum(f["code"] == code for f in findings) for code in ("stale_mutant", "row_unheld")}
    summary = ["## reach early (advisory)", "", SILENCE, ""]
    summary += ["| Code | Path | Line |", "|---|---|---|"] + [
        "| %s | `%s` | %d |" % (f["code"], f["path"], f["line"]) for f in findings] if findings else ["Nothing named."]
    summary += ["", "Not read: %s" % ", ".join(found["unread"])] if found["unread"] else []
    log.append("%s %s" % (SUMMARY, json.dumps({"counts": counts, "findings": findings, "unread": found["unread"],
                                                "seconds": round(seconds, 1)}, sort_keys=True)))
    return log, "\n".join(summary) + "\n"


def main(environ=os.environ, root: pathlib.Path = ROOT, clock=None) -> int:
    """Read the head, a pull request's HEAD_SHA or HEAD at a desk, and say what it names. Always 0."""
    clock = clock or time.monotonic
    started = clock()
    event, head = environ.get("EVENT"), environ.get("HEAD_SHA")
    if event and event != "pull_request":
        print("%s %s" % (SUMMARY, json.dumps({"unread": ["not_a_pull_request"]})))
        return 0
    work = pathlib.Path(tempfile.mkdtemp(prefix="reach-head-"))
    try:
        export(root, head or "HEAD", work)
        found = check(work)
    except Exception as err:    # advisory: whatever fails is named, and the job stays green
        found = {"findings": [], "unread": ["head_unreadable:%s" % type(err).__name__]}
    finally:
        shutil.rmtree(str(work), ignore_errors=True)
    log, summary = report(found, clock() - started)
    if environ.get("GITHUB_STEP_SUMMARY"):
        try:
            with open(environ["GITHUB_STEP_SUMMARY"], "a") as out:
                out.write(summary)
        except OSError:
            print("::warning::summary_unwritable")
    else:
        print(summary)      # at a desk, ahead of the last line
    for line in log:
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
