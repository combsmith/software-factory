"""`python3 -m tools.reach_early`: what a pull request's head breaks that the legs would fail on later (issue 1883).

It reads an export of the head and names each mutant whose text is not found once in its target (`stale_mutant`) and
each record row naming a mutant the runner lacks (`row_unheld`), and each file of mutants the runner cannot read
(`mutants_unread`), for which it runs none. A path the head gives is named only if it is plain
(`SAFE`), so no text of the head reaches a workflow command or the summary. Advisory,
it always exits 0. It speaks three ways: a `::warning` on each line named, the job's summary, and a last line
`reach/1 {...}` of codes, paths and lines.

On a pull request it reads HEAD_SHA, as `tools/untested.py` does; with no event, HEAD, at a desk. It names only what
it reads, so its silence is never "clean".
"""
from __future__ import annotations

import json
import os
import pathlib
import re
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
# A child imports the head's runner, never this process (tools/check_writes.py), with the tree last on its path. It
# prints each mutant by its file, and each file in UNREAD (none before issue 1388), named ahead of ": ".
LISTED = ("import json, sys\nsys.path.append(sys.argv[1])\nfrom tools import mutants\n"
          "print(json.dumps([[[owner, m[0], m[1], m[2]] for owner, held in mutants.GROUPS for m in held],\n"
          "                  [why.partition(': ')[0] for why in getattr(mutants, 'UNREAD', [])]]))\n")
SECONDS = 300
SAFE = re.compile(r"(?!\.\.?(/|$))[A-Za-z0-9._-]+(/(?!\.\.?(/|$))[A-Za-z0-9._-]+)*")
# How `later` says the runner's list could not be read for a row: no row is judged then, so none is named.
UNLISTED = ", so no mutant it names can be read"
SILENCE = ("Silence is not clean: this job names only a mutant whose text is not in its target once, a record row "
           "the runner's mutants do not hold and a file of mutants the runner cannot read. The required checks still run every check and test.")


def export(root: pathlib.Path, head: str, to: pathlib.Path) -> None:
    """Write the tree of `head` to `to`, as git archive gives it, through the records' check's own reads. Raises
    Unreadable or ValueError where it cannot."""
    archive = to.parent / "head.tar"
    to.mkdir()
    check_decisions._git(root, "archive", "--format=tar", "-o", str(archive), head)
    try:
        untar = subprocess.run(["tar", "-x", "--no-same-owner", "--no-same-permissions", "-C", str(to), "-f",
                                str(archive)], capture_output=True, timeout=SECONDS)
    except (OSError, subprocess.TimeoutExpired) as err:
        raise ValueError("export: %s" % type(err).__name__) from None
    finally:
        archive.unlink()
    if untar.returncode:
        raise ValueError("export: tar %s" % untar.returncode)


def listed(head: pathlib.Path) -> tuple:
    """([[its file, description, target, text]] of each mutant the head's runner holds, [each file of mutants it
    cannot read]), as a child prints them from an empty folder of bytecode; Unreadable where it prints none."""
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
    held, files = found if isinstance(found, list) and len(found) == 2 else (None, None)
    if not (isinstance(held, list) and isinstance(files, list) and (held or files) and all(
            isinstance(m, list) and len(m) == 4 and all(isinstance(part, str) for part in m) for m in held)
            and all(isinstance(rel, str) for rel in files)):
        raise Unreadable("mutants_unreadable:no_list")
    return held, files


def _line(text: str, name: str) -> int:
    """The first line of `text` that holds `name` as a string in Python, quoted either way, else bare; 1 where none
    does."""
    for needle in (json.dumps(name), "'%s'" % name.replace("\\", "\\\\").replace("'", "\\'"), name):
        at = text.find(needle)
        if at >= 0:
            return text.count("\n", 0, at) + 1
    return 1


def _read(head: pathlib.Path, rel: str):
    """The text of `rel` at `head`, decoded as the runner does; None where it is not plain, leaves the tree or cannot
    be read."""
    try:
        path = (head / rel).resolve()
        if SAFE.fullmatch(rel) and head.resolve() in path.parents:
            return path.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError, RuntimeError, ValueError):
        pass
    return None


