"""The dated outcome files (design section 8.7, decision 1687): which dates are due, and a date's file as text.
Pure, and given nothing from the control room."""
from __future__ import annotations

import datetime
import json

from controller import outcomes
from controller.shared import Refused, errors, moment

# A stage's folder, and the days from the item's date until its file may be written.
STAGES = {"close": ("view/outcomes", 1), "later": ("view/later", 61)}


def _day(text):
    try:
        day = datetime.datetime.strptime(text, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None
    return day if day.isoformat() == text else None     # the one form, as a file is named


def ready(stage: str, date: str, now: str) -> bool:
    """Whether `date`'s file may be written at `now`; never for what is no date or time."""
    day, at = _day(date), moment(now)
    if day is None or at is None:
        return False
    return day + datetime.timedelta(days=STAGES[stage][1]) <= at.date()


def due(stage: str, now: str, first: str, last: str) -> list:
    """The dates from `first` to `last`, both counted, whose file may be written at `now`, oldest first."""
    start, end = _day(first), _day(last)
    if start is None or end is None:
        return []
    days = [(start + datetime.timedelta(days=n)).isoformat() for n in range((end - start).days + 1)]
    return [day for day in days if ready(stage, day, now)]


def path(stage: str, date: str) -> str:
    return "%s/%s.jsonl" % (STAGES[stage][0], date)


def file(stage: str, date: str, lines: list, whole: bool):
    """`date`'s file: a line to an item, by repo and number. None unless every read was whole: a file is written
    once, so a short read would stand for good. A whole day with no item is an empty file."""
    if whole is not True:
        return None
    for line in lines:
        problems = errors(line, "finding-outcome") or outcomes.unsuited(line)
        if problems:
            raise Refused("finding-outcome: %s" % "; ".join(problems))
        if (line["stage"], line["date"]) != (stage, date):
            raise Refused("finding-outcome: a line of another stage or date")
    keys = [(line["item"]["repo"], line["item"]["number"]) for line in lines]
    if len(set(keys)) != len(keys):
        raise Refused("finding-outcome: an item is given twice")
    ordered = sorted(lines, key=lambda line: (line["item"]["repo"], line["item"]["number"]))
    return "".join(json.dumps(line, sort_keys=True, separators=(",", ":")) + "\n" for line in ordered)


def files(stage: str, now: str, days: dict) -> dict:
    """Each file to write at `now`, path to text, from `days`: a date to its `(lines, whole)`. A date with no file
    is tried again by a later run."""
    found = {}
    for date in sorted(days):
        lines, whole = days[date]
        text = file(stage, date, lines, whole) if ready(stage, date, now) else None
        if text is not None:
            found[path(stage, date)] = text
    return found
