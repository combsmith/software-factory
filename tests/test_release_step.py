"""The release workflow's step (#197's rulings 4′, 4″ and 5′): the commit's facts read by `adapters/candidate.py`, the
tags written by `adapters/tags.py`, the Deployment by `adapters/deployments.py`, and `release.move step`, which sends
a plan's writes and reads each back. No test writes to GitHub: every answer is a replay, in the shapes GitHub's REST
reference gives; what the release step's runs answered is in `release/fixtures/`, which `tests/test_release.py` reads."""
from __future__ import annotations

import base64
import contextlib
import copy
import hashlib
import io
import json
import pathlib
import sys
import unittest
import zipfile
from unittest import mock

from adapters import artifacts, candidate, deployments, evidence, github, records, releases, tags
from harness import eval as eval_gate
from release import cut, move, notes, promote
from tools.jsonschema_lite import validate

REPO = "combsmith/software-factory"
A, B, C, D = ("a" * 40, "b" * 40, "c" * 40, "d" * 40)
NEXT, STABLE, VERSION = "factory/v0-next", "factory/v0-stable", "factory/v0.3.0"
REFS = {"factory/v0.1.0": A, "factory/v0.2.0": B, NEXT: B}
STORE = "https://productionresultssa7.blob.core.windows.net/actions-results/0a1b/eval-report.zip?sig=redacted"
SET = {"schema": "eval-set/1", "role": "pr-review", "intent": "review-change", "count": 1,
       "cases": [{"id": "synthetic-early-return", "sha256": "a" * 64}]}
SET_BYTES = (json.dumps(SET, indent=2) + "\n").encode()
EVAL_RUN = 4242
MAIN = "e" * 40     # main's head, read by its ref
ROOT = pathlib.Path(__file__).resolve().parent.parent


def ex(method, path, status, body, sent=None, headers=None, via="rest"):
    return {"request": {"via": via, "call": "%s %s" % (method, path), "headers": {}, "body": sent},
            "response": {"status": status, "headers": headers or {}, "body": body}}


def refs_read(refs, status=200):
    body = [{"ref": "refs/tags/" + name, "object": {"sha": sha, "type": "commit"}} for name, sha in sorted(refs.items())]
    return ex("GET", tags.path(REPO), status, body)


def report(commit=D, release=VERSION, verdict="pass", **change):
    document = {"schema": "eval-report/1", "release": release, "commit": commit, "role": SET["role"],
                "intent": SET["intent"], "set": {"count": SET["count"], "sha256": hashlib.sha256(SET_BYTES).hexdigest()},
                "models": ["claude-opus"], "prompt_sha256": "1" * 64, "rubric_sha256": "2" * 64,
                "cases": [dict(SET["cases"][0], verdict=verdict, reasons=[] if verdict == "pass" else ["finding_not_raised"],
                               usage={"turns": 2, "cost_usd": 0.17, "seconds": 2.7})], "passed": 1 if verdict == "pass" else 0,
                "split_ok": True, "kinds_pass": {"finding": True, "met": True}, "blocking_pass": True}
    document.update(change)
    return document


