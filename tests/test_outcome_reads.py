"""What the outcome job reads of each due date (`controller/outcome_reads.py`; issue 2004): a `close` line for each
item, a date skipped with one code, and the dates after a refused token held back."""
from __future__ import annotations

import unittest
import unittest.mock

from adapters import closed, github
from controller import outcome_reads, publish
from tests.test_publish import Hub

NOW, REPO, BRANCH = "2026-12-06T09:00:00Z", "combsmith/software-factory", "main"
CONTROL_ROOM, HISTORY = "combsmith/software-factory-control-room", "history"
WORKFLOWS, DISPATCHER, POLLER, OWNER, LENSES = ["pr-review.yml"], ("Bot", 1), "poller.yml", "pr-review", ["pr-review", "security"]
FIRST, SECOND, THIRD, FOURTH = "2026-12-02", "2026-12-03", "2026-12-04", "2026-12-05"
TRANSPORT, SLEEP, ACCOUNTS = object(), object(), object()
SECRET = "a token's text"     # a fault's text, which no code or file may hold


def ended(number: int, merged: bool = True, final=None) -> dict:
    return {"number": number, "created": "2026-12-01T10:00:00Z", "ended": "merged" if merged else "closed",
            "merged_at": "2026-12-03T10:00:00Z" if merged else None, "final": final, "head": "a" * 40, "base": "main"}


class Reads:
    """`closed.ended` and `closed.item` as a fixture gives them: an item's number to its read, or to the fault raised."""

    def __init__(self, dates: dict, faults=None, broken=None, overridden=None):
        self.dates, self.faults, self.broken, self.asked, self.walked = dates, faults or {}, broken, [], []
        self.overridden = overridden or {}     # an item's number to its pass record's override, else merged

    def ended(self, transport, repo, dates, sleep):
        assert (transport, repo, sleep) == (TRANSPORT, REPO, SLEEP)
        self.walked.append(list(dates))
        if self.broken is not None:
            raise self.broken
        return {date: got for date, got in self.dates.items() if date in dates}

    def item(self, transport, repo, branch, workflows, dispatcher, poller, number, created, merged_at, now, lenses,
             owner, accounts, end, sleep):
        assert (transport, accounts, sleep) == (TRANSPORT, ACCOUNTS, SLEEP)
        assert end["number"] == number and end["merged_at"] == merged_at     # its own ended_on entry
        self.asked.append((repo, branch, workflows, dispatcher, poller, number, created, merged_at, now, lenses, owner))
        if number in self.faults:
            raise self.faults[number]
        return {"runs": [], "rulings": [], "later": {}, "places": {}, "opened": {},
                "overridden": self.overridden.get(number, merged_at is not None)}

    def read(self, first=FIRST, last=FOURTH, now=NOW) -> tuple:
        # Patched to the real signatures, so that a call the adapter would refuse fails here too.
        with unittest.mock.patch.object(closed, "ended", autospec=True, side_effect=self.ended), \
                unittest.mock.patch.object(closed, "item", autospec=True, side_effect=self.item):
            return outcome_reads.read(TRANSPORT, REPO, BRANCH, WORKFLOWS, DISPATCHER, POLLER, OWNER, LENSES, ACCOUNTS,
                                      now, first, last, sleep=SLEEP)


def numbers(read: dict) -> dict:
    return {date: ([line["item"]["number"] for line in lines], whole) for date, (lines, whole) in read.items()}


