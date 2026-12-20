"""The lines a `-U0` diff touches, on its head's side (issue 1883), and those it removes, on its base's (issue 2246):
read by tools/reach_run.py for the tests it runs first and by tools/reached.py for the mutants a changed test module
reaches (issue 1583).

Pure: it reads no file and runs nothing.
"""
from __future__ import annotations

import re

HUNK = re.compile(r"^@@ -[0-9]+(?:,([0-9]+))? \+([0-9]+)(?:,([0-9]+))? @@", re.M)
OLD = re.compile(r"^@@ -([0-9]+)(?:,([0-9]+))? \+[0-9]+(?:,[0-9]+)? @@")


def _top(text: str) -> bool:
    """Whether the line `text` holds code at column 0: a form feed in its indent, and only there, sets the column
    back to 0."""
    code = text.lstrip(" \t\f")
    return code[:1] not in ("", "#") and not text[:len(text) - len(code)].rsplit("\f", 1)[-1]


def _files(diff: str):
    """Each line of `diff` past its files' headers, with its file's path at the head, or None for a file it removes."""
    rel, header = None, False
    for line in diff.split("\n"):     # a diff's lines end at a newline alone, never at a form feed in one
        if line.startswith("diff --git "):      # a file's header begins; no line of a hunk begins so
            rel, header = None, True
            continue
        if header and line.startswith("+++ "):      # the header's, never an added "++" line of a hunk
            rel, header = (line[6:] if line.startswith("+++ b/") else None), False
            continue
        yield rel, line


def touched(diff: str) -> dict:
    """{path: the head's lines each hunk of `diff`, a `-U0` diff, adds, and those on each side of one that removes a
    line, and 0 where one removes a top-level line} for each file in it."""
    found = {}
    for rel, line in _files(diff):
        head = HUNK.match(line)
        if head and rel is not None:
            old, start, count = (int(n) if n is not None else 1 for n in head.groups())
            # A hunk that removes a line touches the line on each side of it too, as a pure removal does, whose start
            # is the line before it (issue 2108).
            sides = 1 if old else 0
            found.setdefault(rel, set()).update(range(start - sides, start + count + sides) if count else (start, start + 1))
        elif rel in found and line[:1] == "-" and any(_top(part) for part in line[1:].split("\r")):
            # It may bind a name a class reads: line 0, outside every class (issue 2166). Python ends a line at a
            # lone CR too.
            found[rel].add(0)
    return found


def removed(diff: str) -> dict:
    """{path: the base's lines each hunk of `diff`, a `-U0` diff, removes} for each file in it."""
    found = {}
    for rel, line in _files(diff):
        old = OLD.match(line)
        if old and rel is not None:
            start, count = int(old.group(1)), int(old.group(2) or 1)
            found.setdefault(rel, set()).update(range(start, start + count))
    return found