def zipped(document) -> bytes:
    held = io.BytesIO()
    with zipfile.ZipFile(held, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(candidate.MEMBER, document if isinstance(document, str) else json.dumps(document))
    return held.getvalue()


def main_ref(sha=MAIN, **change):
    return ex("GET", "/repos/%s/git/ref/heads/main" % REPO, 200,
              dict({"ref": "refs/heads/main", "object": {"sha": sha, "type": "commit"}}, **change))


def compared(commit=D, status="ahead", base=None):
    """main's head read by its ref, then the commit compared with it."""
    return [main_ref(), ex("GET", "/repos/%s/compare/%s...%s?per_page=1" % (REPO, commit, MAIN), 200,
                           {"status": status, "merge_base_commit": {"sha": commit if base is None else base}})]


SUITE = 5150      # the check suite the verify check run is of


def verify_runs(commit=D, conclusion="success", app=candidate.ACTIONS_APP, more=()):
    runs = [{"name": "verify", "head_sha": commit, "status": "completed", "conclusion": conclusion, "app": {"id": app},
             "check_suite": {"id": SUITE}, "id": 77, "details_url": "https://github.com/%s/actions/runs/901/job/77" % REPO}]
    runs += list(more)
    return ex("GET", "/repos/%s/commits/%s/check-runs?check_name=verify&filter=latest&per_page=100" % (REPO, commit),
              200, {"total_count": len(runs), "check_runs": runs})


def verify_suite(commit=D, path=candidate.VERIFY_WORKFLOW, runs=None, total=None, status=200, suite=SUITE):
    """The verify check run's suite's workflow runs, read by the suite's id, as the actions runs list gives them."""
    runs = [{"id": 901, "path": path, "head_sha": commit, "check_suite_id": suite}] if runs is None else runs
    return ex("GET", "/repos/%s/actions/runs?check_suite_id=%d&per_page=100" % (REPO, suite), status,
              {"total_count": len(runs) if total is None else total, "workflow_runs": runs})


HARNESS = json.loads((ROOT / "config" / "harness.json").read_text())


def config(commit=D, document=None):
    """The configuration at the commit, as the gate reads it for a gate set it may name (issue 613): this repo's own."""
    data = (json.dumps(HARNESS if document is None else document, indent=1) + "\n").encode()
    return ex("GET", "/repos/%s/contents/%s?ref=%s" % (REPO, candidate.CONFIG, commit), 200,
              {"type": "file", "path": candidate.CONFIG, "encoding": "base64", "size": len(data),
               "content": base64.b64encode(data).decode()})


def manifest(commit=D, data=SET_BYTES, status=200):
    return ex("GET", "/repos/%s/contents/%s?ref=%s" % (REPO, candidate.SET, commit), status,
              {"type": "file", "path": candidate.SET, "encoding": "base64", "size": len(data),
               "content": base64.b64encode(data).decode()})


def run_of(commit=D, **change):
    return dict({"id": EVAL_RUN, "run_number": 7, "head_sha": commit, "conclusion": "success",
                 "event": "workflow_dispatch", "path": ".github/workflows/eval.yml"}, **change)


def eval_runs(commit=D, runs=None, total=None):
    runs = [run_of(commit)] if runs is None else runs
    return ex("GET", "/repos/%s/actions/workflows/eval.yml/runs?head_sha=%s&per_page=100" % (REPO, commit), 200,
              {"total_count": len(runs) if total is None else total, "workflow_runs": runs})


def timed_run(**change):
    return run_of(**dict(dict(event="schedule", status="completed", run_attempt=1), **change))


def timed_runs(runs, total=None, status=200):
    """The eval job's newest scheduled runs, as the schedule's cut asks for them."""
    return ex("GET", "/repos/%s/actions/workflows/eval.yml/runs?event=schedule&per_page=10" % REPO, status,
              {"total_count": len(runs) if total is None else total, "workflow_runs": runs})


def report_download(document, ident=9, run=EVAL_RUN):
    data = zipped(document)
    return [ex("GET", "/repos/%s/actions/runs/%d/artifacts?name=eval-report&per_page=100" % (REPO, run), 200,
               {"total_count": 1, "artifacts": [{"id": ident, "name": "eval-report", "expired": False,
                                                 "size_in_bytes": len(data),
                                                 "digest": "sha256:" + hashlib.sha256(data).hexdigest()}]}),
            ex("GET", "/repos/%s/actions/artifacts/%d/zip" % (REPO, ident), 302, None, headers={"location": STORE}),
            ex("GET", STORE, 200, data.decode("utf-8", errors="surrogateescape"), via="storage")]


def gate_reads(commit=D, document=None):
    return [config(commit), manifest(commit), eval_runs(commit)] + report_download(report(commit) if document is None else document)


def facts_reads(commit=D, document=None):
    return compared(commit) + [verify_runs(commit), verify_suite(commit)] + gate_reads(commit, document)


class Candidate(unittest.TestCase):
    def test_the_facts_of_a_commit_on_main_verified_and_judged(self):
        facts = candidate.facts(github.Replay(facts_reads()), REPO, D, VERSION)
        self.assertEqual(facts, {"commit": D, "on_main": True, "verified": True, "gate": "pass", "release": VERSION})
        self.assertTrue(candidate.on_main(github.Replay(compared(status="identical")), REPO, D))
        missing = [main_ref(), dict(compared()[1], response={"status": 404, "headers": {}, "body": {"message": "x"}})]
        for odd in (compared(status="diverged"), compared(status="behind"), compared(base=A), missing,
                    [dict(compared()[0], response=dict(compared()[0]["response"], body={"status": "ahead"}))],
                    # Each with the comparison it would lead to, so the ref's own reading is what refuses it.
                    [main_ref(ref="refs/tags/main"), compared()[1]],
                    [main_ref(object={"sha": MAIN, "type": "tag"}), compared()[1]],
                    [main_ref(object="bad")],
                    [main_ref(sha="main"), ex("GET", "/repos/%s/compare/%s...main?per_page=1" % (REPO, D), 200,
                                              {"status": "ahead", "merge_base_commit": {"sha": D}})],
                    [main_ref(), dict(compared()[1], response=dict(compared()[1]["response"],
                                                                     body={"status": "ahead", "merge_base_commit": "x"}))]):
            with self.subTest(reads=odd):
                self.assertFalse(candidate.on_main(github.Replay(odd), REPO, D))
        self.assertFalse(candidate.on_main(github.Replay([]), REPO, D))

    def test_verify_counts_only_as_github_actions_one_success_on_the_commit(self):
        for odd in (verify_runs(conclusion="failure"), verify_runs(app=99), verify_runs(commit=D, more=[
                        {"name": "verify", "head_sha": D, "status": "completed", "conclusion": "success",
                         "app": {"id": 99}}]),
                    ex("GET", "/repos/%s/commits/%s/check-runs?check_name=verify&filter=latest&per_page=100" % (REPO, D),
                       200, {"total_count": 2, "check_runs": []}),
                    ex("GET", "/repos/%s/commits/%s/check-runs?check_name=verify&filter=latest&per_page=100" % (REPO, D),
                       200, {"total_count": 0, "check_runs": []}),
                    verify_runs(more=[{"name": "verify-extra", "head_sha": D, "status": "completed",
                                       "conclusion": "success", "app": {"id": candidate.ACTIONS_APP}}]),
                    dict(verify_runs(), response=dict(verify_runs()["response"],
                                                      body=dict(verify_runs()["response"]["body"], total_count=2)))):
            with self.subTest(runs=odd["response"]["body"]):
                # The suite's run is answered as verify.yml's, so only the check run itself can make it fail.
                self.assertFalse(candidate.verified(github.Replay([odd, verify_suite()]), REPO, D))
        self.assertFalse(candidate.verified(github.Replay([]), REPO, D))
        self.assertTrue(candidate.verified(github.Replay([verify_runs(), verify_suite()]), REPO, D))
        for change in ({"head_sha": A}, {"status": "in_progress"}, {"app": "x"}):
            with self.subTest(change=change):
                answered = verify_runs()
                answered["response"]["body"]["check_runs"][0].update(change)
                self.assertFalse(candidate.verified(github.Replay([answered, verify_suite()]), REPO, D))

    def test_verify_counts_only_from_verify_yml_as_the_kernels_lens_reads_it(self):  # decision 0080
        # The check, its App and its workflow file are the Kernel's verify Lens's, read from config/defaults.json.
        lenses = json.loads((ROOT / "config" / "defaults.json").read_text())["required_lenses"]["deterministic"]
        lens = next(lens for lens in lenses if lens["lens"] == "verify")
        self.assertEqual((candidate.VERIFY, candidate.ACTIONS_APP, candidate.VERIFY_WORKFLOW),
                         (lens["check"], lens["app_id"], lens["workflow"]))
        # A check of that name and App that another workflow's job reported, or whose run cannot be read, is no verify.
        two = [{"id": 901, "path": candidate.VERIFY_WORKFLOW, "head_sha": D, "check_suite_id": SUITE},
               {"id": 902, "path": candidate.VERIFY_WORKFLOW, "head_sha": D, "check_suite_id": SUITE}]
        for suite in (verify_suite(path=".github/workflows/other.yml"), verify_suite(commit=A), verify_suite(runs=[]),
                      verify_suite(runs=two), verify_suite(total=2), verify_suite(status=500), verify_suite(runs=["x"]),
                      verify_suite(runs=[{"id": 901, "path": candidate.VERIFY_WORKFLOW, "head_sha": D,
                                          "check_suite_id": SUITE + 1}])):
            with self.subTest(suite=suite["response"]["body"]):
                self.assertFalse(candidate.verified(github.Replay([verify_runs(), suite]), REPO, D))
        # A check a job created under verify's name, in verify.yml's suite, has details that are not its own job's (P-35,
        # decision 0104): nor is one of another run or another check.
        for change in ({"details_url": "https://github.com/%s/runs/77" % REPO}, {"details_url": None}, {"id": 78},
                       {"details_url": "https://github.com/%s/actions/runs/902/job/77" % REPO}):
            with self.subTest(change=change):
                answered = verify_runs()
                answered["response"]["body"]["check_runs"][0].update(change)
                self.assertFalse(candidate.verified(github.Replay([answered, verify_suite()]), REPO, D))
        # A suite id that is no positive integer is none, though a suite of that number would answer as verify's.
        for change, suite in (({"check_suite": None}, []), ({"check_suite": {"id": True}}, [verify_suite(suite=1)]),
                              ({"check_suite": {"id": 0}}, [verify_suite(suite=0)])):
            with self.subTest(change=change):
                answered = verify_runs()
                answered["response"]["body"]["check_runs"][0].update(change)
                self.assertFalse(candidate.verified(github.Replay([answered] + suite), REPO, D))
        # A suite that is not answered is no verify, and is not an error.
        self.assertFalse(candidate.verified(github.Replay([verify_runs()]), REPO, D))
        # An answer that is no 200 is none, whatever its body holds.
        failed = verify_runs()
        failed["response"]["status"] = 500
        self.assertFalse(candidate.verified(github.Replay([failed, verify_suite()]), REPO, D))
        unmerged = compared()
        unmerged[1] = dict(unmerged[1], response=dict(unmerged[1]["response"], status=500))
        self.assertFalse(candidate.on_main(github.Replay(unmerged), REPO, D))

    def test_the_sets_manifest_is_read_only_as_the_file_it_names(self):  # Muse's read of #354
        for change in ({"type": "symlink"}, {"path": "evals/other.json"}, {"encoding": "utf-8"}, {"size": "x"},
                       {"size": candidate.SET_MOST + 1}, {"size": len(SET_BYTES) + 1}):
            with self.subTest(change=change):
                answered = manifest()
                answered["response"]["body"].update(change)
                self.assertEqual(candidate.gate(github.Replay([config(), answered]), REPO, D, VERSION), "eval_set_unreadable")
        failed = manifest(status=500)
        self.assertEqual(candidate.gate(github.Replay([config(), failed]), REPO, D, VERSION), "eval_set_unreadable")
        # A manifest past its bound, though whole and readable, is not read: GitHub inlines no more.
        big = manifest(data=SET_BYTES + b" " * candidate.SET_MOST)
        self.assertEqual(candidate.gate(github.Replay([config(), big] + gate_reads()[2:]), REPO, D, VERSION),
                         "eval_set_unreadable")

    def test_the_eval_gate_is_closed_by_anything_not_read_whole_or_not_passed(self):
        # Ruling 4″: anything but the eval job's own `pass`, for this commit and this Release, keeps the gate closed,
        # and cut.plan reads every such word as eval_gate_closed.
        self.assertEqual(candidate.gate(github.Replay(gate_reads()), REPO, D, VERSION), "pass")
        self.assertEqual(candidate.gate(github.Replay(gate_reads(document=report(blocking_pass=False))), REPO, D, VERSION), "pass")
        empty = json.dumps(dict(SET, count=0, cases=[])).encode()
        broken = (
            ([config(), manifest(status=404)], "eval_set_unreadable"),
            ([config(), manifest(data=b"{")], "eval_set_unreadable"),
            ([config(), dict(manifest(), response=dict(manifest()["response"], body=dict(manifest()["response"]["body"],
                                                                              size=len(SET_BYTES) + 1)))],
             "eval_set_unreadable"),
            ([config(), manifest(data=empty)] + [eval_runs()] + report_download(report()), "another_set"),
            ([config(), manifest(), eval_runs(runs=[])], "eval_not_run"),
            ([config(), manifest(), eval_runs(runs=[run_of(head_sha=A)])], "eval_not_run"),
            ([config(), manifest(), eval_runs(runs=[run_of(path=".github/workflows/other.yml")])], "eval_not_run"),
            ([config(), manifest(), eval_runs(total=2)], "eval_not_run"),
            ([config(), manifest(), eval_runs(runs=[run_of(conclusion="failure")])], "eval_not_run"),
            ([config(), manifest(), eval_runs(runs=[run_of(event="push")])], "eval_not_run"),
            ([config(), manifest(), eval_runs(runs=[run_of(event="push", run_attempt=1)])], "eval_not_run"),
            # A dispatch whose id is no GitHub id is none, though a run of that number would answer with a report.
            ([config(), manifest(), eval_runs(runs=[run_of(id=0)])] + report_download(report(), run=0), "eval_not_run"),
            ([config(), manifest(), eval_runs(runs=[run_of(id=True)])] + report_download(report(), run=1), "eval_not_run"),
            ([config(), manifest(data=b"[" * 60000)], "eval_set_unreadable"),
            (gate_reads(document="[" * 60000), "report_unreadable"),
            (gate_reads(document=report(release="factory/v0.2.9")), "another_release"),
            (gate_reads(document=report(commit=A)), "another_commit"),
            (gate_reads(document=report(verdict="fail")), "case_failed"),
            # A set short of a kind closes the gate by the report's one word, which says neither count; and so does a
            # report that cannot say, and a run the job failed for it, whatever its report (decision 0120).
            (gate_reads(document=report(split_ok=False)), "eval_split_short"),
            (gate_reads(document=report(split_ok=None)), "eval_split_short"),
            (gate_reads(document={k: v for k, v in report().items() if k != "split_ok"}), "report_unreadable"),
            # So does the word for each kind, which is a word for both, and never a count (decision 0120).
            (gate_reads(document={k: v for k, v in report().items() if k != "kinds_pass"}), "report_unreadable"),
            (gate_reads(document=report(kinds_pass={})), "report_unreadable"),
            (gate_reads(document=report(kinds_pass={"finding": True})), "report_unreadable"),
            (gate_reads(document=report(kinds_pass={"finding": True, "met": 16})), "report_unreadable"),
            (gate_reads(document=report(kinds_pass={"finding": 16, "met": True})), "report_unreadable"),
            (gate_reads(document=report(kinds_pass={"finding": False, "met": True})), "case_failed"),
            (gate_reads(document=report(kinds_pass={"finding": True, "met": False})), "case_failed"),
            (gate_reads(document=report(kinds_pass=None)), "eval_split_short"),
            # The word for the cases that expect a blocking Finding is never a count, and a report must say it, though a
            # false one closes nothing by itself (decision 0150).
            (gate_reads(document=report(blocking_pass=None)), "eval_split_short"),
            (gate_reads(document=report(blocking_pass=1)), "report_unreadable"),
            (gate_reads(document={k: v for k, v in report().items() if k != "blocking_pass"}), "report_unreadable"),
            (gate_reads(document="not json"), "report_unreadable"),
            ([config(), manifest(), eval_runs()], "report_unreadable"),
        )
        for reads, code in broken:
            with self.subTest(code=code):
                said = candidate.gate(github.Replay(reads), REPO, D, VERSION)
                self.assertEqual(said, code)
                self.assertEqual(cut.plan({"command": "cut", "channel": NEXT, "version": VERSION, "commit": D}, REFS,
                                          {"commit": D, "on_main": True, "verified": True, "gate": said,
                                           "release": VERSION}, frozenset({NEXT})), ([], cut.EVAL_GATE_CLOSED))
        # Of two dispatches on the commit, the later is read.
        later = [config(), manifest(), eval_runs(runs=[run_of(id=1, run_number=3), run_of(run_number=9)])] + report_download(report())
        self.assertEqual(candidate.gate(github.Replay(later), REPO, D, VERSION), "pass")
        # A commit or a repo that is not one asks nothing, and closes the gate.
        for commit, repo in (("main", REPO), (D.upper(), REPO), (D, "combsmith/.."), (None, REPO)):
            with self.subTest(commit=commit, repo=repo):
                facts = candidate.facts(github.Replay([]), repo, commit, VERSION)
                self.assertEqual((facts["on_main"], facts["verified"], facts["gate"]), (False, False, "report_unreadable"))

    def test_the_newest_scheduled_evals_commit_is_read_from_its_list_or_not_at_all(self):  # issue 2657
        head = lambda *reads: candidate.timed_head(github.Replay(list(reads)), REPO)
        old = timed_run(id=1, run_number=6, head_sha=A)
        # The newest by its number, wherever it stands in the list, and from the first page of a longer list.
        self.assertEqual(head(timed_runs([old, timed_run()])), D)
        self.assertEqual(head(timed_runs([timed_run(id=n, run_number=n) for n in range(40, 30, -1)], total=32)), D)
        for newest in (dict(conclusion="failure"), dict(status="in_progress", conclusion=None), dict(run_attempt=2),
                       dict(status="in_progress")):
            with self.subTest(newest=newest):
                self.assertEqual(head(timed_runs([timed_run(**newest), old])), "")
        self.assertEqual(head(timed_runs([])), "")
        for unread in (timed_runs([timed_run()], total=2), timed_runs([timed_run()], total="1"), timed_runs([timed_run()], status=500),
                       timed_runs([timed_run()], total=True), timed_runs(["x"]), timed_runs(None, total=0)):
            with self.subTest(unread=unread["response"]):
                self.assertIsNone(head(unread))
        # One run told wrongly closes the list, though the newest would pass: which is newest is then not known.
        for change in ({"event": "workflow_dispatch"}, {"path": ".github/workflows/verify.yml"}, {"run_number": "9"},
                       {"head_sha": "main"}, {"run_attempt": None}):
            with self.subTest(change=change):
                self.assertIsNone(head(timed_runs([timed_run(), dict(old, **change)])))
        self.assertIsNone(head())
        self.assertIsNone(candidate.timed_head(github.Replay([timed_runs([timed_run()])]), "combsmith/.."))

    def test_scheduled_evals_count_only_if_each_on_the_commit_succeeded_on_its_first_attempt(self):  # issue 2655
        def timed(**change):
            fields = dict(id=1, run_number=9, event="schedule", status="completed", run_attempt=1)
            return run_of(**dict(fields, **change))

        def said(runs, counted=None):
            reads = [config(), manifest(), eval_runs(runs=runs)]
            reads += report_download(report(), run=counted) if counted else []
            return candidate.gate(github.Replay(reads), REPO, D, VERSION)

        self.assertEqual(said([timed()], counted=1), "pass")
        self.assertEqual(said([timed(id=1, run_number=8), timed(id=2)], counted=2), "pass")
        self.assertEqual(said([timed(head_sha="0" * 40)]), "eval_not_run")
        # A scheduled run that is no first attempt that succeeded leaves a trace: no scheduled run counts beside it, so
        # a later tick on the commit is never the best of several. The Maintainer's own dispatch still counts.
        traces = {"tried again": [dict(run_attempt=n) for n in (2, 3, 0)],
                  "failed": [dict(conclusion=c) for c in ("failure", "cancelled", "timed_out")],
                  "still running": [dict(status="in_progress", conclusion=None)]}
        for trace, changes in traces.items():
            for change in changes:
                with self.subTest(trace=trace, change=change):
                    left = timed(id=3, run_number=5, **change)
                    self.assertEqual(said([left]), "eval_not_run")
                    self.assertEqual(said([left, timed()]), "eval_not_run")
                    self.assertEqual(said([run_of(run_number=3), left], counted=EVAL_RUN), "pass")
        # An attempt not told by its number closes the list, however many runs beside it would count.
        for attempt in (None, True, "1", 1.0):
            with self.subTest(attempt=attempt):
                self.assertEqual(said([run_of(run_number=3), timed(run_attempt=attempt)]), "eval_not_run")
        # A dispatch's attempt is not asked, and one that failed leaves no trace: a dispatch is the Maintainer's own
        # (decision 0169).
        self.assertEqual(said([run_of(run_attempt=2)], counted=EVAL_RUN), "pass")
        self.assertEqual(said([run_of(id=4, run_number=10, conclusion="failure"), timed()], counted=1), "pass")

    def test_a_gate_set_is_judged_by_every_dispatch_on_the_commit(self):  # issue 613
        gate_set = {"schema": "eval-set/1", "role": "pr-review", "intent": "review-change", "gate": True, "count": 40,
                    "cases": [{"id": "g-%d" % i, "sha256": "%064x" % i, "natural": False} for i in range(40)],
                    "bars": {"finding": [3, 10], "met": [9, 10]}, "kind_least": 20,
                    "record": "docs/decisions/0164-the-gate-sets-record.md", "preflight": ["p-0", "p-1", "p-2"]}
        gate_bytes = (json.dumps(gate_set, indent=2) + "\n").encode()
        path = "evals/pr-review-gate/cases.json"
        named = config(document=dict(HARNESS, gate_set="pr-review-gate"))

        def gate_manifest(data=gate_bytes):
            return ex("GET", "/repos/%s/contents/%s?ref=%s" % (REPO, path, D), 200,
                      {"type": "file", "path": path, "encoding": "base64", "size": len(data),
                       "content": base64.b64encode(data).decode()})

        def counts(finding=6, met=18, **change):
            document = {"schema": "eval-aggregate/1", "release": VERSION, "commit": D, "role": "pr-review",
                        "intent": "review-change", "set": {"count": 40, "sha256": hashlib.sha256(gate_bytes).hexdigest()},
                        "passed": finding + met,
                        "kinds": {kind: {"cases": 20, "passed": p, "interval": eval_gate.wilson(p, 20)}
                                  for kind, p in (("finding", finding), ("met", met))},
                        "criteria": {},
                        "origin": {"natural": {"cases": 0, "passed": 0}, "constructed": {"cases": 40, "passed": finding + met}},
                        "faults": [], "retried": 0, "preflight": {"cases": 3, "passed": 3, "faults": []},
                        "usage": {"answered": 40, "input_tokens": 1, "cache_creation_input_tokens": 0,
                                                "cache_read_input_tokens": 0, "output_tokens": 1, "turns": 40,
                                                "cost_usd": 1.5, "seconds": 60.0},
                        "engine": eval_gate.engine_of("pr-review"), "models": ["claude-opus"],
                        "bars": {"finding": [3, 10], "met": [9, 10]}, "kind_least": 20, "criterion_bars": {},
                        "split_ok": True,
                        "kinds_pass": {"finding": finding * 10 >= 60, "met": met * 10 >= 180}, "blocking_pass": True,
                        "ledger": {"salted_sha256": "e" * 64, "sealed_sha256": "f" * 64}}
            document.update(change)
            return document

        def dispatches(runs):
            return ex("GET", "/repos/%s/actions/workflows/eval.yml/runs?head_sha=%s&event=workflow_dispatch&per_page=100"
                      % (REPO, D), 200, {"total_count": len(runs), "workflow_runs": runs})

        def judged(reports, runs=None, head=None):
            """The gate's word on dispatches 1, 2, 3...: each its report of `reports`, oldest first; and whether every
            read was asked."""
            runs = [dict(run_of(id=100 + i, run_number=i), status="completed", run_attempt=1) for i in range(len(reports))] \
                if runs is None else runs
            reads = (head or [named, gate_manifest()]) + [dispatches(runs)]
            for i, document in enumerate(reports):
                reads += report_download(document, ident=500 + i, run=100 + i) if document is not None else []
            transport = github.Replay(reads)
            return candidate.gate(transport, REPO, D, VERSION), not transport._left

        self.assertEqual(judged([counts(), counts(), counts()]), ("pass", True))
        # Every dispatch is read and pooled, none the best of the rest: a fourth that brings the pool under closes it,
        # newest or oldest; and a run under the bar alone is pooled.
        self.assertEqual(judged([counts(), counts(), counts(), counts(finding=0)]), ("case_failed", True))
        self.assertEqual(judged([counts(finding=0), counts(), counts(), counts()]), ("case_failed", True))
        self.assertEqual(judged([counts(finding=5), counts(finding=7), counts(finding=7)]), ("pass", True))
        # Two that pass and one faulted close the gate, by its report or by its conclusion; and two alone are short.
        engine = counts(faults=[{"code": "engine_timeout", "count": 1}], passed=23,
                        origin={"natural": {"cases": 0, "passed": 0}, "constructed": {"cases": 40, "passed": 23}},
                        kinds={"finding": {"cases": 20, "passed": 6, "interval": eval_gate.wilson(6, 20)},
                               "met": {"cases": 20, "passed": 17, "interval": eval_gate.wilson(17, 20)}},
                        kinds_pass={"finding": True, "met": False})
        self.assertEqual(judged([counts(), counts(), engine])[0], "eval_dispatch_faulted")
        # So does one whose preflight stopped it, its cases each unanswered (issue 613).
        stopped = counts(faults=[{"code": "unanswered", "count": 40}], passed=0, preflight={
            "cases": 3, "passed": 2, "faults": [{"code": "engine_timeout", "count": 1}]},
            origin={"natural": {"cases": 0, "passed": 0}, "constructed": {"cases": 40, "passed": 0}},
            kinds=None, kinds_pass=None, split_ok=None, blocking_pass=None)
        self.assertEqual(judged([counts(), counts(), counts(), stopped])[0], "eval_dispatch_faulted")
        for conclusion in ("cancelled", "timed_out", None, "skipped"):
            with self.subTest(conclusion=conclusion):
                runs = [dict(run_of(id=100 + i, run_number=i), status="completed", run_attempt=1) for i in range(3)]
                runs[1]["conclusion"] = conclusion
                self.assertEqual(judged([counts(), counts(), counts()], runs)[0], "eval_dispatch_faulted")
        self.assertEqual(judged([counts(), None, counts()])[0], "eval_dispatch_faulted")
        # A dispatch whose fetch stopped, `home_unreadable`, failed with no report: it closes the gate (the Solution
        # Architect's ruling of 2026-12-08).
        runs = [dict(run_of(id=100 + i, run_number=i), status="completed", run_attempt=1) for i in range(3)]
        runs[1]["conclusion"] = "failure"
        self.assertEqual(judged([counts(), None, counts()], runs)[0], "eval_dispatch_faulted")
        self.assertEqual(judged([counts(), "not json", counts()])[0], "eval_dispatch_faulted")
        self.assertEqual(judged([counts(), dict(counts(), set="pr-review"), counts()])[0], "eval_dispatch_faulted")
        # A set named but not by its count and hash alone cannot be told, and is no other set's either.
        for which in (dict(counts()["set"], name="pr-review-gate"), dict(counts()["set"], sha256="D" * 64),
                      dict(counts()["set"], count="40")):
            with self.subTest(which=which):
                self.assertEqual(judged([counts(), dict(counts(), set=which), counts()])[0], "eval_dispatch_faulted")
        # A dispatch run again shows its latest attempt alone, which could hide a fault before it: it is a fault itself.
        for attempt in (2, None, "1", True):
            with self.subTest(attempt=attempt):
                runs = [dict(run_of(id=100 + i, run_number=i), status="completed", run_attempt=1) for i in range(3)]
                runs[1]["run_attempt"] = attempt
                self.assertEqual(judged([counts(), counts(), counts()], runs)[0], "eval_dispatch_faulted")
        self.assertEqual(judged([counts(), counts()])[0], "eval_pool_short")
        # A run of the job that failed by its own bar is no fault, and is pooled.
        runs = [dict(run_of(id=100 + i, run_number=i), status="completed", run_attempt=1) for i in range(3)]
        runs[0]["conclusion"] = "failure"
        self.assertEqual(judged([counts(finding=5), counts(finding=7), counts(finding=7)], runs), ("pass", True))
        # Another set's dispatch on the commit is not counted: a development set's report beside three gate set runs.
        self.assertEqual(judged([counts(), report(), counts(), counts()]), ("pass", True))
        self.assertEqual(judged([counts(), report(), counts()])[0], "eval_pool_short")
        # One still running, or one of another commit, workflow or event in the answer, leaves the commit unjudged.
        for change in ({"status": "in_progress"}, {"head_sha": A}, {"path": ".github/workflows/other.yml"},
                       {"event": "push"}, {"id": 0}, {"id": True}, {"run_number": None}):
            with self.subTest(change=change):
                runs = [dict(run_of(id=100 + i, run_number=i), status="completed", run_attempt=1) for i in range(3)]
                runs[2].update(change)
                self.assertEqual(judged([counts(), counts(), counts()], runs)[0], "eval_not_run")
        self.assertEqual(judged([counts()] * 3, runs=[])[0], "eval_pool_short")
        # A list not read whole, or not answered 200, leaves the commit unjudged; a dispatch listed three times is one
        # dispatch's evidence, never a pool (Muse's read of #642).
        runs = [dict(run_of(id=100 + i, run_number=i), status="completed", run_attempt=1) for i in range(3)]
        listing = "/repos/%s/actions/workflows/eval.yml/runs?head_sha=%s&event=workflow_dispatch&per_page=100" % (REPO, D)
        # Each with the reports a pool would read after it, so that a list read as whole would pass.
        for n, listed in enumerate((ex("GET", listing, 200, {"total_count": 4, "workflow_runs": runs}),
                                    ex("GET", listing, 500, {"total_count": 3, "workflow_runs": runs}),
                                    dispatches([runs[0]] * 3))):
            ran = [100] * 3 if n == 2 else [100, 101, 102]
            reads = [named, gate_manifest(), listed] + [r for i, run in enumerate(ran)
                                                        for r in report_download(counts(), ident=500 + i, run=run)]
            with self.subTest(n=n):
                self.assertEqual(candidate.gate(github.Replay(reads), REPO, D, VERSION), "eval_not_run")
        # The set named must be a gate set, by a name of one part; a configuration not read names nothing.
        development = (json.dumps({k: v for k, v in gate_set.items() if k not in eval_gate.OWN + ("gate",)}, indent=2)
                       + "\n").encode()
        # Each answered with what a reading that let it through would ask next, so that only the reading refuses it.
        climbed = "evals/../pr-review-gate/cases.json"
        for head in ([named, gate_manifest(development)],
                     [config(document=dict(HARNESS, gate_set="../pr-review-gate")),
                      ex("GET", "/repos/%s/contents/%s?ref=%s" % (REPO, climbed, D), 200,
                         dict(gate_manifest()["response"]["body"], path=climbed))],
                     [config(document=dict(HARNESS, gate_set=7)), manifest()],
                     [config(document=[HARNESS]), manifest()],
                     [dict(config(), response=dict(config()["response"], status=404)), manifest()]):
            with self.subTest(head=head[0]["response"]["body"].get("content", "")[:40]):
                self.assertEqual(judged([counts()] * 3, head=head)[0], "eval_set_unreadable")
        # The review Intent's set read where a gate set is named is no gate set either.
        self.assertEqual(candidate.gate(github.Replay([config(document=dict(HARNESS, gate_set="pr-review")),
                                                      ex("GET", "/repos/%s/contents/%s?ref=%s" % (REPO, candidate.SET, D),
                                                         200, manifest()["response"]["body"])]), REPO, D, VERSION),
                         "eval_set_unreadable")


class Writes(unittest.TestCase):
    def test_a_release_is_created_and_a_channel_created_once_then_moved_with_force(self):
        made = {"ref": "refs/tags/" + VERSION, "object": {"sha": D, "type": "commit"}}
        self.assertTrue(tags.write(github.Replay([ex("POST", "/repos/%s/git/refs" % REPO, 201, made,
                                                     sent={"ref": "refs/tags/" + VERSION, "sha": D})]),
                                   REPO, ("create", VERSION, D), REFS))
        moved = {"ref": "refs/tags/" + NEXT, "object": {"sha": D, "type": "commit"}}
        self.assertTrue(tags.write(github.Replay([ex("PATCH", "/repos/%s/git/refs/tags/%s" % (REPO, NEXT), 200, moved,
                                                     sent={"sha": D, "force": True})]),
                                   REPO, ("move", NEXT, D), REFS))
        self.assertTrue(tags.write(github.Replay([ex("POST", "/repos/%s/git/refs" % REPO, 201, moved,
                                                     sent={"ref": "refs/tags/" + NEXT, "sha": D})]),
                                   REPO, ("move", NEXT, D), {}))
        # stable is created and moved as next is; which step may move it is release/cut.py's.
        stable = {"ref": "refs/tags/" + STABLE, "object": {"sha": D, "type": "commit"}}
        self.assertTrue(tags.write(github.Replay([ex("POST", "/repos/%s/git/refs" % REPO, 201, stable,
                                                     sent={"ref": "refs/tags/" + STABLE, "sha": D})]),
                                   REPO, ("move", STABLE, D), REFS))
        self.assertTrue(tags.write(github.Replay([ex("PATCH", "/repos/%s/git/refs/tags/%s" % (REPO, STABLE), 200, stable,
                                                     sent={"sha": D, "force": True})]),
                                   REPO, ("move", STABLE, D), dict(REFS, **{STABLE: A})))
        # Nothing is sent for a Release that exists, a Release moved, a Channel created as a Release, or a name of
        # neither; and an answer not of the ref and commit asked is no write.
        for planned, refs in ((("create", "factory/v0.1.0", D), REFS), (("move", "factory/v0.1.0", D), REFS),
                              (("create", STABLE, D), {}), (("move", "factory/v0-later", D), {}),
                              (("create", NEXT, D), {}), (("create", "factory/x", D), {}), (("delete", NEXT, D), REFS),
                              (("move", NEXT, "main"), REFS), (("move", NEXT), REFS), (("move", NEXT, D), None)):
            with self.subTest(planned=planned):
                asked = []

                class Anything:
                    def send(self, req):
                        asked.append(req)
                        return {"status": 201, "headers": {}, "body": {"ref": "refs/tags/" + str(planned[1]),
                                                                       "object": {"sha": D}}}
                self.assertFalse(tags.write(Anything(), REPO, planned, refs))
                self.assertEqual(asked, [])
        for status, body in ((422, {"message": "Reference already exists"}), (201, dict(made, ref="refs/tags/x")),
                             (201, {"ref": "refs/tags/" + VERSION, "object": {"sha": A}})):
            with self.subTest(status=status, body=body):
                self.assertFalse(tags.write(github.Replay([ex("POST", "/repos/%s/git/refs" % REPO, status, body,
                                                              sent={"ref": "refs/tags/" + VERSION, "sha": D})]),
                                            REPO, ("create", VERSION, D), REFS))
        # A repo that could name another path is never asked, whatever GitHub would answer.
        for repo in ("combsmith/..", "combsmith/.", "combsmith", None):
            with self.subTest(repo=repo):
                asked = []

                class Answers:
                    def send(self, req):
                        asked.append(req)
                        return {"status": 201, "headers": {}, "body": {"ref": "refs/tags/" + VERSION, "object": {"sha": D}}}
                self.assertFalse(tags.write(Answers(), repo, ("create", VERSION, D), REFS))
                self.assertEqual(asked, [])

    def test_a_deployment_of_next_is_recorded_with_its_status(self):
        sent = {"ref": D, "task": "deploy", "auto_merge": False, "required_contexts": [], "environment": "factory-next",
                "description": VERSION, "transient_environment": False, "production_environment": False}
        made = ex("POST", "/repos/%s/deployments" % REPO, 201, {"id": 77, "sha": D, "environment": "factory-next"},
                  sent=sent)
        status = ex("POST", "/repos/%s/deployments/77/statuses" % REPO, 201, {"state": "success"},
                    sent={"state": "success", "environment": "factory-next"})
        self.assertEqual(deployments.record(github.Replay([made, status]), REPO, D, VERSION, "factory-next"), 77)
        # Each Channel's move is recorded in its own environment, and an answer of another is no record.
        stable = [ex("POST", "/repos/%s/deployments" % REPO, 201, {"id": 78, "sha": D, "environment": "factory-stable"},
                     sent=dict(sent, environment="factory-stable")),
                  ex("POST", "/repos/%s/deployments/78/statuses" % REPO, 201, {"state": "success"},
                     sent={"state": "success", "environment": "factory-stable"})]
        self.assertEqual(deployments.record(github.Replay(stable), REPO, D, VERSION, "factory-stable"), 78)
        self.assertIsNone(deployments.record(github.Replay([dict(stable[0], response=made["response"])]), REPO, D,
                                             VERSION, "factory-stable"))
        for answers in ([dict(made, response=dict(made["response"], status=202))], [made],
                        [dict(made, response=dict(made["response"], status=202)), status],
                        [dict(made, response=dict(made["response"], body={"id": 77, "sha": A,
                                                                           "environment": "factory-next"})), status],
                        [made, dict(status, response=dict(status["response"], body={"state": "failure"}))],
                        [dict(made, response=dict(made["response"], body={"id": 77, "sha": D, "environment": "other"})),
                         status],
                        [dict(made, response=dict(made["response"], body={"id": 0, "sha": D,
                                                                           "environment": "factory-next"})),
                         dict(status, request=dict(status["request"],
                                                   call="POST /repos/%s/deployments/0/statuses" % REPO))],
                        [dict(made, response=dict(made["response"], body={"id": True, "sha": D,
                                                                           "environment": "factory-next"})),
                         dict(status, request=dict(status["request"],
                                                   call="POST /repos/%s/deployments/1/statuses" % REPO))],
                        [made, dict(status, response=dict(status["response"], status=200))]):
            with self.subTest(answers=len(answers)):
                self.assertIsNone(deployments.record(github.Replay(answers), REPO, D, VERSION, "factory-next"))

    def test_a_channels_newest_deployments_are_read_with_the_statuses_of_the_one_recorded_and_the_one_moved_off(self):
        # Issue 2659: each is told on the page by its id and commit, and each status is read apart from the other.
        def page(answers, ident=77, off=B, environment="factory-next"):
            return deployments.page(github.Replay(answers), REPO, environment, ident, off)
        listed, own, off = newest_reads()
        wrong = lambda exchange, **change: dict(exchange, response=dict(exchange["response"], **change))
        self.assertEqual(page([listed, own, off]), {77: [marked()], 76: [marked("inactive")]})
        self.assertEqual(page(newest_reads("factory-stable", 80, 79, moved=D), 80, D, "factory-stable"),
                         {80: [marked()], 79: [marked("inactive")]})
        self.assertEqual(page(newest_reads(off=None), off=None), {77: [marked()]})      # a first move moved off none
        self.assertEqual(page([listed, own], off=None), {77: [marked()]})
        self.assertEqual(page([listed, own], off=A), {77: [marked()]})      # the one below is of another commit

        def sent(answers, off=B):
            replay, asked = github.Replay(answers), []

            class Asked:
                def send(self, req):
                    asked.append(req["path"])
                    return replay.send(req)
            return deployments.page(Asked(), REPO, "factory-next", 77, off), asked
        newest = "/repos/%s/deployments?environment=factory-next&per_page=4" % REPO
        of_own = "/repos/%s/deployments/77/statuses" % REPO
        # Where none was moved off, or the one below is of another commit, only the recorded one's statuses are asked.
        for commit in (A, None):
            with self.subTest(commit=commit):
                self.assertEqual(sent([listed, own, off], commit), ({77: [marked()]}, [newest, of_own]))
        self.assertEqual(sent(newest_reads(off=None), None), ({77: [marked()]}, [newest, of_own]))
        # The one recorded is told by its id wherever it lies on the page, and the one below it by its commit.
        rows = listed["response"]["body"]
        third = wrong(listed, body=[dict(rows[2], id=79), dict(rows[3], id=78), rows[0], rows[1]])
        self.assertEqual(sent([third, own, off]), ({77: [marked()], 76: [marked("inactive")]},
                                                        [newest, of_own, "/repos/%s/deployments/76/statuses" % REPO]))
        last = wrong(listed, body=rows[1:] + rows[:1])
        self.assertEqual(sent([last, own, off]), ({77: [marked()]}, [newest, of_own]))
        # A page longer than the four asked is not the newest four, so no statuses are asked of it.
        self.assertEqual(sent([wrong(listed, body=rows + [dict(rows[3], id=46)]), own, off]), (None, [newest]))
        nought = dict(listed, response=dict(listed["response"], body=[listed["response"]["body"][0], {"id": 0, "sha": B}]))
        self.assertEqual(page([nought, own]), {77: [marked()]})      # an id of 0 is no Deployment's
        unsaid = dict(listed, response=dict(listed["response"], body=[listed["response"]["body"][0], {"id": 76}]))
        self.assertEqual(page([unsaid, own], off=None), {77: [marked()]})      # a first move, whatever lies below
        # A Deployment recorded since stands above the step's own: the one moved off is still the one below its own.
        above = dict(listed, response=dict(listed["response"], body=[dict(listed["response"]["body"][0], id=78)]
                                           + listed["response"]["body"][:3]))
        self.assertEqual(page([above, own, off]), {77: [marked()], 76: [marked("inactive")]})
        # A status refused, or a full page of them, leaves the other read all the same.
        full = [marked("inactive")] * 30      # GitHub's first page where no per_page is asked
        for bad, said in ((wrong(own, status=404), {77: None, 76: [marked("inactive")]}),
                          (wrong(own, body={"statuses": []}), {77: None, 76: [marked("inactive")]}),
                          (wrong(own, body=["a status"]), {77: None, 76: [marked("inactive")]}),
                          (wrong(own, body=full), {77: None, 76: [marked("inactive")]}),
                          (wrong(own, body=full[1:]), {77: full[1:], 76: [marked("inactive")]})):
            with self.subTest(bad=bad["response"]["body"]):
                self.assertEqual(page([listed, bad, off]), said)
        self.assertEqual(page([listed, own, wrong(off, status=404)]), {77: [marked()], 76: None})
        self.assertEqual(page([listed, own]), {77: [marked()], 76: None})
        # Each answer but the one refused is as GitHub would answer it, so that one refusal alone says None.
        twice = wrong(listed, body=listed["response"]["body"][:1] * 2)
        for answers, ident in (([], 77), ([wrong(listed, status=500), own, off], 77),
                               ([wrong(listed, body={"deployments": []})], 77), ([wrong(listed, body=[])], 77),
                               ([wrong(listed, body=["a Deployment"])], 77), ([listed, own, off], 75), ([twice], 77),
                               ([wrong(listed, body=[{"id": True}]), own], True), ([listed, own, off], "77"),
                               ([wrong(listed, body=[{"id": 1, "sha": D}]), own], True),
                               ([wrong(listed, body=[{"id": True, "sha": D}]), own], 1),
                               ([wrong(listed, body=[{"id": 0, "sha": D}]), own], 0)):
            with self.subTest(answers=answers, ident=ident):
                self.assertIsNone(page(answers, ident))


APP = "combsmith-sf-release[bot]"
ACCOUNT = (349046324, "Bot")      # the release App's, as the Deployment P-30 read names it
SINCE = "2026-12-20T10:00:00Z"


def by(account=ACCOUNT):
    """A creator as GitHub gives one: the release App's login whatever the account, so the login tells no one."""
    return {"login": APP, "id": account[0], "type": account[1]}


def deployed(ident=77, sha=D, environment="factory-next", account=ACCOUNT, created=SINCE):
    return {"id": ident, "sha": sha, "environment": environment, "created_at": created, "creator": by(account)}


def deployments_read(found, status=200):
    return ex("GET", "/repos/%s/deployments?sha=%s&environment=factory-next&per_page=100" % (REPO, D), status, found)


def statuses_read(found, ident=77, status=200):
    return ex("GET", "/repos/%s/deployments/%d/statuses?per_page=100" % (REPO, ident), status, found)


def marked(state="success", account=ACCOUNT):
    return {"state": state, "creator": by(account)}


def applied_of(run, *states, release=VERSION):
    return {"schema": "applied/1", "run": run, "release": release, "findings": [],
            "effects": [{"id": "e%d" % i, "type": "approve", "state": s, "key": "k", "reason": "ok"}
                        for i, s in enumerate(states)]}


def completed(run, started, conclusion="success"):
    return {"run": run, "status": "completed", "conclusion": conclusion, "started_at": started}


class Evidence(unittest.TestCase):
    """What `next` shows of a Release before `stable` may move to it (issue 2573)."""

    def test_served_is_a_success_the_release_app_marked_on_a_deployment_of_the_commit(self):
        def served(*answers):
            return deployments.served(github.Replay(list(answers)), REPO, D, "factory-next", ACCOUNT)
        self.assertEqual(served(deployments_read([deployed()]), statuses_read([marked("inactive"), marked()])),
                         (SINCE, True))
        # The first Deployment marked success is the floor; one another account made is passed over.
        later = deployed(78, created="2026-12-21T10:00:00Z")
        self.assertEqual(served(deployments_read([later, deployed(), deployed(79, account=(5, "Bot"))]),
                                statuses_read([marked()]), ), (SINCE, True))
        self.assertEqual(served(deployments_read([deployed()]), statuses_read([marked("failure")])), (None, True))
        # An account is told by its id and type, on the Deployment and on its status; its login tells no one.
        for other in ((5, "Bot"), (ACCOUNT[0], "User"), (True, "Bot"), (None, "Bot")):
            with self.subTest(other=other):
                self.assertEqual(served(deployments_read([deployed()]), statuses_read([marked(account=other)])),
                                 (None, True))
                self.assertEqual(served(deployments_read([deployed(79, account=other)])), (None, True))
        # An id of True is no account, though Python takes it for 1.
        self.assertEqual(deployments.served(github.Replay([deployments_read([deployed(79, account=(True, "Bot"))])]),
                                            REPO, D, "factory-next", (1, "Bot")), (None, True))
        # A creator that cannot be read asks nothing and is not whole.
        for creator, made in (((True, "Bot"), (1, "Bot")), ((0, "Bot"), (0, "Bot")), ((ACCOUNT[0], None), (ACCOUNT[0], None)),
                              (list(ACCOUNT), ACCOUNT), (ACCOUNT[:1], ACCOUNT), (None, ACCOUNT)):
            with self.subTest(creator=creator):
                answers = [deployments_read([deployed(account=made)]), statuses_read([marked(account=made)])]
                self.assertEqual(deployments.served(github.Replay(answers), REPO, D, "factory-next", creator), (None, False))
        self.assertEqual(served(deployments_read([])), (None, True))
        for answers in ([deployments_read([], status=404)], [deployments_read({"deployments": []})],
                        [deployments_read([deployed(n) for n in range(1, 101)])],
                        [deployments_read([deployed(sha=A)]), statuses_read([marked()])],
                        [deployments_read([deployed(environment="other")]), statuses_read([marked()])],
                        [deployments_read([deployed(ident=True)])], [deployments_read([deployed(ident=0)])],
                        [deployments_read([deployed(created="today")])],
                        [deployments_read([deployed()]), statuses_read([], status=500)],
                        [deployments_read([deployed()]), statuses_read([marked("inactive")] * 100)]):
            with self.subTest(answers=answers):
                self.assertEqual(deployments.served(github.Replay(answers), REPO, D, "factory-next", ACCOUNT),
                                 (None, False))

    def test_the_intent_is_the_one_the_set_the_gate_judges_names(self):
        self.assertEqual(candidate.intent(github.Replay([config(), manifest()]), REPO, D), "review-change")
        self.assertIsNone(candidate.intent(github.Replay([config(), manifest(status=404)]), REPO, D))

    def evidence(self, runs, applied, ids=None, complete=True, unidentified=(), since=SINCE, whole=True,
                 named="review-change", bar=None):
        listed = {"runs": runs, "unidentified": list(unidentified), "complete": complete,
                  "github_ids": ids if ids is not None else {r["run"]: [n + 1] for n, r in enumerate(runs)}}
        asked = []

        def read(transport, repo, github_id, run, required=False):
            asked.append((github_id, run, required))
            if applied.get(run) is github.Unanswered:
                raise github.Unanswered("no answer")
            return applied.get(run, (None, True))
        lists = {"side_effect": github.Unanswered("no answer")} if complete is github.Unanswered \
            else {"return_value": listed}
        with mock.patch.object(deployments, "served", return_value=(since, whole)) as serving, \
                mock.patch.object(records, "runs", **lists) as listing, \
                mock.patch.object(artifacts, "applied", side_effect=read), \
                mock.patch.object(candidate, "intent", return_value=named):
            found = evidence.read(None, REPO, "main", ["run.yml"], (41898282, "Bot"), ACCOUNT, "factory-from",
                                  {"commit": D, "gate": "pass"}, VERSION,
                                  bar or {"runs": 2, "families": frozenset({"review-change", "fix-change"})})
        self.listing, self.serving, self.asked = listing, serving, asked
        return found

    def test_each_completed_run_of_the_release_counts_once_newest_first_up_to_the_bar(self):
        runs = [completed("r_AAAAAA", "2026-12-21T10:00:00Z"), completed("r_BBBBBB", "2026-12-23T10:00:00Z"),
                completed("r_CCCCCC", "2026-12-22T10:00:00Z", "failure"),
                {"run": "r_DDDDDD", "status": "in_progress", "conclusion": None, "started_at": "2026-12-24T10:00:00Z"}]
        applied = {"r_AAAAAA": (applied_of("r_AAAAAA", "applied"), True),
                   "r_BBBBBB": (applied_of("r_BBBBBB", "applied", "failed"), True),
                   "r_CCCCCC": (applied_of("r_CCCCCC", "already_applied"), True)}
        found = self.evidence(runs, applied)
        self.assertEqual(found, {"release": VERSION, "served": True, "whole": True, "runs": 2,
                                 "evals": {"review-change": "pass"}})
        self.assertEqual(self.asked, [(2, "r_BBBBBB", True), (3, "r_CCCCCC", False), (1, "r_AAAAAA", True)])
        self.assertEqual(self.listing.call_args.kwargs, {"floor": SINCE, "outcomes": False})
        self.assertEqual(self.serving.call_args.args[1:], (REPO, D, "factory-from", ACCOUNT))
        # At the bar, no older Run is read.
        found = self.evidence(runs, dict(applied, r_BBBBBB=(applied_of("r_BBBBBB", "applied"), True)))
        self.assertEqual((found["runs"], [run for _, run, _ in self.asked]), (2, ["r_BBBBBB", "r_CCCCCC"]))
        # Another Release's record, one past retention, and none, count nothing.
        found = self.evidence(runs, {"r_AAAAAA": (applied_of("r_AAAAAA", "applied", release="factory/v0.2.0"), True),
                                     "r_BBBBBB": (artifacts.EXPIRED, True)})
        self.assertEqual((found["runs"], found["whole"]), (0, True))
        # A Release next never served reads no Run.
        found = self.evidence(runs, applied, since=None)
        self.assertEqual((found["served"], found["whole"], found["runs"], self.asked), (False, True, 0, []))
        self.assertEqual(self.evidence(runs, applied, named="fix-change")["evals"], {"fix-change": "pass"})

    def test_evidence_not_read_whole_says_so(self):
        runs = [completed("r_AAAAAA", "2026-12-21T10:00:00Z"), completed("r_BBBBBB", "2026-12-23T10:00:00Z")]
        good = {"r_AAAAAA": (applied_of("r_AAAAAA", "applied"), True), "r_BBBBBB": (applied_of("r_BBBBBB", "applied"), True)}
        self.assertTrue(self.evidence(runs, good)["whole"])
        for case in ({"complete": False}, {"complete": github.Unanswered}, {"whole": False}, {"named": None},
                     {"unidentified": [{"run": "1", "created_at": "2026-12-22T10:00:00Z", "status": "completed"}]},
                     {"unidentified": [{"run": "1", "created_at": SINCE, "status": "completed"}],
                      "applied": dict(good, r_AAAAAA=(None, True))},
                     {"ids": {"r_AAAAAA": [1], "r_BBBBBB": [2, 3]}},
                     {"applied": dict(good, r_BBBBBB=(None, False))}, {"applied": dict(good, r_BBBBBB=github.Unanswered)}):
            with self.subTest(case=case):
                given = dict({"applied": good}, **case)
                self.assertFalse(self.evidence(runs, **given)["whole"])
        # A Run still unnamed counts if it is not yet done, or older than the oldest Run read at the bar.
        for state, created in (("queued", "2026-12-22T10:00:00Z"), ("completed", SINCE)):
            self.assertTrue(self.evidence(runs, good, unidentified=[{"run": "1", "created_at": created,
                                                                     "status": state}])["whole"])
        # Past MOST records short of the bar, the count stands as read and is not whole.
        many = [completed("r_%06d" % n, "2026-12-21T10:%02d:%02dZ" % divmod(n, 60), "failure") for n in range(101)]
        found = self.evidence(many, {}, bar={"runs": 2, "families": frozenset({"review-change"})})
        self.assertEqual((found["whole"], len(self.asked)), (False, evidence.MOST))


INDEX = "\nThe records' index.\n"     # what the step is given as the index of the decision records
SUBJECTS = ["release: publish the notes (#2658) (#2700)", "a subject in no plain form"]
PUBLISHED = 88      # the GitHub Release's id


def compare_page(previous, new, subjects=SUBJECTS, page=1, total=None, code=200, **change):
    """One page of GitHub's comparison of commit `previous` to `new`, each commit on it its own."""
    body = dict({"status": "ahead", "behind_by": 0, "total_commits": len(subjects) if total is None else total,
                 "commits": [{"sha": "%04d%036d" % (page, n), "commit": {"message": s + "\n\nIts body."}}
                             for n, s in enumerate(subjects)]}, **change)
    return ex("GET", "/repos/%s/compare/%s...%s?per_page=100&page=%d" % (REPO, previous, new, page), code, body)


def release_made(version, body, status=201, **change):
    return ex("POST", "/repos/%s/releases" % REPO, status,
              dict({"id": PUBLISHED, "tag_name": version, "draft": False, "prerelease": False}, **change),
              sent={"tag_name": version, "target_commitish": D, "name": version, "body": body, "draft": False,
                    "prerelease": False, "generate_release_notes": False})


def notes_reads(version=VERSION, previous="factory/v0.2.0", index=INDEX):
    body = notes.notes(SUBJECTS, version, previous) + "\n## Decision records\n" + index
    return [compare_page(B, D), release_made(version, body)]


def newest_reads(environment="factory-next", own=77, off=76, sha=D, release=VERSION, moved=B, was="factory/v0.2.0"):
    """The step's read of `environment`'s newest Deployments, a full page: `own`, of `release` at `sha`, then `off`,
    of `was` at `moved`, the one moved off, and two older; then the statuses of `own` and `off` alone."""
    listed = [{"id": own, "sha": sha, "environment": environment, "description": release, "created_at": SINCE,
               "creator": {"login": APP, "id": ACCOUNT[0], "type": "Bot"}}]
    listed += [] if off is None else [{"id": ident, "sha": at, "environment": environment, "description": name,
                                      "created_at": "2026-12-19T10:00:00Z", "creator": {"login": APP, "id": ACCOUNT[0]}}
                                     for ident, at, name in ((off, moved, was), (off - 10, A, "factory/v0.1.0"),
                                                             (off - 20, A, "factory/v0.1.0"))]
    return ([ex("GET", "/repos/%s/deployments?environment=%s&per_page=4" % (REPO, environment), 200, listed)]
            + [ex("GET", "/repos/%s/deployments/%d/statuses" % (REPO, ident), 200, [marked(state)])
               for ident, state in ((own, "success"), (off, "inactive")) if ident is not None])


def cut_reads(document=None, version=VERSION, notes=True, newest=True):
    """Every exchange of a cut of version at D, from the first read of the tags to the Deployment and next's newest,
    then its notes."""
    after_create = dict(REFS, **{version: D})
    after_move = dict(after_create, **{NEXT: D})
    return ([refs_read(REFS)] + facts_reads(D, document if document is not None else report(release=version))
            + [ex("POST", "/repos/%s/git/refs" % REPO, 201, {"ref": "refs/tags/" + version, "object": {"sha": D}},
                  sent={"ref": "refs/tags/" + version, "sha": D}), refs_read(after_create), refs_read(after_create),
               ex("PATCH", "/repos/%s/git/refs/tags/%s" % (REPO, NEXT), 200,
                  {"ref": "refs/tags/" + NEXT, "object": {"sha": D}}, sent={"sha": D, "force": True}),
               refs_read(after_move),
               ex("POST", "/repos/%s/deployments" % REPO, 201, {"id": 77, "sha": D, "environment": "factory-next"},
                  sent={"ref": D, "task": "deploy", "auto_merge": False, "required_contexts": [],
                        "environment": "factory-next", "description": version, "transient_environment": False,
                        "production_environment": False}),
               ex("POST", "/repos/%s/deployments/77/statuses" % REPO, 201, {"state": "success"},
                  sent={"state": "success", "environment": "factory-next"})]
            + (newest_reads(release=version) if newest else []) + (notes_reads(version) if notes else []))


def accounted(account):
    """The Controller's own file, with `account` as its release account."""
    controller = json.loads(move.CONTROLLER.read_text())
    controller["accounts"]["release"] = account
    return controller


def _creators(value):
    """Every Deployment's creator in a fixture, at any depth."""
    if isinstance(value, dict):
        own = [value["creator"]] if "statuses_url" in value and isinstance(value.get("creator"), dict) else []
        return own + [c for v in value.values() for c in _creators(v)]
    return [c for v in value for c in _creators(v)] if isinstance(value, list) else []


class Failing:
    def send(self, req):
        raise RecursionError("what GitHub answered")


class Step(unittest.TestCase):
    def run_step(self, environ, answers, **given):
        replay, tokens = github.Replay(answers), []
        self.asked = []
        asked = self.asked

        class Kept:
            _left = property(lambda _: replay._left)

            def send(self, req):
                asked.append("%s %s" % (req["method"], req["path"]))
                return replay.send(req)

        def connect(token):
            tokens.append(token)
            return Kept()
        done, code = move.run(environ, connect, **dict({"index": INDEX}, **given))
        return done, code, tokens, replay

    def test_a_cut_creates_the_release_moves_next_reads_each_back_and_records_the_deployment(self):
        env = {"RELEASE_COMMAND": "cut", "RELEASE_VERSION": VERSION, "RELEASE_CUT_COMMIT": D, "RELEASE_TOKEN": "the token"}
        done, code, tokens, replay = self.run_step(env, cut_reads())
        self.assertEqual((done, code, tokens), ({"writes": [["create", VERSION, D], ["move", NEXT, D]],
                                                 "deployments": [77], "published": PUBLISHED}, None, ["the token"]))
        self.assertEqual(replay._left, [])

    def test_a_fault_reading_the_newest_deployments_never_changes_the_step(self):  # issue 2659
        env = {"RELEASE_COMMAND": "cut", "RELEASE_VERSION": VERSION, "RELEASE_CUT_COMMIT": D, "RELEASE_TOKEN": "t"}
        want = ({"writes": [["create", VERSION, D], ["move", NEXT, D]], "deployments": [77], "published": PUBLISHED}, None)
        unread = cut_reads(newest=False)
        self.assertEqual(self.run_step(env, unread)[:2], want)
        with mock.patch.object(deployments, "page", side_effect=RecursionError("what GitHub answered")):
            done, code, _, replay = self.run_step(env, unread)
        self.assertEqual(((done, code), replay._left), (want, []))

    def test_a_cut_asked_with_no_version_is_of_the_next_patch(self):
        # The schedule's cut names no version: it is the next patch of next's major, judged by the gate as that one.
        env = {"RELEASE_COMMAND": "cut", "RELEASE_VERSION": "", "RELEASE_CUT_COMMIT": D, "RELEASE_TOKEN": "t"}
        done, code, _, replay = self.run_step(env, cut_reads(version="factory/v0.2.1"))
        self.assertEqual((done["writes"], code, replay._left),
                         ([["create", "factory/v0.2.1", D], ["move", NEXT, D]], None, []))

    def timed_step(self, timed, reads, env=None):
        """The step on the schedule, whose run is of main's head, given the newest scheduled evals and what follows."""
        env = dict({"RELEASE_COMMAND": "cut", "RELEASE_VERSION": "", "RELEASE_CUT_COMMIT": MAIN, "RELEASE_TOKEN": "t",
                    "GITHUB_EVENT_NAME": "schedule", "GITHUB_SHA": MAIN}, **env or {})
        done, code, _, replay = self.run_step(env, [refs_read(REFS)] + timed + reads)
        return done["writes"], code, replay._left

    def test_the_schedules_cut_is_of_the_commit_the_newest_scheduled_eval_judged(self):  # issue 2657
        cutting = cut_reads(version="factory/v0.2.1")[1:]
        made = ([["create", "factory/v0.2.1", D], ["move", NEXT, D]], None, [])
        self.assertEqual(self.timed_step([timed_runs([timed_run()])], cutting), made)
        # A dispatch is of its own run's commit, and asks nothing of the eval's timer.
        self.assertEqual(self.timed_step([], cutting, {"GITHUB_EVENT_NAME": "workflow_dispatch", "RELEASE_CUT_COMMIT": D}),
                         made)

    def test_the_schedule_with_nothing_to_cut_writes_nothing_and_says_why(self):  # issue 2657
        older = timed_run(id=1, run_number=6)
        for why, runs, code in (
                ("it failed", [timed_run(conclusion="failure"), older], cut.EVAL_GATE_CLOSED),
                ("it was skipped", [timed_run(conclusion="skipped"), older], cut.EVAL_GATE_CLOSED),
                ("it still runs", [timed_run(status="in_progress", conclusion=None), older], cut.EVAL_GATE_CLOSED),
                ("it was run again", [timed_run(run_attempt=2), older], cut.EVAL_GATE_CLOSED),
                ("there is none", [], cut.EVAL_GATE_CLOSED),
                ("the list is not read", [dict(timed_run(), event="push")], cut.STEP_UNREADABLE)):
            with self.subTest(why=why):
                self.assertEqual(self.timed_step([timed_runs(runs)], []), ([], code, []))
        # Its commit is a Release already.
        released = facts_reads(B, report(commit=B, release="factory/v0.2.0"))
        self.assertEqual(self.timed_step([timed_runs([timed_run(head_sha=B)])], released), ([], cut.ALREADY_RELEASED, []))

    def test_a_scheduled_cut_overtaken_by_a_release_writes_nothing(self):  # issue 2657
        # A cut dispatched since the eval took the patch it judged its commit for: this one is then of the patch after,
        # which that report does not name.
        overtaken = facts_reads(D, report(release="factory/v0.2.0"))
        self.assertEqual(self.timed_step([timed_runs([timed_run()])], overtaken), ([], cut.EVAL_GATE_CLOSED, []))

    def test_a_closed_gate_writes_nothing(self):
        env = {"RELEASE_COMMAND": "cut", "RELEASE_VERSION": VERSION, "RELEASE_CUT_COMMIT": D, "RELEASE_TOKEN": "t"}
        reads = [refs_read(REFS)] + facts_reads(D, report(verdict="fail"))
        done, code, _, replay = self.run_step(env, reads)
        self.assertEqual((done, code, replay._left), ({"writes": [], "deployments": []}, cut.EVAL_GATE_CLOSED, []))

    def test_a_commit_github_does_not_answer_as_verified_and_on_main_is_refused_and_nothing_is_written(self):  # issue 866
        # The facts the plan reads are what GitHub answered the port, each on its own read. With the eval gate open, a
        # commit whose verify failed, and one main does not hold, each reaches the plan as its own refusal, and
        # nothing is written: for a cut, and for a move forward to a Release at such a commit.
        def failed(commit):
            return compared(commit) + [verify_runs(commit, conclusion="failure")]

        def off_main(commit):
            return compared(commit, status="diverged") + [verify_runs(commit), verify_suite(commit)]
        cutting = {"RELEASE_COMMAND": "cut", "RELEASE_VERSION": VERSION, "RELEASE_CUT_COMMIT": D, "RELEASE_TOKEN": "t"}
        moving = {"RELEASE_COMMAND": "move", "RELEASE_TO": "factory/v0.2.0", "RELEASE_TOKEN": "t"}
        for env, refs, commit, release in ((cutting, REFS, D, VERSION), (moving, dict(REFS, **{NEXT: A}), B, "factory/v0.2.0")):
            judged = gate_reads(commit, report(commit=commit, release=release))
            for reads, said, code in ((failed(commit) + judged, {"on_main": True, "verified": False}, cut.NOT_VERIFIED),
                                      (off_main(commit) + judged, {"on_main": False, "verified": True}, cut.NOT_ON_MAIN)):
                with self.subTest(command=env["RELEASE_COMMAND"], code=code):
                    facts = candidate.facts(github.Replay(reads), REPO, commit, release)
                    self.assertEqual(facts, dict(said, commit=commit, gate="pass", release=release))
                    done, refused, _, replay = self.run_step(env, [refs_read(refs)] + reads)
                    self.assertEqual((done, refused, replay._left), ({"writes": [], "deployments": []}, code, []))
                    self.assertEqual([a for a in self.asked if not a.startswith("GET ")], [])

    def test_a_write_not_read_back_stops_the_step_there(self):
        env = {"RELEASE_COMMAND": "cut", "RELEASE_VERSION": VERSION, "RELEASE_CUT_COMMIT": D, "RELEASE_TOKEN": "t"}
        answers = cut_reads()
        unchanged = answers.index(refs_read(dict(REFS, **{VERSION: D})))
        answers[unchanged] = refs_read(REFS)
        done, code, _, _ = self.run_step(env, answers[:unchanged + 1] + [refs_read(REFS)])
        self.assertEqual((done, code), ({"writes": [], "deployments": [], "sent": ["create", VERSION, D]},
                                        "not_read_back"))
        # A read that had not caught up is read once more, and the step goes on.
        caught = answers[:unchanged + 1] + cut_reads()[unchanged:]
        done, code, _, _ = self.run_step(env, caught)
        self.assertEqual((done["writes"], code), ([["create", VERSION, D], ["move", NEXT, D]], None))
        # A Release read back on a commit another Release also names is not read back as the one planned.
        twice = cut_reads()[:unchanged] + [refs_read(dict(REFS, **{VERSION: D, "factory/v0.3.1": D}))] * 2
        done, code, _, _ = self.run_step(env, twice)
        self.assertEqual(code, "not_read_back")
        refused = copy.deepcopy(cut_reads())
        refused[refused.index(refs_read(dict(REFS, **{VERSION: D}))) - 1]["response"]["status"] = 422
        done, code, _, _ = self.run_step(env, refused[:len(facts_reads()) + 2])
        self.assertEqual((done, code), ({"writes": [], "deployments": []}, "write_unanswered"))
        undeployed = cut_reads(notes=False, newest=False)[:-1]
        undeployed[-1] = dict(undeployed[-1], response=dict(undeployed[-1]["response"], status=500))
        done, code, _, _ = self.run_step(env, undeployed)
        self.assertEqual((done["writes"], code), ([["create", VERSION, D], ["move", NEXT, D]], "deployment_unrecorded"))

    def test_next_moved_since_the_plan_stops_the_step_before_it_moves(self):  # decision 0080
        # Just before next is moved its tag is read again: moved since the plan by a step beside it or a person, the
        # step stops, channel_moved, and moves nothing; the Release a cut created stays, read back.
        env = {"RELEASE_COMMAND": "cut", "RELEASE_VERSION": VERSION, "RELEASE_CUT_COMMIT": D, "RELEASE_TOKEN": "t"}
        answers = cut_reads()
        recheck = answers.index(refs_read(dict(REFS, **{VERSION: D}))) + 1
        moved = answers[:recheck] + [refs_read(dict(REFS, **{VERSION: D, NEXT: A}))]
        done, code, _, replay = self.run_step(env, moved)
        self.assertEqual((done, code, replay._left), ({"writes": [["create", VERSION, D]], "deployments": []},
                                                      "channel_moved", []))
        # Moved before the created Release was read back: the read-back and the read before the move both show it,
        # and next is held to where the plan read it, not to the read-back (the Claude review of #379).
        early = dict(REFS, **{VERSION: D, NEXT: A})
        done, code, _, _ = self.run_step(env, answers[:recheck - 1] + [refs_read(early), refs_read(early)])
        self.assertEqual((done["writes"], code), ([["create", VERSION, D]], "channel_moved"))
        unread = answers[:recheck] + [refs_read(REFS, status=500)]
        self.assertEqual(self.run_step(env, unread)[1], "refs_unreadable")
        rollback = {"RELEASE_COMMAND": "rollback", "RELEASE_TOKEN": "t", "RELEASE_TO": "factory/v0.1.0"}
        done, code, _, _ = self.run_step(rollback, [refs_read(REFS), refs_read(dict(REFS, **{NEXT: D}))])
        self.assertEqual((done["writes"], code), ([], "channel_moved"))

    def test_a_channel_not_on_its_commit_after_the_move_is_not_read_back(self):  # Muse's read of #354
        # The PATCH answered, yet next still names the commit it was on: the Release moved to is read on its own tag,
        # but the Channel is not on it, so the move is not read back.
        env = {"RELEASE_COMMAND": "rollback", "RELEASE_TOKEN": "t", "RELEASE_TO": "factory/v0.1.0"}
        answers = [refs_read(REFS), refs_read(REFS),
                   ex("PATCH", "/repos/%s/git/refs/tags/%s" % (REPO, NEXT), 200,
                      {"ref": "refs/tags/" + NEXT, "object": {"sha": A}}, sent={"sha": A, "force": True}),
                   refs_read(REFS), refs_read(REFS)]
        done, code, _, _ = self.run_step(env, answers)
        self.assertEqual((done["writes"], done.get("sent"), code), ([], ["move", NEXT, A], "not_read_back"))

    def test_the_step_runs_with_no_argument_as_the_workflow_calls_it(self):  # Muse's read of #358
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = move.main([], environ={"RELEASE_COMMAND": "cut", "RELEASE_VERSION": VERSION,
                                          "RELEASE_CUT_COMMIT": D, "RELEASE_TOKEN": "the token"},
                             connect=lambda token: github.Replay(cut_reads()), index=INDEX)
        self.assertEqual((code, json.loads(out.getvalue())),
                         (0, {"writes": [["create", VERSION, D], ["move", NEXT, D]], "deployments": [77],
                              "published": PUBLISHED}))
        # Any other argument is no step.
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertEqual(move.main(["move"], environ={}), 2)
        self.assertIn("usage", err.getvalue())

    def test_a_rollback_reads_no_fact_and_moves_next_back(self):
        env = {"RELEASE_COMMAND": "rollback", "RELEASE_TOKEN": "t", "RELEASE_TO": "factory/v0.1.0"}
        back = dict(REFS, **{NEXT: A})
        answers = [refs_read(REFS), refs_read(REFS),
                   ex("PATCH", "/repos/%s/git/refs/tags/%s" % (REPO, NEXT), 200,
                      {"ref": "refs/tags/" + NEXT, "object": {"sha": A}}, sent={"sha": A, "force": True}),
                   refs_read(back),
                   ex("POST", "/repos/%s/deployments" % REPO, 201, {"id": 78, "sha": A, "environment": "factory-next"},
                      sent={"ref": A, "task": "deploy", "auto_merge": False, "required_contexts": [],
                            "environment": "factory-next", "description": "factory/v0.1.0",
                            "transient_environment": False, "production_environment": False}),
                   ex("POST", "/repos/%s/deployments/78/statuses" % REPO, 201, {"state": "success"},
                      sent={"state": "success", "environment": "factory-next"})] + newest_reads(own=78, sha=A, release="factory/v0.1.0")
        done, code, _, replay = self.run_step(env, answers)
        self.assertEqual((done, code, replay._left), ({"writes": [["move", NEXT, A]], "deployments": [78]}, None, []))
        self.assertEqual(len(self.asked), len(answers), "a rollback asks nothing of the commit it moves to")

    def test_a_rollback_of_stable_reads_no_fact_and_moves_stable_back_alone(self):  # issue 2573
        # With no `to`, the Channel goes to the greatest Release below the one it is on: rollback-stable moves
        # stable alone, recorded to factory-stable, and a bare rollback asked of the same tags moves next alone.
        refs = dict(REFS, **{VERSION: D, NEXT: D, STABLE: D})
        for command, channel, environment in (("rollback-stable", STABLE, "factory-stable"),
                                              ("rollback", NEXT, "factory-next")):
            answers = [refs_read(refs), refs_read(refs),
                       ex("PATCH", "/repos/%s/git/refs/tags/%s" % (REPO, channel), 200,
                          {"ref": "refs/tags/" + channel, "object": {"sha": B}}, sent={"sha": B, "force": True}),
                       refs_read(dict(refs, **{channel: B})),
                       ex("POST", "/repos/%s/deployments" % REPO, 201, {"id": 81, "sha": B, "environment": environment},
                          sent={"ref": B, "task": "deploy", "auto_merge": False, "required_contexts": [],
                                "environment": environment, "description": "factory/v0.2.0",
                                "transient_environment": False, "production_environment": False}),
                       ex("POST", "/repos/%s/deployments/81/statuses" % REPO, 201, {"state": "success"},
                          sent={"state": "success", "environment": environment})] + newest_reads(
                              environment, 81, 80, B, "factory/v0.2.0", D, VERSION)
            with self.subTest(command=command), mock.patch.object(evidence, "read") as reading:
                done, code, _, replay = self.run_step({"RELEASE_COMMAND": command, "RELEASE_TOKEN": "t"}, answers)
                self.assertEqual((done, code, replay._left, reading.called),
                                 ({"writes": [["move", channel, B]], "deployments": [81]}, None, [], False))
                self.assertEqual(len(self.asked), len(answers), "a rollback asks nothing of the commit it moves to")

    def test_a_move_forward_reads_the_facts_of_the_release_it_moves_to(self):
        # Forward to an existing Release, through the gate judged for that Release at its commit (ruling 9′'s step 5).
        env = {"RELEASE_COMMAND": "move", "RELEASE_TO": "factory/v0.2.0", "RELEASE_TOKEN": "t"}
        refs = dict(REFS, **{NEXT: A})
        forward = dict(refs, **{NEXT: B})
        answers = ([refs_read(refs)] + facts_reads(B, report(commit=B, release="factory/v0.2.0"))
                   + [refs_read(refs), ex("PATCH", "/repos/%s/git/refs/tags/%s" % (REPO, NEXT), 200,
                         {"ref": "refs/tags/" + NEXT, "object": {"sha": B}}, sent={"sha": B, "force": True}),
                      refs_read(forward),
                      ex("POST", "/repos/%s/deployments" % REPO, 201, {"id": 79, "sha": B, "environment": "factory-next"},
                         sent={"ref": B, "task": "deploy", "auto_merge": False, "required_contexts": [],
                               "environment": "factory-next", "description": "factory/v0.2.0",
                               "transient_environment": False, "production_environment": False}),
                      ex("POST", "/repos/%s/deployments/79/statuses" % REPO, 201, {"state": "success"},
                         sent={"state": "success", "environment": "factory-next"})]
                   + newest_reads(own=79, sha=B, release="factory/v0.2.0", moved=A, was="factory/v0.1.0"))
        done, code, _, replay = self.run_step(env, answers)
        self.assertEqual((done, code, replay._left), ({"writes": [["move", NEXT, B]], "deployments": [79]}, None, []))
        # The gate judged for another Release than the one moved to keeps it shut.
        shut = [refs_read(refs)] + facts_reads(B, report(commit=B, release=VERSION))
        done, code, _, _ = self.run_step(env, shut)
        self.assertEqual((done["writes"], code), ([], cut.EVAL_GATE_CLOSED))

    def promote(self, shown=None, refs=None, recheck=None, **given):
        """A promotion of VERSION, on D, with `shown` the evidence the port would read of it."""
        env = {"RELEASE_COMMAND": "promote", "RELEASE_TO": VERSION, "RELEASE_TOKEN": "t"}
        refs = dict(REFS, **{VERSION: D, NEXT: D}) if refs is None else refs
        moved = dict(refs, **{STABLE: D})
        answers = ([refs_read(refs)] + facts_reads(D) + [
            refs_read(refs), ex("POST", "/repos/%s/git/refs" % REPO, 201, {"ref": "refs/tags/" + STABLE, "object": {"sha": D}},
                                sent={"ref": "refs/tags/" + STABLE, "sha": D}),
            refs_read(moved),
            ex("POST", "/repos/%s/deployments" % REPO, 201, {"id": 80, "sha": D, "environment": "factory-stable"},
               sent={"ref": D, "task": "deploy", "auto_merge": False, "required_contexts": [],
                     "environment": "factory-stable", "description": VERSION, "transient_environment": False,
                     "production_environment": False}),
            ex("POST", "/repos/%s/deployments/80/statuses" % REPO, 201, {"state": "success"},
               sent={"state": "success", "environment": "factory-stable"})] + newest_reads("factory-stable", 80, None))
        if recheck is not None:
            # The tags read again just before stable moves show `recheck`.
            answers = answers[:1 + len(facts_reads(D))] + [refs_read(recheck)]
        shown = {"release": VERSION, "served": True, "whole": True, "runs": 10,
                 "evals": {"review-change": "pass"}} if shown is None else shown
        with mock.patch.object(evidence, "read", return_value=shown) as reading:
            found = self.run_step(env, answers, **given)
        self.reading = reading
        return found

    def test_a_promotion_moves_stable_on_nexts_evidence_and_records_its_deployment_there(self):  # issue 2573
        done, code, _, replay = self.promote()
        self.assertEqual((done, code, replay._left), ({"writes": [["move", STABLE, D]], "deployments": [80]}, None, []))
        # The evidence is read once, of next's Deployments by the release App and of the run file's Runs.
        args = self.reading.call_args.args
        self.assertEqual(args[1:7] + args[8:], (REPO, "main", ["run.yml"], (41898282, "Bot"), (349046324, "Bot"),
                                                "factory-next", VERSION,
                                                {"runs": 10, "families": frozenset({"review-change"})}))
        self.assertEqual((args[7]["commit"], args[7]["gate"], args[7]["release"]), (D, "pass", VERSION))
        # Short of the bar, or not read whole, it moves nothing.
        for shown, said in (({"runs": 9}, "too_few_runs"), ({"whole": False}, "evidence_unreadable")):
            with self.subTest(said=said):
                done, code, _, _ = self.promote(dict({"release": VERSION, "served": True, "whole": True, "runs": 10,
                                                      "evals": {"review-change": "pass"}}, **shown))
                self.assertEqual((done["writes"], code), ([], said))
        self.assertNotIn("POST /repos/%s/deployments" % REPO, self.asked)

    def test_stable_moved_since_the_plan_stops_a_promotion(self):  # decision 0080
        refs = dict(REFS, **{VERSION: D, NEXT: D})
        done, code, _, replay = self.promote(refs=refs, recheck=dict(refs, **{STABLE: A}))
        self.assertEqual((done, code, replay._left), ({"writes": [], "deployments": []}, "channel_moved", []))

    def test_only_a_promotion_of_a_release_reads_the_evidence(self):
        # A cut, a move and a rollback read none, though the Controller names the release account.
        controller = accounted({"login": APP, "id": ACCOUNT[0], "type": "Bot"})
        env = {"RELEASE_COMMAND": "cut", "RELEASE_VERSION": VERSION, "RELEASE_CUT_COMMIT": D, "RELEASE_TOKEN": "t"}
        with mock.patch.object(evidence, "read") as reading:
            done, code, _, replay = self.run_step(env, cut_reads(), controller=controller)
        self.assertEqual((code, replay._left, reading.called), (None, [], False))
        # A promotion to no Release asks nothing of its commit.
        done, code, _, _ = self.promote(refs=dict(REFS, **{NEXT: D}))
        self.assertEqual((done["writes"], code, self.reading.called), ([], cut.NOT_A_RELEASE, False))

    def test_a_promotion_with_no_stable_or_no_release_account_moves_nothing(self):
        rings = json.loads(move.RINGS.read_text())
        del rings["channels"]["stable"]
        self.assertEqual(self.run_step({"RELEASE_COMMAND": "promote", "RELEASE_TO": VERSION, "RELEASE_TOKEN": "t"},
                                       [], rings=rings)[1:3], (cut.STEP_UNREADABLE, []))
        for controller in (accounted(None),
                           accounted({"login": APP, "id": ACCOUNT[0], "type": "User"}),
                           accounted({"login": APP, "id": True, "type": "Bot"}),
                           accounted({"login": APP, "id": 0, "type": "Bot"})):
            with self.subTest(controller=controller["accounts"].get("release", "none")):
                done, code, _, _ = self.promote(controller=controller)
                self.assertEqual((done["writes"], code, self.reading.called), ([], promote.EVIDENCE_UNREADABLE, False))

    def test_the_release_accounts_id_is_the_one_its_deployments_name(self):  # trial P-30
        found = json.loads((ROOT / "trials" / "P-30.json").read_text())
        creators = {(c["login"], c["id"], c["type"]) for c in _creators(found)}
        account = json.loads(move.CONTROLLER.read_text())["accounts"]["release"]
        self.assertEqual(creators, {(account["login"], account["id"], account["type"])})

    def test_the_release_account_is_a_bot_by_an_id_from_1_and_its_bots_login(self):  # issue 2573
        schema = json.loads((ROOT / "schemas" / "controller.schema.json").read_text())
        self.assertEqual([validate(accounted(None), schema), validate(json.loads(move.CONTROLLER.read_text()), schema)],
                         [[], []])
        account = {"login": APP, "id": ACCOUNT[0], "type": "Bot"}
        for wrong in ({"type": "User"}, {"id": 0}, {"id": True}, {"id": "349046324"}, {"login": "combsmith-sf-release"},
                      {"login": None}, {"name": APP}):
            with self.subTest(wrong=wrong):
                self.assertNotEqual(validate(accounted(dict(account, **wrong)), schema), [])
        for missing in ("id", "type", "login"):
            with self.subTest(missing=missing):
                self.assertNotEqual(validate(accounted({k: v for k, v in account.items() if k != missing}), schema), [])
        controller = accounted(None)
        del controller["accounts"]["release"]
        self.assertNotEqual(validate(controller, schema), [])

    def test_a_step_that_cannot_be_read_asks_nothing(self):
        for env, code in (({"RELEASE_COMMAND": "delete", "RELEASE_TOKEN": "t"}, cut.STEP_UNREADABLE),
                          ({"RELEASE_COMMAND": "rollback"}, "token_unreadable"),
                          ({"RELEASE_COMMAND": "rollback", "RELEASE_TOKEN": ""}, "token_unreadable")):
            with self.subTest(env=env):
                done, said, tokens, _ = self.run_step(env, [])
                self.assertEqual((said, tokens), (code, []))
        done, said, _, _ = self.run_step({"RELEASE_COMMAND": "rollback", "RELEASE_TOKEN": "t"},
                                         [refs_read(REFS, status=500)])
        self.assertEqual(said, "refs_unreadable")
        # A token the transport refuses asks nothing.
        refused = move.run({"RELEASE_COMMAND": "rollback", "RELEASE_TOKEN": "bad token"},
                           lambda token: github.Live(token))
        self.assertEqual(refused, ({"writes": [], "deployments": []}, "token_unreadable"))
        # The ring file and the home come from the Release's own data; with neither, nothing is asked.
        self.assertEqual(move.run({"RELEASE_COMMAND": "rollback", "RELEASE_TOKEN": "t"}, None, rings={}),
                         ({"writes": [], "deployments": []}, cut.STEP_UNREADABLE))
        self.assertEqual(move.run({"RELEASE_COMMAND": "rollback", "RELEASE_TOKEN": "t"}, None, controller={}),
                         ({"writes": [], "deployments": []}, cut.STEP_UNREADABLE))
        # A home that is no object names neither the repo nor the branch: the step stops there, for every command, and
        # reads no default for either (Argon's read of #354).
        for bad in ("combsmith/software-factory", ["combsmith/software-factory"], 1, True, {"repo": 1, "branch": "main"},
                    {"branch": "main"}, {"repo": REPO, "branch": 1}, {"repo": REPO, "branch": ""}, {"repo": REPO}):
            for command in ("cut", "move", "rollback"):
                with self.subTest(home=bad, command=command):
                    env = {"RELEASE_COMMAND": command, "RELEASE_TOKEN": "t", "RELEASE_CUT_COMMIT": D,
                           "RELEASE_TO": VERSION}
                    self.assertEqual(move.run(env, None, controller={"home": bad}),
                                     ({"writes": [], "deployments": []}, cut.STEP_UNREADABLE))

    def test_the_step_prints_codes_alone_and_exits_by_them(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = move.main(["step"], environ={"RELEASE_COMMAND": "cut", "RELEASE_VERSION": VERSION,
                                                "RELEASE_CUT_COMMIT": D, "RELEASE_TOKEN": "the token"},
                             connect=lambda token: github.Replay(cut_reads()), index=INDEX)
        self.assertEqual((code, json.loads(out.getvalue())),
                         (0, {"writes": [["create", VERSION, D], ["move", NEXT, D]], "deployments": [77],
                              "published": PUBLISHED}))
        self.assertNotIn("the token", out.getvalue())
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = move.main(["step"], environ={"RELEASE_COMMAND": "rollback"}, connect=lambda token: None)
        self.assertEqual((code, json.loads(out.getvalue())["refused"]), (1, "token_unreadable"))
        # Whatever else stops the step prints one code and no traceback; a ring file that cannot be read moves nothing.
        out = io.StringIO()

        def broken(token):
            raise RecursionError("what GitHub answered")
        with contextlib.redirect_stdout(out):
            code = move.main(["step"], environ={"RELEASE_COMMAND": "rollback", "RELEASE_TOKEN": "t"},
                             connect=lambda token: Failing())
        self.assertEqual((code, json.loads(out.getvalue())), (1, {"writes": [], "deployments": [],
                                                                  "refused": "step_failed"}))
        self.assertNotIn("what GitHub answered", out.getvalue())
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = move.main(["step"], rings=pathlib.Path("/nonexistent/rings.json"),
                             environ={"RELEASE_COMMAND": "rollback", "RELEASE_TOKEN": "t"}, connect=broken)
        self.assertEqual((code, json.loads(out.getvalue())["refused"]), (1, cut.STEP_UNREADABLE))


class Notes(unittest.TestCase):
    """A cut's notes, published as its tag's GitHub Release by the step once the cut was read back (issue 2658)."""

    def cut(self, answers, **given):
        env = {"RELEASE_COMMAND": "cut", "RELEASE_VERSION": VERSION, "RELEASE_CUT_COMMIT": D, "RELEASE_TOKEN": "t"}
        return move.run(env, lambda token: github.Replay(answers), **dict({"index": INDEX}, **given))

    def test_a_cut_publishes_its_notes_since_the_release_before_with_the_index_under_them(self):
        done, code = self.cut(cut_reads())
        self.assertEqual((done["published"], code), (PUBLISHED, None))
        body = notes_reads()[1]["request"]["body"]["body"]
        self.assertTrue(body.startswith("## %s\n\n2 changes since factory/v0.2.0." % VERSION))
        self.assertTrue(body.endswith("\n\n## Decision records\n" + INDEX))
        # The index the step prints by itself is the checkout's own, under the body's heading and not its own.
        self.assertEqual(move._index(), records_index().split("\n", 1)[1])
        # A mention in it notifies no one, as none in the notes does.
        refs, sent = dict(REFS, **{VERSION: D, NEXT: D}), notes_reads(index="\nBy @someone.\n")
        sent[1]["request"]["body"]["body"] = sent[1]["request"]["body"]["body"].replace("@", "@\u2060")
        self.assertEqual(move.published(github.Replay(sent), REPO, VERSION, D, refs, "\nBy @someone.\n"),
                         {"published": PUBLISHED})

    def test_the_checkouts_index_is_left_out_of_a_cut_of_another_commit(self):  # issue 2657
        # The schedule's job runs main's head, whose index may hold records the commit cut does not.
        alone = notes.notes(SUBJECTS, VERSION, "factory/v0.2.0")
        printed = alone + "\n## Decision records\n" + INDEX
        for sha, body, said in ((D, printed, {}), (C, alone, {"index_left_out": "index_of_another_commit"}),
                                (None, alone, {"index_left_out": "index_of_another_commit"})):
            env = {"RELEASE_COMMAND": "cut", "RELEASE_VERSION": VERSION, "RELEASE_CUT_COMMIT": D, "RELEASE_TOKEN": "t"}
            env.update({"GITHUB_SHA": sha} if sha else {})
            answers = cut_reads(notes=False) + [notes_reads()[0], release_made(VERSION, body)]
            with self.subTest(sha=sha), mock.patch.object(move, "_index", return_value=INDEX):
                done, code = move.run(env, lambda token: github.Replay(answers))
                self.assertEqual((done["published"], {k: v for k, v in done.items() if k == "index_left_out"}, code),
                                 (PUBLISHED, said, None))

    def test_a_failure_never_changes_the_cut(self):
        cutting = cut_reads(notes=False)
        made = {"writes": [["create", VERSION, D], ["move", NEXT, D]], "deployments": [77]}
        failing = {
            "subjects_unread": cutting + [compare_page(B, D, code=500)],
            "notes_refused": cutting + [compare_page(B, D, subjects=[""])],
            "publish_unanswered": cutting + notes_reads()[:1] + [dict(notes_reads()[1], response={
                "status": 422, "headers": {}, "body": {"message": "Validation Failed"}})],
        }
        for said, answers in failing.items():
            with self.subTest(said=said):
                self.assertEqual(self.cut(answers), (dict(made, unpublished=said), None))
        # Whatever raises on the way, the cut stands and no traceback is printed.
        with mock.patch.object(releases, "publish", side_effect=RecursionError("what GitHub answered")):
            self.assertEqual(self.cut(cutting + notes_reads()[:1]), (dict(made, unpublished="notes_failed"), None))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = move.main([], environ={"RELEASE_COMMAND": "cut", "RELEASE_VERSION": VERSION, "RELEASE_CUT_COMMIT": D,
                                          "RELEASE_TOKEN": "t"}, connect=lambda token: github.Replay(cutting), index=INDEX)
        self.assertEqual((code, json.loads(out.getvalue())), (0, dict(made, unpublished="subjects_unread")))
        # A module the notes need that cannot load is a notes failure too, never the step's.
        with mock.patch.dict(sys.modules, {"adapters.releases": None}), mock.patch.dict(vars(sys.modules["adapters"])):
            del vars(sys.modules["adapters"])["releases"]
            self.assertEqual(self.cut(cutting), (dict(made, unpublished="notes_failed"), None))

    def test_a_cut_whose_deployment_went_unrecorded_still_publishes_its_notes(self):
        undeployed = cut_reads(newest=False)      # no Deployment recorded, so none of next's is read
        deploying = len(cut_reads(notes=False, newest=False)) - 2
        undeployed[deploying] = dict(undeployed[deploying], response=dict(undeployed[deploying]["response"], status=500))
        del undeployed[deploying + 1]
        replay = github.Replay(undeployed)
        done, code = move.run({"RELEASE_COMMAND": "cut", "RELEASE_VERSION": VERSION, "RELEASE_CUT_COMMIT": D,
                               "RELEASE_TOKEN": "t"}, lambda token: replay, index=INDEX)
        self.assertEqual((done, code, replay._left), ({"writes": [["create", VERSION, D], ["move", NEXT, D]],
                                                        "deployments": [], "published": PUBLISHED},
                                                       "deployment_unrecorded", []))
        # The step's last line, which the cut skill reads, keeps both, and the step still fails.
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = move.main([], environ={"RELEASE_COMMAND": "cut", "RELEASE_VERSION": VERSION, "RELEASE_CUT_COMMIT": D,
                                          "RELEASE_TOKEN": "t"}, connect=lambda token: github.Replay(undeployed), index=INDEX)
        self.assertEqual((code, json.loads(out.getvalue())["published"], json.loads(out.getvalue())["refused"]),
                         (1, PUBLISHED, "deployment_unrecorded"))
        # The writes planned after that Deployment are still never made: the notes are read next, not the tags.
        twice = [("create", VERSION, D), ("move", NEXT, D), ("move", NEXT, D)]
        replay = github.Replay(undeployed)
        with mock.patch.object(cut, "plan", return_value=(twice, None)):
            done, code = move.run({"RELEASE_COMMAND": "cut", "RELEASE_VERSION": VERSION, "RELEASE_CUT_COMMIT": D,
                                   "RELEASE_TOKEN": "t"}, lambda token: replay, index=INDEX)
        self.assertEqual((done["writes"], code, replay._left),
                         ([["create", VERSION, D], ["move", NEXT, D]], "deployment_unrecorded", []))

    def test_notes_alone_past_the_cap_are_never_sent(self):
        refs = dict(REFS, **{VERSION: D, NEXT: D})
        for size, said in ((move.BODY_MOST + 1, {"unpublished": "notes_too_large"}),
                           (move.BODY_MOST, {"published": PUBLISHED, "index_left_out": "index_too_large"})):
            with self.subTest(size=size), mock.patch.object(notes, "notes", return_value="x" * size):
                replay = github.Replay([compare_page(B, D), release_made(VERSION, "x" * size)])
                self.assertEqual(move.published(replay, REPO, VERSION, D, refs, INDEX), said)
                self.assertEqual(len(replay._left), 1 if said.get("unpublished") else 0)

    def test_the_first_release_publishes_nothing_and_asks_nothing(self):
        self.assertEqual(move.published(github.Replay([]), REPO, "factory/v0.1.0", A, {"factory/v0.1.0": A, NEXT: A}),
                         {"unpublished": "no_previous"})

    def test_an_index_that_would_pass_the_cap_or_cannot_be_printed_is_left_out(self):
        alone = notes.notes(SUBJECTS, VERSION, "factory/v0.2.0")
        refs = dict(REFS, **{VERSION: D, NEXT: D})
        for said, index, kept in (("index_too_large", "x" * move.BODY_MOST, alone),
                                  (None, "x" * (move.BODY_MOST - len(alone) - len("\n## Decision records\n")),
                                   None)):
            whole = kept or alone + "\n## Decision records\n" + index
            answers = [compare_page(B, D), release_made(VERSION, whole)]
            with self.subTest(said=said):
                shown = move.published(github.Replay(answers), REPO, VERSION, D, refs, index)
                self.assertEqual(shown, dict({"published": PUBLISHED}, **({"index_left_out": said} if said else {})))
        with mock.patch.object(move, "_index", side_effect=OSError("a record cannot be read")):
            answers = [compare_page(B, D), release_made(VERSION, alone)]
            self.assertEqual(move.published(github.Replay(answers), REPO, VERSION, D, refs),
                             {"published": PUBLISHED, "index_left_out": "index_unreadable"})

    def test_the_subjects_are_read_whole_from_every_page_or_not_at_all(self):
        first, second = ["area: change %d (#1) (#%d)" % (n, n) for n in range(1, 101)], ["area: last (#1) (#101)"]
        paged = [compare_page(A, B, first, total=101), compare_page(A, B, second, page=2, total=101)]
        self.assertEqual(releases.subjects(github.Replay(paged), REPO, A, B), first + second)
        # A message is read to its first line, as git reads it, though it ends its lines as Windows does.
        crlf = compare_page(A, B, total=1, commits=[{"sha": D, "commit": {"message": "area: x (#1)\r\n\r\nIts body."}}])
        self.assertEqual(releases.subjects(github.Replay([crlf]), REPO, A, B), ["area: x (#1)"])
        again = paged[0]["response"]["body"]["commits"]
        bad = {
            "a commit given twice": [compare_page(A, B, first, total=200), compare_page(A, B, page=2, total=200, commits=again)],
            "a commit with no sha": [compare_page(A, B, total=1, commits=[{"commit": {"message": "a"}}])],
            "a count that is true": [compare_page(A, B, ["area: x (#1)"], total=True)],
            "a page lost": paged[:1],
            "a count that changed": [compare_page(A, B, first, total=150), compare_page(A, B, second, page=2, total=101)],
            "an empty page short of the count": [paged[0], compare_page(A, B, [], page=2, total=101)],
            "a history behind": [compare_page(A, B, behind_by=1)],
            "a history diverged": [compare_page(A, B, status="diverged")],
            "no count": [compare_page(A, B, total="2")],
            "no commits": [compare_page(A, B, commits=None)],
            "a message not text": [compare_page(A, B, total=1, commits=[{"sha": A, "commit": {"message": None}},
                                                                        {"sha": B, "commit": {"message": "a"}}])],
            "a commit not an object": [compare_page(A, B, total=1, commits=[{"sha": A, "commit": "x"},
                                                                            {"sha": B, "commit": {"message": "a"}}])],
            "no history": [compare_page(A, B, [])],
            "a refusal": [compare_page(A, B, code=404)],
        }
        for said, answers in bad.items():
            with self.subTest(said=said):
                self.assertIsNone(releases.subjects(github.Replay(answers), REPO, A, B))
        # More than five pages are never read whole, though the sixth would end it.
        many = [compare_page(A, B, first, page=n, total=501) for n in range(1, 6)]
        many.append(compare_page(A, B, second, page=6, total=501))
        replay = github.Replay(many)
        self.assertIsNone(releases.subjects(replay, REPO, A, B))
        # It is refused at the first page, which says the count, and no other page is asked.
        self.assertEqual(len(replay._left), 5)
        pages = [["area: page %d change %d (#%d)" % (n, k, k) for k in range(100)] for n in range(1, 6)]
        whole = [compare_page(A, B, pages[n - 1], page=n, total=500) for n in range(1, 6)]
        self.assertEqual(releases.subjects(github.Replay(whole), REPO, A, B), sum(pages, []))

    def test_a_release_counts_as_published_only_as_made_on_its_tag(self):
        self.assertEqual(releases.publish(github.Replay([release_made(VERSION, "b")]), REPO, VERSION, D, "b"), PUBLISHED)
        for said, answer in (("another tag", release_made(VERSION, "b", tag_name="factory/v0.3.1")),
                             ("a draft", release_made(VERSION, "b", draft=True)),
                             ("a pre-release", release_made(VERSION, "b", prerelease=True)),
                             ("an id that is true", release_made(VERSION, "b", id=True)),
                             ("no id", release_made(VERSION, "b", id=0)),
                             ("refused", release_made(VERSION, "b", status=422))):
            with self.subTest(said=said):
                self.assertIsNone(releases.publish(github.Replay([answer]), REPO, VERSION, D, "b"))
        self.assertIsNone(releases.publish(github.Replay([]), REPO, VERSION, D, "b"))


def records_index():
    from tools import records as index
    return index.render(ROOT)


if __name__ == "__main__":
    unittest.main()
