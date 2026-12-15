"""The dated files sent to the control room (decision 1687, issue 1686): each file `controller/days.py` makes, created
once through `adapters/view.py`, and no other text. A function of what it is given: its caller holds the token and the
clock, and a date not created is tried again by a later run."""
from __future__ import annotations

from adapters import view
from controller import days

# After either, no later path of the same run can fare better: the rest wait for the next run (decision 1138).
STOPS = {"token_refused", "github_unavailable"}
HELD_BACK = "held_back"


def publish(transport, repo: str, branch: str, stage: str, now: str, read: dict) -> tuple:
    """`(sent, refused)`: each path `days.files` made of `read`, oldest first, with the port's `(state, code)`, or
    `(FAILED, HELD_BACK)` once a path before it was stopped; and the dates `days.files` refused, which are sent nothing."""
    found, refused = days.files(stage, now, read)
    sent, stopped = {}, False
    for path, text in found.items():
        if stopped:
            sent[path] = (view.FAILED, HELD_BACK)
            continue
        sent[path] = view.create(transport, repo, branch, path, text)
        stopped = sent[path][1] in STOPS
    return sent, refused
