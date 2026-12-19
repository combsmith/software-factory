"""The outcome job's join (decision 2230): what `controller/outcome_reads.py` read of each due date, handed on as one
`outcome-handoff/1`; what of it `controller/publish.py` is handed; and one line for each date not written. Pure: its
caller holds the token, the clock and the sleep, and sends the files."""
from __future__ import annotations

from adapters import view
from controller import days, outcome_reads
from controller.shared import Refused, checked

SCHEMA = "outcome-handoff/1"
EXPIRING, REFUSED = "past_bound_expiring", "refused"


def derived(transport, repo: str, branch: str, workflows: list, dispatcher: tuple, poller: str, owner: str, lenses,
            accounts, now: str, first: str, last: str, sleep) -> dict:
    """The handoff: each date read whole with its lines, and each skipped with its code; a date past the walk's bound
    in its last days before the horizon is `past_bound_expiring` (decision 2033)."""
    read, codes = outcome_reads.read(transport, repo, branch, workflows, dispatcher, poller, owner, lenses, accounts,
                                     now, first, last, sleep)
    said = {date: EXPIRING if code == outcome_reads.PAST_BOUND and days.expiring(date, now) else code
            for date, code in codes.items()}
    return checked({"schema": SCHEMA, "stage": outcome_reads.STAGE, "now": now,
                    "days": [{"date": date, "lines": lines} for date, (lines, whole) in sorted(read.items()) if whole],
                    "skipped": [{"date": date, "code": said[date]} for date in sorted(said)]}, "outcome-handoff")


def handed(document: dict) -> tuple:
    """`(stage, now, read)` for `publish`, the one writer of the view's files: the dates `document` read whole, at its
    own stage and moment. A document outside its schema, or naming a date twice, is refused whole."""
    checked(document, "outcome-handoff")
    dates = [day["date"] for day in document["days"]] + [skip["date"] for skip in document["skipped"]]
    if len(set(dates)) != len(dates):
        raise Refused("outcome-handoff: a date is given twice")
    return document["stage"], document["now"], {day["date"]: (day["lines"], True) for day in document["days"]}


def told(document: dict, sent: dict, refused: list) -> list:
    """`DATE code` for each date not written, oldest first: skipped by the read, refused by `days.files`, or failed at
    the port. A file created or already there tells nothing; no line holds a fault's text."""
    found = {skip["date"]: skip["code"] for skip in document["skipped"]}
    found.update(dict.fromkeys(refused, REFUSED))
    for path, (state, code) in sent.items():
        if state == view.FAILED:
            found[path.rsplit("/", 1)[1][: -len(".jsonl")]] = code
    return ["%s %s" % (date, found[date]) for date in sorted(found)]
