"""The dated outcome files a day at a time (`controller/days.py`): which dates are due, and a date's file as text
(design section 8.7, decision 1687)."""
from __future__ import annotations

import json
import unittest

from controller import days
from controller.shared import Refused
from tests.support import ROOT

DATE, NOW = "2026-12-04", "2026-12-05T00:00:00Z"


def line(number=42, name="finding-outcome.json", repo="combsmith/software-factory", **change) -> dict:
    found = json.loads((ROOT / "examples" / name).read_text(encoding="utf-8"))
    return dict(found, item={"repo": repo, "number": number}, **change)


def later(number=42, **change) -> dict:
    return line(number, "finding-outcome.later.json", **change)


class Due(unittest.TestCase):
    def test_a_close_file_is_due_from_the_day_after_its_date(self):
        self.assertFalse(days.ready("close", DATE, "2026-12-04T23:59:59Z"))
        self.assertTrue(days.ready("close", DATE, "2026-12-05T00:00:00Z"))

    def test_a_later_file_is_due_sixty_one_days_after_its_date(self):
        self.assertFalse(days.ready("later", DATE, "2027-02-02T23:59:59Z"))
        self.assertTrue(days.ready("later", DATE, "2027-02-03T00:00:00Z"))

    def test_a_date_or_a_time_that_is_none_is_never_due(self):
        for date, now in ((None, NOW), ("2026-12-4", NOW), ("2026-02-30", NOW), ("yesterday", NOW), (DATE, None),
                          (DATE, "2026-12-05"), (DATE, "soon")):
            self.assertFalse(days.ready("close", date, now), (date, now))
        for first, last in ((None, DATE), (DATE, None), ("2026-13-01", DATE), (DATE, "soon")):
            self.assertEqual(days.due("close", NOW, first, last), [], (first, last))
        self.assertEqual(days.due("close", None, DATE, DATE), [])

    def test_a_range_gives_its_due_dates_oldest_first_and_both_ends(self):
        self.assertEqual(days.due("close", "2026-12-03T12:00:00Z", "2026-11-29", "2026-12-04"),
                         ["2026-11-29", "2026-11-30", "2026-12-01", "2026-12-02"])
        self.assertEqual(days.due("close", NOW, DATE, DATE), [DATE])
        self.assertEqual(days.due("close", NOW, "2026-12-05", DATE), [])     # a range that ends before it starts
        self.assertEqual(days.due("later", "2027-01-12T00:00:00Z", "2026-11-11", "2026-12-04"),
                         ["2026-11-11", "2026-11-12"])

    def test_a_file_is_named_for_its_stage_and_date(self):
        self.assertEqual(days.path("close", DATE), "view/outcomes/2026-12-04.jsonl")
        self.assertEqual(days.path("later", DATE), "view/later/2026-12-04.jsonl")


class File(unittest.TestCase):
    def test_a_file_holds_a_line_to_an_item_by_repo_and_number(self):
        given = [line(10), line(9), line(7, repo="combsmith/software-factory-other"),
                 line(3, "finding-outcome.closed-not-merged.json")]
        text = days.file("close", DATE, given, True)
        self.assertTrue(text.endswith("\n"))
        read = [json.loads(row) for row in text.splitlines()]
        self.assertEqual([(row["item"]["repo"], row["item"]["number"]) for row in read],
                         [("combsmith/software-factory", 3), ("combsmith/software-factory", 9),
                          ("combsmith/software-factory", 10), ("combsmith/software-factory-other", 7)])
        self.assertEqual(read[1], line(9))
        self.assertEqual(text.splitlines()[1], json.dumps(line(9), sort_keys=True, separators=(",", ":")))

    def test_a_date_not_read_whole_has_no_file(self):
        for whole in (False, None, 1, "yes"):
            self.assertIsNone(days.file("close", DATE, [line()], whole), whole)
        self.assertIsNone(days.file("close", DATE, [], False))

    def test_a_whole_day_with_no_item_is_an_empty_file(self):
        self.assertEqual(days.file("close", DATE, [], True), "")
        self.assertEqual(days.files("close", NOW, {DATE: ([], True)}), {"view/outcomes/2026-12-04.jsonl": ""})

    def test_a_line_the_writer_cannot_state_refuses_the_file(self):
        unsuited = line(fix_forward="measured")     # the schema takes it; section 8.7's refusals do not
        invalid = line(outcome="fine")
        for bad in (unsuited, invalid):
            with self.assertRaises(Refused):
                days.file("close", DATE, [line(41), bad], True)

    def test_a_line_of_another_stage_or_date_refuses_the_file(self):
        with self.assertRaises(Refused):
            days.file("close", DATE, [line(date="2026-12-03")], True)
        with self.assertRaises(Refused):
            days.file("close", DATE, [later()], True)
        with self.assertRaises(Refused):
            days.file("later", DATE, [line()], True)
        self.assertEqual(len(days.file("later", DATE, [later()], True).splitlines()), 1)

    def test_an_item_given_twice_refuses_the_file(self):
        with self.assertRaises(Refused):
            days.file("close", DATE, [line(42), line(42, "finding-outcome.closed-not-merged.json")], True)
        self.assertEqual(len(days.file("close", DATE, [line(42), line(42, repo="combsmith/another")], True).splitlines()), 2)


class Files(unittest.TestCase):
    DAYS = {"2026-12-02": ([line(5, date="2026-12-02"), line(4, date="2026-12-02")], True),
            "2026-12-03": ([line(6, date="2026-12-03")], False),
            "2026-12-04": ([line(8), line(7)], True),
            "2026-12-05": ([line(9, date="2026-12-05")], True)}

    def test_a_date_not_due_or_not_read_whole_is_left_for_a_later_run(self):
        self.assertEqual(sorted(days.files("close", "2026-12-05T09:00:00Z", self.DAYS)),
                         ["view/outcomes/2026-12-02.jsonl", "view/outcomes/2026-12-04.jsonl"])
        self.assertEqual(days.files("later", "2026-12-05T09:00:00Z", {DATE: ([later()], True)}), {})

    def test_a_view_rebuilt_over_a_range_equals_the_one_written_day_by_day(self):
        # Day by day: each run at its own time writes the dates then due and whole. The rebuild: one run later, over
        # the whole range, its items read in another order.
        written = {}
        for now in ("2026-12-03T09:00:00Z", "2026-12-04T09:00:00Z", "2026-12-05T09:00:00Z", "2026-12-06T09:00:00Z"):
            for name, text in days.files("close", now, self.DAYS).items():
                self.assertEqual(written.setdefault(name, text), text)     # a file once made is the same text again
        again = {date: (list(reversed(lines)), whole) for date, (lines, whole) in reversed(list(self.DAYS.items()))}
        rebuilt = days.files("close", "2027-01-15T00:00:00Z", again)
        self.assertEqual(rebuilt, written)
        self.assertEqual(sorted(rebuilt), [days.path("close", d) for d in ("2026-12-02", "2026-12-04", "2026-12-05")])
        self.assertEqual([json.loads(row)["item"]["number"] for row in rebuilt["view/outcomes/2026-12-02.jsonl"].splitlines()],
                         [4, 5])


if __name__ == "__main__":
    unittest.main()
