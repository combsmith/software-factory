"""The outcome job's read step (`adapters/outcome_step.py`; issue 2004): the dates it reads, the token it reads under,
the handoff it writes and the codes it prints."""
from __future__ import annotations

import contextlib
import datetime
import io
import json
import pathlib
import tempfile
import unittest
import unittest.mock

from adapters import closed, facts, github, outcome_step
from controller import days, outcome_job
from controller.shared import Refused, errors
from tests.support import ROOT

NOW = "2026-12-06T09:00:00Z"
CLOCK = lambda: datetime.datetime(2026, 12, 6, 9, 0, tzinfo=datetime.timezone.utc).timestamp()
SLEEP, TRANSPORT, SECRET = object(), object(), "a token's text"


def ended(number: int) -> dict:
    return {"number": number, "created": "2026-12-01T10:00:00Z", "ended": "merged",
            "merged_at": "2026-12-03T10:00:00Z", "final": None, "head": "a" * 40, "base": "main"}


class Hub:
    """`closed.ended` and `closed.item` as a fixture gives them, each call kept."""

    def __init__(self, dates: dict, broken=None):
        self.dates, self.broken, self.walked, self.asked = dates, broken, [], []

    def ended(self, transport, repo, dates, sleep):
        assert (transport, sleep) == (TRANSPORT, SLEEP)
        self.walked.append((repo, list(dates)))
        if self.broken is not None:
            raise self.broken
        return {date: got for date, got in self.dates.items() if date in dates}

    def item(self, transport, repo, branch, workflows, dispatcher, poller, number, created, merged_at, now, lenses,
             owner, accounts, end, sleep):
        self.asked.append((repo, branch, workflows, dispatcher, poller, now, lenses, owner, type(accounts).__name__))
        return {"runs": [], "rulings": [], "later": {}, "places": {}, "opened": {}, "overridden": False}


