"""The release step's own exchanges, kept for its run's artifact (issue 531): what `release/exchanges.py` keeps of each,
and what it leaves out, since anyone signed in may download an artifact of a public repo."""
from __future__ import annotations

import base64
import contextlib
import hashlib
import io
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

from adapters import github
from release import exchanges, move
from tests.test_release_step import A, B, D, INDEX, NEXT, SET, SINCE, STORE, VERSION, cut_reads
from tests.test_tools import SHAPED
from tools.jsonschema_lite import validate

ROOT = pathlib.Path(__file__).resolve().parent.parent
REPO = "combsmith/software-factory"


class Answering:
    """A transport that answers each request with the next of `answers`, as `Live` would hand it back."""

    def __init__(self, *answers):
        self.answers, self.asked = list(answers), []

    def send(self, req):
        self.asked.append(req)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


def written(recording) -> str:
    return json.dumps(recording.kept(), sort_keys=True)


class Kept(unittest.TestCase):
    def test_the_leak_surface_is_left_out(self):
        # Each of the five things box 1 of #531 names, sent as GitHub could, and none of it kept.
        token = SHAPED["ghs"]
        signed = SHAPED["signed url"]
        recording = exchanges.Recording(Answering(
            # A body's field no list names, beside one that is kept; and a header no fixture keeps, beside one it does.
            {"status": 200, "headers": {"etag": "W/\"1\"", "set-cookie": "user_session=E2F1A08A3", "location": signed},
             "body": [{"ref": "refs/tags/" + NEXT, "object": {"sha": D, "type": "commit"}, "url": signed,
                       "node_id": "MDM6UmVm", "unknown": token}]},
            # An artifact's download, followed to the storage: its address and its bytes are never kept.
            {"status": 200, "headers": {"content-type": "application/zip", "location": STORE},
             "body": "PK\x03\x04 the eval report, which may hold a held-out case"},
            # A file at a commit: its text, base64 in a JSON body, is never kept.
            {"status": 200, "headers": {"content-type": "application/json"},
             "body": {"name": "manifest.json", "content": "c3ludGhldGljLWVhcmx5LXJldHVybg==", "sha": "f" * 40,
                      "download_url": signed}},
            # An error: its message and documentation are kept, redacted; anything else it carries is not.
            {"status": 404, "headers": {}, "body": {"message": "Not Found " + token, "documentation_url": "https://docs",
                                                    "errors": [{"value": "the text of a file at a commit"}]}},
            # A download the storage answers as JSON is still kept by its measure alone, whatever its fields.
            {"status": 200, "headers": {"content-type": "application/json"}, "body": {"message": "held-out JSON"}},
            # A body that is not JSON, at a path no rule names: its text is never kept.
            {"status": 502, "headers": {"content-type": "text/html"}, "body": "<html>a gateway's page, quoting a log</html>"},
        ))
        recording.send(github.request("GET", "/repos/%s/git/matching-refs/tags/factory" % REPO))
        recording.send(github.download("/repos/%s/actions/artifacts/9/zip" % REPO))
        recording.send(github.request("GET", "/repos/%s/contents/evals/manifest.json?ref=%s" % (REPO, D)))
        recording.send(github.request("GET", "/repos/%s/compare/%s...%s" % (REPO, D, "e" * 40)))
        recording.send(github.download("/repos/%s/actions/artifacts/10/zip" % REPO))
        recording.send(github.request("GET", "/repos/%s/git/ref/heads/main" % REPO))
        text = written(recording)
        for left in (token, signed, STORE, "E2F1A08A3", "MDM6UmVm", "held-out", "c3ludGhldGlj", "text of a file",
                     "location", "gateway's page"):
            self.assertNotIn(left, text, left)
        kept = recording.kept()["exchanges"]
        self.assertEqual(kept[0]["response"]["body"], [{"ref": "refs/tags/" + NEXT,
                                                        "object": {"sha": D, "type": "commit"}}])
        self.assertEqual(kept[0]["response"]["headers"], {"etag": "W/\"1\""})
        self.assertEqual(set(kept[1]["response"]), {"status", "headers", "measured"})
        self.assertEqual(set(kept[1]["response"]["measured"]), {"size", "sha256"})
        self.assertEqual(set(kept[2]["response"]["measured"]), {"size", "sha256"})
        self.assertEqual(kept[3]["response"]["body"], {"documentation_url": "https://docs"})
        self.assertEqual(set(kept[4]["response"]["measured"]), {"size", "sha256"})
        self.assertEqual(set(kept[5]["response"]["measured"]), {"size", "sha256"})
        self.assertIn("exchanges[3].response.body.message", recording.kept()["removed"])
        self.assertEqual(kept[0]["request"]["as"], {"kind": "app", "name": "release"})
        self.assertNotIn("authorization", json.dumps([e["request"]["headers"] for e in kept]).lower())

    def test_what_is_sent_is_held_to_the_lists_too_and_each_field_left_out_is_named(self):
        # A request's own body and headers are held as an answer's are, and every field left out, of either, is named
        # in `dropped` by its place: the Claude review of #531.
        recording = exchanges.Recording(Answering(
            {"status": 201, "headers": {}, "body": {"ref": "refs/tags/x", "node_id": "MDM6", "url": "https://u"}},
            {"status": 204, "headers": {}, "body": None}))
        recording.send({"method": "POST", "path": "/repos/%s/git/refs" % REPO, "accept": "application/json",
                        "headers": {"If-None-Match": "W/\"1\"", "X-Secret": "the secret"},
                        "body": {"ref": "refs/tags/x", "sha": D, "payload": "what no list names"}})
        recording.send(github.download("/repos/%s/actions/artifacts/9/zip" % REPO))
        kept = recording.kept()
        sent = kept["exchanges"][0]["request"]
        self.assertEqual(sent["body"], {"ref": "refs/tags/x", "sha": D})
        self.assertEqual(sent["headers"], {"if-none-match": "W/\"1\"", "accept": "application/json"})
        self.assertEqual(sorted(kept["dropped"]), ["exchanges[0].request.body.payload",
                                                   "exchanges[0].response.body.node_id",
                                                   "exchanges[0].response.body.url"])
        # An opaque read with no body has nothing to measure, and is still a release-exchanges/1.
        self.assertEqual(kept["exchanges"][1]["response"], {"status": 204, "headers": {}})
        schema = json.loads((ROOT / "schemas" / "release-exchanges.schema.json").read_text())
        self.assertEqual(validate(kept, schema), [])

    def test_a_value_is_kept_only_under_a_field_a_list_names(self):
        # Muse's read of #531: a text in a list no field names, or a body that is a bare value, is no field, and so is
        # left out; and a field's name that is not a plain identifier is never written where it was left out.
        recording = exchanges.Recording(Answering(
            {"status": 200, "headers": {" Content-Type ": "application/json"},
             "body": ["a held-out sentence", {"ref": "refs/tags/x"}, [["deeper"]], 7, None]},
            {"status": 200, "headers": {}, "body": {"held-out case synthetic-early-return": "v", "ref": "r"}}))
        recording.send({"method": "POST", "path": "/repos/%s/x" % REPO, "headers": {}, "body": "a bare body"})
        recording.send(github.request("GET", "/repos/%s/git/ref/heads/main" % REPO))
        kept = recording.kept()
        first = kept["exchanges"][0]
        self.assertEqual(first["response"]["body"], [{"ref": "refs/tags/x"}, [[]], None])
        self.assertIsNone(first["request"]["body"])
        self.assertEqual(first["request"]["headers"], {})          # no Accept was given, so none is written
        self.assertEqual(first["response"]["headers"], {"content-type": "application/json"})
        self.assertEqual(kept["exchanges"][1]["response"]["body"], {"ref": "r"})
        text = json.dumps(kept)
        for left in ("held-out", "a bare body", "deeper"):
            self.assertNotIn(left, text, left)
        self.assertIn("exchanges[1].response.body.?", kept["dropped"])
        self.assertIn("exchanges[0].response.body[3]", kept["dropped"])

    def test_an_exchange_not_kept_leaves_no_place_named(self):
        # Argon's read of #531: what is left out is named only once its exchange is kept.
        recording = exchanges.Recording(Answering(
            {"status": 200, "headers": {}, "body": {"encoding": "base64", "content": "!!! not base64 !!!"}}))
        recording.send({"method": "POST", "path": "/repos/%s/contents/f" % REPO, "headers": {},
                        "body": {"unlisted": 1}})
        self.assertEqual((recording.kept()["exchanges"], recording.kept()["dropped"], recording.kept()["unkept"]),
                         ([], [], 1))

    def test_a_file_at_a_commit_is_measured_as_the_file_itself(self):
        text = b'{"schema": "eval-set/1"}\n'
        recording = exchanges.Recording(Answering(
            {"status": 200, "headers": {}, "body": {"name": "manifest.json", "encoding": "base64",
                                                   "content": base64.b64encode(text).decode()}}))
        recording.send(github.request("GET", "/repos/%s/contents/evals/manifest.json?ref=%s" % (REPO, D)))
        self.assertEqual(recording.kept()["exchanges"][0]["response"]["measured"],
                         {"size": len(text), "sha256": hashlib.sha256(text).hexdigest()})

    def test_every_counter_example_of_the_trials_redaction_is_left_out_here(self):
        # The Factory Builder's ruling on #531: one set of patterns, held to every case the trials' own tests use.
        for name, value in SHAPED.items():
            recording = exchanges.Recording(Answering(
                {"status": 200, "headers": {"etag": value}, "body": {"message": value, "ref": [value], "name": "x"}}))
            recording.send(github.request("POST", "/repos/%s/git/refs" % REPO, body={"ref": value, "sha": D}))
            self.assertNotIn(value, written(recording), name)

    def test_importing_the_redaction_starts_nothing_and_reads_nothing_but_modules(self):
        # The ruling's first condition: what release/ imports of tools/ is pure at import. A module is read as a path
        # ending .py or .pyc opened to read; any other open, a write or a path in bytes among them, is the module's.
        # Two kinds of open are the interpreter's, not the module's (issue 1241). -B, on an empty bytecode cache each
        # time: importing writes no bytecode, whose temporary files are named X.pyc.N. random first: it seeds itself
        # when imported, and the desk's Mac (Command Line Tools Python 3.9) reads /dev/urandom to do so, where Linux
        # asks getrandom(), unaudited.
        # Nor does it fork, make a socket, look up a host, or make, move, remove or change a file (issue 1456). The
        # hook raises on each, and on an open that is not a module's, so that nothing it refuses is done, by a
        # BaseException no `except Exception` at import can swallow; it prints the events' names alone, never their
        # arguments. shutil.move is not named: it moves by os.rename, or by a copy that opens a file to write.
        # Limits: os.mkfifo and os.mknod are not audited, so a node they make is not seen.
        refused = ("subprocess.Popen", "os.system", "os.exec", "os.spawn", "os.posix_spawn", "os.fork", "os.forkpty",
                   "socket.connect", "socket.__new__", "socket.getaddrinfo", "socket.gethostbyname",
                   "socket.gethostbyaddr", "socket.getnameinfo", "os.mkdir", "os.rename", "os.remove", "os.rmdir",
                   "os.link", "os.symlink", "os.truncate", "os.chmod", "os.chown", "os.utime", "os.chflags",
                   "os.setxattr", "os.removexattr", "shutil.rmtree", "shutil.copyfile", "shutil.copytree")
        probe = ("import random, sys\nseen = []\n"
                 "class Refused(BaseException):\n    pass\n"
                 "def heard(event, args):\n"
                 "    if event in %r or (event == 'open' and not (isinstance(args[0], str)"
                 " and args[0].endswith(('.py', '.pyc')) and args[1] in ('r', 'rb'))):\n"
                 "        seen.append(event)\n        raise Refused(event)\n"
                 "sys.addaudithook(heard)\n"
                 "try:\n    import release.exchanges\nexcept Refused:\n    pass\n"
                 "print(seen)\n" % (refused,))
        with tempfile.TemporaryDirectory() as cache:
            done = subprocess.run([sys.executable, "-B", "-c", probe], cwd=str(ROOT), capture_output=True, text=True,
                                  timeout=60, env=dict(os.environ, PYTHONPYCACHEPREFIX=cache))
        self.assertEqual((done.returncode, done.stdout.strip()), (0, "[]"), done.stderr)

    def test_a_fault_in_keeping_never_changes_what_the_step_is_answered(self):
        answer = {"status": 200, "headers": None, "body": {"ref": object()}}
        recording = exchanges.Recording(Answering(answer, ValueError("refused")))
        self.assertIs(recording.send(github.request("GET", "/repos/%s" % REPO)), answer)
        with self.assertRaises(ValueError):
            recording.send(github.request("GET", "/repos/%s" % REPO))
        self.assertEqual(recording.kept()["exchanges"][-1]["response"], {"raised": "ValueError"})
        broken = exchanges.Recording(Answering("not an answer"))
        self.assertEqual(broken.send(github.request("GET", "/repos/%s" % REPO)), "not an answer")
        self.assertEqual((broken.kept()["exchanges"], broken.kept()["unkept"]), ([], 1))
        # A number that is not finite drops its exchange, counted, and the file of the rest is still written (issue 922).
        nan = exchanges.Recording(Answering({"status": 200, "headers": None, "body": {"id": float("nan")}}))
        nan.send(github.request("GET", "/repos/%s" % REPO))
        self.assertEqual((nan.kept()["exchanges"], nan.kept()["unkept"]), ([], 1))
        folder = pathlib.Path(tempfile.mkdtemp())
        self.assertTrue(nan.write(str(folder)))
        self.assertEqual(json.loads((folder / exchanges.NAME).read_text())["unkept"], 1)
        # And a request the transport raised on is held the same way (cubic's read).
        raised = exchanges.Recording(Answering(ValueError("refused")))
        with self.assertRaises(ValueError):
            raised.send(github.request("POST", "/repos/%s/git/refs" % REPO, body={"sha": float("nan")}))
        self.assertEqual((raised.kept()["exchanges"], raised.kept()["unkept"]), ([], 1))
        # And what is kept is written with no number that is not finite, or not at all.
        kept = exchanges.Recording(Answering())
        kept.kept = lambda: {"cost": float("inf")}
        folder = pathlib.Path(tempfile.mkdtemp())
        self.assertFalse(kept.write(str(folder)))
        self.assertEqual(list(folder.iterdir()), [])

    def test_it_writes_only_the_one_file_in_the_folder_the_workflow_names(self):
        folder = pathlib.Path(tempfile.mkdtemp())
        recording = exchanges.Recording(Answering())
        for wrong in ("relative", str(folder / "gone")):
            self.assertFalse(recording.write(wrong), wrong)
        # A relative folder that stands is refused too: it is wherever the step happens to stand (Muse, #531).
        (folder / "here").mkdir()
        before = os.getcwd()
        try:
            os.chdir(str(folder))
            self.assertFalse(recording.write("here"))
        finally:
            os.chdir(before)
        self.assertEqual(list((folder / "here").iterdir()), [])
        self.assertTrue(recording.write(str(folder)))
        self.assertFalse(recording.write(str(folder)))      # never over a file that stands
        self.assertEqual(json.loads((folder / exchanges.NAME).read_text())["schema"], "release-exchanges/1")


