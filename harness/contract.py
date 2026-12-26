"""qa-lead's pushed contract, decoded from the bytes its push writes (issues 2439, 2448). A leaf: it imports no module
of `harness/` or `adapters/`, so a reader of a contract loads neither the push nor `apply` (issue 2542)."""
from __future__ import annotations

import json

from guards import contracted

# A pushed contract is read whole by GitHub's contents API once merged, which inlines a file of 1 MiB at most.
CONTRACT_BYTES = 1024 * 1024
# A whole number of this many digits no contract needs: Python 3.9 reads one of any length.
DIGITS = 64


def _constant(name: str):
    raise ValueError("%s is no value of JSON's" % name)


def _finite(text: str) -> float:
    if abs(float(text)) == float("inf"):
        raise ValueError("%s is no finite number" % text)
    return float(text)


def _whole(digits: str) -> int:
    if len(digits.lstrip("-")) >= DIGITS:
        raise ValueError("a whole number of more digits than a contract holds")
    return int(digits)


def _pairs(pairs: list) -> dict:
    if len(dict(pairs)) != len(pairs):
        raise ValueError("a key is given twice")
    return dict(pairs)


def _contract(changes, issue):
    """The contract the push writes for `issue`, or None; one past `CONTRACT_BYTES` is not decoded. Limits: the bundle
    and its applied bytes are held by then: this bounds the decode alone (issue 2448)."""
    written = changes["written"].get(contracted.FOLDER + str(issue) + contracted.SUFFIX)
    if written is None or len(written[1]) > CONTRACT_BYTES:
        return None
    try:
        return json.loads(written[1].decode("utf-8"), parse_constant=_constant, parse_float=_finite,
                          parse_int=_whole, object_pairs_hook=_pairs)
    except (ValueError, RecursionError):
        return None
