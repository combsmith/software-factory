"""The dated outcome files a day at a time (`controller/days.py`): which dates are due, and a date's file as text
(design section 8.7, decision 1687)."""
from __future__ import annotations

import json
import unittest

from controller import days
from controller.shared import Refused
from tests.support import ROOT

DATE, NOW = "2026-12-04", "2026-12-05T06:00:00Z"


def line(number=42, name="finding-outcome.json", repo="combsmith/software-factory", **change) -> dict:
    found = json.loads((ROOT / "examples" / name).read_text(encoding="utf-8"))
    return dict(found, item={"repo": repo, "number": number}, **change)


def later(number=42, **change) -> dict:
    return line(number, "finding-outcome.later.json", **change)


def stated(found: dict) -> dict:
    """A line as a file states it: its Findings by id, an event's Lenses by name."""
    events = found["events"] and [dict(e, lenses=sorted(e["lenses"], key=lambda v: v["lens"])) for e in found["events"]]
    return dict(found, findings=sorted(found["findings"], key=lambda f: f["finding"]), events=events)


class Due(unittest.TestCase):
    def test_a_close_file_is_due_six_hours_into_the_day_after_its_date(self):
        self.assertFalse(days.ready("close", DATE, "2026-12-04T23:59:59Z"))
        self.assertFalse(days.ready("close", DATE, "2026-12-05T05:59:59Z"))
        self.assertTrue(days.ready("close", DATE, "2026-12-05T06:00:00Z"))

    def test_a_later_file_is_due_sixty_one_days_after_its_date(self):
        self.assertFalse(days.ready("later", DATE, "2027-02-03T05:59:59Z"))
        self.assertTrue(days.ready("later", DATE, "2027-02-03T06:00:00Z"))

    def test_a_date_or_a_time_that_is_none_is_never_due(self):
        for date, now in ((None, NOW), ("2026-12-4", NOW), ("2026-02-30", NOW), ("yesterday", NOW), (DATE, None),
                          (DATE, "2026-12-05"), (DATE, "soon"), ("1999-12-31", NOW), ("2100-01-01", "2200-01-01T00:00:00Z"),
                          ("9999-12-31", NOW)):
            self.assertFalse(days.ready("close", date, now), (date, now))
        self.assertTrue(days.ready("close", "2099-12-31", "2100-01-01T06:00:00Z"))
        self.assertTrue(days.ready("close", "2000-01-01", NOW))
        for first, last in ((None, DATE), (DATE, None), ("2026-13-01", DATE), (DATE, "soon")):
            self.assertEqual(days.due("close", NOW, first, last), [], (first, last))
        self.assertEqual(days.due("close", None, DATE, DATE), [])

    def test_a_range_gives_its_due_dates_oldest_first_and_both_ends(self):
        self.assertEqual(days.due("close", "2026-12-03T12:00:00Z", "2026-11-29", "2026-12-04"),
                         ["2026-11-29", "2026-11-30", "2026-12-01", "2026-12-02"])
        self.assertEqual(days.due("close", NOW, DATE, DATE), [DATE])
        self.assertEqual(days.due("close", NOW, "2026-12-05", DATE), [])     # a range that ends before it starts
        self.assertEqual(days.due("later", "2027-01-12T06:00:00Z", "2026-11-11", "2026-12-04"),
                         ["2026-11-11", "2026-11-12"])

    def test_a_date_past_the_horizon_is_not_walked_and_is_named_past_retention(self):     # issue 2025
        # 12-04's 89th day, 03-03 in `ready`'s measure, ends at 03-04 06:00 and its 90th begins: in each stage alike.
        for stage in ("close", "later"):
            self.assertEqual((days.due(stage, "2027-03-04T05:59:59Z", DATE, DATE),
                              days.past(stage, "2027-03-04T05:59:59Z", DATE, DATE)), ([DATE], []), stage)
            self.assertEqual((days.due(stage, "2027-03-04T06:00:00Z", DATE, DATE),
                              days.past(stage, "2027-03-04T06:00:00Z", DATE, DATE)), ([], [DATE]), stage)
        self.assertEqual(days.due("later", "2027-03-04T06:00:00Z", "2026-12-03", "2026-12-07"),
                         ["2026-12-05", "2026-12-06", "2026-12-07"])
        self.assertEqual(days.past("later", "2027-03-04T06:00:00Z", "2026-12-03", "2026-12-07"), ["2026-12-03", DATE])
        self.assertEqual(days.past("close", NOW, "2026-11-01", DATE), [])     # dates not yet due are no one's
        self.assertEqual((days.past("close", None, DATE, DATE), days.past("close", NOW, None, DATE)), ([], []))
        self.assertEqual((days.HORIZON, days.PAST_RETENTION), (89, "past_retention"))

    def test_a_file_is_named_for_its_stage_and_date(self):
        self.assertEqual(days.path("close", DATE), "view/outcomes/2026-12-04.jsonl")
        self.assertEqual(days.path("later", DATE), "view/later/2026-12-04.jsonl")
        for date in ("../later/2026-12-04", "2026-12-4", "1999-12-31", None):
            with self.assertRaises(Refused):
                days.path("close", date)


