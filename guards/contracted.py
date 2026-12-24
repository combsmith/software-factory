"""What qa-lead's push may change: its acceptance contract and the test files it names, each new (issue 2433; the
Solution Architect's ruling of 2026-12-23; design section 4.8).

`refusal(issue, contract, changes, tree)` is None where the push writes `acceptance/<issue>.json` and the file of each
`test` criterion, exactly those, none of them in the admitted `tree`, and removes and reads nothing. A test's file is
`tests/test_*.py`, a module name, where verify finds it. `issue` is the admitted Decision's; `contract` is the
Harness's read of the pushed contract, or None; `changes` is `patch.applied`'s. `BEYOND` and `UNREAD` are the Role's.
An issue or changes in no shape give `push.NOT_PERMITTED`, and a tree `patch.TREE_UNREAD`.

Before the mint: `named`, `created`.

Limits: what a new test does when verify runs it is not held here. That the contract names its own issue and protects
itself is the prompt's. The caller gives every argument; this reads nothing itself.
"""
from __future__ import annotations

from guards import judged, patch, push

BEYOND = "push_beyond_contract"      # a path beyond its contract and tests, a test out of place, or one the tree holds
UNREAD = "push_contract_unread"      # the pushed contract, read as none or in no shape `judged` reads
ROLE = "qa-lead"                     # the one Role whose push this holds, as `harness/apply.py` tells it (issue 2439)
FOLDER = "acceptance/"
SUFFIX = ".json"
TESTS, NAMED, PYTHON = "tests", "test_", "py"
WORD = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_"  # a module's name, after test_


def _located(path) -> bool:
    """A test's file is `tests/test_*.py`, a module discovery imports from `tests/` alone: no conftest or package."""
    folder, _, name = path.partition("/")
    stem, _, suffix = name.partition(".")
    return folder == TESTS and stem.startswith(NAMED) and all(letter in WORD for letter in stem) and suffix == PYTHON


def named(issue, written, read):
    """None where a push's names read nothing, write `acceptance/<issue>.json` and else tests' files; or the code why
    not. Asked before the mint (issue 2443). Limits: a name shows no removal or file the tree holds."""
    shaped = all(type(names) in (list, tuple) and all(type(n) is str for n in names) for names in (written, read))
    if type(issue) is not int or issue < 1 or not shaped:
        return push.NOT_PERMITTED
    own = FOLDER + str(issue) + SUFFIX
    if read or not all(path == own or _located(path) for path in written):
        return BEYOND
    return None if own in written else UNREAD


def created(data):
    """`patch.applied`'s answer for new files on an empty tree; else `(None, BEYOND)`. Asked before the mint
    (issue 2453). Limits: a refusal resting on the admitted tree (a path it holds, a twin, a folder held as no
    directory) comes later."""
    sections = patch.read(data)
    if sections is not None and any(section["kind"] != "new" for section in sections):
        return None, BEYOND
    return patch.applied(data, {}, {})


def refusal(issue, contract, changes, tree):
    """None for a push of its contract and the test files it names alone, each new; or the code why not."""
    there, why = push.existing(changes, tree)
    if why is not None:
        return why
    why = named(issue, list(changes["written"]), changes["read"])
    if why is not None:
        return why
    files, why = judged.tests(contract)
    if why is not None:
        return UNREAD
    if not all(_located(path) for path in files):
        return BEYOND
    if there or set(changes["written"]) != set([FOLDER + str(issue) + SUFFIX] + files):
        return BEYOND
    return None
