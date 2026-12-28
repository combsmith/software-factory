"""What a Role's push may do to the tests the admitted commit holds: nothing (issue 838; FR-14; the Solution
Architect's ruling of 2026-12-28).

`refusal(changes, tree)` is None where the push changes, removes or renames no file the admitted `tree` holds under
`tests/`, at any depth and of any name, and `ALTERED` where it does: a test's helper or fixture is part of it, and so
is a new file Python may import in place of a module there. Other new files, and copies read from one, pass.
`changes` is `patch.applied`'s; changes or a tree in no shape give `push.existing`'s code. `ALTERED` is the Role's.

Limits: FR-14's exception for a cited justification is not built. Another new file that changes what a test does is
not held, nor is any path outside `tests/`. The caller gives every argument; this reads nothing itself.
"""
from __future__ import annotations

from guards import contracted, push

ALTERED = "push_test_altered"  # a file the admitted tree holds under tests/, changed, removed, renamed or shadowed


def _shadows(path, tree) -> bool:
    """Whether a new `path` may be imported in place of a module `tree` holds under `tests/`: any file in a folder of
    its name, maybe a package Python takes first, or a file of its name and another suffix."""
    return any(path.startswith(held[:-len(".py")] + "/") or path.startswith(held[:-len(".py")] + ".")
               for held in tree if held.endswith(".py") and held.startswith(contracted.TESTS + "/"))


def refusal(changes, tree):
    """None for a push that leaves each file the admitted tree holds under `tests/` as it was; or the code why not."""
    files, why = push.existing(changes, tree)
    if why is not None:
        return why
    if any(path.startswith(contracted.TESTS + "/") for path in files):
        return ALTERED
    return ALTERED if any(_shadows(path, tree) for path in changes["written"]) else None