class File(unittest.TestCase):
    def test_a_file_holds_a_line_to_an_item_by_repo_and_number(self):
        given = [line(10), line(9), line(7, repo="combsmith/software-factory-other"),
                 line(3, "finding-outcome.closed-not-merged.json")]
        text = days.file("close", DATE, given, True)
        self.assertEqual([row["item"]["number"] for row in given], [10, 9, 7, 3])     # the lines given are left as given
        self.assertTrue(text.endswith("\n"))
        read = [json.loads(row) for row in text.splitlines()]
        self.assertEqual([(row["item"]["repo"], row["item"]["number"]) for row in read],
                         [("combsmith/software-factory", 3), ("combsmith/software-factory", 9),
                          ("combsmith/software-factory", 10), ("combsmith/software-factory-other", 7)])
        self.assertEqual(read[1], stated(line(9)))
        self.assertEqual(text.splitlines()[1], json.dumps(stated(line(9)), sort_keys=True, separators=(",", ":")))

    def test_a_line_states_its_findings_and_an_events_lenses_in_one_order(self):
        given = later()
        turned = dict(given, findings=given["findings"][::-1],
                      events=[dict(given["events"][0], lenses=given["events"][0]["lenses"][::-1])])
        text = days.file("later", DATE, [given], True)
        self.assertEqual(days.file("later", DATE, [turned], True), text)
        read = json.loads(text)
        self.assertEqual([found["finding"] for found in read["findings"]], ["f_3b7a", "f_77d0", "f_9c1e"])
        self.assertEqual([verdict["lens"] for verdict in read["events"][0]["lenses"]], ["coderabbit", "pr-review"])
        self.assertEqual(given, later())

    def test_a_date_not_read_whole_has_no_file(self):
        for whole in (False, None, 1, "yes"):
            self.assertIsNone(days.file("close", DATE, [line()], whole), whole)
        self.assertIsNone(days.file("close", DATE, [], False))

    def test_a_whole_day_with_no_item_is_an_empty_file(self):
        self.assertEqual(days.file("close", DATE, [], True), "")
        self.assertEqual(days.files("close", NOW, {DATE: ([], True)}), ({"view/outcomes/2026-12-04.jsonl": ""}, []))

    def test_what_is_no_list_of_lines_or_no_date_refuses_the_file(self):
        for lines in ({}, None, (), "", {"lines": []}):
            with self.assertRaises(Refused):
                days.file("close", DATE, lines, True)
        for date in ("../escape", "2026-02-30", None):
            with self.assertRaises(Refused):
                days.file("close", date, [], True)

    def test_a_line_the_writer_cannot_state_refuses_the_file(self):
        unsuited = line(fix_forward="measured")     # the schema takes it; section 8.7's refusals do not
        found = line()["findings"]
        invalid = line(findings=[dict(found[0], outcome="fine")] + found[1:])
        for bad in (unsuited, invalid):
            for given in ([line(41), bad], [bad, line(41)]):
                with self.assertRaises(Refused):
                    days.file("close", DATE, given, True)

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
        with self.assertRaises(Refused):
            days.file("close", DATE, [line(42), line(41), line(42)], True)
        self.assertEqual(len(days.file("close", DATE, [line(42), line(42, repo="combsmith/another")], True).splitlines()), 2)


