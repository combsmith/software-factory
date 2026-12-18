"""What the outcome job reads of each due date for `controller/publish.py` (decision 2171): each item's `close` line,
and a code for each date skipped. Its caller holds the token, the clock and the sleep."""
from __future__ import annotations

from adapters import closed
from adapters.github import Unanswered
from controller import days, outcomes
from controller.publish import HELD_BACK, STOPS

STAGE = "close"     # the `later` stage's line is not built yet
TOKEN_REFUSED, UNAVAILABLE, ANSWERED, UNANSWERED, PAST_BOUND = (
    "token_refused", "github_unavailable", "answered", "unanswered", "past_bound")


def code(fault: Unanswered) -> str:
    """A fault's code, from GitHub's status where it answered one; never the fault's text."""
    status = getattr(fault, "status", None)
    if type(status) is not int:
        return UNANSWERED
    if status in (401, 403):
        return TOKEN_REFUSED
    if status == 429 or 500 <= status <= 599:
        return UNAVAILABLE
    return ANSWERED


def read(transport, repo: str, branch: str, workflows: list, dispatcher: tuple, poller: str, owner: str, lenses,
         accounts, now: str, first: str, last: str, sleep) -> tuple:
    """`(read, codes)`: `{date: (lines, whole)}` of each date `days.due` names, `([], False)` where skipped, as `publish`
    takes it; and `{date: code}` of each date skipped or past the horizon."""
    codes = dict.fromkeys(days.past(STAGE, now, first, last), days.PAST_RETENTION)
    dates = days.due(STAGE, now, first, last)
    found = {}
    if not dates:
        return found, codes
    try:
        ended = closed.ended(transport, repo, dates, sleep=sleep)
    except Unanswered as fault:
        return {date: ([], False) for date in dates}, dict(codes, **dict.fromkeys(dates, code(fault)))
    stopped = False
    for date in dates:     # oldest first, nearest its Runs' expiry
        items = ended.get(date)
        if stopped:
            codes[date] = HELD_BACK
        elif items is None:     # left out by the walk: it may yet be read
            codes[date] = UNANSWERED
        elif items is closed.PAST_BOUND:
            codes[date] = PAST_BOUND
        else:
            try:
                found[date] = ([_line(transport, repo, branch, workflows, dispatcher, poller, owner, lenses, accounts,
                                      now, date, item, sleep) for item in items], True)
                continue
            except Unanswered as fault:
                codes[date] = code(fault)
                stopped = codes[date] in STOPS
        found[date] = ([], False)
    return found, codes


def _line(transport, repo, branch, workflows, dispatcher, poller, owner, lenses, accounts, now, date, item,
          sleep) -> dict:
    # The same Lenses are read and kept (issue 1676).
    read = closed.item(transport, repo, branch, workflows, dispatcher, poller, item["number"], item["created"],
                       item["merged_at"], now, lenses, owner, accounts, item,
                       sleep=sleep)
    got = outcomes.found(read)
    if got is None:
        raise Unanswered("the item's Runs were not read whole")
    findings, runs, every_run_read = got
    return outcomes.at_close({"repo": repo, "number": item["number"]}, date, item["ended"], item["final"],
                             read["overridden"], findings, runs, lenses, every_run_read=every_run_read)
