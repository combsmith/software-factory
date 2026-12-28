"""The rules that cut a Consumer's repo and Intent family over to `stable`, or back, pure (issue 2573; section 9.6).

Cutover is pause, then repoint: the proof of concept's line stops serving the family first, then the ring file lists
it. `plan(step, rings, facts)` returns `(serves, None)`, the ring file's new `serves`, or `(None, code)`. `step` is
`{"command": "cutover" or "rollback", "repo", "family", "channel"}`; `facts` holds `eval_set`, whether the family's
eval set exists, and `paused`, whether the pause was confirmed. Who reads either is not decided here (decision 0010).
A rollback takes the row out, and asks neither fact, since the proof of concept serves again only after it.
"""
from __future__ import annotations

CUTOVER_UNREADABLE = "cutover_unreadable"
ONLY_STABLE_IS_CUT_OVER = "only_stable_is_cut_over"
ALREADY_SERVED = "already_served"
NO_EVAL_SET = "no_eval_set"
NOT_PAUSED = "not_paused"
NOT_CUT_OVER = "not_cut_over"
CODES = frozenset({CUTOVER_UNREADABLE, ONLY_STABLE_IS_CUT_OVER, ALREADY_SERVED, NO_EVAL_SET, NOT_PAUSED,
                   NOT_CUT_OVER})
COMMANDS = ("cutover", "rollback")
FIELDS = ("repo", "family", "channel")
LOWER = frozenset("abcdefghijklmnopqrstuvwxyz")
OWNER = LOWER | frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-")
NAME = OWNER | frozenset("._")


def _text(value) -> bool:
    return isinstance(value, str) and bool(value)


def _named(step) -> bool:
    """Whether the step's repo and family are as `schemas/rings.schema.json` spells them, in ASCII alone."""
    repo, family = step.get("repo"), step.get("family")
    if not (_text(repo) and _text(family)) or repo.count("/") != 1:
        return False
    owner, name = repo.split("/")
    return bool(owner) and set(owner) <= OWNER and bool(name) and set(name) <= NAME and len(family) > 1 \
        and set(family) <= LOWER | {"-"} and family[0] in LOWER and family[-1] in LOWER


def _serves(rings):
    """The ring file's `serves`, each row a repo, family and Channel, or None where it cannot be read."""
    serves = rings.get("serves") if isinstance(rings, dict) else None
    if not isinstance(serves, list) or not isinstance(rings.get("channels"), dict):
        return None
    if not all(isinstance(row, dict) and all(_text(row.get(field)) for field in FIELDS) for row in serves):
        return None
    return serves


def _same(row, step) -> bool:
    """Whether a row serves the step's repo and family; GitHub names a repo whatever its case (decision 0080)."""
    return row["repo"].casefold() == step["repo"].casefold() and row["family"] == step["family"]


def plan(step, rings, facts) -> tuple:
    """`(serves, None)` or `(None, code)`; see the module's docstring."""
    serves = _serves(rings)
    if serves is None or not isinstance(step, dict) or step.get("command") not in COMMANDS \
            or not _named(step) or not _text(step.get("channel")):
        return None, CUTOVER_UNREADABLE
    if step["channel"] != "stable" or step["channel"] not in rings["channels"]:
        return None, ONLY_STABLE_IS_CUT_OVER
    row = {field: step[field] for field in FIELDS}
    if step["command"] == "rollback":
        kept = [dict(served) for served in serves if not (_same(served, step) and served["channel"] == "stable")]
        return (kept, None) if len(kept) < len(serves) else (None, NOT_CUT_OVER)
    if not isinstance(facts, dict):
        return None, CUTOVER_UNREADABLE
    if any(_same(served, step) for served in serves):
        return None, ALREADY_SERVED
    if facts.get("eval_set") is not True:
        return None, NO_EVAL_SET
    if facts.get("paused") is not True:
        return None, NOT_PAUSED
    return [dict(served) for served in serves] + [row], None
