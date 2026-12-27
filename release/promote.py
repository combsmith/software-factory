"""The rules that promote a Release to `stable` on `next`'s evidence, pure (issue 2573).

`release/cut.py` delegates its `promote` step here once its own rules hold of the Release asked: it is one Release
alone on its commit, of the Channel's major, on `main`. `plan(step, refs, facts, bar, gated)` returns
`([("move", stable, commit)], None)` or `([], code)`. `gated` is the code that closes the eval gate for the Release,
or None. `bar` is `bar(rings)`, what `release/rings.json` asks. `facts["evidence"]` is what was read of the Release
on `next`, as counts and codes alone: `release`, the Release it is of; `whole`, whether every record was read whole;
`served`, whether `next` has a success Deployment of its commit; `runs`, the Runs `runs` counts; and `evals`,
each family's eval word for it.
"""
from __future__ import annotations

from release import current

ONLY_STABLE_IS_PROMOTED = "only_stable_is_promoted"
NOT_NEWER_THAN_STABLE = "not_newer_than_stable"
EVIDENCE_UNREADABLE = "evidence_unreadable"
NOT_SERVED_BY_NEXT = "not_served_by_next"
TOO_FEW_RUNS = "too_few_runs"
FAMILY_NOT_EVALUATED = "family_not_evaluated"
CODES = frozenset({ONLY_STABLE_IS_PROMOTED, NOT_NEWER_THAN_STABLE, EVIDENCE_UNREADABLE, NOT_SERVED_BY_NEXT,
                   TOO_FEW_RUNS, FAMILY_NOT_EVALUATED})
PASS = "pass"
READ_BACK = frozenset({"applied", "already_applied"})
STATES = READ_BACK | {"refused", "failed"}


def _count(value) -> bool:
    """A count of at least one; a bool is none."""
    return type(value) is int and value >= 1


def bar(rings) -> dict | None:
    """What promotion asks, from the ring file: `{"runs": N, "families": every family it serves}`, or None where it
    cannot be read. Every family is evaluated, since no rule yet says which Intent's inputs a Release changed."""
    if not isinstance(rings, dict) or not isinstance(rings.get("promotion"), dict):
        return None
    promotion, serves = rings["promotion"], rings.get("serves")
    evidence = promotion.get("evidence")
    if promotion.get("from") != "next" or promotion.get("to") != "stable" or not isinstance(evidence, dict):
        return None
    if not _count(evidence.get("runs")) or evidence.get("effects_read_back") is not True \
            or evidence.get("eval_for_each_changed_intent") is not True:
        return None
    if not isinstance(serves, list) or not all(isinstance(s, dict) and isinstance(s.get("family"), str)
                                               for s in serves):
        return None
    families = frozenset(s["family"] for s in serves)
    return {"runs": evidence["runs"], "families": families} if families else None


def readable(value) -> bool:
    """Whether `value` is a bar as `bar` returns one."""
    return isinstance(value, dict) and _count(value.get("runs")) and isinstance(value.get("families"), frozenset) \
        and bool(value["families"])


def counted(record, release) -> bool:
    """Whether one `applied/1` record counts as a Run behind `release`: of that Release, with an Effect read back and
    none failed. A refused Effect is `apply` keeping a rule, so it neither counts nor closes."""
    if not isinstance(record, dict) or record.get("schema") != "applied/1" or record.get("release") != release:
        return False
    effects = record.get("effects")
    if not isinstance(effects, list) or not all(isinstance(effect, dict) for effect in effects):
        return False
    states = [effect.get("state") for effect in effects]
    if not all(isinstance(state, str) and state in STATES for state in states):
        return False
    return any(state in READ_BACK for state in states) and "failed" not in states


def runs(records, release) -> int:
    """The Runs behind `release` among `records`, each Run once by its run id, however many of its records are read."""
    return len({record["run"] for record in records if counted(record, release) and isinstance(record.get("run"), str)})


def _evidence(value, release) -> bool:
    """Whether the evidence was read whole, of `release`, in its shape."""
    return isinstance(value, dict) and value.get("whole") is True and value.get("release") == release \
        and type(value.get("runs")) is int and isinstance(value.get("evals"), dict)


def plan(step, refs, facts, bar, gated) -> tuple:
    """`([("move", stable, commit)], None)`, or `([], code)`; see the module's docstring."""
    to, channel = step["to"], step["channel"]
    if channel in refs:
        on = current.resolve(refs[channel], refs)
        if on is None or current.version(to) <= current.version(on):
            return [], NOT_NEWER_THAN_STABLE
    evidence = facts.get("evidence")
    if not _evidence(evidence, to):
        return [], EVIDENCE_UNREADABLE
    if evidence.get("served") is not True:
        return [], NOT_SERVED_BY_NEXT
    if gated:
        return [], gated
    if evidence["runs"] < bar["runs"]:
        return [], TOO_FEW_RUNS
    if any(evidence["evals"].get(family) != PASS for family in bar["families"]):
        return [], FAMILY_NOT_EVALUATED
    return [("move", channel, refs[to])], None