class TheStep(unittest.TestCase):
    def run_main(self, environ, connect) -> tuple:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = move.main([], environ=environ, connect=connect, index=INDEX)
        return code, out.getvalue()

    def test_a_cut_keeps_each_exchange_and_prints_what_it_printed_before(self):
        folder = pathlib.Path(tempfile.mkdtemp())
        env = {"RELEASE_COMMAND": "cut", "RELEASE_VERSION": VERSION, "RELEASE_CUT_COMMIT": D, "RELEASE_TOKEN": "t"}
        plain = self.run_main(env, lambda token: github.Replay(cut_reads()))
        kept = self.run_main(dict(env, RELEASE_EXCHANGES=str(folder)),
                             lambda token: github.Replay(cut_reads()))
        self.assertEqual(kept, plain)
        self.assertEqual(plain[0], 0)
        data = json.loads((folder / exchanges.NAME).read_text())
        schema = json.loads((ROOT / "schemas" / "release-exchanges.schema.json").read_text())
        self.assertEqual(validate(data, schema), [])
        calls = [e["request"]["call"] for e in data["exchanges"]]
        # The download and its storage's answer, two exchanges of the replay, are one send of the step.
        self.assertEqual(len(calls), len(cut_reads()) - 1)
        self.assertIn("POST /repos/%s/deployments" % REPO, calls)
        # next's newest Deployments, read after the move for the cut's fixture, keep what it keeps and no creator.
        page = data["exchanges"][calls.index("GET /repos/%s/deployments?environment=factory-next&per_page=4" % REPO)]
        self.assertEqual(page["response"]["body"][0], {"id": 77, "sha": D, "environment": "factory-next",
                                                       "description": VERSION, "created_at": SINCE})
        self.assertEqual([(d["id"], d["sha"], d["description"]) for d in page["response"]["body"]],
                         [(77, D, VERSION), (76, B, "factory/v0.2.0"), (66, A, "factory/v0.1.0"),
                          (56, A, "factory/v0.1.0")])
        # The statuses of its own and of the one moved off, in that order, each kept with its state and no creator.
        read = [(e["request"]["call"], e["response"]["body"]) for e in data["exchanges"]
                if e["request"]["call"].endswith("/statuses") and e["request"]["call"].startswith("GET ")]
        self.assertEqual(read, [("GET /repos/%s/deployments/77/statuses" % REPO, [{"state": "success"}]),
                                ("GET /repos/%s/deployments/76/statuses" % REPO, [{"state": "inactive"}])])
        text = json.dumps(data)
        for left in (STORE, SET["cases"][0]["id"]):
            self.assertNotIn(left, text)
        self.assertNotIn("release-exchanges", plain[1])

    def test_a_step_that_stops_or_fails_still_keeps_what_it_sent(self):
        folder = pathlib.Path(tempfile.mkdtemp())
        env = {"RELEASE_COMMAND": "rollback", "RELEASE_TOKEN": "t", "RELEASE_TO": "factory/v0.1.0",
               "RELEASE_EXCHANGES": str(folder)}
        code, printed = self.run_main(env, lambda token: Answering(RecursionError("what GitHub answered")))
        self.assertEqual((code, json.loads(printed)), (1, {"writes": [], "deployments": [], "refused": "step_failed"}))
        data = json.loads((folder / exchanges.NAME).read_text())
        self.assertEqual([e["response"] for e in data["exchanges"]], [{"raised": "RecursionError"}])
        self.assertNotIn("what GitHub answered", (folder / exchanges.NAME).read_text())

    def test_a_step_that_stops_before_it_connects_still_writes_its_file(self):  # Argon's read of #531
        folder = pathlib.Path(tempfile.mkdtemp())
        code, _ = self.run_main({"RELEASE_COMMAND": "promote", "RELEASE_EXCHANGES": str(folder)},
                                lambda token: Answering())
        self.assertEqual(code, 1)
        self.assertEqual(json.loads((folder / exchanges.NAME).read_text())["exchanges"], [])

    def test_with_no_file_named_nothing_is_kept(self):
        folder = pathlib.Path(tempfile.mkdtemp())
        env = {"RELEASE_COMMAND": "cut", "RELEASE_VERSION": VERSION, "RELEASE_CUT_COMMIT": D, "RELEASE_TOKEN": "t"}
        seen = []
        self.run_main(env, lambda token: seen.append(1) or github.Replay(cut_reads()))
        self.assertEqual(list(folder.iterdir()), [])
        self.assertEqual(seen, [1])


if __name__ == "__main__":
    unittest.main()
