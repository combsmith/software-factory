"""The results of an approved contract's `test` criteria, as `facts/1`'s `acceptance.results` holds them (decision 0025).

A ref binds when its file is a protected `tests/test_*.py` at the head, parsed and never run, holding the test as a
method named `test...` of a top-level `TestCase` class: discovery runs nothing else. A logical line of more than
`TOKENS` tokens is not parsed, as a deep one can crash the parser.

Each success of the configured reporter's check, the latest of its check suite, passes each bound criterion on this
content. Every check of that name is given, another App's too, so the Kernel's `foreign_results` refuses it. A
failure, a cancel or a running check gives no result, never `failing`.

Limits: a run's success says the suite passed, not that this test ran; a ref that does not bind is not whole.
"""
from __future__ import annotations

import ast
import io
import json
import pathlib
import tokenize

from adapters import acceptance, checks
from adapters.github import Unanswered

ROOT = pathlib.Path(__file__).resolve().parent.parent
BYTES = 2 ** 20     # the most of a test file parsed; GitHub's contents API inlines no more
PREFIX = "test"     # unittest's own: a method named otherwise is never run
FOLDER, SUFFIX = "tests/", ".py"
SEPARATOR = "::"
TOKENS = 20000      # the most tokens of a logical line parsed; Python 3.9's parser crashes near 300,000


def _reporter():
    """The check name of the Lens the configuration names for `test`, or None where none reports it."""
    config = json.loads((ROOT / "config" / "defaults.json").read_text())
    name = config["acceptance_reporters"].get("test")
    return next((lens["check"] for lens in config["required_lenses"]["deterministic"] if lens["lens"] == name), None)


REPORTER = _reporter()


def _is_case(node) -> bool:
    return isinstance(node, ast.ClassDef) and any(
        (isinstance(base, ast.Name) and base.id == "TestCase") or
        (isinstance(base, ast.Attribute) and base.attr == "TestCase") for base in node.bases)


def _shallow(source: bytes) -> bool:
    """Whether no logical line of `source` holds more than `TOKENS` tokens."""
    count = 0
    for token in tokenize.tokenize(io.BytesIO(source).readline):
        count = 0 if token.type == tokenize.NEWLINE else count + 1
        if count > TOKENS:
            return False
    return True


def _binds(ref: str, protected: list, entries: dict) -> bool:
    """Whether `ref` names a test method its file, a protected path whose bytes `entries` holds, defines."""
    path, _, test = ref.partition(SEPARATOR)
    found = entries.get(path)
    name = path.rsplit("/", 1)[-1]
    module = name[:-len(SUFFIX)] if name.endswith(SUFFIX) else ""
    if path not in protected or path != FOLDER + name or not (module.startswith(PREFIX + "_") and module.isidentifier()) \
            or not isinstance(found, tuple) or found[1] is None or len(found[1]) > BYTES or b"\0" in found[1]:
        return False
    owner, _, method = test.rpartition(".")
    if not method.startswith(PREFIX) or "." in owner:
        return False
    try:
        tree = ast.parse(found[1]) if _shallow(found[1]) else None
    except (SyntaxError, ValueError, RecursionError, MemoryError, SystemError, tokenize.TokenError):
        return False
    return tree is not None and any(_is_case(node) and owner in ("", node.name) and any(
        isinstance(item, ast.FunctionDef) and item.name == method for item in node.body) for node in tree.body)


def _latest(nodes: list) -> list:
    """The reporter's checks that succeeded, each the latest of its check suite: one still running is the latest."""
    latest = {}
    for node in nodes:
        found = checks.check(node)
        if found["name"] != REPORTER:
            continue
        key = (found["app_id"], found.get("run_id"))
        held = latest.get(key)
        if held is None or found["completed_at"] is None or (
                held[0]["completed_at"] is not None and found["completed_at"] >= held[0]["completed_at"]):
            latest[key] = (found, node)
    return [node for found, node in latest.values() if found["conclusion"] == "success"]


def read(held: dict, entries: dict, nodes: list, content_id: str) -> tuple:
    """`(results, whole)` for contract `held`, the head's files `entries`, `{path: (blob sha, bytes or None)}`, and
    check runs `nodes` as GitHub gave them; `([], False)` where a ref does not bind or a check cannot be read."""
    bound = [c["id"] for c in held["criteria"] if c["check"]["kind"] == "test"]
    if not all(_binds(c["check"]["ref"], held["protected_paths"], entries)
               for c in held["criteria"] if c["check"]["kind"] == "test"):
        return [], False
    try:
        passed = [acceptance.result_check(node) for node in _latest(nodes)]
    except Unanswered:
        return [], False
    return [{"criterion": c, "content_id": content_id, "result": "passing", "check": check}
            for check in passed for c in bound], True