class Files(unittest.TestCase):
    DAYS = {"2026-12-02": ([line(5, date="2026-12-02"), line(4, date="2026-12-02")], True),
            "2026-12-03": ([line(6, date="2026-12-03")], False),
            "2026-12-04": ([line(8), line(7)], True),
            "2026-12-05": ([line(9, date="2026-12-05")], True)}

    def test_a_date_not_due_or_not_read_whole_is_left_for_a_later_run(self):
        found, refused = days.files("close", "2026-12-05T09:00:00Z", self.DAYS)
        self.assertEqual((list(found), refused), (["view/outcomes/2026-12-02.jsonl", "view/outcomes/2026-12-04.jsonl"], []))
        self.assertEqual(days.files("later", "2026-12-05T09:00:00Z", {DATE: ([later()], True)}), ({}, []))
        self.assertEqual(days.files("later", "2027-02-03T06:00:00Z", {DATE: ([later()], True)}),
                         ({"view/later/2026-12-04.jsonl": days.file("later", DATE, [later()], True)}, []))
        for whole in ("no", 1, None):
            self.assertEqual(days.files("close", NOW, {DATE: ([], whole)}), ({}, []), whole)

    def test_a_date_past_the_horizon_has_no_file_though_read_whole(self):     # issue 2025
        given = {"2026-12-03": ([line(6, date="2026-12-03")], True), DATE: ([line(7)], True)}
        self.assertEqual(list(days.files("close", "2027-03-04T05:59:59Z", given)[0]), ["view/outcomes/2026-12-04.jsonl"])
        self.assertEqual(days.files("close", "2027-03-04T06:00:00Z", given), ({}, []))

    def test_a_date_refused_costs_no_other_date_its_file(self):
        given = {"2026-12-02": ([line(5, date="2026-12-02")], True), "2026-12-03": ([line(6)], True),
                 DATE: ([line(7)], True), None: ([], True), "9999-12-31": ([], True), "2026-12-01": ({}, True)}
        found, refused = days.files("close", NOW, given)
        self.assertEqual(list(found), ["view/outcomes/2026-12-02.jsonl", "view/outcomes/2026-12-04.jsonl"])
        self.assertEqual(refused, ["2026-12-01", "2026-12-03"])

    def test_a_view_rebuilt_over_a_range_equals_the_one_written_day_by_day(self):
        # Day by day: each run at its own time writes the dates then due and whole. The rebuild: one run later, over
        # the whole range, its items read in another order.
        written = {}
        for now in ("2026-12-03T09:00:00Z", "2026-12-04T09:00:00Z", "2026-12-05T09:00:00Z", "2026-12-06T09:00:00Z"):
            for name, text in days.files("close", now, self.DAYS)[0].items():
                self.assertEqual(written.setdefault(name, text), text)     # a file once made is the same text again
        again = {date: (list(reversed(lines)), whole) for date, (lines, whole) in reversed(list(self.DAYS.items()))}
        rebuilt, refused = days.files("close", "2027-01-15T00:00:00Z", again)
        self.assertEqual((rebuilt, refused), (written, []))
        self.assertEqual(list(rebuilt), [days.path("close", d) for d in ("2026-12-02", "2026-12-04", "2026-12-05")])
        self.assertEqual([json.loads(row)["item"]["number"] for row in rebuilt["view/outcomes/2026-12-02.jsonl"].splitlines()],
                         [4, 5])


if __name__ == "__main__":
    unittest.main()
