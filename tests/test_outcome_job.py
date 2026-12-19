"""The outcome job's join (`controller/outcome_job.py`; issue 2004): the handoff of what was read, the files sent of it,
and one code for each date not written."""
from __future__ import annotations

import copy
import datetime
import json
import unittest
import unittest.mock

from adapters import closed, github
from controller import days, outcome_job, publish
from controller.shared import Refused, errors, moment, text
from tests.support import ROOT
from tests.test_outcome_reads import (ACCOUNTS, BRANCH, CONTROL_ROOM, DISPATCHER, FIRST, FOURTH, HISTORY, LENSES, NOW,
                                      OWNER, POLLER, REPO, SECOND, SECRET, SLEEP, THIRD, TRANSPORT, WORKFLOWS, Reads,
                                      ended)
from tests.test_publish import Hub

PATH = "view/outcomes/%s.jsonl"


def sent(hub: Hub, document: dict) -> tuple:
    """`publish`'s `(sent, refused)` of what the join hands it."""
    return publish.publish(hub, CONTROL_ROOM, HISTORY, *outcome_job.handed(document))


def derived(reads: Reads, first=FIRST, last=FOURTH, now=NOW) -> dict:
    """The handoff of what `reads` gives, through the real reader."""
    with unittest.mock.patch.object(closed, "ended", autospec=True, side_effect=reads.ended), \
            unittest.mock.patch.object(closed, "item", autospec=True, side_effect=reads.item):
        return outcome_job.derived(TRANSPORT, REPO, BRANCH, WORKFLOWS, DISPATCHER, POLLER, OWNER, LENSES, ACCOUNTS, now,
                                   first, last, SLEEP)


def on_day(date: str, day: int) -> str:
    """The first moment of `date`'s day `day` in `ready`'s measure."""
    return text(moment(date + "T06:00:00Z") + datetime.timedelta(days=day))


class OutcomeJob(unittest.TestCase):
    def test_a_date_past_the_bound_calls_a_person_from_its_seventy_sixth_day(self):  # decision 2033
        for day, expiring in ((75, False), (76, True), (89, True), (90, False)):
            with self.subTest(day=day):
                at = on_day(FIRST, day)
                self.assertIs(days.expiring(FIRST, at), expiring)
                self.assertIs(days.expiring(FIRST, text(moment(at) - datetime.timedelta(seconds=1))),
                              day - 1 in range(76, 90))
        self.assertFalse(days.expiring(None, NOW) or days.expiring(FIRST, None) or days.expiring("2026-12-2", NOW))
        for day, said in ((75, "past_bound"), (76, "past_bound_expiring"), (89, "past_bound_expiring")):
            with self.subTest(said=said, day=day):
                document = derived(Reads({FIRST: closed.PAST_BOUND}), last=FIRST, now=on_day(FIRST, day))
                self.assertEqual(document["skipped"], [{"date": FIRST, "code": said}])
        # Another code is told as read, whatever the day.
        document = derived(Reads({FIRST: [ended(4)]}, faults={4: github.Unanswered(SECRET)}), last=FIRST,
                           now=on_day(FIRST, 80))
        self.assertEqual(document["skipped"], [{"date": FIRST, "code": "unanswered"}])

    def test_each_date_not_written_tells_one_code_and_a_file_written_none(self):
        reads = Reads({FIRST: [ended(4)], SECOND: [ended(5)], THIRD: [], FOURTH: closed.PAST_BOUND},
                      faults={4: github.Answered(404, SECRET)})
        document = derived(reads)
        self.assertEqual(errors(document, "outcome-handoff"), [])
        self.assertEqual(([day["date"] for day in document["days"]], document["skipped"]),
                         ([SECOND, THIRD], [{"date": FIRST, "code": "answered"}, {"date": FOURTH, "code": "past_bound"}]))
        hub = Hub(422, 201)
        found, refused = sent(hub, document)
        self.assertEqual(found, {PATH % SECOND: ("already_there", None), PATH % THIRD: ("created", None)})
        self.assertEqual(outcome_job.told(document, found, refused), ["%s answered" % FIRST, "%s past_bound" % FOURTH])
        for status, told in ((409, [(SECOND, "conflict")]), (401, [(SECOND, "token_refused"), (THIRD, "held_back")])):
            with self.subTest(status=status):
                failed = sent(Hub(status, 201), document)
                self.assertEqual(outcome_job.told(document, *failed),
                                 ["%s %s" % pair for pair in [(FIRST, "answered")] + told + [(FOURTH, "past_bound")]])
        self.assertNotIn(SECRET, repr((document, hub.files())))

    def test_a_refused_date_tells_its_own_code(self):
        document = derived(Reads({FIRST: [ended(4)], SECOND: [ended(5)]}), last=SECOND)
        document["days"][0]["lines"][0]["date"] = SECOND     # a line of another date: days.files refuses its file
        hub = Hub()
        found, refused = sent(hub, document)
        self.assertEqual((found, refused), ({PATH % SECOND: ("created", None)}, [FIRST]))
        self.assertEqual(outcome_job.told(document, found, refused), ["%s refused" % FIRST])

    def test_a_handoff_outside_its_schema_or_naming_a_date_twice_sends_nothing(self):
        document = derived(Reads({FIRST: [ended(4)], SECOND: []}, faults={}), last=SECOND)
        broken = []
        for change in (lambda d: d["skipped"].append({"date": THIRD, "code": SECRET}),
                       lambda d: d["skipped"].append({"date": FIRST, "code": "unanswered"}),
                       lambda d: d["days"].append({"date": SECOND, "lines": []}),
                       lambda d: d.update(stage="later"), lambda d: d.pop("now"),
                       lambda d: d["days"][0]["lines"][0].update(item="a path")):
            wrong = copy.deepcopy(document)
            change(wrong)
            broken.append(wrong)
        for wrong in broken:
            with self.subTest(wrong=wrong["skipped"]):
                hub = Hub()
                with self.assertRaises(Refused):
                    sent(hub, wrong)
                self.assertEqual(hub.sent, [])
        hub = Hub()
        self.assertEqual(len(sent(hub, document)[0]), 2)
        # What the read hands on is held to the schema too: a code the read never says is refused there.
        with unittest.mock.patch.object(outcome_job.outcome_reads, "read", return_value=({}, {FIRST: SECRET})), \
                self.assertRaises(Refused):
            outcome_job.derived(TRANSPORT, REPO, BRANCH, WORKFLOWS, DISPATCHER, POLLER, OWNER, LENSES, ACCOUNTS, NOW,
                                FIRST, FIRST, SLEEP)

    def test_the_files_are_sent_at_the_reads_moment_and_stage(self):
        document = derived(Reads({FIRST: []}), last=FIRST)
        self.assertEqual(outcome_job.handed(document), ("close", NOW, {FIRST: ([], True)}))
        # A handoff of a moment before its date was due sends nothing, whenever it is sent.
        early = dict(document, now="2026-12-03T05:59:59Z")
        hub = Hub()
        self.assertEqual(sent(hub, early), ({}, []))
        self.assertEqual(hub.sent, [])

    def test_the_example_is_a_handoff_as_the_join_makes_one(self):
        example = json.loads((ROOT / "examples" / "outcome-handoff.json").read_text(encoding="utf-8"))
        hub = Hub()
        found, refused = sent(hub, example)
        self.assertEqual(sorted(found), [PATH % "2026-12-04", PATH % "2026-12-05"])
        self.assertEqual(outcome_job.told(example, found, refused), ["2026-12-03 unanswered"])


if __name__ == "__main__":
    unittest.main()