class OutcomeStep(unittest.TestCase):
    def run_step(self, hub: Hub, argv=(), environ=None, now=CLOCK, there=False) -> tuple:
        """`(code, printed, handoff or None, tokens connected)` of one run in a folder of its own."""
        tokens = []
        environ = {outcome_step.TOKEN: "the job's token"} if environ is None else environ
        with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()) as printed, \
                unittest.mock.patch.object(closed, "ended", autospec=True, side_effect=hub.ended), \
                unittest.mock.patch.object(closed, "item", autospec=True, side_effect=hub.item):
            handoff = pathlib.Path(folder, outcome_step.HANDOFF)
            if there:
                handoff.write_text("{}")
            code = outcome_step.main(list(argv), environ, folder, now, SLEEP,
                                     lambda token: tokens.append(token) or TRANSPORT)
            written = json.loads(handoff.read_text()) if handoff.exists() and not there else None
        return code, printed.getvalue(), written, tokens

    def test_with_no_dates_it_reads_the_last_three_days_under_the_jobs_own_token(self):
        hub = Hub({"2026-12-03": [], "2026-12-04": [], "2026-12-05": [ended(7)]})
        code, printed, written, tokens = self.run_step(hub)
        self.assertEqual((code, printed, tokens), (0, "read\n", ["the job's token"]))
        self.assertEqual(hub.walked, [("combsmith/software-factory", ["2026-12-03", "2026-12-04", "2026-12-05"])])
        self.assertEqual(errors(written, "outcome-handoff"), [])
        self.assertEqual((written["now"], [day["date"] for day in written["days"]]),
                         (NOW, ["2026-12-03", "2026-12-04", "2026-12-05"]))
        # Read as the configuration names the Runs: the pass's run files and the account that dispatches them.
        controller = json.loads((ROOT / "config" / "controller.json").read_text())
        self.assertEqual(hub.asked, [("combsmith/software-factory", "main", facts.run_files_of(controller),
                                      facts.dispatcher_of(controller), "poller.yml", NOW, ["pr-review"], "pr-review",
                                      "Accounts")])
        self.assertEqual(outcome_step.trailing("2027-01-01T00:30:00Z"), ("2026-12-29", "2026-12-31"))

    def test_given_two_dates_it_reads_those_and_anything_else_reads_nothing(self):
        hub = Hub({"2026-12-01": [], "2026-12-02": []})
        self.assertEqual(self.run_step(hub, ["2026-12-01", "2026-12-02"])[0], 0)
        self.assertEqual(hub.walked, [("combsmith/software-factory", ["2026-12-01", "2026-12-02"])])
        for argv in (["2026-12-01"], ["2026-12-01", "2026-12-2"], ["2026-12-01", "x", "2026-12-02"], ["--", "x"],
                     ["2026-12-02", "2026-12-01"]):
            with self.subTest(argv=argv):
                hub = Hub({})
                code, printed, written, tokens = self.run_step(hub, argv)
                self.assertEqual((code, written, tokens, hub.walked), (2, None, [], []))
                self.assertTrue(printed.startswith("usage: "))

    def test_with_no_arguments_it_reads_the_dates_its_environment_gives(self):
        # A workflow's step runs the module bare, so a dispatch's dates come by FIRST and LAST; arguments given win.
        token = {outcome_step.TOKEN: "the job's token"}
        hub = Hub({"2026-12-01": [], "2026-12-02": []})
        self.assertEqual(self.run_step(hub, environ=dict(token, FIRST="2026-12-01", LAST="2026-12-02"))[0], 0)
        self.assertEqual(hub.walked, [("combsmith/software-factory", ["2026-12-01", "2026-12-02"])])
        hub = Hub({})
        self.run_step(hub, ["2026-12-02", "2026-12-02"], dict(token, FIRST="2026-12-01", LAST="2026-12-01"))
        self.assertEqual(hub.walked, [("combsmith/software-factory", ["2026-12-02"])])
        hub = Hub(dict.fromkeys(("2026-12-03", "2026-12-04", "2026-12-05"), []))
        self.assertEqual(self.run_step(hub, environ=dict(token, FIRST="", LAST=""))[0], 0)
        self.assertEqual(hub.walked, [("combsmith/software-factory", ["2026-12-03", "2026-12-04", "2026-12-05"])])
        for given in ({"FIRST": "2026-12-01"}, {"LAST": "2026-12-01"}, {"FIRST": "2026-12-01", "LAST": "x"}):
            with self.subTest(given=given):
                hub = Hub({})
                code, printed, written, tokens = self.run_step(hub, environ=dict(token, **given))
                self.assertEqual((code, written, tokens, hub.walked), (2, None, [], []))

    def test_a_date_past_the_bound_in_its_last_days_fails_the_step_with_its_code(self):  # decision 2033
        first = "2026-09-15"     # on its day 82 at NOW
        self.assertTrue(days.expiring(first, NOW))
        code, printed, written, _ = self.run_step(Hub({first: closed.PAST_BOUND}), [first, first])
        self.assertEqual((code, printed), (1, "%s past_bound_expiring\nread\n" % first))
        self.assertEqual(written["skipped"], [{"date": first, "code": outcome_job.EXPIRING}])
        # Another date skipped is told, and the step passes.
        code, printed, _, _ = self.run_step(Hub({"2026-12-01": closed.PAST_BOUND}), ["2026-12-01", "2026-12-01"])
        self.assertEqual((code, printed), (0, "2026-12-01 past_bound\nread\n"))

    def test_a_date_skipped_for_a_fault_fails_the_step_and_the_handoff_is_written(self):
        code, printed, written, _ = self.run_step(Hub({}, broken=github.Answered(403, SECRET)))
        self.assertEqual((code, printed), (1, "".join("2026-12-0%d token_refused\n" % d for d in (3, 4, 5)) + "read\n"))
        self.assertEqual(errors(written, "outcome-handoff"), [])
        with self.subTest(date="past the horizon"):
            first = "2026-09-01"
            code, printed, _, _ = self.run_step(Hub({}), [first, first])
            self.assertEqual((code, printed), (0, "%s past_retention\nread\n" % first))

    def test_with_no_token_or_a_handoff_already_there_nothing_is_read(self):
        for environ, there, said in (({}, False, "token_unreadable\n"),
                                     ({outcome_step.TOKEN: ""}, False, "token_unreadable\n"),
                                     (None, True, "handoff_there\n")):
            with self.subTest(said=said, there=there):
                hub = Hub({})
                code, printed, written, tokens = self.run_step(hub, environ=environ, there=there)
                self.assertEqual((code, printed, written, tokens, hub.walked), (1, said, None, [], []))

    def test_a_fault_prints_a_code_and_never_its_text(self):
        for fault, said in ((RuntimeError(SECRET), "read_failed\n"), (Refused(SECRET), "handoff_refused\n"),
                            (github.Unanswered(SECRET), "")):
            with self.subTest(said=said):
                code, printed, written, _ = self.run_step(Hub({}, broken=fault))
                self.assertNotIn(SECRET, printed + json.dumps(written))
                if said:
                    self.assertEqual((code, printed, written), (1, said, None))
                else:       # GitHub's fault is the read's code for each date, and the handoff is written
                    self.assertEqual(code, 1)
                    self.assertEqual(printed, "".join("2026-12-0%d unanswered\n" % d for d in (3, 4, 5)) + "read\n")


if __name__ == "__main__":
    unittest.main()
