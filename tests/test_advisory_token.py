"""The Controller's alert for an advisory token GitHub did not confirm revoked (decision 0224, issue 925)."""
from __future__ import annotations

import json
import pathlib
import unittest

from controller import shared
from tests.test_controller import NOW, RECORDED, decisions, passed, reads

ROOT = pathlib.Path(__file__).resolve().parent.parent
ALERT = ["advisory_token_not_revoked"]


def unrevoked() -> dict:
    """An `applied/1` whose second advisory Lens's token was not confirmed revoked."""
    done = json.loads((ROOT / "examples" / "applied.json").read_text())
    done["advisory"] = [done["advisory"][0], {"lens": "kimi", "code": "token_not_revoked"}]
    return done


def alerts(*applied, now=NOW, previous=()) -> list:
    return passed(reads(effects=dict(RECORDED, applied=list(applied))), now=now, previous=previous)["alerts"]


class Alert(unittest.TestCase):

    def test_an_advisory_token_not_confirmed_revoked_raises_an_alert_of_its_own_and_no_pause(self):
        done = unrevoked()
        self.assertEqual(shared.errors(done, "applied"), [])
        out = passed(reads(effects=dict(RECORDED, applied=[done])))
        self.assertEqual(shared.errors(out["record"], "pass"), [])
        self.assertEqual(shared.errors(out["view"]["health"], "health"), [])
        self.assertEqual((out["alerts"], out["record"]["alerts"]), (ALERT, ALERT))
        self.assertEqual(out["view"]["health"]["pause"], {"state": "none", "by": []})
        self.assertEqual(decisions(out)[0]["outcome"], "admit")
        # It joins the pass's other alerts and hides none of them.
        bare = {"run": "r_BARE01", "advisory": done["advisory"]}
        self.assertEqual(alerts(done, bare), ALERT + ["reconciliation_unreadable"])

    def test_only_a_lens_whose_token_was_not_confirmed_revoked_raises_it_whichever_record_or_entry(self):
        done = unrevoked()
        revoked = dict(done, advisory=[dict(a, code="shown", key="CR_example") for a in done["advisory"]])
        plain = {k: v for k, v in done.items() if k != "advisory"}
        self.assertEqual(alerts(revoked), [])
        self.assertEqual(alerts(plain, revoked), [])
        self.assertEqual(alerts(plain, done), ALERT)
        self.assertEqual(alerts(done, plain), ALERT)
        self.assertEqual(alerts(dict(done, advisory=list(reversed(done["advisory"])))), ALERT)
        missing = dict(done, advisory=[{"lens": "kimi", "code": "advice_missing"}])
        self.assertEqual(shared.errors(missing, "applied"), [])
        self.assertEqual(alerts(missing, plain), [])

    def test_a_record_that_is_no_applied_record_gives_no_token_alert(self):
        done = unrevoked()
        out = passed(reads(effects=dict(RECORDED, applied=[dict(done, run="")])))
        self.assertEqual(out["record"]["advisory_unrevoked"], [])
        bare = {"run": done["run"], "advisory": done["advisory"]}
        self.assertEqual(alerts(bare), ["reconciliation_unreadable"])

    def test_the_alert_stands_for_the_tokens_hour_from_the_pass_that_first_read_it(self):
        done = unrevoked()
        out = passed(reads(effects=dict(RECORDED, applied=[done])))
        self.assertEqual(out["record"]["advisory_unrevoked"], [{"run": done["run"], "at": NOW}])
        two = passed(reads(effects=dict(RECORDED, applied=[done, dict(done, run="r_000002")])))
        self.assertEqual(two["record"]["advisory_unrevoked"], [{"run": "r_000002", "at": NOW}, {"run": done["run"], "at": NOW}])
        on = passed(reads(), now="2026-10-11T13:59:59Z", previous=[out["record"]])
        self.assertEqual((on["alerts"], on["record"]["advisory_unrevoked"]), (ALERT, [{"run": done["run"], "at": NOW}]))
        self.assertEqual(passed(reads(), now="2026-10-11T14:00:00Z", previous=[on["record"]])["alerts"], ALERT)
        past = passed(reads(), now="2026-10-11T14:00:01Z", previous=[out["record"], on["record"]])
        self.assertEqual((past["alerts"], past["record"]["advisory_unrevoked"]), ([], []))
        # Read again by a later pass, as when the records before could not be read, it keeps its first stamp.
        again = passed(reads(effects=dict(RECORDED, applied=[done])), now="2026-10-11T13:30:00Z", previous=[out["record"]])
        self.assertEqual(again["record"]["advisory_unrevoked"], [{"run": done["run"], "at": NOW}])
        # Read again past its hour, while the record before still carries it, it raises nothing more.
        late = passed(reads(effects=dict(RECORDED, applied=[done])), now="2026-10-11T14:00:01Z", previous=[on["record"]])
        self.assertEqual((late["alerts"], late["record"]["advisory_unrevoked"]), ([], []))

    def test_a_stamp_at_no_moment_or_after_the_pass_is_stamped_again(self):
        done = unrevoked()
        record = passed(reads(effects=dict(RECORDED, applied=[done])))["record"]
        for odd in ("2026-02-31T12:00:00Z", "2026-10-11T15:00:00Z"):
            bad = dict(record, advisory_unrevoked=[{"run": done["run"], "at": odd}])
            self.assertEqual(shared.errors(bad, "pass"), [])
            got = passed(reads(), now="2026-10-11T14:30:00Z", previous=[bad])
            self.assertEqual((got["alerts"], got["record"]["advisory_unrevoked"]),
                             (ALERT, [{"run": done["run"], "at": "2026-10-11T14:30:00Z"}]))

    def test_either_record_before_carries_it_and_the_earliest_stamp_holds(self):
        done = unrevoked()
        record = passed(reads(effects=dict(RECORDED, applied=[done])))["record"]
        for empty in (dict(record, now="2026-10-11T12:55:00Z", advisory_unrevoked=[]),
                      dict(record, now="2026-10-11T13:05:00Z", advisory_unrevoked=[])):
            self.assertEqual(passed(reads(), now="2026-10-11T13:30:00Z", previous=[record, empty])["alerts"], ALERT)
        late = dict(record, now="2026-10-11T12:50:00Z",
                    advisory_unrevoked=[{"run": done["run"], "at": "2026-10-11T13:04:00Z"}])
        early = dict(record, now="2026-10-11T13:05:00Z",
                     advisory_unrevoked=[{"run": done["run"], "at": "2026-10-11T13:00:00Z"}])
        self.assertEqual(passed(reads(), now="2026-10-11T14:02:00Z", previous=[late, early])["alerts"], [])
        other = dict(record, now="2026-10-11T13:10:00Z",
                     advisory_unrevoked=[{"run": done["run"], "at": "2026-10-11T13:10:00Z"},
                                         {"run": "r_OTHER1", "at": "2026-10-11T13:10:00Z"}])
        both = passed(reads(), now="2026-10-11T13:20:00Z", previous=[record, other])["record"]["advisory_unrevoked"]
        self.assertEqual(both, [{"run": done["run"], "at": NOW}, {"run": "r_OTHER1", "at": "2026-10-11T13:10:00Z"}])
        self.assertEqual(passed(reads(), now="2026-10-11T14:05:00Z", previous=[other, record])["record"]["advisory_unrevoked"],
                         [{"run": "r_OTHER1", "at": "2026-10-11T13:10:00Z"}])
        # A stamp that must be stamped again loses to a good, earlier one in the other record.
        odd = dict(record, now="2026-10-11T13:05:00Z",
                   advisory_unrevoked=[{"run": done["run"], "at": "2026-02-31T12:00:00Z"}])
        self.assertEqual(passed(reads(), now="2026-10-11T13:30:00Z", previous=[record, odd])["record"]["advisory_unrevoked"],
                         [{"run": done["run"], "at": NOW}])

    def test_past_what_a_record_holds_the_latest_stamps_are_carried_and_the_pass_stands(self):
        done = unrevoked()
        record = passed(reads(), now="2026-10-11T12:50:00Z")["record"]
        # The earliest stamp is on the last Run, which neither the order read nor the Run's name puts first.
        many = [{"run": "r_%06d" % i, "at": "2026-10-11T12:30:00Z" if i == 999 else "2026-10-11T12:40:00Z"}
                for i in range(1000)]
        out = passed(reads(effects=dict(RECORDED, applied=[done])), previous=[dict(record, advisory_unrevoked=many)])
        carried = out["record"]["advisory_unrevoked"]
        self.assertEqual((len(carried), out["alerts"]), (1000, ALERT))
        self.assertIn({"run": done["run"], "at": NOW}, carried)
        self.assertNotIn(many[999], carried)
        self.assertIn(many[0], carried)


if __name__ == "__main__":
    unittest.main()
