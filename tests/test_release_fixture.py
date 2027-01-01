"""`release/fixture.py`: a cut's fixture built from the reads made once its run ended and from its run's artifact (#2659).

Each case renders `cut.v0-1-35.json`'s answers back into what `gh api --include` printed, gives the step's artifact its
two facts, the Deployment recorded and the commit `next` moved off, and builds the fixture again."""
from __future__ import annotations

import contextlib
import copy
import io
import json
import pathlib
import tempfile
import unittest

from release import fixture

ROOT = pathlib.Path(__file__).resolve().parents[1]
CUT = ROOT / "release" / "fixtures" / "cut.v0-1-35.json"
REPO = "combsmith/software-factory"
OWN, OFF = 8940673598, 8882591056
NEW, OLD = "3c9de71aa917122a6a505cef3eeb5b9ee4d2c10a", "2e95a11904f2a2ee4b33edffa8748ca7d8161c62"


def artifact(own=OWN, off=OLD, moves=1, released=OLD, paged=False, asked=()):
    """The step's exchanges as `release/exchanges.py` keeps them, of those `release/fixture.py` reads: the tags read
    before the move, on one page or two, as adapters/tags.py reads them."""
    refs = [{"ref": "refs/tags/factory/" + name, "object": {"sha": sha, "type": "commit"}}
            for name, sha in (("v0-next", off), ("v0.1.33", "1" * 40), ("v0.1.34", released))]
    read = {"request": {"call": "GET /repos/%s/git/matching-refs/tags/factory" % REPO},
            "response": {"status": 200, "body": refs}}
    if paged:
        second = {"request": {"call": "GET /repositories/7/git/matching-refs/tags/factory?page=2"},
                  "response": {"status": 200, "body": refs[2:]}}
        read = [dict(read, response=dict(read["response"], body=refs[:2])), second]
        return {"schema": "release-exchanges/1", "exchanges": read + artifact(own, off, moves)["exchanges"][1:]}
    move = {"request": {"call": "PATCH /repos/%s/git/refs/tags/factory/v0-next" % REPO},
            "response": {"status": 200, "body": {}}}
    posted = {"request": {"call": "POST /repos/%s/deployments" % REPO}, "response": {"status": 201, "body": {"id": own}}}
    later = dict(read, response={"status": 200, "body": [dict(refs[0], object={"sha": NEW, "type": "commit"})]})
    statuses = [{"request": {"call": "GET /repos/%s/deployments/%d/statuses" % (REPO, ident)},
                 "response": {"status": 200, "body": []}} for ident in asked]      # as the step reads them after
    return {"schema": "release-exchanges/1", "exchanges": [read] + [move] * moves + [later, posted] + statuses}


def refused_at(index, status):
    """The artifact, with exchange `index` refused: the move, or the tags read before it."""
    given = artifact()
    given["exchanges"][index]["response"] = dict(given["exchanges"][index]["response"], status=status)
    return given