def stale(head: pathlib.Path, mutants: list) -> list:
    """A finding for each of `mutants`, as `listed` gives them, whose text is not once in its target (the runner's
    STALE), on the line of its file that names it. A target that cannot be read holds none."""
    texts, found = {}, []
    for owner, name, target, old in mutants:
        if target not in texts:
            texts[target] = _read(head, target)
        if texts[target] is None or texts[target].count(old) != 1:
            if owner not in texts:
                texts[owner] = _read(head, owner)
            if SAFE.fullmatch(owner):
                found.append({"code": "stale_mutant", "path": owner, "line": _line(texts[owner] or "", name)})
    return found


def _row_line(text: str, at: int) -> int:
    """The line of row `at`, counted from 1, of the first table under Boundaries in a record's `text`; 1 if none."""
    lines, plain, fenced = [line.rstrip() for line in text.splitlines()], [], False
    heads = [i for i, line in enumerate(lines) if line == check_decisions.BOUNDARIES]
    if not heads:
        return 1
    for line in lines[heads[0]:]:   # a fenced table is not the table, as `check_decisions.boundaries` reads it
        fenced = fenced != line.startswith("```")
        plain.append("" if fenced or line.startswith("```") else line)
    body = check_decisions._body(plain)
    return heads[0] + body[at - 1] + 1 if 0 < at <= len(body) else 1


def unheld(head: pathlib.Path, later=decisions_later.later) -> tuple:
    """(a finding on the line of each record row `later` judges at `head`, each of whose lines starts "the record,
    boundary N"; ["rows_unreadable"] where the runner's list cannot be read, else [])."""
    found, seen, unread = [], set(), []
    for said in later(head):
        if said.endswith(UNLISTED):
            unread = ["rows_unreadable"]
            continue
        rel, _, rest = said.partition(", boundary ")
        number = rest.partition(":")[0]
        at = int(number) if number.isdigit() else 0
        line = _row_line(_read(head, rel) or "", at) if rel.startswith(check_decisions.FOLDER + "/") else 1
        if SAFE.fullmatch(rel) and (rel, line) not in seen:
            seen.add((rel, line))
            found.append({"code": "row_unheld", "path": rel, "line": line})
    return found, unread


def check(head: pathlib.Path, read=listed, later=decisions_later.later) -> dict:
    """{"findings": [...], "unread": [codes]} for the tree at `head`: a part that cannot be read is named, and the other
    judged all the same."""
    findings, unread = [], []
    try:
        held, files = read(head)
        findings += [{"code": "mutants_unread", "path": rel, "line": 1} for rel in files if SAFE.fullmatch(rel)]
        findings += stale(head, held)
    except Unreadable as err:
        unread.append(str(err).partition(" ")[0])
    except Exception as err:    # whatever else fails is named too
        unread.append("mutants_unreadable:%s" % type(err).__name__)
    try:
        rows, unread_rows = unheld(head, later)
        findings, unread = findings + rows, unread + unread_rows
    except Exception:
        unread.append("rows_unreadable")
    return {"findings": findings, "unread": unread}


def report(found: dict, seconds: float) -> tuple:
    """(the log's lines, the job's summary) for `found`: a warning on each line named, and the last line SUMMARY."""
    findings = found["findings"]
    log = ["::warning file=%s,line=%d::%s" % (f["path"], f["line"], f["code"]) for f in findings]
    counts = {code: sum(f["code"] == code for f in findings) for code in ("stale_mutant", "mutants_unread", "row_unheld")}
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
    work = None
    try:
        if event and not head:
            raise Unreadable("no HEAD_SHA")     # a pull request's head, or nothing: never the checkout's
        work = pathlib.Path(tempfile.mkdtemp(prefix="reach-head-"))
        export(root, head or "HEAD", work / "tree")
        found = check(work / "tree")
    except Exception as err:    # advisory: whatever fails is named, and the job stays green
        found = {"findings": [], "unread": ["head_unreadable:%s" % type(err).__name__]}
    finally:
        if work:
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
