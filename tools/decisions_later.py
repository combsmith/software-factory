"""`later`: the rows of the decision records whose mutants no file of data holds, judged from the tests (issue 1388).

`tools/check_decisions.py` judges every row: one naming a mutant no file of data in `tools/mutants_of/` holds fails there,
since the runner's own lists are empty (issue 1887). This reads the runner's lists all the same, by importing it, which
runs code a push can change, so it is done here, in a child of its own, and only the tests import this file: no check does, so a protected check starts no
process but git (`unclosed` in tools/verify.py).
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile

from tools import check_decisions, walk
from tools.check_decisions import Unreadable


def later(root: pathlib.Path = check_decisions.ROOT) -> list:
    """Why a row names a mutant that no file of data holds, and the runner's list, read by the child, lacks, or lists
    with a test the row does not name: the tests call it, since the child runs code a push can change (issue 1388).
    Every row that names such a mutant is judged, so no base is needed; what `run` says is not said again."""
    return check_decisions._mutants_named(root, {}, check_decisions._records(root)[0],
                                          check_decisions.conforming(root)[0], listed=_mutants)


def _mutants(root: pathlib.Path) -> dict:
    """{description: (file, the tests that kill it)} of every mutant `tools/mutants.py` holds, read once for each root and
    each text of the runner and the files of `tools/mutants_of/`. Two that share a description name no one mutant.
    Raises Unreadable."""
    try:
        files = [root / "tools" / "mutants.py"] + [path for path in walk.files(root, "tools/mutants_of")
                                                   if path.suffix == ".py"]
        key = (str(root.resolve()),) + tuple((path.name, hashlib.sha256(path.read_bytes()).hexdigest()) for path in files)
    except OSError as err:
        raise Unreadable("tools/mutants.py cannot be read (%s)" % type(err).__name__)
    if key not in _READ:
        read = _listed(root)
        if len({name for name, _ in read}) != len(read):
            raise Unreadable("two mutants in tools/mutants.py share a description, so a row cannot name one of them")
        _READ[key] = dict(read)
    return _READ[key]


_READ = {}
# The list `later` judges is read by a child that imports the runner and its files of mutants (issue 1377), never from
# a copy its caller holds: a patch to one of them can misstate the list, but cannot run code in the caller through this
# read. What the child prints is untrusted. The tree comes last on the child's path, so a file at its top named as one
# of Python's own modules is not imported.
LISTED = ("import json, sys\nsys.path.append(sys.argv[1])\nfrom tools import mutants\n"
          "print(json.dumps([[m[0], m[1], list(m[4])] for m in mutants.MUTANTS]))\n")
LISTED_SECONDS = 300


def _listed(root: pathlib.Path) -> list:
    """[(description, (file, tests))] as a child that imports `tools/mutants.py` of `root` prints them on its last line,
    its bytecode read from an empty folder, never a __pycache__ of the tree.
    A child that fails, prints no list or prints anything but a list of mutants makes the mutants unreadable."""
    root, cache = root.resolve(), tempfile.mkdtemp(prefix="mutants-bytecode-")
    try:
        done = subprocess.run([sys.executable, "-I", "-S", "-B", "-X", "pycache_prefix=" + cache, "-c", LISTED, str(root)],
                              cwd=str(root), env={}, stdin=subprocess.DEVNULL, capture_output=True, timeout=LISTED_SECONDS)
        lines = done.stdout.decode("utf-8").splitlines()
        listed = json.loads(lines[-1]) if done.returncode == 0 and lines else None
    except (OSError, subprocess.SubprocessError, UnicodeDecodeError, ValueError, RecursionError, MemoryError) as err:
        raise Unreadable("tools/mutants.py cannot be read (%s)" % type(err).__name__)
    finally:
        shutil.rmtree(cache, ignore_errors=True)
    if not (isinstance(listed, list) and listed and all(_a_mutant(m) for m in listed)):
        raise Unreadable("tools/mutants.py cannot be read (its child printed no list of mutants)")
    return [(m[0], (m[1], tuple(m[2]))) for m in listed]


def _a_mutant(item) -> bool:
    """Whether `item` is [description, file, [test, ...]], each a str, as the child prints a mutant."""
    return (isinstance(item, list) and len(item) == 3 and isinstance(item[0], str) and isinstance(item[1], str)
            and isinstance(item[2], list) and all(isinstance(test, str) for test in item[2]))