class Built(unittest.TestCase):
    def setUp(self):
        self.cut = json.loads(CUT.read_text())
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.folder = pathlib.Path(scratch.name)
        self.reads = self.folder / "reads"
        self.reads.mkdir()
        names = list(fixture.READS[:8]) + ["statuses.%d" % OWN, "statuses.%d" % OFF, fixture.READS[10]]
        self.answers = copy.deepcopy(dict(zip(names, (e["response"] for e in self.cut["items"][0]["exchanges"]))))
        steps = self.answers["jobs"]["body"]["jobs"][0]["steps"]      # as GitHub names them, before redaction
        steps[1]["name"], steps[6]["name"] = "Mint the token", "Post Mint the token"
        for name, answer in self.answers.items():
            self.write(name, answer)
        self.given = self.folder / "artifact.json"
        self.given.write_text(json.dumps(artifact()))

    def write(self, name, answer, body=None):
        text = answer["body"] if name == "log" else json.dumps(answer["body"])
        head = ["HTTP/2.0 %d OK" % answer["status"]] + ["%s: %s" % (k.title(), v) for k, v in answer["headers"].items()]
        (self.reads / (name + ".txt")).write_text("\r\n".join(head) + "\r\n\r\n" + (text if body is None else body))

    def main(self, out="cut.v0-1-35.json", given=None, folder=fixture.FIXTURES):
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed), contextlib.redirect_stderr(io.StringIO()):
            code = fixture.main([str(self.cut["items"][0]["run"]), str(given or self.given), str(self.reads),
                                 str(self.folder / out)], folder)
        return code, json.loads(printed.getvalue())

    def refused(self, given=None, folder=fixture.FIXTURES):
        code, said = self.main(given=given, folder=folder)
        self.assertEqual(code, 1)
        self.assertFalse((self.folder / "cut.v0-1-35.json").exists())
        return said["refused"]

    def test_the_reads_and_the_artifact_build_the_fixture_a_cut_recorded(self):
        self.assertEqual(self.main()[0], 0)
        self.assertEqual(json.loads((self.folder / "cut.v0-1-35.json").read_text()), self.cut)

    def test_the_tags_read_before_the_move_are_read_on_every_page(self):
        self.given.write_text(json.dumps(artifact(paged=True)))
        self.assertEqual(self.main()[0], 0)
        self.assertEqual(json.loads((self.folder / "cut.v0-1-35.json").read_text()), self.cut)

    def test_a_read_refused_made_too_soon_or_not_as_github_answers_refuses(self):
        def refused(name, code, body=None, **change):
            self.write(name, dict(self.answers[name], **change), body=body)
            self.assertEqual(self.refused(), code, name)
            self.write(name, self.answers[name])
        refused("eval", "read_unreadable", status=404, body='{"message": "Not Found"}')
        refused("release", "read_unreadable", status=404)
        refused("jobs", "read_unreadable", body='{"total_count": 0, "jobs": []}')
        refused("jobs", "read_unreadable", body='{"total_count": 0}')
        refused("run", "read_unreadable", headers=dict(self.answers["run"]["headers"], date="not a date"))
        refused("run", "read_unreadable", body=json.dumps(dict(self.answers["run"]["body"], head_branch={"a": "b"})))
        rows = self.answers["deployments"]["body"]
        refused("deployments", "read_unreadable", body=json.dumps(rows + [dict(rows[-1], id=1)]))
        refused("deployments", "read_unreadable", body=json.dumps(["a Deployment"] + rows[:-1]))
        refused("run", "run_unfinished", body=json.dumps(dict(self.answers["run"]["body"], status="in_progress")))
        read_at = self.cut["items"][0]["read_at"]
        refused("run", "read_too_soon", body=json.dumps(dict(self.answers["run"]["body"], updated_at=read_at)))
        # Any read in the second the run ended is too soon, not the first alone.
        refused("jobs", "read_too_soon", headers=dict(self.answers["jobs"]["headers"], date="Tue, 29 Dec 2026 19:53:31 GMT"))
        full = self.answers["statuses.%d" % OWN]["body"] * 30      # a first page of statuses filled is not whole
        refused("statuses.%d" % OWN, "read_unreadable", body=json.dumps(full))
        listed = '<https://api.github.com/repositories/7/deployments/1/statuses?page=2>; rel="next"'
        off = self.answers["statuses.%d" % OFF]
        refused("statuses.%d" % OFF, "read_unreadable", headers=dict(off["headers"], link=listed))
        later = '<https://api.github.com/repositories/7/deployments/1/statuses?page=1>; rel="prev"'
        own = self.answers["statuses.%d" % OWN]
        refused("statuses.%d" % OWN, "read_unreadable", headers=dict(own["headers"], link=later))
        earlier = '<https://api.github.com/repositories/7/deployments?page=1>; rel="prev"'
        refused("deployments", "read_unreadable", headers=dict(self.answers["deployments"]["headers"], link=earlier))
        more = '<https://api.github.com/repositories/7/deployments?page=2>; rel="next"'
        refused("deployments", "read_unreadable", body=json.dumps(rows[:-1]),
                headers=dict(self.answers["deployments"]["headers"], link=more))
        broken = artifact()
        broken["exchanges"][0]["response"] = None
        self.given.write_text(json.dumps(broken))
        self.assertEqual(self.refused(), "artifact_unreadable")

    def test_a_field_or_header_the_fixture_before_it_did_not_keep_is_not_kept(self):
        run = copy.deepcopy(self.answers["run"])
        run["body"]["actor"] = {"login": "someone"}
        run["headers"]["link"] = "<next>"
        self.write("run", run)
        page = copy.deepcopy(self.answers["deployments"])
        page["headers"]["link"] = '<https://api.github.com/x?page=2>; rel="next"'
        self.write("deployments", page)
        self.assertEqual(self.main()[0], 0)
        self.assertEqual(json.loads((self.folder / "cut.v0-1-35.json").read_text()), self.cut)

    def test_a_step_named_for_the_token_loses_its_name_and_removed_says_which(self):
        jobs = copy.deepcopy(self.answers["jobs"])
        steps = jobs["body"]["jobs"][0]["steps"]
        steps[2]["name"] = "Fetch a token"
        self.write("jobs", jobs)
        self.assertEqual(self.main()[0], 0)
        built = json.loads((self.folder / "cut.v0-1-35.json").read_text())
        self.assertNotIn("name", built["items"][0]["exchanges"][1]["response"]["body"]["jobs"][0]["steps"][2])
        self.assertIn("the name of steps[1] and steps[2] and steps[6]", built["removed"][2])
        (self.folder / "cut.v0-1-35.json").unlink()
        for step in steps:
            step["name"] = "A step"
        self.write("jobs", jobs)
        self.assertEqual(self.main()[0], 0)
        built = json.loads((self.folder / "cut.v0-1-35.json").read_text())
        self.assertEqual(built["removed"][2],
                         "items[*].exchanges[1].response.body: every field of the job but those kept")

    def test_steps_that_lose_their_names_after_a_cut_that_lost_none_are_named_in_removed(self):
        templates = self.folder / "templates"
        templates.mkdir()
        before = json.loads((ROOT / "release" / "fixtures" / "cut.v0-1-34.json").read_text())
        before["removed"][2] = "items[*].exchanges[1].response.body: every field of the job but those kept"
        (templates / "cut.v0-1-34.json").write_text(json.dumps(before))
        self.assertEqual(self.main(folder=templates)[0], 0)
        built = json.loads((self.folder / "cut.v0-1-35.json").read_text())
        self.assertEqual(built["removed"][2], "items[*].exchanges[1].response.body: every field of the job but those "
                         "kept, and the name of steps[1] and steps[6], which tools/redact_trial.py took out as lines "
                         "naming a token")
        (self.folder / "cut.v0-1-35.json").unlink()
        del before["removed"][2]
        (templates / "cut.v0-1-34.json").write_text(json.dumps(before))
        self.assertEqual(self.refused(folder=templates), "removed_unmatched")

    def test_a_short_page_with_no_more_after_it_is_the_steps_read(self):
        rows = self.answers["deployments"]["body"]
        self.write("deployments", self.answers["deployments"], body=json.dumps(rows[:-1]))
        self.assertEqual(self.main()[0], 0)      # an environment of fewer than four Deployments still builds

    def test_the_page_is_held_to_the_deployment_recorded_and_the_commit_moved_off_never_its_order(self):
        page = copy.deepcopy(self.answers["deployments"])
        page["body"][0], page["body"][1] = page["body"][1], page["body"][0]
        self.write("deployments", page)
        self.assertEqual(self.refused(), "next_moved_since")
        self.write("deployments", self.answers["deployments"])
        own = self.answers["statuses.%d" % OWN]
        moved = [dict(own["body"][0], state="inactive")] + own["body"]
        self.write("statuses.%d" % OWN, own, body=json.dumps(moved))
        self.assertEqual(self.refused(), "next_moved_since")      # the page still shows it, but its statuses have moved on
        failed = [dict(own["body"][0], state="failure")] + own["body"]
        self.write("statuses.%d" % OWN, own, body=json.dumps(failed))
        self.assertEqual(self.refused(), "next_moved_since")      # any newest status but success, not inactive alone
        self.write("statuses.%d" % OWN, own, body="[]")
        self.assertEqual(self.refused(), "next_moved_since")      # the step's own success is gone
        for malformed in ("[null]", "[{}]", '["bad"]', '[{"state": null}]', '[{"state": 0}]', '[{"state": 1}]'):
            self.write("statuses.%d" % OWN, own, body=malformed)
            self.assertEqual(self.refused(), "read_unreadable", malformed)
        self.write("statuses.%d" % OWN, own, body="[]")
        self.write("run", self.answers["run"], body=json.dumps(dict(self.answers["run"]["body"], updated_at="2027-12-31T00:00:00Z")))
        self.assertEqual(self.refused(), "read_too_soon")      # read before the run ended: too soon, not moved
        self.write("run", self.answers["run"])
        older = own["body"] + [dict(own["body"][0], state="pending")]
        self.write("statuses.%d" % OWN, own, body=json.dumps(older))
        self.assertEqual(self.main()[0], 0)      # the newest is success; an older one need not be
        (self.folder / "cut.v0-1-35.json").unlink()
        self.write("statuses.%d" % OWN, own)
        self.write("deployments", page)      # the swapped page again: the artifact's own is listed, but not first
        self.given.write_text(json.dumps(artifact(own=OWN + 1)))
        self.assertEqual(self.refused(), "own_unlisted")
        self.given.write_text(json.dumps(artifact()))
        self.write("deployments", self.answers["deployments"])
        self.write("log", self.answers["log"], body=self.answers["log"]["body"].replace(str(OWN), "999"))
        self.assertEqual(self.refused(), "own_unlisted")      # the log's line names another Deployment
        self.write("log", self.answers["log"])
        page["body"][0], page["body"][1] = page["body"][1], dict(page["body"][0], sha="4" * 40)
        self.given.write_text(json.dumps(artifact()))
        self.write("deployments", page)
        self.assertEqual(self.refused(), "off_unlisted")      # the one below its own is of another commit
        self.write("deployments", self.answers["deployments"])
        self.given.write_text(json.dumps(artifact(released="6" * 40)))
        self.assertEqual(self.refused(), "off_unlisted")      # the commit moved off is no Release's
        self.given.write_text(json.dumps(artifact(asked=(OWN, OFF + 1))))
        self.assertEqual(self.refused(), "off_unlisted")      # the step read the statuses of another one moved off
        self.given.write_text(json.dumps(artifact(asked=(OWN, OFF))))
        self.assertEqual(self.main()[0], 0)

    def test_a_read_or_artifact_that_cannot_be_read_refuses_with_its_code(self):
        (self.reads / ("statuses.%d.txt" % OFF)).unlink()
        self.assertEqual(self.refused(), "statuses_unread")
        self.write("statuses.%d" % OFF, self.answers["statuses.%d" % OFF])
        (self.reads / "eval-runs.txt").unlink()
        self.assertEqual(self.refused(), "read_unreadable")
        self.write("eval-runs", self.answers["eval-runs"], body="{not json")
        self.assertEqual(self.refused(), "read_unreadable")
        (self.reads / "eval-runs.txt").write_text("not a status line\n\n{}")
        self.assertEqual(self.refused(), "read_unreadable")
        self.write("eval-runs", self.answers["eval-runs"])
        for given in ("{not json", json.dumps({"exchanges": {}}), json.dumps(artifact(moves=0)),
                      json.dumps(artifact(moves=2)), json.dumps(refused_at(1, 422)), json.dumps(refused_at(0, 404))):
            self.given.write_text(given)
            self.assertEqual(self.refused(), "artifact_unreadable")

    def test_a_log_with_no_one_group_and_one_printed_line_refuses(self):
        log = self.answers["log"]["body"]
        *step, last = log.splitlines()
        later = "%s ##[group]Run another step" % last.split(" ", 1)[0]      # its printed line only in the next step
        for body in (log.replace("##[group]", ""), log + last + "\n", "\n".join(step + [later, last]) + "\n"):
            self.write("log", self.answers["log"], body=body)
            self.assertEqual(self.refused(), "log_unreadable")

    def test_a_run_that_cut_nothing_refuses(self):
        log = self.answers["log"]["body"].replace('["move", ', '["moved", ')
        self.write("log", self.answers["log"], body=log)
        self.assertEqual(self.refused(), "no_cut")

    def test_with_no_fixture_before_it_nothing_is_built(self):
        self.assertEqual(fixture.template_for("factory/v0.1.35", ROOT / "release" / "fixtures")["version"],
                         "factory/v0.1.34")
        with self.assertRaises(fixture.Refused) as refused:
            fixture.template_for("factory/v0.1.0", ROOT / "release" / "fixtures")
        self.assertEqual(refused.exception.args, ("no_template",))

    def test_a_credential_shaped_value_or_a_refused_fixture_writes_nothing(self):
        run = copy.deepcopy(self.answers["run"])
        run["body"]["display_title"] = "ghp_" + "a1B2" * 9
        self.write("run", run)
        self.assertEqual(self.refused(), "credential_shaped")
        # A header the fixture before it kept and `tools/check_release.py` refuses stops it there.
        folder = self.folder / "fixtures"
        folder.mkdir()
        before = json.loads((ROOT / "release" / "fixtures" / "cut.v0-1-34.json").read_text())
        before["items"][0]["exchanges"][0]["response"]["headers"]["x-served-by"] = "a cache"
        (folder / "cut.v0-1-34.json").write_text(json.dumps(before))
        run["body"]["display_title"] = self.answers["run"]["body"]["display_title"]
        run["headers"]["x-served-by"] = "a cache"
        self.write("run", run)
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed), contextlib.redirect_stderr(io.StringIO()):
            code = fixture.main([str(self.cut["items"][0]["run"]), str(self.given), str(self.reads),
                                 str(self.folder / "cut.v0-1-35.json")], folder)
        self.assertEqual((code, json.loads(printed.getvalue())), (1, {"refused": "fixture_refused"}))
        self.assertFalse((self.folder / "cut.v0-1-35.json").exists())

    def test_a_fixture_already_written_is_never_written_over(self):
        (self.folder / "cut.v0-1-35.json").write_text("{}")
        self.assertEqual(self.main(), (1, {"refused": "fixture_exists"}))
        self.assertEqual((self.folder / "cut.v0-1-35.json").read_text(), "{}")

    def test_a_malformed_command_line_is_a_usage_error(self):
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(fixture.main(["run", "a", "b", "c"]), 2)
            self.assertEqual(fixture.main(["1", "a", "b"]), 2)
            self.assertEqual(fixture.main(["\u00b2", "a", "b", "c"]), 2)      # a digit int cannot read

    def test_a_list_keeps_every_field_any_of_its_items_kept_at_any_depth(self):
        shape = [{"a": {"x": 0}, "b": [{"p": 0}]}, {"a": {"y": 0}, "b": [{"q": 0}]}]
        value = [{"a": {"x": 1, "y": 2, "z": 3}, "b": [{"p": 4, "q": 5, "r": 6}]}]
        self.assertEqual(fixture.shaped(value, shape), [{"a": {"x": 1, "y": 2}, "b": [{"p": 4, "q": 5}]}])


if __name__ == "__main__":
    unittest.main()