class OutcomeReads(unittest.TestCase):
    def test_a_date_skipped_leaves_the_next_written(self):  # the 12-15 ruling on issue 1676, part 4
        reads = Reads({FIRST: [ended(4)], SECOND: [ended(6), ended(5, merged=False)]},
                      faults={4: github.Unanswered(SECRET)})
        read, codes = reads.read(last=SECOND)
        self.assertEqual(numbers(read), {FIRST: ([], False), SECOND: ([6, 5], True)})
        self.assertEqual(codes, {FIRST: "unanswered"})
        hub = Hub()
        sent, refused = publish.publish(hub, CONTROL_ROOM, HISTORY, "close", NOW, read)
        self.assertEqual((sent, refused), ({"view/outcomes/%s.jsonl" % SECOND: ("created", None)}, []))
        self.assertNotIn(SECRET, repr((read, codes, hub.files())))

    def test_each_item_is_read_with_the_lenses_its_line_keeps(self):
        reads = Reads({FIRST: [ended(4)], SECOND: [ended(5, merged=False)]})
        read, codes = reads.read(last=SECOND)
        self.assertEqual(reads.asked, [
            (REPO, BRANCH, WORKFLOWS, DISPATCHER, POLLER, 4, "2026-12-01T10:00:00Z", "2026-12-03T10:00:00Z", NOW, LENSES,
             OWNER),
            (REPO, BRANCH, WORKFLOWS, DISPATCHER, POLLER, 5, "2026-12-01T10:00:00Z", None, NOW, LENSES, OWNER)])
        (line,), _ = read[FIRST]
        self.assertEqual((line["stage"], line["date"], line["item"], line["ended"]),
                         ("close", FIRST, {"repo": REPO, "number": 4}, "merged"))
        self.assertEqual((read[SECOND][0][0]["item"]["number"], read[SECOND][0][0]["ended"]), (5, "closed"))
        self.assertEqual(codes, {})
        findings, runs = [{"finding": "f"}], [("r", [])]
        with unittest.mock.patch.object(outcome_reads.outcomes, "found", return_value=(findings, runs, False)), \
                unittest.mock.patch.object(outcome_reads.outcomes, "at_close", return_value={}) as at_close:
            reads.read(last=FIRST)
        self.assertEqual(at_close.call_args.args[-3:], (findings, runs, LENSES))
        self.assertEqual(at_close.call_args.args[:5], ({"repo": REPO, "number": 4}, FIRST, "merged", None, True))
        self.assertIs(at_close.call_args.kwargs["every_run_read"], False)
        # A merged item no override let in, at a content its read gives: both reach its line as read.
        final = "sha256:" + "c" * 64
        kept = Reads({FIRST: [ended(4, final=final)]}, overridden={4: False})
        with unittest.mock.patch.object(outcome_reads.outcomes, "found", return_value=(findings, runs, True)), \
                unittest.mock.patch.object(outcome_reads.outcomes, "at_close", return_value={}) as at_close:
            kept.read(last=FIRST)
        self.assertEqual(at_close.call_args.args[:5], ({"repo": REPO, "number": 4}, FIRST, "merged", final, False))

    def test_a_fault_is_told_by_its_status_alone(self):
        for fault, said in ((github.Answered(401, SECRET), "token_refused"), (github.Answered(403, SECRET), "token_refused"),
                            (github.Answered(429, SECRET), "github_unavailable"),
                            (github.Answered(500, SECRET), "github_unavailable"),
                            (github.Answered(599, SECRET), "github_unavailable"),
                            (github.Answered(400, SECRET), "answered"), (github.Answered(402, SECRET), "answered"),
                            (github.Answered(428, SECRET), "answered"), (github.Answered(430, SECRET), "answered"),
                            (github.Answered(499, SECRET), "answered"),
                            (github.Answered(404, SECRET), "answered"), (github.Answered(422, SECRET), "answered"),
                            (github.Answered(600, SECRET), "answered"), (github.RedirectRefused(301), "answered"),
                            (github.Unanswered(SECRET), "unanswered"), (closed.PastBound(SECRET), "unanswered")):
            with self.subTest(fault=type(fault).__name__, status=getattr(fault, "status", None)):
                self.assertEqual(outcome_reads.code(fault), said)
        odd = github.Answered(401, SECRET)
        odd.status = True     # a status that is no number is none
        self.assertEqual(outcome_reads.code(odd), "unanswered")
        unread = Reads({FIRST: [ended(4)]}, faults={4: github.Answered(502, SECRET)})
        self.assertEqual(unread.read(last=FIRST)[1], {FIRST: "github_unavailable"})
        gone = Reads({FIRST: [ended(4)]})
        with unittest.mock.patch.object(outcome_reads.outcomes, "found", return_value=None):
            self.assertEqual(gone.read(last=FIRST), ({FIRST: ([], False)}, {FIRST: "unanswered"}))

    def test_after_a_refused_token_or_no_answer_the_later_dates_are_held_back(self):
        for status, said in ((401, "token_refused"), (503, "github_unavailable")):
            with self.subTest(status=status):
                reads = Reads({FIRST: [ended(4)], SECOND: [ended(5), ended(6)], THIRD: [ended(7)], FOURTH: [ended(8)]},
                              faults={6: github.Answered(status, SECRET)})
                read, codes = reads.read()
                self.assertEqual(numbers(read), {FIRST: ([4], True), SECOND: ([], False), THIRD: ([], False),
                                                 FOURTH: ([], False)})
                self.assertEqual(codes, {SECOND: said, THIRD: "held_back", FOURTH: "held_back"})
                self.assertEqual([asked[5] for asked in reads.asked], [4, 5, 6])
        for fault, said in ((github.Answered(404, SECRET), "answered"), (github.Unanswered(SECRET), "unanswered")):
            with self.subTest(code=said):
                reads = Reads({FIRST: [ended(5), ended(6), ended(3)], SECOND: [ended(7)]}, faults={6: fault})
                read, codes = reads.read(last=SECOND)
                self.assertEqual(numbers(read), {FIRST: ([], False), SECOND: ([7], True)})
                self.assertEqual(codes, {FIRST: said})
                self.assertEqual([asked[5] for asked in reads.asked], [5, 6, 7])

    def test_a_date_past_the_bound_or_left_out_by_the_walk_is_skipped(self):
        reads = Reads({FIRST: closed.PAST_BOUND, THIRD: []})
        read, codes = reads.read(last=THIRD)
        self.assertEqual(numbers(read), {FIRST: ([], False), SECOND: ([], False), THIRD: ([], True)})
        self.assertEqual(codes, {FIRST: "past_bound", SECOND: "unanswered"})
        self.assertEqual(reads.walked, [[FIRST, SECOND, THIRD]])

    def test_a_walk_that_raises_gives_each_due_date_its_code(self):
        for fault, said in ((github.Answered(403, SECRET), "token_refused"), (github.Unanswered(SECRET), "unanswered")):
            with self.subTest(code=said):
                read, codes = Reads({FIRST: []}, broken=fault).read(first="2026-09-07", last="2026-09-08")
                self.assertEqual(read, {"2026-09-08": ([], False)})
                self.assertEqual(codes, {"2026-09-07": "past_retention", "2026-09-08": said})
                read, codes = Reads({FIRST: []}, broken=fault).read(last=SECOND)
                self.assertEqual(read, {FIRST: ([], False), SECOND: ([], False)})
                self.assertIsNot(read[FIRST][0], read[SECOND][0])
                self.assertEqual(codes, {FIRST: said, SECOND: said})

    def test_a_date_past_the_horizon_is_told_and_never_walked(self):
        reads = Reads({"2026-09-07": [ended(3)], "2026-09-08": [ended(4)]})
        read, codes = reads.read(first="2026-09-07", last="2026-09-08")
        self.assertEqual(reads.walked, [["2026-09-08"]])
        self.assertEqual(numbers(read), {"2026-09-08": ([4], True)})
        self.assertEqual(codes, {"2026-09-07": "past_retention"})
        none = Reads({})
        self.assertEqual(none.read(first="2026-09-01", last="2026-09-02"),
                         ({}, {"2026-09-01": "past_retention", "2026-09-02": "past_retention"}))
        self.assertEqual(none.walked, [])


if __name__ == "__main__":
    unittest.main()
