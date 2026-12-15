"""The dated files sent to the control room (`controller/publish.py`; decision 1687, issue 1686): what
`controller/days.py` made, created once through the view's port."""
from __future__ import annotations

import base64
import unittest
import unittest.mock

from adapters import view
from controller import days, publish
from tests.test_days import later as later_line, line

NOW, REPO, BRANCH = "2026-12-06T09:00:00Z", "combsmith/software-factory-control-room", "history"
READ = {"2026-12-05": ([line(9, date="2026-12-05")], True),
        "2026-12-03": ([line(6, date="2026-12-03")], False),
        "2026-12-02": ([line(5, date="2026-12-02"), line(4, date="2026-12-02")], True),
        "2026-12-04": ([line(8), line(7)], True)}
DUE = ["view/outcomes/2026-12-02.jsonl", "view/outcomes/2026-12-04.jsonl", "view/outcomes/2026-12-05.jsonl"]


class Hub:
    """A transport that answers each create with the next status of `statuses`, the last again once they run out, and
    keeps each request it was sent."""

    def __init__(self, *statuses):
        self.sent, self.statuses = [], list(statuses) or [201]

    def send(self, req: dict) -> dict:
        self.sent.append(req)
        status = self.statuses.pop(0) if len(self.statuses) > 1 else self.statuses[0]
        path = req["path"].split("/contents/", 1)[1]
        body = {"content": {"path": path}} if status == 201 else {"message": view.ALREADY if status == 422 else "no"}
        return {"status": status, "headers": {}, "body": body}

    def files(self) -> list:
        """Each request as `(method, path from the API's root, branch, text)`, in the order sent."""
        return [(req["method"], req["path"], req["body"]["branch"], base64.b64decode(req["body"]["content"]).decode())
                for req in self.sent]


def asked(found: dict) -> list:
    return [("PUT", "/repos/%s/contents/%s" % (REPO, path), BRANCH, text) for path, text in found.items()]


def sent(hub, read=None, stage="close", now=NOW) -> tuple:
    return publish.publish(hub, REPO, BRANCH, stage, now, READ if read is None else read)


class Publish(unittest.TestCase):
    def test_a_dated_file_is_sent_only_as_days_made_it(self):
        hub = Hub()
        made, refused = days.files("close", NOW, READ)
        self.assertEqual(list(made), DUE)       # oldest first, though read in another order
        self.assertEqual(sent(hub), ({path: ("created", None) for path in DUE}, refused))
        self.assertEqual(hub.files(), asked(made))
        later = Hub()
        self.assertEqual(sent(later, {"2026-12-04": ([later_line()], True)}, "later", "2027-02-03T06:00:00Z"),
                         ({"view/later/2026-12-04.jsonl": ("created", None)}, []))
        self.assertEqual(later.files(), asked({"view/later/2026-12-04.jsonl":
                                               days.file("later", "2026-12-04", [later_line()], True)}))
        nothing = Hub()
        self.assertEqual(sent(nothing, now="2026-12-03T05:59:59Z"), ({}, []))
        self.assertEqual(nothing.sent, [])

    def test_a_refused_date_is_sent_nothing_and_costs_no_other_date_its_file(self):
        hub = Hub()
        read = dict(READ, **{"2026-12-01": ([line(3)], True)})     # a line of another date
        self.assertEqual(sent(hub, read), ({path: ("created", None) for path in DUE}, ["2026-12-01"]))
        self.assertEqual(hub.files(), asked(days.files("close", NOW, READ)[0]))

    def test_a_path_already_there_or_refused_alone_leaves_the_next_path_sent(self):
        for status, code in ((422, None), (409, "conflict"), (400, "unexpected")):
            with self.subTest(status=status):
                hub = Hub(status, 201)
                self.assertEqual(sent(hub)[0], dict(zip(DUE, [("already_there" if code is None else "failed", code)]
                                                        + [("created", None)] * 2)))
                self.assertEqual(len(hub.sent), 3)
        hub = Hub()
        with unittest.mock.patch.object(view, "LARGEST", 1):       # each file too large to send
            self.assertEqual(sent(hub)[0], dict.fromkeys(DUE, ("failed", "not_sent")))
        self.assertEqual(hub.sent, [])

    def test_after_a_refused_token_or_no_answer_the_rest_wait_for_a_later_run(self):
        for status, code in ((401, "token_refused"), (404, "token_refused"), (503, "github_unavailable"),
                             (429, "github_unavailable")):
            with self.subTest(status=status):
                hub = Hub(status, 201)
                self.assertEqual(sent(hub)[0], dict(zip(DUE, [("failed", code)] + [("failed", "held_back")] * 2)))
                self.assertEqual([path for _, path, _, _ in hub.files()], ["/repos/%s/contents/%s" % (REPO, DUE[0])])
                hub = Hub(201, status, 201)
                self.assertEqual(sent(hub)[0], dict(zip(DUE, [("created", None), ("failed", code), ("failed", "held_back")])))
                self.assertEqual(len(hub.sent), 2)


if __name__ == "__main__":
    unittest.main()
