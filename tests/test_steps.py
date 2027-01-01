"""The steps a Run's jobs run (issue 196, PR 2b-1): the reader's step that reads what the Task is built from, `run`'s
form that takes its folder, `verify`, `apply`'s step and the outcome it always leaves, the approving act's step, and the
Controller's token minted from its key in the effects step. Each step is driven with its ports stood in for, as the
workflow will call it; nothing here reaches the network, and each test reads and writes in a scratch folder alone."""
from __future__ import annotations

import base64
import contextlib
import copy
import datetime
import hashlib
import io
import json
import os
import pathlib
import subprocess
import tempfile
import unittest
import unittest.mock

from adapters import effects, github, identity, issues, passes, records
from controller import writes as writes_
from harness import apply_step, approve_step, outcome, read, reread, run, shared, steps, verify
from tests import support
from tests.support import pending
from tests import test_approve as ta
from tests import test_controller as tc
from tests.test_adapters import Recording, a_pass, a_record, pass_stored, pass_zip, passes_listed
from tools.jsonschema_lite import validate

ROOT = pathlib.Path(__file__).resolve().parent.parent
HOME = "combsmith/software-factory"
DIFF = b"diff --git a/x b/x\n--- a/x\n+++ b/x\n@@ -1 +1 @@\n-a\n+b\n"
CONTENT = "sha256:" + hashlib.sha256(DIFF).hexdigest()
HEAD = "9f1c2d3e4b5a69788796a5b4c3d2e1f0a9b8c7d6"
RELEASE = "factory/v0.3.1"
CHECKED_OUT = "c" * 40
# The job's own commit carries the pass record's Release, and `next` points at it.
TAGS = {RELEASE: CHECKED_OUT, "factory/v0.3.0": "e" * 40, "factory/v0-next": CHECKED_OUT}


def admitted():
    """A pass record that admitted one Run on pull request 42's content, its run-name and its Run id."""
    out = tc.passed(tc.reads(pulls=[tc.pr(content_id=CONTENT)]))
    return out["record"], out["dispatch"][0]["name"], out["dispatch"][0]["run"]


RECORD, NAME, RUN = admitted()
ITEM = "%s#42" % HOME
PASS = RECORD["pass"]


def ran(step, *given):
    """The step's exit and what it printed, its Release the one its environment names as `RELEASE`."""
    printed = io.StringIO()
    environ = given[1] if len(given) > 1 and isinstance(given[1], dict) else {}
    with contextlib.redirect_stdout(printed), support.releasing(environ):
        code = steps.run(step, *given)
    return code, printed.getvalue()


ISSUE_TEXT = {"id": "issue:7", "by": {"kind": "human", "name": "don-petry", "can_write": True}, "body": "What it asks."}
LENS = {"kind": "lens", "name": "pr-review", "can_write": False}
# The contract writer's opening on issue 7, admitted at the default branch's head where no branch stands (issue 838).
ASKED = issues.content_id("An opening", "What it asks.")
BASE_HEAD = "b45e0f1d2c3a49586777a6b5c4d3e2f1a0b9c8d7"
OPENED = dict(json.loads((ROOT / "examples" / "issue-facts.json").read_text()), content_id=ASKED,
              item={"repo": HOME, "type": "issue", "number": 7})


def an_opening(role="qa-lead", intent="open-pull-request", **admit) -> tuple:
    """A pass record that admitted the opening Run on issue 7, beside RECORD's, and its run-name."""
    record = copy.deepcopy(RECORD)
    decision = dict(json.loads((ROOT / "examples" / "issue-decision.the-first-opening-run.json").read_text()),
                    item=dict(OPENED["item"]))
    decision["admit"] = dict(decision["admit"], role=role, intent=intent, content_id=ASKED, **admit)
    if decision["admit"]["branch_head"] is not None:
        del decision["admit"]["base_head"]      # an opening at a branch that stands is given no base head
    record["issues"].append({"facts": copy.deepcopy(OPENED), "decision": decision, "run": "r_000007A"})
    assert not shared.errors(record, "pass"), shared.errors(record, "pass")
    return record, "sf %s#7 %s %s %s r_000007A" % (HOME, intent, role, ASKED)


class Shared(unittest.TestCase):
    def test_a_steps_files_are_new_and_its_own(self):
        with tempfile.TemporaryDirectory() as d:
            folder = steps.new_folder(d, "out")
            steps.write(folder, "a.json", {"a": 1})
            steps.write(folder, "b", b"bytes")
            self.assertEqual(os.stat(os.path.join(folder, "a.json")).st_mode & 0o777, 0o600)
            self.assertEqual(os.stat(folder).st_mode & 0o777, 0o700)
            with self.assertRaises(FileExistsError):
                steps.write(folder, "a.json", {})
            for taken in ("out", "/tmp"):
                with self.assertRaises(steps.Stop, msg=taken):
                    steps.new_folder(d, taken)
            # A path that climbs out is refused before anything is made, wherever it would land.
            for out in ("../elsewhere", "inner/../../elsewhere", "/etc/passwd"):
                with self.assertRaisesRegex(steps.Stop, "^path_outside$", msg=out):
                    steps.inside(d, out)
            os.symlink(os.path.join(d, "nowhere"), os.path.join(d, "link"))
            with self.assertRaises(steps.Stop):
                steps.new_folder(d, "link")
        self.assertEqual(ran(lambda: "fine"), (0, "fine\n"))
        self.assertEqual(ran(lambda: (_ for _ in ()).throw(steps.Stop("a_code"))), (1, "a_code\n"))
        self.assertEqual(ran(lambda: (_ for _ in ()).throw(ValueError("GitHub said something"))), (1, "step_failed\n"))

    def test_a_steps_folder_swapped_for_a_link_moves_nothing_it_writes(self):
        """Issue 1409: the folder is held by its descriptor from the check on, so a swap after it moves no write."""
        with tempfile.TemporaryDirectory() as d:
            folder = steps.new_folder(d, "out")
            steps.write(folder, "first.json", {"a": 1})
            sibling = os.path.join(d, "sibling")
            os.mkdir(sibling)
            os.rename(folder, os.path.join(d, "moved"))
            os.symlink(sibling, folder)
            steps.write(folder, "second.json", {"b": 2})
            self.assertEqual(os.listdir(sibling), [])
            self.assertEqual(sorted(os.listdir(os.path.join(d, "moved"))), ["first.json", "second.json"])
            # A name with a folder in it, or none, is refused before anything is made.
            for name in ("../sibling/x", "inner/x", "", os.curdir, os.pardir, os.path.join(sibling, "absolute.json")):
                with self.assertRaisesRegex(steps.Stop, "^path_outside$", msg=name):
                    steps.write(folder, name, {})
            self.assertEqual(os.listdir(sibling), [])
            # A folder that is a link, or no folder, is never held.
            for there in (folder, os.path.join(d, "moved", "first.json")):
                with self.assertRaisesRegex(steps.Stop, "^out_exists$", msg=there):
                    steps.held(there)
            # A folder no longer held closes its descriptor, so a run of many steps in one process leaks none.
            fd = folder.fd
            del folder
            with self.assertRaises(OSError):
                os.fstat(fd)

    def test_a_steps_folder_is_made_through_the_folders_above_it_as_checked(self):
        """Issue 1409: a folder above OUT swapped for a link after the check, or OUT swapped for a folder that holds
        something before it is held, is refused, and nothing is made where the link points."""
        with tempfile.TemporaryDirectory() as d:
            sibling, stage = os.path.join(d, "sibling"), os.path.join(d, "stage")
            os.mkdir(sibling)
            os.mkdir(stage)
            checked = steps.inside

            def swapped(base, path):
                real = checked(base, path)
                os.rename(stage, os.path.join(d, "stage-moved"))
                os.symlink(sibling, stage)
                return real
            with unittest.mock.patch.object(steps, "inside", swapped), \
                    self.assertRaisesRegex(steps.Stop, "^out_exists$"):
                steps.new_folder(d, "stage/out")
            self.assertEqual(os.listdir(sibling), [])
            made = os.mkdir

            def planted(name, mode=0o777, *, dir_fd=None):
                made(name, mode, dir_fd=dir_fd)
                os.rename(os.path.join(d, "out"), os.path.join(d, "out-moved"))
                made(os.path.join(d, "out"))
                open(os.path.join(d, "out", "marker"), "w").close()
            with unittest.mock.patch.object(steps.os, "mkdir", planted), \
                    self.assertRaisesRegex(steps.Stop, "^out_exists$"):
                steps.new_folder(d, "out")
            self.assertEqual(os.listdir(os.path.join(d, "out")), ["marker"])
            # A folder made below folders that stand is made, and held.
            os.mkdir(os.path.join(d, "a"))
            deep = steps.new_folder(d, "a/out")
            steps.write(deep, "x.json", {})
            self.assertEqual(os.listdir(os.path.join(d, "a", "out")), ["x.json"])

    def test_a_standing_folder_is_held_through_the_folders_above_it_as_checked(self):
        """Issue 1730: a folder above it that is a link, or none, is refused, and one swapped once held moves nothing."""
        with tempfile.TemporaryDirectory() as d:
            d = os.path.realpath(d)
            at = os.path.join(d, "stage", "job", "out")
            for top in ("stage", "sibling"):
                os.makedirs(os.path.join(d, top, "job", "out"))
            held = steps.standing(d, at)
            steps.write(held, "x.json", {})
            self.assertEqual((str(held), os.listdir(at)), (at, ["x.json"]))
            del held
            open_before = len(os.listdir("/dev/fd"))
            steps.standing(d, at)       # held and let go
            down = steps._down

            def swapped(root, above):
                found = down(root, above)
                os.rename(os.path.join(d, "stage"), os.path.join(d, "moved"))
                os.symlink(os.path.join(d, "sibling"), os.path.join(d, "stage"))
                return found
            with unittest.mock.patch.object(steps, "_down", swapped):
                steps.write(steps.standing(d, at), "y.json", {})
            self.assertEqual(sorted(os.listdir(os.path.join(d, "moved", "job", "out"))), ["x.json", "y.json"])
            for there in (at, os.path.join(d, "stage"), os.path.join(d, "nothing", "out"),
                          os.path.join(d, "moved", "job", "out", "x.json")):
                with self.assertRaisesRegex(steps.Stop, "^out_exists$", msg=there):
                    steps.standing(d, there)
            os.makedirs(os.path.join(d, "two", "job", "out"))       # a folder deeper above swapped for a link
            os.rename(os.path.join(d, "two", "job"), os.path.join(d, "two", "job-moved"))
            os.symlink(os.path.join(d, "sibling", "job"), os.path.join(d, "two", "job"))
            with self.assertRaisesRegex(steps.Stop, "^out_exists$"):
                steps.standing(d, os.path.join(d, "two", "job", "out"))
            for there in (d, os.path.dirname(d), d + "-beside", d + "/moved/../../x", d + "/./moved", d + "/a\0b"):
                with self.assertRaisesRegex(steps.Stop, "^path_outside$", msg=there):
                    steps.standing(d, there)
            self.assertEqual(os.listdir(os.path.join(d, "sibling", "job", "out")), [])
            self.assertEqual(len(os.listdir("/dev/fd")), open_before)      # a refusal leaves no folder open

class ReleaseName(unittest.TestCase):
    """The Release a step runs as, read from its own checkout's tags (the ruling on issue 196's Release name)."""

    def repo(self, d, *tags):
        env = dict(steps.GIT_ENV, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t",
                   GIT_COMMITTER_EMAIL="t@t", HOME=d)
        for args in (["init", "-q"], ["commit", "-q", "--allow-empty", "-m", "x"]) + tuple(["tag", t] for t in tags):
            subprocess.run(["git"] + args, cwd=d, env=env, check=True, capture_output=True)

    def test_the_release_is_its_one_tag(self):
        for tags, want in ((("factory/v0.3.1",), "factory/v0.3.1"),
                           (("factory/v0.3.1", "factory/v0-next"), "factory/v0.3.1"),
                           (("factory/v0.3.1", "a-tag", "v0.3.1"), "factory/v0.3.1")):
            with tempfile.TemporaryDirectory() as d:
                self.repo(d, *tags)
                self.assertEqual(steps.release(d), want, tags)
                self.assertRegex(steps.commit(d), r"^[0-9a-f]{40}$")
        # None, the Channel's alone, or a name a Release's tag is not, is no Release; two refuse rather than pick.
        for tags, want in (((), "release_untagged"), (("factory/v0-next",), "release_untagged"),
                           (("factory/v0.3.01", "factory/v1.2"), "release_untagged"),
                           (("factory/v0.3.1", "factory/v0.3.2"), "release_twice")):
            with tempfile.TemporaryDirectory() as d:
                self.repo(d, *tags)
                with self.assertRaisesRegex(steps.Stop, "^%s$" % want, msg=tags):
                    steps.release(d)
        with tempfile.TemporaryDirectory() as d:
            for read in (steps.release, steps.commit):
                with self.assertRaisesRegex(steps.Stop, "^release_unreadable$"):
                    read(d)     # no repository at all
        # It asks git for the tags on HEAD, in an environment of its own.
        seen = []

        def run(args, **kw):
            seen.append((args, kw["env"]))
            return subprocess.CompletedProcess(args, 0, "factory/v1.0.0\n", "")
        self.assertEqual(steps.release("/x", run), "factory/v1.0.0")
        for said in ("not a sha\n", "abc\n", ""):
            with self.assertRaisesRegex(steps.Stop, "^release_unreadable$", msg=said):
                steps.commit("/x", lambda args, **kw: subprocess.CompletedProcess(args, 0, said, ""))
        self.assertEqual(seen, [(["git", "tag", "--points-at", "HEAD"], steps.GIT_ENV)])

    def test_the_first_job_hands_on_the_commit_it_checked_out(self):
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "github_output")
            with unittest.mock.patch.object(steps, "commit", lambda: "a" * 40):
                self.assertEqual(steps.handed_on({"GITHUB_OUTPUT": out}), "commit " + "a" * 40)
            self.assertEqual(pathlib.Path(out).read_text(), "commit=%s\n" % ("a" * 40))

    def test_a_step_with_no_release_reads_no_key(self):
        # apply and the act refuse before a key or a token is read, so no credential is held under no Release.
        _, printed, _, calls = Apply().go({"RELEASE": "factory/v0-next"})
        self.assertEqual((printed, calls["minted"]), ("release_untagged\n", []))
        used = []
        with tempfile.TemporaryDirectory() as d:
            code, printed = ran(approve_step.step, [NAME, ITEM, PASS, "o"], {approve_step.TOKEN: "t"}, d,
                                lambda: 0, lambda token: used.append(token))
        self.assertEqual((code, printed, used), (1, "release_untagged\n", []))


class WorkflowForm(unittest.TestCase):
    def test_each_step_takes_the_runs_inputs_from_its_environment_and_its_folders_by_name(self):
        # A workflow's run: line is `python3 -m <module>` alone, so a step with no argument reads the Run's three inputs
        # from its environment, and its folders by their fixed names.
        env = {"NAME": NAME, "ITEM": ITEM, "PASS": PASS}
        self.assertEqual(steps.given([], env, steps.INPUTS, ("task",)), [NAME, ITEM, PASS, "task"])
        self.assertEqual(steps.given(["a", "b"], env, steps.INPUTS, ("task",)), ["a", "b"])
        self.assertEqual(steps.given([], {}, ("NAME",), ("applied", "outcome")), [None, "applied", "outcome"])
        seen = []
        for module, folders in ((read, ["task"]), (verify, ["result", "verdict"]), (apply_step, ["result", "applied", "advice"]),
                                (outcome, ["applied", "outcome", "reader-outcome"]), (approve_step, ["applied"])):
            with tempfile.TemporaryDirectory() as d:
                with unittest.mock.patch.object(steps, "given", lambda a, e, i, f: seen.append((module, list(f))) or
                                                (_ for _ in ()).throw(steps.Stop("seen"))):
                    ran(module.step, [], env, d)
        self.assertEqual(seen, [(m, f) for m, f in ((read, ["task"]), (verify, ["result", "verdict"]),
                                                    (apply_step, ["result", "applied", "advice"]),
                                                    (outcome, ["applied", "outcome", "reader-outcome"]),
                                                    (approve_step, ["applied"]))])

    def test_run_hands_on_the_digest_alone_as_its_steps_output(self):
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "github_output")
            with unittest.mock.patch.object(run, "job", lambda paths, env, config: "sha256:" + "a" * 64), \
                    unittest.mock.patch.object(run, "from_folder", lambda folder, result: [folder, result]), \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(run.main([], {"GITHUB_OUTPUT": out}), 0)
            self.assertEqual(pathlib.Path(out).read_text(), "digest=sha256:%s\n" % ("a" * 64))



def recorded_spy(module, calls: list):
    """`module.applied.recorded`, patched to keep what each caller asks it, the Lenses' names and the authority table
    among it, and to answer as it does (issue 338)."""
    real = module.applied.recorded

    def spy(transport, repo, runs, numbers, lenses, authority):
        calls.append({"repo": repo, "numbers": list(numbers), "lenses": set(lenses), "authority": authority})
        return real(transport, repo, runs, numbers, lenses, authority)
    return unittest.mock.patch.object(module.applied, "recorded", spy)


AUTHORITY = json.loads((ROOT / "config" / "authority.json").read_text())


README_BLOB = hashlib.sha1(b"blob 9\0# a repo\n").hexdigest()   # the git blob of the one file support.tarball holds


class Reader(unittest.TestCase):
    """The reader's step, its ports stood in for: what it reads, what it holds them to, and its token."""

    def go(self, record=RECORD, head=HEAD, first=HEAD, change=DIFF, revoked=True, argv=None, environ=None, complete=True,
           refs=TAGS, commit=CHECKED_OUT, tarred=None, tree=None, raising=None, threads=(), said=None, runs=(), created=None,
           opened=OPENED, asked=ASKED, kept=None, author=None, manifest=None, models=None, reviews=None):
        """`commit` is what `steps.commit()` gives, or a function that stands in for it; `tarred` what the head's
        tarball read gives for a commit, or raises; `tree` what the read of the commit's tree gives, or raises: by default
        the tree of the one file `support.tarball` holds. `raising`, where given, is `(module, name, error)`: that read
        raises `error` in place of its stand-in."""
        calls = {"minted": [], "revoked": 0, "tags": [], "tarballs": [], "trees": [], "keyed": 0}

        def fetched(transport, repo, sha):
            calls["tarballs"].append((transport, repo, sha))
            return support.tarball(sha) if tarred is None else tarred(sha)

        def tree_read(transport, repo, sha):
            calls["trees"].append((transport, repo, sha))
            return {"files": {"README.md": (README_BLOB, 9)}, "links": set()} if tree is None else tree(sha)

        def tags_read(transport, repo):
            calls["tags"].append((transport, repo))
            return copy.deepcopy(refs)

        def from_key(app, repo, wanted, key, now, connect):
            calls["keyed"] += 1
            if not key:
                raise identity.Refused("key_unreadable")
            calls["minted"].append((app["name"], repo, wanted, key))

            def revoke():
                calls["revoked"] += 1
                return revoked
            return "the reader's transport", revoke
        facts = support.facts(item=dict(support.ITEM, number=42), content_id=CONTENT, threads=list(threads))
        if reviews is not None:
            facts["reviews"] = list(reviews)
        pulled = {"head": {"sha": first}, "number": 42}
        if created is not None:
            pulled["created_at"] = created
        listed = {"runs": list(runs), "unidentified": [], "complete": complete, "reads": [], "github_ids": {}}
        calls["recorded"], calls["listed"], calls["asked"], calls["opener"] = [], [], [], []
        calls["pulls"] = []
        calls["opened"], calls["opened_role"] = [], []
        made = {"named": {26: [("r_01JA7Q", 36)]}, "unreadable": set(), "whole": True}

        def snapshot(*a, **k):
            calls["recorded"].append(k["recorded"])
            calls["opener"].append(k.get("opener", "not told"))
            calls["opened"].append(k["opened"] is made)
            return facts, "title", head

        def read_issues(transport, pull_read, who, opener, opened):
            calls["issues"] = (pull_read is pulled, opener, opened is made)
            calls["accounts"] = who
            return [ISSUE_TEXT]

        def read_findings(transport, pull_read, who, lens, asked):
            # Whose comment is the Lens's own is the port's to tell by the accounts the reader types, the ones it reads
            # the issues by (issue 856).
            calls.setdefault("findings", []).append((transport, pull_read is pulled, isinstance(who, read.timeline.Accounts), lens,
                                                     list(asked)))
            calls.setdefault("findings_by", []).append(who)
            if said is not None:
                return said(asked)
            return [{"id": "thread:%s" % ident, "by": dict(LENS), "body": "What it said on %s." % ident} for ident in asked]

        def read_opened(transport, repo, runs, role):
            calls["opened_role"].append(role)
            return made

        def issue_facts(transport, config, number, now, clock, record=None, contracts=None):
            calls.setdefault("issue_facts", []).append((transport, number, now == clock(), record))
            calls.setdefault("contracts", []).append(contracts)
            if isinstance(contracts, dict):
                contracts.update(copy.deepcopy(kept or {}))
            return copy.deepcopy(opened), tc.listed([]), "factory-work/issue-7-1"

        # `kept` is what the issue's read keeps of its drafts' contracts, `author` the Kernel's author Role, and
        # `manifest` that Role's manifest, which the repo holds none of yet.
        loaded, read_json = read.configuration.load, read.steps.read_json

        def load(*a):
            config = loaded(*a)
            if models is not None:      # the model Lenses the Kernel requires
                lenses = dict(config["kernel"]["required_lenses"], model=list(models))
                config = dict(config, kernel=dict(config["kernel"], required_lenses=lenses))
            return config if author is None else dict(config, kernel=dict(config["kernel"], author_role=author))

        def role_read(base, path):
            calls.setdefault("roles", []).append(path)
            return copy.deepcopy(manifest) if manifest and path == "roles/%s.json" % manifest["name"] else \
                read_json(base, path)

        def issue_text(transport, repo, number, who):
            calls.setdefault("issue_text", []).append((transport, repo, number, isinstance(who, read.timeline.Accounts)))
            return [ISSUE_TEXT], asked
        with tempfile.TemporaryDirectory() as d, \
                unittest.mock.patch.object(identity, "from_key", from_key), \
                unittest.mock.patch.object(passes, "find", lambda *a: copy.deepcopy(record)), \
                unittest.mock.patch.object(read.steps, "commit", commit if callable(commit) else lambda: commit), \
                unittest.mock.patch.object(read.tags, "read", tags_read), \
                unittest.mock.patch.object(read.records, "runs",
                                           lambda *a, **k: calls["listed"].append((a[3], k)) or copy.deepcopy(listed)), \
                recorded_spy(read, calls["asked"]), \
                unittest.mock.patch.object(read.facts_, "snapshot", snapshot), \
                unittest.mock.patch.object(read.facts_, "opener_of", lambda *told: (12, "Bot")), \
                unittest.mock.patch.object(read.applied, "opened", read_opened), \
                unittest.mock.patch.object(read.facts_, "opener_role", lambda kernel: "dev-lead"), \
                unittest.mock.patch.object(read.pull, "read", lambda *a: calls["pulls"].append(a[1:]) or pulled), \
                unittest.mock.patch.object(read.pull, "base", lambda *a: {"head": "b" * 40}), \
                unittest.mock.patch.object(read.pull, "change", lambda *a: change), \
                unittest.mock.patch.object(read.texts, "issues", read_issues), \
                unittest.mock.patch.object(read.texts, "findings", read_findings), \
                unittest.mock.patch.object(read.head_, "fetch", fetched), \
                unittest.mock.patch.object(read.head_, "tree", tree_read), \
                contextlib.ExitStack() as more:
            more.enter_context(unittest.mock.patch.object(read.work, "facts_of", issue_facts))
            more.enter_context(unittest.mock.patch.object(read.texts, "issue", issue_text))
            more.enter_context(unittest.mock.patch.object(read.configuration, "load", load))
            more.enter_context(unittest.mock.patch.object(read.steps, "read_json", role_read))
            if raising is not None:
                module, name, error = raising

                def raised(*a, **k):
                    raise error
                more.enter_context(unittest.mock.patch.object(module, name, raised))
            code, printed = ran(read.step, argv or [NAME, ITEM, PASS, "task"],
                                environ if environ is not None else {read.KEY: "the key"}, d)
            folder = pathlib.Path(d, "task")
            files = sorted(p.name for p in folder.iterdir()) if folder.is_dir() else None
            kept = {n: (folder / n).read_bytes() for n in files or () if n != "head"}
            calls["head"] = sorted(p.name for p in (folder / "head").iterdir()) if (folder / "head").is_dir() else None
        return code, printed, files, kept, calls

    def test_the_reader_writes_the_tasks_inputs(self):
        code, printed, files, kept, calls = self.go()
        self.assertEqual((code, files), (0, sorted(read.FILES + ("head",))), printed)
        # The head's tarball is read of the home repo, at the head the diff was read at, with the reader's token, and
        # unpacked into `head/` (decision 0138); and the commit's tree, which the head is held to, the same way (decision 0142).
        self.assertEqual((calls["tarballs"], calls["head"]), ([("the reader's transport", HOME, HEAD)], ["README.md"]))
        self.assertEqual(calls["trees"], [("the reader's transport", HOME, HEAD)])
        self.assertEqual(kept["diff"], DIFF)
        self.assertEqual(kept["run"].decode().strip(), RUN)
        self.assertEqual(json.loads(kept["record.json"]), RECORD)
        self.assertEqual((json.loads(kept["texts.json"]), json.loads(kept["findings.json"])), ([ISSUE_TEXT], []))
        # The issues the change serves are read of the pull request read, by what the snapshot was told of its opener.
        self.assertEqual(calls["issues"], (True, (12, "Bot"), True))
        self.assertEqual(json.loads(kept["role.json"])["name"], "pr-review")
        # The threads are held to what the item's Lenses recorded, read from the run records (issue 338).
        self.assertEqual(calls["recorded"], [({}, True, [])])
        # What the opening Runs recorded is read for the configured Role and handed to the snapshot (issue 342).
        self.assertEqual((calls["opened"], calls["opened_role"]), ([True], ["dev-lead"]))
        # Of the run list of both Role workflows, the model Lenses' Runs on this item, held to the authority table.
        # No job is asked: this read hands the Kernel no run record, so when a Run began is nothing to it, and jobs
        # that could not be read would refuse a Task for nothing (decision 0199).
        # The outcomes the pass record read are kept, not read again.
        self.assertEqual(calls["listed"], [(["run.yml", "approve.yml"], dict(reread.held(RECORD), floor=None))])
        failed = dict(tc.run(status="completed", conclusion="failure", outcome="environment"), engine_started=False)
        key = (failed["run"], failed["started_at"])
        self.assertEqual(self.go(record=dict(RECORD, runs=[failed]))[4]["listed"],
                         [(["run.yml", "approve.yml"], {"kept": {key: "environment"}, "engines": {key: {"engine_started": False}}, "floor": None})])
        # The pull request read first gives its own creation less `LIFE`, the floor of the run list's read (issues 1742, 1792).
        floored = self.go(created="2020-01-01T00:00:00Z")[4]
        self.assertEqual((floored["listed"][0][1]["floor"], floored["pulls"]), ("2019-11-27T00:00:00Z", [(HOME, 42)] * 2))
        self.assertIsNone(self.go(created="yesterday")[4]["listed"][0][1]["floor"])
        # A newer one's floor stands at now less `BEHIND`, earlier than the creation.
        self.assertLess(self.go(created="2999-01-01T00:00:00Z")[4]["listed"][0][1]["floor"], "2998")
        self.assertEqual(calls["asked"], [{"repo": HOME, "numbers": [42], "lenses": {"pr-review"}, "authority": AUTHORITY}])
        # A list read short holds them to nothing recorded, not whole: the Task is refused rather than built on it.
        self.assertEqual(self.go(complete=False)[4]["recorded"], [({}, False, [])])
        # Minted once, for the home repo, with reads alone, and revoked once.
        (app, repo, wanted, key), = calls["minted"]
        self.assertEqual((app, repo, key, calls["revoked"]), ("combsmith-sf-reader", HOME, "the key", 1))
        self.assertEqual(set(wanted.values()), {"read"})
        # The pull request is read with the App that opens pull requests, as the pass reads it (issue 295).
        self.assertEqual(calls["opener"], [(12, "Bot")])
        # What `run` takes from the folder is what the reader wrote.
        with tempfile.TemporaryDirectory() as d:
            os.mkdir(os.path.join(d, "task"))
            for name, data in kept.items():
                pathlib.Path(d, "task", name).write_bytes(data)
            self.assertEqual(run.from_folder("task", "result", d)[:2], [os.path.join("task", "record.json"), RUN])
            pathlib.Path(d, "task", "run").write_text("../../x\n")
            with self.assertRaises(run.task.Refused):
                run.from_folder("task", "result", d)

    def test_the_reader_reads_the_contract_writers_opening(self):  # issue 838
        record, name = an_opening()
        argv = [name, "%s#7" % HOME, record["pass"], "task"]
        code, printed, files, kept, calls = self.go(record=record, argv=argv)
        self.assertEqual((code, files), (0, sorted(read.FILES + ("head",))), printed)
        # The issue's facts as the pass reads them, with the record that admitted the Run as the one before, and its
        # body the one text, read of the home repo with the accounts the reader types.
        self.assertEqual(calls["issue_facts"], [("the reader's transport", 7, True, record)])
        self.assertEqual(calls["issue_text"], [("the reader's transport", HOME, 7, True)])
        self.assertEqual((json.loads(kept["facts.json"]), json.loads(kept["texts.json"])), (OPENED, [ISSUE_TEXT]))
        # No diff, no Finding, and the pull request's reads none of them.
        self.assertEqual((kept["diff"], json.loads(kept["findings.json"]), calls["pulls"], calls["listed"]),
                         (b"", [], [], []))
        self.assertEqual((json.loads(kept["role.json"])["name"], kept["run"]), ("qa-lead", b"r_000007A\n"))
        # A push lands on the commit the Run was admitted for, the default branch's head here: it is the head given.
        self.assertEqual((calls["tarballs"], calls["trees"], calls["head"]),
                         ([("the reader's transport", HOME, BASE_HEAD)], [("the reader's transport", HOME, BASE_HEAD)],
                          ["README.md"]))
        self.assertEqual(calls["revoked"], 1)
        # An opening at a commit an earlier Run pushed pushes nothing (decision 0238): it reads no commit, and has none.
        record, name = an_opening(branch_head="d" * 40)
        code, printed, files, kept, calls = self.go(record=record, argv=[name, "%s#7" % HOME, record["pass"], "task"])
        self.assertEqual((code, files, calls["tarballs"], calls["trees"]), (0, sorted(read.FILES), [], []), printed)
        self.assertEqual(printed, "read 7 files for run r_000007A\n")
        # Its one text is still the issue's body.
        self.assertEqual(json.loads(kept["texts.json"]), [ISSUE_TEXT])

    def test_an_opening_read_short_or_moved_builds_no_task(self):  # issue 838
        record, name = an_opening()
        argv = [name, "%s#7" % HOME, record["pass"], "task"]
        # The facts and the text must be the content the Decision admitted, both.
        for over in ({"opened": dict(OPENED, content_id="sha256:" + "0" * 64)}, {"asked": "sha256:" + "0" * 64}):
            code, printed, files, _, calls = self.go(record=record, argv=argv, **over)
            self.assertEqual((code, printed, files, calls["revoked"]), (1, "content_moved\n", [], 1), over)
        # An issue whose facts moved while read stops as an issue's; a read not answered by the stage that named it.
        def staged(stage):
            err = github.Unanswered("what GitHub said")
            err.stage = stage
            return err
        for raising, want in (((read.work, "facts_of", read.facts_.Moved("moved")), "issue_moved"),
                              ((read.work, "facts_of", staged("issue_facts")), "issue_facts_unreadable"),
                              ((read.texts, "issue", github.Unanswered("no")), "issue_text_unreadable"),
                              ((read.head_, "fetch", read.head_.Refused("no")), "head_unreadable")):
            code, printed, files, _, calls = self.go(record=record, argv=argv, raising=raising)
            self.assertEqual((code, printed, files, calls["revoked"]), (1, want + "\n", [], 1), raising)

    def test_an_issues_run_is_read_for_the_contract_writers_opening_alone(self):  # issue 838
        for role, intent in (("dev-lead", "open-pull-request"), ("qa-lead", "investigate-issue"),
                             ("dev-lead", "investigate-issue"), ("dev-lead", "implement"), ("dev-lead", "mark-ready")):
            name = "sf %s#7 %s %s %s r_000007A" % (HOME, intent, role, ASKED)
            code, printed, files, _, calls = self.go(argv=[name, "%s#7" % HOME, PASS, "task"])
            self.assertEqual((code, printed, files, calls["minted"]), (1, "issue_not_built\n", None, []), (role, intent))

    # The author Role's implementing Run on issue 7's draft 11 (I-29): the draft's head as the issue's read told it, and
    # the contract a person approved as that read kept it from the issue's own file.
    DRAFT = "d1e2f3a4b5c6d7e8f9a0b1c2d3e4f5a6b7c8d9e0"
    LINKED = dict(OPENED["linked"][0], number=11, contract="approved",
                  head={"sha": DRAFT, "ref": "factory-work/issue-7-1"})
    IMPLEMENTED = dict(OPENED, linked=[LINKED])
    KEPT = {11: ({"schema": "contract/1", "item": OPENED["item"]}, "acceptance/7.json")}
    DEV_LEAD = {"name": "dev-lead", "intents": []}

    def implement(self, record=None, opened=IMPLEMENTED, kept=KEPT, author="dev-lead", manifest=DEV_LEAD, **over):
        record, name = record or an_opening("dev-lead", "implement", pull_request=11, branch_head=self.DRAFT)
        return self.go(record=record, argv=[name, "%s#7" % HOME, record["pass"], "task"], opened=opened, kept=kept,
                       author=author, manifest=manifest, **over)

    def test_the_reader_reads_an_implementing_runs_draft_at_its_head(self):  # I-29
        code, printed, files, kept, calls = self.implement()
        self.assertEqual((code, files), (0, sorted(read.FILES + ("head",))), printed)
        # The issue read once, as an opening's, the admitting record the one before, its contracts kept by that read.
        record = json.loads(kept["record.json"])
        self.assertEqual((calls["issue_facts"], calls["contracts"]),
                         ([("the reader's transport", 7, True, record)], [self.KEPT]))
        self.assertEqual(calls["issue_text"], [("the reader's transport", HOME, 7, True)])
        self.assertEqual((json.loads(kept["facts.json"]), json.loads(kept["texts.json"])), (self.IMPLEMENTED, [ISSUE_TEXT]))
        # No diff, no Finding, no pull request read, and no contract text: the model reads the head's own, which the
        # Kernel held to the one a person approved.
        self.assertEqual((kept["diff"], json.loads(kept["findings.json"]), calls["pulls"], calls["listed"]),
                         (b"", [], [], []))
        self.assertEqual((json.loads(kept["role.json"]), kept["run"]), (self.DEV_LEAD, b"r_000007A\n"))
        self.assertEqual(calls["roles"], ["roles/dev-lead.json"])
        # The head is the draft's, the commit the Run was admitted for, held to its tree.
        self.assertEqual((calls["tarballs"], calls["trees"], calls["head"]),
                         ([("the reader's transport", HOME, self.DRAFT)], [("the reader's transport", HOME, self.DRAFT)],
                          ["README.md"]))
        self.assertEqual((calls["revoked"], printed), (1, "read 7 files and the head for run r_000007A\n"))
        # An issue that asks no contract has none kept, and is read the same.
        code, printed, files, _, _ = self.implement(opened=dict(OPENED, linked=[dict(self.LINKED, contract="none")]),
                                                    kept={})
        self.assertEqual((code, files), (0, sorted(read.FILES + ("head",))), printed)

    def test_an_implementing_run_not_the_authors_or_its_draft_moved_builds_no_task(self):  # I-29
        # Only the author Role the Kernel names, never the contract writer, before a key is read.
        # The author's own Run of another Intent is none of these.
        for author, role, intent in ((None, "dev-lead", "implement"), ("qa-lead", "qa-lead", "implement"),
                                     ("dev-lead", "pr-review", "implement"), ("dev-lead", "dev-lead", "open-pull-request")):
            drafted = {"pull_request": 11, "branch_head": self.DRAFT} if intent == "implement" else {}
            code, printed, files, _, calls = self.implement(record=an_opening(role, intent, **drafted), author=author)
            self.assertEqual((code, printed, files, calls["keyed"], calls["minted"]),
                             (1, "issue_not_built\n", None, 0, []), (author, intent))
        # The Role's manifest is read first: with none, the issue is never read.
        code, printed, files, _, calls = self.implement(manifest=None)
        self.assertEqual((code, printed, files, calls.get("issue_facts")), (1, "file_unreadable\n", [], None))
        # A draft the one read did not tell, or not as admitted, is an issue that moved; its head elsewhere, a head moved.
        other = lambda **k: dict(OPENED, linked=[dict(self.LINKED, **k)])
        for over, want in (({"kept": {}}, "issue_moved"), ({"opened": other(number=12)}, "issue_moved"),
                           ({"opened": other(contract="changed")}, "issue_moved"),
                           ({"opened": other(head={"sha": self.DRAFT, "ref": "factory-work/issue-8-1"})}, "issue_moved"),
                           ({"opened": other(head={"sha": "e" * 40, "ref": "factory-work/issue-7-1"})}, "head_moved"),
                           ({"asked": "sha256:" + "0" * 64}, "content_moved"),
                           ({"raising": (read.work, "facts_of", read.facts_.Moved("moved"))}, "issue_moved"),
                           ({"raising": (read.head_, "fetch", read.head_.Refused("no"))}, "head_unreadable"),
                           ({"raising": (read.head_, "tree", read.head_.Refused("no"))}, "head_unreadable")):
            code, printed, files, _, calls = self.implement(**over)
            self.assertEqual((code, printed, files, calls["revoked"]), (1, want + "\n", [], 1), over)

    def test_the_reader_hands_a_review_its_lenss_open_findings_and_what_it_said(self):  # issue 856
        # A review rules on a Finding only if it is shown it. The reader lists each open thread of the Run's own Lens
        # that gates, `apply.shown` of the facts, as a Finding of the Task, and reads what the Lens said on it, by the
        # thread's id, as the text `finding:` and the Finding's id, before the issue's.
        fid = lambda key: read.apply.finding_id("pr-review", {"type": "thread", "key": key})
        threads = [support.thread("PRRT_kw7"), support.thread("PRRT_kw9", kind="human", name="don-petry"),
                   support.thread("PRRT_kw8", category="security"), support.thread("PRRT_kw14", severity="blocking")]
        code, printed, files, kept, calls = self.go(threads=threads)
        self.assertEqual(code, 0, printed)
        self.assertEqual(calls["findings"], [("the reader's transport", True, True, "pr-review", [key])
                                             for key in ("PRRT_kw7", "PRRT_kw14")])
        self.assertTrue(all(who is calls["accounts"] for who in calls["findings_by"]))
        self.assertEqual(json.loads(kept["findings.json"]), [fid("PRRT_kw7"), fid("PRRT_kw14")])
        self.assertEqual(json.loads(kept["texts.json"]), [
            {"id": "finding:" + fid("PRRT_kw7"), "by": LENS, "body": "What it said on PRRT_kw7."},
            {"id": "finding:" + fid("PRRT_kw14"), "by": LENS, "body": "What it said on PRRT_kw14."}, ISSUE_TEXT])
        # A thread its Lens's later review said nothing of is open, and shown (issue 856); an arriving mark is no fact,
        # nor the word dropped (issue 1970).
        silent = support.thread("PRRT_kw15", resolved=True, ruling=None, at="2026-10-11T11:00:00Z")
        later = support.run(content=CONTENT, at="2026-10-11T12:30:00Z")
        later["item"] = dict(later["item"], number=42)
        all_three = [fid("PRRT_kw7"), fid("PRRT_kw14"), fid("PRRT_kw15")]
        for last, runs in ((silent, [later]), (silent, []), (dict(silent, superseded=True), [later]),
                           (dict(silent, dropped=True), [later])):
            code, printed, files, kept, calls = self.go(threads=threads + [last], runs=runs)
            self.assertEqual((code, json.loads(kept["findings.json"])), (0, all_three), printed)
            self.assertIn({"id": "finding:" + all_three[2], "by": LENS, "body": "What it said on PRRT_kw15."},
                          json.loads(kept["texts.json"]))
        # Marks that cannot be made are none, and each arriving mark is dropped all the same (issue 1971); the facts are
        # written as they came, and a thread the Kernel cannot read still shows none.
        other = support.thread("PRRT_kw16", resolved=True, ruling=None, at="2026-10-11T11:30:00Z")
        for mark in ({}, {"superseded": True}):
            given = threads + [dict(silent, **mark), dict(other, **mark)]
            arrived = copy.deepcopy(given)
            with unittest.mock.patch.object(read.derive, "as_read", side_effect=KeyError("item")):
                code, printed, files, kept, calls = self.go(threads=given, runs=[later])
            self.assertEqual((code, json.loads(kept["findings.json"])), (0, all_three + [fid("PRRT_kw16")]), printed)
            self.assertEqual(json.loads(kept["facts.json"])["threads"], arrived)
        with unittest.mock.patch.object(read.derive, "as_read", side_effect=KeyError("item")):
            code, printed, files, kept, calls = self.go(threads=[None, dict(silent, superseded=True)], runs=[later])
        self.assertEqual((code, json.loads(kept["findings.json"])), (0, []), printed)
        # With none to show, nothing is asked of the texts port for it.
        self.assertNotIn("findings", self.go(threads=threads[1:3])[4])
        # A thread whose words are not its Lens's own, an edited comment's among them, is the item's own state, which
        # anyone who can write may make: the Finding is listed and given no text, so that `run` asks nothing and ends as
        # the item's; the step does not stop, or an edited comment on two pull requests could pause the Factory.
        def edited(asked):
            if asked == ["PRRT_kw7"]:
                raise read.texts.NotOwn("a thread's first comment is a reply, or was edited")
            return [{"id": "thread:%s" % ident, "by": dict(LENS), "body": "What it said on %s." % ident} for ident in asked]
        code, printed, files, kept, calls = self.go(threads=threads, said=edited)
        self.assertEqual(code, 0, printed)
        self.assertEqual(json.loads(kept["findings.json"]), [fid("PRRT_kw7"), fid("PRRT_kw14")])
        self.assertEqual(json.loads(kept["texts.json"]), [
            {"id": "finding:" + fid("PRRT_kw14"), "by": LENS, "body": "What it said on PRRT_kw14."}, ISSUE_TEXT])
        # More threads than the port reads: each is listed, none is shown, and nothing is asked of the port.
        many = [support.thread("PRRT_kw%d" % n) for n in range(100, 100 + read.texts.THREADS + 1)]
        code, printed, files, kept, calls = self.go(threads=many)
        self.assertEqual((code, len(json.loads(kept["findings.json"])), json.loads(kept["texts.json"]), "findings" in calls),
                         (0, read.texts.THREADS + 1, [ISSUE_TEXT], False), printed)
        self.assertEqual(len(json.loads(self.go(threads=many[1:])[3]["texts.json"])), read.texts.THREADS + 1)
        # A thread in a shape the Kernel's reading does not take, resolved by an account the port could not type, is the
        # item's own state: no Finding is listed and the step does not stop; `apply` asks the Kernel again, which defers.
        for unread in (dict(support.thread("PRRT_kw7"), resolved=True, resolved_by=None),
                       {k: v for k, v in support.thread("PRRT_kw7").items() if k != "severity"}):
            code, printed, files, kept, calls = self.go(threads=[unread, support.thread("PRRT_kw14")])
            self.assertEqual((code, json.loads(kept["findings.json"]), json.loads(kept["texts.json"]), "findings" in calls),
                             (0, [], [ISSUE_TEXT], False), printed)
        # A read GitHub did not answer builds no Task: the step stops by its code, the token revoked, and so it does
        # where the port answers other than one text for the thread.
        for threads_, raising, said in ((threads, (read.texts, "findings", read.Unanswered("a thread's read answered 502")), None),
                                        (threads, None, lambda asked: []),
                                        (threads, None, lambda asked: [{"id": "thread:x", "by": LENS, "body": "x"}] * 2)):
            code, printed, files, kept, calls = self.go(threads=threads_, raising=raising, said=said)
            self.assertEqual((code, files, calls["revoked"]), (1, [], 1), printed)
            self.assertIn("finding_texts_unreadable", printed)

    def fix(self, reason="findings_open", evidence=("PRRT_kw14", "PRRT_kw8"), author="dev-lead", intent="fix-findings",
            **over):
        """The author Role's Run on pull request 42, admitted for `intent` on `reason` and `evidence`."""
        record = copy.deepcopy(RECORD)
        decision = record["pull_requests"][0]["decision"]
        decision.update(state="addressing", reason=reason, evidence=list(evidence), attention="working")
        decision["admit"] = dict(decision["admit"], role="dev-lead", intent=intent)
        assert not shared.errors(record, "pass"), shared.errors(record, "pass")
        name = "sf %s#42 %s dev-lead %s %s" % (HOME, intent, CONTENT, RUN)
        return self.go(record=record, argv=[name, ITEM, PASS, "task"], author=author,
                       manifest={"name": "dev-lead", "intents": []}, models=("pr-review", "qa-review"), **over)

    def test_the_reader_hands_a_fix_the_lens_findings_its_decision_names(self):  # decision 2729
        # A fix is shown each gate the Kernel named for its author, in that order, security ones too: each a Lens's
        # Finding by its `f_` id, and what that thread's own Lens said on it, not the fix's Role.
        fid = lambda lens, key: read.apply.finding_id(lens, {"type": "thread", "key": key})
        threads = [support.thread("PRRT_kw7"), support.thread("PRRT_kw8", category="security"),
                   support.thread("PRRT_kw14", name="qa-review")]
        code, printed, files, kept, calls = self.fix(threads=threads)
        self.assertEqual(code, 0, printed)
        self.assertEqual(calls["findings"], [("the reader's transport", True, True, "qa-review", ["PRRT_kw14"]),
                                             ("the reader's transport", True, True, "pr-review", ["PRRT_kw8"])])
        self.assertEqual(json.loads(kept["findings.json"]), [fid("qa-review", "PRRT_kw14"), fid("pr-review", "PRRT_kw8")])
        self.assertEqual([t["id"] for t in json.loads(kept["texts.json"])],
                         ["finding:" + fid("qa-review", "PRRT_kw14"), "finding:" + fid("pr-review", "PRRT_kw8"), "issue:7"])
        self.assertEqual(json.loads(kept["role.json"])["name"], "dev-lead")
        # Its gates are the Kernel's as it reads them: an arriving mark is no fact (issue 1971).
        silent = dict(support.thread("PRRT_kw15", resolved=True, ruling=None, at="2026-10-11T11:00:00Z"), superseded=True)
        later = support.run(content=CONTENT, at="2026-10-11T12:30:00Z")
        later["item"] = dict(later["item"], number=42)
        code, printed, files, kept, calls = self.fix(evidence=["PRRT_kw15"], threads=threads + [silent], runs=[later])
        self.assertEqual((code, json.loads(kept["findings.json"])), (0, [fid("pr-review", "PRRT_kw15")]), printed)
        # Facts the Kernel's reading does not take show a fix nothing it could mend: the item moved.
        unread = dict(support.thread("PRRT_kw7"), resolved=True, resolved_by=None)
        code, printed, files, kept, calls = self.fix(threads=[unread] + threads[1:])
        self.assertEqual((code, printed, files), (1, "pull_moved\n", []))
        # Nor does a fix take the facts unmarked where the Kernel's marks cannot be made.
        with unittest.mock.patch.object(read.derive, "as_read", side_effect=KeyError("item")):
            code, printed, files, kept, calls = self.fix(threads=threads)
        self.assertEqual((code, printed, files), (1, "pull_moved\n", []))
        # A person's request under the login a Lens's gate has for its id is a person's Finding all the same.
        asked_by = support.review("changes_requested", kind="human", name="PRRT_kw14")
        code, printed, files, kept, calls = self.fix(threads=threads, reviews=[asked_by])
        self.assertEqual((code, printed, files), (1, "human_finding_not_built\n", []))
        # A fix for a failing check or criterion is shown no Finding, and asks the port for none.
        for reason, evidence in (("check_failed", ["checks"]), ("acceptance_failed", ["AC-1"]), ("check_failed", ["PRRT_kw8"])):
            code, printed, files, kept, calls = self.fix(reason, evidence, threads=threads)
            self.assertEqual((code, json.loads(kept["findings.json"]), "findings" in calls), (0, [], False), printed)
        # A gate that holds no more is an item that moved; a person's, a fix not built yet, and so is any fix admitted
        # for a person's Finding or a conflict, before the pull request is read.
        for reason, evidence, want in (("findings_open", ["PRRT_kw14", "PRRT_kw99"], "pull_moved"),
                                       ("findings_open", ["PRRT_kw14", "PRRT_kw9"], "human_finding_not_built"),
                                       ("human_finding", ["PRRT_kw9"], "human_finding_not_built"),
                                       ("conflict", [], "conflict_not_built")):
            code, printed, files, kept, calls = self.fix(reason, evidence, threads=threads + [
                support.thread("PRRT_kw9", kind="human", name="don-petry")])
            self.assertEqual((code, printed, files, calls["revoked"]), (1, want + "\n", [], 1), reason)
            self.assertEqual(calls["pulls"] == [], reason != "findings_open", reason)
        # Not the author's fix, the Kernel naming none, or the author's other Intent: read as before, each the Run's
        # own Lens's Findings, of which dev-lead has none.
        for author, intent in ((None, "fix-findings"), ("qa-lead", "fix-findings"), ("dev-lead", "adjudicate-findings")):
            code, printed, files, kept, calls = self.fix("human_finding", ["PRRT_kw9"], author, intent, threads=threads)
            self.assertEqual((code, json.loads(kept["findings.json"])), (0, []), (author, intent, printed))

    def test_a_head_that_cannot_be_read_or_unpacked_whole_builds_no_task(self):
        # Decision 0138: the review reads the head, so a head the reader cannot read, or an archive it will not write,
        # stops the step by its one code, and the token is revoked all the same.
        def refused(sha):
            raise read.head_.Refused("the tarball was not answered")
        for name, tarred in (("not answered", refused), ("another commit's", lambda sha: support.tarball("e" * 40)),
                             ("a device", lambda sha: support.tarball(sha, [("dev", b"3", b"")]))):
            with self.subTest(name=name):
                code, printed, files, _, calls = self.go(tarred=tarred)
                self.assertEqual((code, printed, calls["revoked"]), (1, "head_unreadable\n", 1))
                # Nothing is left that a run could take for a Task: no file, and no part of the head (Astra's read).
                self.assertEqual(files, [], name)
        partial = lambda sha: support.tarball(sha, [("README.md", b"0", b"# a\n"), ("dev", b"3", b"")])
        code, printed, files, _, _ = self.go(tarred=partial)
        self.assertEqual((code, printed, files), (1, "head_unreadable\n", []))
        # Issue 543: a tree that cannot be read, or a head that is not its commit's tree, a file the archive left out or
        # one it holds otherwise than committed, is refused the same way, and leaves nothing either.
        def unread(sha):
            raise read.head_.Refused("the commit's tree was not answered whole")
        for name, tree in (("no tree", unread),
                           ("a file left out", lambda sha: {"files": {"README.md": (README_BLOB, 9), "kept.md": (README_BLOB, 9)},
                                                            "links": set()}),
                           ("a file otherwise", lambda sha: {"files": {"README.md": ("e" * 40, 9)}, "links": set()})):
            with self.subTest(name=name):
                code, printed, files, _, calls = self.go(tree=tree)
                self.assertEqual((code, printed, files, calls["revoked"]), (1, "head_unreadable\n", [], 1))

    def test_a_readers_folder_swapped_for_a_link_moves_no_part_of_the_head(self):
        """Issue 1473: the head is made, held to its tree and, when refused, removed through the reader's folder as made,
        so the folder swapped for a link to a sibling during the GitHub reads writes and removes nothing there."""
        made, held = read.steps.new_folder, []

        def new_folder(base, path):
            held.append(made(base, path))
            return held[-1]
        good = lambda sha: support.tarball(sha)
        partial = lambda sha: support.tarball(sha, [("README.md", b"0", b"# a\n"), ("dev", b"3", b"")])
        for name, archive, standing, code in (("an empty sibling", good, False, 0), ("a sibling's head", good, True, 0),
                                              ("a head refused", partial, True, 1)):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as outside:
                sibling, moved = os.path.join(outside, "sibling"), os.path.join(outside, "moved")
                os.mkdir(sibling)
                if standing:
                    os.mkdir(os.path.join(sibling, "head"))
                    pathlib.Path(sibling, "head", "kept.md").write_bytes(b"kept")

                def swapped(sha):
                    os.rename(held[-1], moved)
                    os.symlink(sibling, held[-1])
                    return archive(sha)
                with unittest.mock.patch.object(read.steps, "new_folder", new_folder):
                    got, printed, _, _, _ = self.go(tarred=swapped)
                self.assertEqual(got, code, printed)
                if code:
                    self.assertEqual(printed, "head_unreadable\n")
                self.assertEqual(sorted(os.listdir(sibling)), ["head"] if standing else [])
                if standing:
                    self.assertEqual(os.listdir(os.path.join(sibling, "head")), ["kept.md"])
                self.assertEqual("head" in os.listdir(moved), not code)
                if not code:
                    self.assertEqual(os.listdir(os.path.join(moved, "head")), ["README.md"])
        # Whatever else stops the head, an error the steps do not name among them, leaves no part of it (the security read).
        deep = RecursionError("maximum recursion depth exceeded")
        code, printed, files, _, calls = self.go(raising=(read.head_, "held", deep))
        self.assertEqual((code, printed, files, calls["revoked"]), (1, "step_failed\n", [], 1))

    def test_a_run_on_another_release_than_its_pass_builds_no_task(self):
        # `next` moved between the pass and the Run: the commit the job checked out is another Release's. The Run
        # builds no Task, and leaves its outcome under its own Release (#197's ruling 8).
        moved = {"factory/v0.3.2": CHECKED_OUT, RELEASE: "e" * 40, "factory/v0-next": CHECKED_OUT}
        code, printed, files, kept, calls = self.go(refs=moved)
        self.assertEqual((code, printed, files), (1, "release_moved\n", ["outcome.json"]))
        self.assertEqual(json.loads(kept["outcome.json"]), {"schema": "outcome/1", "run": RUN, "release": "factory/v0.3.2",
                                                            "outcome": "superseded", "reason": "release_moved"})
        self.assertEqual(shared.errors(json.loads(kept["outcome.json"]), "outcome"), [])
        # The tags are read with the reader's own token, of the home repo, and the token is revoked.
        self.assertEqual((calls["tags"], calls["revoked"]), ([("the reader's transport", HOME)], 1))
        # A token GitHub did not revoke is the step's one code: no outcome is left to say the Run was superseded
        # (Muse's read of #340).
        code, printed, files, _, _ = self.go(refs=moved, revoked=False)
        self.assertEqual((code, printed, files), (1, "token_not_revoked\n", []))
        # A Run id the record does not hold leaves no outcome for it, whatever Release the job is on.
        stranger = NAME.rsplit(" ", 1)[0] + " r_000009Z"
        code, printed, files, _, _ = self.go(refs=moved, argv=[stranger, ITEM, PASS, "task"])
        self.assertEqual((code, printed, files), (1, "not_the_decision\n", []))
        # End to end: `run` failed by that code, so `apply` read nothing and said `run_failed`; the last step keeps
        # the reader's outcome, so the Run ends `superseded`, never the environment's fault.
        with tempfile.TemporaryDirectory() as d:
            for folder, said in (("task", kept["outcome.json"]), ("applied", json.dumps(
                    {"schema": "outcome/1", "run": RUN, "release": "factory/v0.3.2", "outcome": "environment",
                     "reason": "run_failed"}).encode())):
                os.mkdir(os.path.join(d, folder))
                pathlib.Path(d, folder, "outcome.json").write_bytes(said)
            env = {"RELEASE": "factory/v0.3.2"}
            self.assertEqual(ran(outcome.step, [NAME, "applied", "o", "task"], env, d), (1, "release_moved\n"))
            # The workflow's form: the run job's `reader-outcome` artifact, downloaded to the folder of its name.
            os.rename(os.path.join(d, "task"), os.path.join(d, "reader-outcome"))
            self.assertEqual(ran(outcome.step, [], dict(env, NAME=NAME), d), (1, "release_moved\n"))
            self.assertEqual(json.loads(pathlib.Path(d, "outcome", "outcome.json").read_bytes()),
                             json.loads(kept["outcome.json"]))
            os.rename(os.path.join(d, "reader-outcome"), os.path.join(d, "task"))
            self.assertEqual(json.loads(pathlib.Path(d, "o", "outcome.json").read_bytes()), json.loads(kept["outcome.json"]))
            # Without the reader's folder, or under another Release than the reader's, `apply`'s word stands.
            self.assertEqual(ran(outcome.step, [NAME, "applied", "o2"], env, d), (1, "run_failed\n"))
            moved_elsewhere = dict(json.loads(kept["outcome.json"]), release="factory/v0.3.3")
            for n, other in enumerate((moved_elsewhere, dict(moved_elsewhere, release="factory/v0.3.2", run="r_000009Z"),
                                       dict(moved_elsewhere, release="factory/v0.3.2", reason="head_moved"),
                                       dict(moved_elsewhere, release="factory/v0.3.2", outcome="item"))):
                with self.subTest(other=other):
                    folder = "task%d" % n
                    os.mkdir(os.path.join(d, folder))
                    pathlib.Path(d, folder, "outcome.json").write_text(json.dumps(other))
                    self.assertEqual(ran(outcome.step, [NAME, "applied", "o%d" % (n + 3), folder], env, d),
                                     (1, "run_failed\n"))

    def test_a_run_whose_own_release_cannot_be_named_builds_no_task(self):
        # Never the pass record's Release in its place: with none named, nothing is written but the code.
        for change in ({"refs": None}, {"refs": {"factory/v0-next": CHECKED_OUT}},
                       {"refs": dict(TAGS, **{"factory/v0.3.2": CHECKED_OUT})},
                       {"commit": None}, {"commit": "HEAD"}, {"commit": CHECKED_OUT.upper()}):
            with self.subTest(change=change):
                code, printed, files, _, calls = self.go(**change)
                self.assertEqual((code, printed, files, calls["revoked"]), (1, "release_unresolved\n", [], 1))
        # The commit is the job's own, `steps.commit()`, read before any key: a checkout it cannot read mints nothing.
        def unreadable():
            raise steps.Stop("release_unreadable")
        code, printed, files, _, calls = self.go(commit=unreadable)
        self.assertEqual((code, printed, calls["minted"]), (1, "release_unreadable\n", []))

    def test_the_reader_fails_closed(self):
        def varied(change):
            record = copy.deepcopy(RECORD)
            for e in record["pull_requests"]:
                if e["run"] == RUN:
                    change(e["decision"])
            return record
        other = varied(lambda d: d["admit"].update(intent="fix-findings"))
        elsewhere = varied(lambda d: d["item"].update(number=43))
        moved = varied(lambda d: d["admit"].update(content_id="sha256:" + "0" * 64))
        for change, want in (({"record": None}, "record_not_found"), ({"record": other}, "not_the_decision"),
                             ({"record": elsewhere}, "not_the_decision"), ({"record": moved}, "not_the_decision"),
                             ({"record": {"pass": PASS}}, "record_unreadable"),
                             ({"record": None, "revoked": False}, "token_not_revoked"),
                             ({"first": "a" * 40}, "head_moved"), ({"change": DIFF + b"+c\n"}, "content_moved"),
                             ({"revoked": False}, "token_not_revoked"), ({"environ": {}}, "key_unreadable")):
            code, printed, files, _, calls = self.go(**change)
            self.assertEqual((code, printed, files), (1, want + "\n", []), change)
            # A key read is always revoked, whatever stopped the reads.
            self.assertEqual(calls["revoked"], 0 if change == {"environ": {}} else 1, change)
        # An approving run-name finds its act, and the reader builds no Task on it: the approval is the approving act's.
        out = tc.passed(tc.reads(pulls=[tc.pr(1), tc.pr(42)], runs=[tc.run(number=42)]))
        approving, = [d for d in out["dispatch"] if " issue-approval " in d["name"]]
        code, printed, files, _, calls = self.go(record=out["record"],
                                                 argv=[approving["name"], ITEM, out["record"]["pass"], "task"])
        self.assertEqual((code, printed, files, calls["revoked"]), (1, "not_the_decision\n", [], 1))
        # The reader's token is its App's reads alone, whatever else the App were granted.
        apps = json.loads((ROOT / "config" / "apps.json").read_text())
        app = copy.deepcopy(apps["apps"]["reader"])
        app["permissions"]["pull_requests"] = dict(app["permissions"]["pull_requests"], level="write",
                                                   needs=app["permissions"]["pull_requests"]["needs"] + ["effect:comment"])
        self.assertEqual(set(read.wanted({"app": app, "needs": apps["needs"]}).values()), {"read"})
        issue_name = "sf %s#7 investigate-issue dev-lead sha256:aaaa r_000002A" % HOME
        for argv, want in (([NAME, "%s#43" % HOME, PASS, "task"], "item_not_the_run_names"),
                           ([issue_name, "%s#7" % HOME, PASS, "task"], "issue_not_built"),
                           (["not a run-name", ITEM, PASS, "task"], "run_name_unreadable"),
                           ([NAME, ITEM, "p_bad", "task"], "pass_unreadable"),
                           ([NAME.replace(HOME, "a/fork"), "a/fork#42", PASS, "task"], "item_not_home")):
            code, printed, files, _, calls = self.go(argv=argv)
            self.assertEqual((code, printed, files, calls["minted"]), (1, want + "\n", None, []), argv)
        # A read GitHub did not answer stops the step by a code that names the read, never by what GitHub said, so a Run
        # that stops says which read it was (pull request 688, the dry run); one that moved is told apart; the token is
        # revoked anyway.
        def part():
            err = github.Unanswered("what GitHub said")
            err.part = "timeline"
            return err
        no = lambda: github.Unanswered("what GitHub said")
        for (module, name, error), want in (((read.tags, "read", no), "release_refs_unreadable"),
                                            ((passes, "find", no), "pass_record_unreadable"),
                                            ((read.records, "runs", no), "run_records_unreadable"),
                                            ((read.applied, "recorded", no), "lens_records_unreadable"),
                                            ((read.applied, "opened", no), "opened_records_unreadable"),
                                            ((read.facts_, "snapshot", no), "snapshot_unreadable"),
                                            ((read.facts_, "snapshot", part), "snapshot_timeline_unreadable"),
                                            ((read.facts_, "snapshot", lambda: read.facts_.Moved("moved")), "pull_moved"),
                                            ((read.pull, "read", no), "pull_unreadable"),
                                            ((read.pull, "change", no), "change_unreadable"),
                                            ((read.texts, "issues", no), "issue_texts_unreadable"),
                                            # A read no stage names, should one be added, still stops by a code.
                                            ((read.facts_, "accounts_of", no), "facts_unreadable"),
                                            # A fault of a read's own code is told its stage (decision 0187), and the
                                            # reader still fails on it as it did, by no read's code.
                                            ((read.facts_, "snapshot", lambda: TypeError("x")), "step_failed"),
                                            ((read.records, "runs", lambda: KeyError("x")), "step_failed")):
            code, printed, files, _, calls = self.go(raising=(module, name, error()))
            self.assertEqual((code, printed, files, calls["revoked"]), (1, want + "\n", [], 1), want)


class PassFound(unittest.TestCase):
    def test_a_runs_record_is_found(self):
        record = dict(a_record("2026-10-11T12:57:00Z"), **{"pass": "p_0000AAA"})
        other = dict(a_record("2026-10-11T12:54:00Z"), **{"pass": "p_0000BBB"})
        listed = passes_listed([a_pass(30, status="in_progress"), a_pass(20)])
        # A Run reads twenty runs to find its pass, written out: the hundred the records read is theirs alone (issue 1491).
        listed["request"]["call"] = "GET /repos/%s/actions/workflows/poller.yml/runs?branch=main&per_page=20" % HOME
        replay = github.Replay([listed] + pass_stored(30, pass_zip(other)) + pass_stored(20, pass_zip(record)))
        self.assertEqual(passes.find(replay, HOME, "main", "poller.yml", "p_0000AAA"), record)
        replay = github.Replay([listed] + pass_stored(30, pass_zip(other)) + pass_stored(20, pass_zip(record)))
        self.assertIsNone(passes.find(replay, HOME, "main", "poller.yml", "p_0000CCC"))
        # A record over 64 KiB zipped is found, under the pass record's own bound (decision 0060).
        big = dict(record, filler=base64.b64encode(os.urandom(90 * 1024)).decode())
        zipped = pass_zip(big)
        self.assertGreater(len(zipped), github.STORED)
        found = github.Replay([dict(listed, response=dict(listed["response"], body={"total_count": 1,
                                                                                   "workflow_runs": [a_pass(20)]}))]
                              + pass_stored(20, zipped))
        self.assertEqual(passes.find(found, HOME, "main", "poller.yml", "p_0000AAA"), big)
        # What cannot be read raises, the environment's, never a Run with no Decision: the list, or a pass's artifact.
        with self.assertRaises(github.Unanswered):
            passes.find(github.Replay([]), HOME, "main", "poller.yml", "p_0000AAA")
        alone = copy.deepcopy(listed)
        alone["response"]["body"] = {"total_count": 1, "workflow_runs": [a_pass(30)]}
        for broken in (pass_stored(30, pass_zip(other), size_in_bytes=1), pass_stored(30, pass_zip(b"not json")),
                       pass_stored(30, pass_zip(b"[" * 1000000))):  # issue 2182
            with self.assertRaises(github.Unanswered):
                passes.find(github.Replay([alone] + broken), HOME, "main", "poller.yml", "p_0000AAA")
        for answer in ({"status": 502, "headers": {}, "body": None}, {"status": 200, "headers": {}, "body": {}}):
            with self.assertRaises(github.Unanswered, msg=answer):
                passes.find(github.Replay([dict(listed, response=answer)]), HOME, "main", "poller.yml", "p_0000AAA")
        for bad in ("", "p_x", None, "p_0000AAA/../x"):
            sent = Recording(github.Replay([]))
            self.assertIsNone(passes.find(sent, HOME, "main", "poller.yml", bad), bad)
            self.assertEqual(sent.sent, [], bad)
        # A run of another file or branch is passed over, not read.
        elsewhere = passes_listed([a_pass(30, path=".github/workflows/run.yml"), a_pass(20, head_branch="x")])
        elsewhere["request"]["call"] = listed["request"]["call"]
        sent = Recording(github.Replay([elsewhere]))
        self.assertIsNone(passes.find(sent, HOME, "main", "poller.yml", "p_0000AAA"))
        self.assertEqual(len(sent.sent), 1)


class Verify(unittest.TestCase):
    def test_verify_takes_the_results_digest(self):
        result = json.loads((ROOT / "examples" / "result.json").read_text())
        data = (json.dumps(result) + "\n").encode()
        digest = "sha256:" + hashlib.sha256(data).hexdigest()
        with tempfile.TemporaryDirectory() as d:
            os.mkdir(os.path.join(d, "result"))
            pathlib.Path(d, "result", "result.json").write_bytes(data)
            ok = {"RUN_DIGEST": digest, "RELEASE": result["release"]}
            self.assertEqual(ran(verify.step, ["result", "verdict"], ok, d)[0], 0)
            # A commit no Release tag names is refused first; a Result of another Release than the job's, refused.
            self.assertEqual(ran(verify.step, ["result", "v4"], {"RUN_DIGEST": digest}, d), (1, "release_untagged\n"))
            self.assertEqual(ran(verify.step, ["result", "v5"], dict(ok, RELEASE="factory/v9.9.9"), d),
                             (1, "release_differs\n"))
            said = json.loads(pathlib.Path(d, "verdict", "verdict.json").read_text())
            self.assertEqual((said["checks"], said["digest"], said["run"]), ("not_run", digest, result["run"]))
            for environ, want in (({"RUN_DIGEST": "sha256:" + "0" * 64}, "result_not_the_runs"),
                                  ({}, "digest_unreadable"), ({"RUN_DIGEST": "abc"}, "digest_unreadable")):
                environ = dict(environ, RELEASE=result["release"])
                self.assertEqual(ran(verify.step, ["result", "v2"], environ, d), (1, want + "\n"), environ)
            pathlib.Path(d, "result", "result.json").write_bytes(b"{}")
            self.assertEqual(ran(verify.step, ["result", "v3"], {"RUN_DIGEST": "sha256:" + hashlib.sha256(b"{}").hexdigest(),
                                                                 "RELEASE": result["release"]}, d), (1, "result_unreadable\n"))
            # No more of the file is read than a Result may be (issue 1938): one of the most bytes is taken, and one a
            # byte larger is not, though its digest is the one the Run reported.
            for more, want in ((0, (0, "")), (1, (1, "result_unreadable\n"))):
                padded = data.ljust(shared.RESULT_LARGEST + more)
                pathlib.Path(d, "result", "result.json").write_bytes(padded)
                environ = dict(ok, RUN_DIGEST="sha256:" + hashlib.sha256(padded).hexdigest())
                code, said = ran(verify.step, ["result", "most%d" % more], environ, d)
                self.assertEqual((code, said if code else ""), want, more)
            # Nor is a link at the Result's name followed.
            os.unlink(os.path.join(d, "result", "result.json"))
            pathlib.Path(d, "elsewhere.json").write_bytes(data)
            os.symlink(os.path.join(d, "elsewhere.json"), os.path.join(d, "result", "result.json"))
            self.assertEqual(ran(verify.step, ["result", "v6"], ok, d), (1, "result_unreadable\n"))
            # Nor is the Result read from a folder that is a link.
            os.mkdir(os.path.join(d, "real"))
            pathlib.Path(d, "real", "result.json").write_bytes(data)
            os.symlink(os.path.join(d, "real"), os.path.join(d, "linked"))
            self.assertEqual(ran(verify.step, ["real", "v7"], ok, d)[0], 0)
            self.assertEqual(ran(verify.step, ["linked", "v8"], ok, d), (1, "result_unreadable\n"))


NEEDS = json.dumps({"run": {"result": "success", "outputs": {}}, "verify": {"result": "success", "outputs": {}}})


def advice_of(lens, content=CONTENT, **changed) -> bytes:
    """An advisory Lens's Result of the admitted Run, as `advise` writes it."""
    result = json.loads((ROOT / "examples" / "advice.json").read_text().replace("astra", lens))
    result.update(dict(run=RUN, release=RELEASE), **changed)
    for found in result["findings"]:
        found["content_id"] = content
    return (json.dumps(result) + "\n").encode()


def files(lens, data, digest=None) -> dict:
    # `handed.LENS` is no file: `go` hands it on as the run job's output does, in `ADVICE_DIGESTS` (issue 934).
    said = "sha256:" + hashlib.sha256(data).hexdigest() if digest is None else digest
    return {"advice.%s.json" % lens: data, "handed.%s" % lens: said}


WRITTEN_FOR = ("astra", "kimi")     # the readers Apply's tests hold Results of, whatever else the configuration adds


def written_for(harness: dict) -> dict:
    """`harness` with only the readers of WRITTEN_FOR, so that a reader added to the configuration changes no test here."""
    return dict(harness, readers={lens: harness["readers"][lens] for lens in WRITTEN_FOR}, advisory=[
        lens for lens in harness["advisory"] if lens in WRITTEN_FOR or lens not in harness["readers"]])


class Branch:
    """A work branch at `head`, on a commit of one file, as GitHub's git data API answers a push to it, keeping each
    request asked as `(method, path, body)`."""
    MADE, KEPT = "5" * 40, b"kept\n"

    def __init__(self, head):
        self.head, self.asked, self.trees, self.made = head, [], {}, None
        self.before = self.tree({"kept.txt": self.blob(self.KEPT)})

    def blob(self, data):
        return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest(), len(data)

    def tree(self, files):
        from adapters import push as port
        sha = port._tree_name([("100644", path, blob) for path, (blob, _) in files.items()])
        self.trees[sha] = files
        return sha

    def send(self, req):
        method, path, body = req["method"], req["path"], req["body"]
        self.asked.append((method, path, body))
        what = path.split("/git/")[1]
        if what.startswith("ref"):
            self.head = body["sha"] if method == "PATCH" else self.head
            return {"status": 200, "body": {"ref": "refs/heads/" + what.split("/heads/")[1],
                                            "object": {"type": "commit", "sha": self.head}}}
        if what.startswith("trees/"):
            sha = what[len("trees/"):].split("?")[0]
            return {"status": 200, "body": {"sha": sha, "truncated": False, "tree": [
                {"path": path, "mode": "100644", "type": "blob", "sha": blob, "size": size}
                for path, (blob, size) in self.trees[sha].items()]}}
        if what.startswith("commits/"):
            sha = what[len("commits/"):]
            return {"status": 200, "body": self.made if sha == self.MADE else {"sha": sha, "tree": {"sha": self.before}}}
        if what == "blobs":
            self.written = self.blob(base64.b64decode(body["content"]))
            return {"status": 201, "body": {"sha": self.written[0]}}
        if what == "trees":
            entry, = body["tree"]
            return {"status": 201, "body": {"sha": self.tree(dict(self.trees[self.before], **{entry["path"]: self.written}))}}
        self.made = {"sha": self.MADE, "message": body["message"], "tree": {"sha": body["tree"]},
                     "parents": [{"sha": sha} for sha in body["parents"]]}
        return {"status": 201, "body": self.made}


class Apply(unittest.TestCase):
    def setUp(self):
        read_json = steps.read_json
        pinned = unittest.mock.patch.object(apply_step.steps, "read_json", lambda root, path: written_for(
            read_json(root, path)) if path.endswith("harness.json") else read_json(root, path))
        pinned.start()
        self.addCleanup(pinned.stop)

    def go(self, environ=None, record=RECORD, job=None, mint_refuses=None, revoked=True, result=None, a_job=None,
           advice=None, linked=False, linked_folder=False, run_name=NAME, item=ITEM, tokens=None):
        calls = {"minted": [], "revoked": 0, "job": [], "granted": [], "keys": [], "work": []}
        real_from_key, real_job = identity.from_key, apply_step.apply.job

        def from_key(app, repo, wanted, key, now, connect):
            calls["minted"].append((app["name"], wanted))
            calls["keys"].append(key)
            if key is None:     # an absent key is refused by the port itself, before any request
                return real_from_key(app, repo, wanted, key, now, connect)
            if mint_refuses:
                raise identity.Refused(mint_refuses)

            def revoke():
                calls["revoked"] += 1
                return revoked
            # Each mint its own transport, the first the reads': a write through the wrong token is seen.
            if tokens:
                return tokens[len(calls["minted"]) - 1], revoke
            return "the read transport" if len(calls["minted"]) == 1 else "minted %d" % len(calls["minted"]), revoke

        def recorded(admit, result, read_, write, mint, role, config, now, held=None, work=None):
            calls["job"].append((admit, result, config))
            calls["work"].append(work)
            if tokens:      # the transports of each mint, the reads' first, which the real job is driven through
                return real_job(admit, result, read_, write, mint, role, config, now, held, work)
            if a_job:
                return a_job(admit, result, read_, write, mint, role, config, now, held)
            return job(admit) if job else apply_step._ended(admit["run"], admit["release"], (None, None))
        def find(*a):
            if record is github.Unanswered:
                raise github.Unanswered("no answer")
            return copy.deepcopy(record)
        env = {"RELEASE": RELEASE, "NEEDS": NEEDS, "PR_REVIEW_APP_KEY": "k", "RUN_DIGEST": "sha256:" + "0" * 64,
               "GITHUB_RUN_ID": "4242"}
        if isinstance(advice, dict):
            env["ADVICE_DIGESTS"] = json.dumps({n[len("handed."):]: d for n, d in advice.items() if n.startswith("handed.")})
            advice = {n: d for n, d in advice.items() if not n.startswith("handed.")}
        env.update(environ or {})
        # The pr-review App as the Maintainer expands it for the re-read (decision 0054): every read apply names, at read.
        def granted(app, needs, names, kind):
            calls["granted"].append((tuple(names), kind))
            return {needs[n]["permission"]: "read" for n in names if "permission" in needs.get(n, {})}
        with tempfile.TemporaryDirectory() as d, \
                unittest.mock.patch.object(identity, "from_key", from_key), \
                unittest.mock.patch.object(identity, "granted", granted), \
                unittest.mock.patch.object(passes, "find", find), \
                unittest.mock.patch.object(apply_step.apply, "job", recorded):
            if result is not None:
                folder = "real" if linked_folder else "result"
                os.mkdir(os.path.join(d, folder))
                pathlib.Path(d, "elsewhere.json" if linked else folder + "/result.json").write_bytes(result)
                if linked:
                    os.symlink(os.path.join(d, "elsewhere.json"), os.path.join(d, "result", "result.json"))
                if linked_folder:
                    os.symlink(os.path.join(d, "real"), os.path.join(d, "result"))
            if isinstance(advice, dict):
                os.mkdir(os.path.join(d, "advice"))
                for name, data in advice.items():
                    if data is None:
                        os.mkfifo(os.path.join(d, "advice", name))     # a file that would never end, were it waited on
                    else:
                        pathlib.Path(d, "advice", name).write_bytes(data)
            folders = ["result", "applied"] + ["advice"] * (advice is not None)
            code, printed = ran(apply_step.step, [run_name, item, PASS] + folders,
                                {k: v for k, v in env.items() if v is not None}, d)
            folder = pathlib.Path(d, "applied")
            ended = json.loads((folder / "outcome.json").read_text()) if (folder / "outcome.json").is_file() else None
            calls["applied"] = json.loads((folder / "applied.json").read_text()) if ended is not None else None
        return code, printed, ended, calls

    def test_apply_records_what_it_took_of_each_advisory_result(self):  # decision 0224
        # Each advisory Lens's Result is taken by the digest handed on, and held to the admitted Run; the
        # record says, for each Lens with a reader, why it was not shown: here, of an item not read again.
        astra = advice_of("astra")
        code, printed, ended, calls = self.go(advice=dict(files("astra", astra), **files("kimi", advice_of("kimi"))))
        self.assertEqual((code, ended["outcome"]), (0, None), printed)
        held = [{"lens": "astra", "code": "item_not_read"}, {"lens": "kimi", "code": "item_not_read"}]
        self.assertEqual(calls["applied"]["advisory"], held)
        for given, code_ in ((files("astra", astra, "sha256:" + "0" * 64), "advice_digest_differs"),
                             ({"advice.astra.json": astra}, "advice_no_digest"), ({}, "advice_missing"),
                             ({"handed.astra": files("astra", astra)["handed.astra"]}, "advice_not_delivered"),
                             (files("astra", advice_of("astra", content="sha256:" + "0" * 64)), "advice_not_the_content"),
                             (files("astra", astra, 7), "advice_no_digest"),
                             (files("astra", b"{not json"), "advice_invalid"),
                             (files("astra", advice_of("astra", run="r_01JA00")), "advice_not_the_runs"),
                             (files("astra", advice_of("kimi")), "advice_not_the_lens"),
                             (files("astra", astra.ljust(apply_step.advice_.LARGEST)), "item_not_read"),
                             (files("astra", astra.ljust(apply_step.advice_.LARGEST + 1)), "advice_too_large"),
                             (dict(files("astra", astra), **{"advice.astra.json": None}), "advice_not_delivered")):
            code, printed, ended, calls = self.go(advice=dict(given, **files("kimi", advice_of("kimi"))))
            self.assertEqual(calls["applied"]["advisory"], [{"lens": "astra", "code": code_},
                                                            {"lens": "kimi", "code": "item_not_read"}], code_)
        # No folder, no field: nothing was downloaded to take; nor for a Run of an Intent no advisory Lens reads.
        # A fault no one foresaw in one Result is that Lens's alone, and the Run's record stands.
        held_ = apply_step.advice_.held
        with unittest.mock.patch.object(apply_step.advice_, "held",
                                        lambda data, *a: held_(data, *a) if b"kimi" in data else 1 / 0):
            code, printed, ended, calls = self.go(advice=dict(files("astra", astra), **files("kimi", advice_of("kimi"))))
        self.assertEqual(calls["applied"]["advisory"], [{"lens": "astra", "code": "advice_invalid"}, held[1]])
        self.assertEqual((code, ended["outcome"]), (0, None), printed)
        # Only a Lens advice/1 can name is recorded, and no more than applied/1 holds.
        harness = json.loads((ROOT / "config" / "harness.json").read_text())
        many = ["kimi2", "deep-seek"] + ["kimi" + "x" * n for n in range(10)]
        harness = dict(harness, advisory=["astra"] + many, readers=dict(
            harness["readers"], **{lens: harness["readers"]["kimi"] for lens in many}))
        read_json = steps.read_json
        with unittest.mock.patch.object(apply_step.steps, "read_json",
                                        lambda root, path: harness if path.endswith("harness.json") else read_json(root, path)):
            code, printed, ended, calls = self.go(advice=files("astra", astra))
        self.assertEqual(calls["applied"]["advisory"], [{"lens": "astra", "code": "item_not_read"}] + [
            {"lens": "kimi" + "x" * n, "code": "advice_missing"} for n in range(7)], printed)
        harness = dict(harness, advisory=["kimi", "astra"])   # in the configuration's order, not the alphabet's
        with unittest.mock.patch.object(apply_step.steps, "read_json",
                                        lambda root, path: harness if path.endswith("harness.json") else read_json(root, path)):
            code, printed, ended, calls = self.go(advice=files("astra", astra))
        self.assertEqual([shown["lens"] for shown in calls["applied"]["advisory"]], ["kimi", "astra"])
        for advice in (None, "absent"):
            code, printed, ended, calls = self.go(advice=advice)
            self.assertNotIn("advisory", calls["applied"], advice)
        admitted = apply_step.apply.admitted
        with unittest.mock.patch.object(apply_step.apply, "admitted", lambda *a: dict(admitted(*a), intent="fix-findings")):
            code, printed, ended, calls = self.go(advice=files("astra", astra))
        self.assertNotIn("advisory", calls["applied"])

    def test_apply_reads_the_rubric_only_for_a_reviewing_run(self):  # issue 2575, decision 0062
        rubric = json.loads((ROOT / "config" / "rubric-pr-review.json").read_text())
        code, printed, ended, calls = self.go()
        (_, _, config), = calls["job"]
        self.assertEqual((code, config["rubric"]), (0, rubric), printed)
        admitted = apply_step.apply.admitted
        with unittest.mock.patch.object(apply_step.apply, "admitted",
                                        lambda *a: dict(admitted(*a), intent="adjudicate-findings")):
            code, printed, ended, calls = self.go()
        (_, _, config), = calls["job"]
        self.assertEqual((code, config["rubric"]), (0, None), printed)
        # A Run of a Role with no rubric file, one that opens, still writes its outcome.
        opening = dict(records.named(NAME), role="qa-lead", intent="open-pull-request")
        with unittest.mock.patch.object(apply_step.read_, "asked", lambda *a: opening):
            code, printed, ended, calls = self.go({"QA_LEAD_APP_KEY": "q"})
        self.assertEqual((code, ended["outcome"]), (0, "superseded"), printed)
        # A review whose rubric cannot be read writes nothing: the outcome step ends it `environment`.
        read_json = apply_step.steps.read_json

        def unreadable(root, path):
            if path.endswith("rubric-pr-review.json"):
                raise apply_step.Stop("file_unreadable")
            return read_json(root, path)
        with unittest.mock.patch.object(apply_step.steps, "read_json", unreadable):
            code, printed, ended, calls = self.go()
        self.assertEqual((code, printed.strip(), ended, calls["job"], calls["revoked"]),
                         (1, "file_unreadable", None, [], 1))

    def test_apply_lets_a_review_handed_the_reads_adopt_only_the_findings_of_each_result_held(self):  # issue 1931
        astra, kimi = advice_of("astra"), advice_of("kimi")
        both = dict(files("astra", astra), **files("kimi", kimi))
        harness = json.loads((ROOT / "config" / "harness.json").read_text())
        read_json = steps.read_json

        def adoptable(over, advice=both, admitted=None):
            given = dict(harness, **over)
            with unittest.mock.patch.object(apply_step.steps, "read_json", lambda root, path:
                                            given if path.endswith("harness.json") else read_json(root, path)), \
                    unittest.mock.patch.object(apply_step.apply, "admitted", admitted or apply_step.apply.admitted):
                code, printed, ended, calls = self.go(advice=advice)
            (_, _, config), = calls["job"]
            return config["adoptable"]
        ids = lambda data: {f["id"] for f in json.loads(data)["findings"]}
        self.assertTrue(ids(astra))
        self.assertEqual(adoptable({"advisory_hand_over": True}), {"astra": ids(astra), "kimi": ids(kimi)})
        # A Result not held gives nothing to adopt.
        self.assertEqual(adoptable({"advisory_hand_over": True}, dict(files("astra", astra, "sha256:" + "0" * 64),
                                                                      **files("kimi", kimi))), {"kimi": ids(kimi)})
        # With the reads not handed over, or of another Intent's Run, nothing may be adopted through an annotation.
        for over in ({"advisory_hand_over": False}, {"advisory_hand_over": 1}, {}):
            self.assertEqual(adoptable(over), {}, over)
        admitted = apply_step.apply.admitted
        self.assertEqual(adoptable({"advisory_hand_over": True},
                                   admitted=lambda *a: dict(admitted(*a), intent="fix-findings")), {})

    def test_apply_takes_each_advisory_result_by_the_digest_handed_on_not_the_file_beside_it(self):  # issue 934
        # The Engine's step could write the folder before its upload: a Result and a digest beside it replaced together
        # are refused, and a Result with no digest handed on is not held, whatever the folder holds.
        astra, other = advice_of("astra"), advice_of("astra", findings=[])
        beside = lambda data: {"advice.astra.json": data,
                               "advice.astra.sha256": ("sha256:" + hashlib.sha256(data).hexdigest() + "\n").encode()}
        handed = {"handed.astra": files("astra", astra)["handed.astra"]}
        stale = dict(beside(astra), **handed, **{"advice.astra.sha256": beside(other)["advice.astra.sha256"]})
        for folder, want in ((dict(beside(astra), **handed), "item_not_read"), (stale, "item_not_read"),
                             (dict(beside(other), **handed), "advice_digest_differs"), (beside(astra), "advice_no_digest")):
            code, printed, ended, calls = self.go(advice=folder)
            self.assertEqual(calls["applied"]["advisory"][0], {"lens": "astra", "code": want}, printed)
        # Only a JSON object of at most 4,096 characters is read; anything else hands on none.
        # Nesting too deep raises RecursionError on 3.9 but parses on 3.12, so "deep" stands for it on every Python.
        both = dict(files("astra", astra), **files("kimi", advice_of("kimi")))
        whole = json.dumps({n[len("handed."):]: d for n, d in both.items() if n.startswith("handed.")})
        crossed = json.dumps({"astra": json.loads(whole)["kimi"], "kimi": json.loads(whole)["astra"]})
        nan = whole[:-1] + ', "other": NaN}'
        loads = json.loads

        def deep(said, *a, **k):
            if said == "deep":
                raise RecursionError("maximum recursion depth exceeded")
            return loads(said, *a, **k)
        none = "advice_no_digest"
        for said, want in ((whole.ljust(4096), "item_not_read"), (crossed, "advice_digest_differs"), (nan, none),
                           (whole.ljust(4097), none), ("not json", none), ("deep", none), (json.dumps([whole]), none),
                           (None, none)):
            with unittest.mock.patch.object(apply_step.json, "loads", deep):
                code, printed, ended, calls = self.go(advice=both, environ={"ADVICE_DIGESTS": said})
            self.assertEqual((code, calls["applied"]["advisory"]), (0, [{"lens": "astra", "code": want},
                                                                       {"lens": "kimi", "code": want}]), said)

    def test_apply_tells_advice_withheld_and_a_failed_dependency_apart(self):  # issue 1848
        astra, kimi = advice_of("astra"), advice_of("kimi")
        handed = lambda lens, data: {"handed." + lens: files(lens, data)["handed." + lens]}
        no_digest, not_delivered, missing = "advice_no_digest", "advice_not_delivered", "advice_missing"
        # A Result with no digest handed on, and a digest whose Result did not come, are each told by a code.
        for folder, want in (({"advice.astra.json": astra, "advice.kimi.json": kimi}, [no_digest, no_digest]),
                             (dict(handed("astra", astra), **handed("kimi", kimi)), [not_delivered, not_delivered]),
                             (dict(handed("astra", astra), **{"advice.kimi.json": kimi}), [not_delivered, no_digest]),
                             (handed("kimi", kimi), [missing, not_delivered])):
            code, printed, ended, calls = self.go(advice=folder)
            self.assertEqual((code, [a["code"] for a in calls["applied"]["advisory"]]), (0, want), printed)
        # Digests handed on with no folder downloaded: the record still names each Lens, by what was handed on for it.
        said = json.dumps({"astra": files("astra", astra)["handed.astra"], "other": "sha256:" + "0" * 64})
        code, printed, ended, calls = self.go(advice="absent", environ={"ADVICE_DIGESTS": said})
        self.assertEqual((code, calls["applied"]["advisory"]), (0, [{"lens": "astra", "code": not_delivered},
                                                                   {"lens": "kimi", "code": missing}]), printed)
        # Neither a folder nor a digest of a Lens asked for leaves no field, as where no reader was asked.
        for said in (json.dumps({"other": "sha256:" + "0" * 64}), json.dumps({"astra": 7}), "{}", None):
            code, printed, ended, calls = self.go(advice="absent", environ={"ADVICE_DIGESTS": said})
            self.assertNotIn("advisory", calls["applied"], said)
        # After a job that failed nothing is read with a key, held or shown: each Lens of a review says so.
        failed = [{"lens": "astra", "code": "dependency_failed"}, {"lens": "kimi", "code": "dependency_failed"}]
        both = dict(files("astra", astra), **files("kimi", kimi))
        for needs in (json.dumps({"run": {"result": "failure"}, "verify": {"result": "skipped"}}),
                      json.dumps({"run": {"result": "success"}, "verify": {"result": "failure"}}), "not json"):
            for advice in (both, "absent"):
                code, printed, ended, calls = self.go({"NEEDS": needs}, advice=advice)
                self.assertEqual((code, ended["outcome"], calls["applied"]["advisory"], calls["minted"]),
                                 (0, "environment", failed, []), printed)
            code, printed, ended, calls = self.go({"NEEDS": needs})    # a job given no folder of advice to read
            self.assertNotIn("advisory", calls["applied"])
            fixing = dict(records.named(NAME), intent="fix-findings")
            with unittest.mock.patch.object(apply_step.read_, "asked", lambda *a: fixing):
                code, printed, ended, calls = self.go({"NEEDS": needs}, advice=both)
            self.assertEqual((code, ended["outcome"]), (0, "environment"), printed)
            self.assertNotIn("advisory", calls["applied"])

    def test_apply_shows_each_advisory_result_held_as_its_own_neutral_check_run(self):  # decision 0224
        # Of the content admitted, read again, each Result held is shown through one token of the check run's write
        # alone, revoked after, by the effects port; the record keeps each check run's key, and the outcome stands.
        shows, content = [], [CONTENT]

        def reread_item(transport, config, number, now, clock, record=None):
            return {"content_id": content[0]}, HEAD, [], {}

        def job(admit, result, read_, write, mint, role, config, now, held):
            read_()
            return apply_step._ended(admit["run"], admit["release"], (None, None))

        def write(transport, item, head, run, lens, result, login):
            shows.append((transport, item["number"], head, run, lens, effects.advice.shown(result)["title"], login))
            handed.append((lens, result))
            return backs.pop(0) if backs else {"state": "applied", "key": "CR_" + lens}
        both = dict(files("astra", advice_of("astra")), **files("kimi", advice_of("kimi", off_change=0)))
        backs, handed = [], []
        with unittest.mock.patch.object(apply_step.reread, "item", reread_item), \
                unittest.mock.patch.object(effects, "advisory_write", write):
            code, printed, ended, calls = self.go(advice=both, a_job=job)
            # Each is handed the whole Result held, never an output built of it.
            self.assertEqual(handed, [(lens, json.loads(both["advice.%s.json" % lens])) for lens in ("astra", "kimi")])
            self.assertEqual((code, ended["outcome"]), (0, None), printed)
            self.assertEqual(calls["applied"]["advisory"], [{"lens": "astra", "code": "shown", "key": "CR_astra"},
                                                            {"lens": "kimi", "code": "shown", "key": "CR_kimi"}])
            # The record holds each key as applied/1 does, and no key in words.
            schema = shared.SCHEMAS["applied"]
            self.assertEqual(validate(calls["applied"], schema, schemas=shared.SCHEMAS), [])
            worded = copy.deepcopy(calls["applied"])
            worded["advisory"][0]["key"] = "the check run's node id"
            self.assertNotEqual(validate(worded, schema, schemas=shared.SCHEMAS), [])
            # Each Lens's check run shows its own Result, as `advice.shown` builds it.
            self.assertEqual(shows, [("minted 2", 42, HEAD, RUN, lens, "completed: 0 blocking, 1 major, 0 minor, 0 info; "
                                      "%d off the change" % off, "combsmith-sf-pr-review[bot]")
                                     for lens, off in (("astra", 1), ("kimi", 0))])
            # Each code a record holds of advice is applied/1's, an earlier Release's held among them.
            for code_ in ("held", "item_not_read", "superseded", "out_of_time", "token_not_minted", "not_written",
                          "not_read_back", "token_not_revoked"):
                given = dict(calls["applied"], advisory=[{"lens": "astra", "code": code_}])
                self.assertEqual(validate(given, schema, schemas=shared.SCHEMAS), [], code_)
            self.assertEqual((calls["granted"][-1], calls["minted"][-1][1], calls["revoked"]),
                             ((("effect:create_check_run",), "effect"), {"checks": "read"}, 2))
            # What the port read back is each Lens's own: sent and not read back, failed, a key no record holds.
            for back, code_ in (({"state": "sent", "key": None}, "not_read_back"), ({"state": "failed"}, "not_written"),
                                ({"state": "failed", "key": "CR_astra"}, "not_written"),
                                ({"state": "applied", "key": "a key"}, "not_read_back"), (None, "not_written"),
                                ({"state": "already_applied", "key": "CR_astra"}, "shown")):
                backs[:] = [back]
                code, printed, ended, calls = self.go(advice=both, a_job=job)
                self.assertEqual(calls["applied"]["advisory"], [{"lens": "astra", "code": code_, "key": "CR_astra"}
                                                                if code_ == "shown" else {"lens": "astra", "code": code_},
                                                                {"lens": "kimi", "code": "shown", "key": "CR_kimi"}], back)
            # A Lens not held is not shown; a content moved, or a Run superseded, shows none.
            shows[:] = []
            code, printed, ended, calls = self.go(advice=files("kimi", advice_of("kimi")), a_job=job)
            self.assertEqual([a["code"] for a in calls["applied"]["advisory"]], ["advice_missing", "shown"])
            self.assertEqual([show[4] for show in shows], ["kimi"])
            with unittest.mock.patch.object(apply_step, "SHOWING", -1):     # none begun once the step's time is past
                code, printed, ended, calls = self.go(advice=both, a_job=job)
            self.assertEqual([a["code"] for a in calls["applied"]["advisory"]], ["out_of_time"] * 2)
            content[0] = "sha256:" + "0" * 64
            code, printed, ended, calls = self.go(advice=both, a_job=job)
            self.assertEqual([a["code"] for a in calls["applied"]["advisory"]], ["superseded"] * 2)
            content[0] = CONTENT

            def moved(admit, result, read_, *rest):
                read_()
                return apply_step._ended(admit["run"], admit["release"], ("superseded", "head_moved"))
            code, printed, ended, calls = self.go(advice=both, a_job=moved)
            self.assertEqual([a["code"] for a in calls["applied"]["advisory"]], ["superseded"] * 2)
            self.assertEqual([show[4] for show in shows], ["kimi"])     # none was written since
            self.assertEqual(len(calls["minted"]), 1)     # the reads' token alone: none to write a check run

    def test_apply_shows_advice_in_time_and_through_a_token_it_revokes(self):  # decision 0224
        held = [{"lens": "astra", "code": "held"}, {"lens": "kimi", "code": "advice_missing"},
                {"lens": "deep", "code": "held"}]
        revoked, times, wrote, revokes = [True], [], [], []

        def mint():
            def revoke():
                revokes.append(1)
                return revoked[0]() if callable(revoked[0]) else revoked[0]
            return "t", revoke

        def write(transport, lens):
            wrote.append(lens)
            return {"state": "applied", "key": "CR_" + lens}
        clock = lambda: times.pop(0) if times else 0
        shown = apply_step.show(held, None, mint, write, clock, 10)
        self.assertEqual(shown, [{"lens": "astra", "code": "shown", "key": "CR_astra"}, held[1],
                                 {"lens": "deep", "code": "shown", "key": "CR_deep"}])
        times[:], revokes[:] = [11], []
        self.assertEqual([a["code"] for a in apply_step.show(held, None, mint, write, clock, 10)],
                         ["out_of_time", "advice_missing", "out_of_time"])
        times[:], wrote[:] = [10, 10, 11], []     # none begun once the time is past, and those shown keep their keys
        self.assertEqual(apply_step.show(held, None, mint, write, clock, 10),
                         [{"lens": "astra", "code": "shown", "key": "CR_astra"}, held[1],
                          {"lens": "deep", "code": "out_of_time"}])
        self.assertEqual(wrote, ["astra"])
        self.assertEqual(apply_step.show(held, "item_not_read", mint, write, clock, 10),
                         [{"lens": "astra", "code": "item_not_read"}, held[1], {"lens": "deep", "code": "item_not_read"}])
        self.assertEqual(revokes, [1])      # one token, of the show begun in time; none past the time or skipped

        def refused():
            raise apply_step.identity.Refused("key_unreadable")
        self.assertEqual([a["code"] for a in apply_step.show(held, None, refused, write, clock, 10)],
                         ["token_not_minted", "advice_missing", "token_not_minted"])
        self.assertEqual([a["code"] for a in apply_step.show(held, None, lambda: {}["mint"], write, clock, 10)],
                         ["token_not_minted", "advice_missing", "token_not_minted"])     # nor does a mint that raises
        minted = []
        self.assertEqual(apply_step.show([held[1]], None, lambda: minted.append(1), write, clock, 10), [held[1]])
        self.assertEqual(minted, [])        # nothing held, nothing minted
        revoked[0] = None
        self.assertEqual(apply_step.show(held, None, mint, write, clock, 10),
                         [{"lens": "astra", "code": "token_not_revoked", "key": "CR_astra"}, held[1],
                          {"lens": "deep", "code": "token_not_revoked", "key": "CR_deep"}])
        revoked[0] = lambda: {}["revoked"]      # a revocation that raises is not confirmed
        self.assertEqual(apply_step.show(held, None, mint, write, clock, 10)[0],
                         {"lens": "astra", "code": "token_not_revoked", "key": "CR_astra"})
        raised = lambda transport, lens: 1 / 0 if lens == "astra" else write(transport, lens)
        revoked[0], revokes[:] = True, []
        self.assertEqual([a["code"] for a in apply_step.show(held, None, mint, raised, clock, 10)],
                         ["not_written", "advice_missing", "shown"])
        self.assertEqual(revokes, [1])
        raised = lambda transport, lens: {}["key"] if lens == "astra" else write(transport, lens)
        self.assertEqual([a["code"] for a in apply_step.show(held, None, mint, raised, clock, 10)],
                         ["not_written", "advice_missing", "shown"])
        self.assertEqual(apply_step.show([held[1]], None, refused, write, clock, 10), [held[1]])

    def test_apply_waits_for_its_jobs(self):
        for needs, want in ((json.dumps({"run": {"result": "failure"}, "verify": {"result": "skipped"}}), "run_failed"),
                            (json.dumps({"run": {"result": "success"}, "verify": {"result": "failure"}}),
                             "verify_failed"),
                            ("not json", "needs_unreadable"), (None, "needs_unreadable")):
            code, _, ended, calls = self.go({"NEEDS": needs})
            self.assertEqual((code, ended["outcome"], ended["reason"], calls["minted"]), (0, "environment", want, []),
                             needs)

    def test_apply_says_whether_the_engine_step_started(self):  # issue 757
        # The run job hands on its Engine step's outcome. GitHub skips that step once a step before it failed, as the
        # CLI's install did in the outage: then the Run spent no model, and its outcome says `engine_started` false.
        # The run job hands on its Engine step's outcome, and `apply` is given every job's results and outputs.
        live = (ROOT / ".github" / "workflows" / "run-jobs.yml").read_text()
        for line in ("      engine: ${{ steps.engine.outcome }}\n", "      - name: Run the Engine\n        id: engine\n",
                     "      NEEDS: ${{ toJSON(needs) }}\n"):
            self.assertEqual(live.count(line), 1, line)

        def needs(run_result, engine, verify="skipped"):
            run = {"result": run_result, "outputs": {} if engine is None else {"engine": engine}}
            return json.dumps({"run": run, "verify": {"result": verify, "outputs": {}}})
        for engine, run_result, started in (("skipped", "failure", False), ("failure", "failure", True),
                                            ("cancelled", "cancelled", True), ("success", "failure", True)):
            code, _, ended, calls = self.go({"NEEDS": needs(run_result, engine)})
            self.assertEqual((code, ended["outcome"], ended["reason"], ended.get("engine_started"), calls["minted"]),
                             (0, "environment", "run_failed", started, []), engine)
        # A Run whose run job succeeded reached the Engine, whatever ends it after.
        code, _, ended, _ = self.go({"NEEDS": needs("success", "success", verify="failure")})
        self.assertEqual((ended["reason"], ended.get("engine_started")), ("verify_failed", True))
        code, printed, ended, _ = self.go({"NEEDS": needs("success", "success", verify="success")})
        self.assertEqual((code, ended["outcome"], ended.get("engine_started")), (0, None, True), printed)
        # What does not say the Engine step was skipped, or ran, says nothing: the field is left out, and the Run is read
        # as one that may have reached the model.
        for engine in (None, "", "neutral", 0, True, ["skipped"]):
            code, _, ended, _ = self.go({"NEEDS": needs("failure", engine)})
            self.assertEqual((ended["reason"], "engine_started" in ended), ("run_failed", False), engine)
        odd = json.dumps({"run": {"result": "failure", "outputs": "skipped"}, "verify": {"result": "skipped"}})
        for said in (odd, json.dumps({"run": {"result": "failure"}, "verify": {"result": "skipped"}}), "not json", None):
            code, _, ended, _ = self.go({"NEEDS": said})
            self.assertNotIn("engine_started", ended, said)

    def test_apply_prints_the_reason_the_kernel_gave_when_it_no_longer_admits_the_run(self):  # issue 2316
        def job(admit):
            ended = apply_step._ended(admit["run"], admit["release"], ("superseded", "not_admitted"))
            return dict(ended[0], reasked="mergeable_unreadable"), ended[1]
        code, printed, ended, calls = self.go(job=job)
        self.assertEqual((code, printed, calls["applied"]["reasked"]),
                         (0, "applied, outcome superseded, reasked mergeable_unreadable\n", "mergeable_unreadable"))
        code, printed, _, calls = self.go()
        self.assertEqual((printed, "reasked" in calls["applied"]), ("applied, outcome none\n", False))

    def test_apply_mints_through_the_app_and_key_of_the_runs_role(self):  # issue 838, decision 0035
        both = {"PR_REVIEW_APP_KEY": "k", "QA_LEAD_APP_KEY": "q"}
        code, printed, ended, calls = self.go(both)
        self.assertEqual(([n for n, _ in calls["minted"]], calls["keys"]), (["combsmith-sf-pr-review"], ["k"]), printed)
        opening = dict(records.named(NAME), role="qa-lead", intent="open-pull-request")
        record = copy.deepcopy(RECORD)      # a pass that admitted this Run as qa-lead's, so that it applies
        entry, = [e for e in record["pull_requests"] if e["run"] == RUN]
        entry["decision"]["admit"].update(role="qa-lead", intent="open-pull-request")
        with unittest.mock.patch.object(apply_step.read_, "asked", lambda *a: opening):
            code, printed, ended, calls = self.go(both, record=record)
        self.assertEqual(([n for n, _ in calls["minted"]], calls["keys"]), (["combsmith-sf-qa-lead"], ["q"]), printed)
        (admit, _, config), = calls["job"]
        self.assertEqual((admit["role"], config["app"]["name"]), ("qa-lead", "combsmith-sf-qa-lead"))
        # The apply job holds no qa-lead key until issue 838's part 4: such a Run ends `key_unreadable`, unapplied.
        with unittest.mock.patch.object(apply_step.read_, "asked", lambda *a: opening):
            code, printed, ended, calls = self.go(record=record)
        self.assertEqual((code, ended["outcome"], ended["reason"], calls["keys"], calls["job"]),
                         (0, "environment", "key_unreadable", [None], []), printed)
        # A Role whose App's key the apply job does not hold, or with no App, mints nothing.
        for role in ("reader", "controller", "nobody"):
            with unittest.mock.patch.object(apply_step.read_, "asked", lambda *a: dict(opening, role=role)):
                code, printed, ended, calls = self.go(both)
            self.assertEqual((code, ended["outcome"], ended["reason"], calls["minted"]),
                             (0, "environment", "app_not_in_apply", []), role)

    def opened(self, told=None, raised=None, result=True, a_job=None):
        """The contract writer's opening on issue 7 applied, its issue's read again told `told` or raising `raised`, and
        what it was read with."""
        record, name = an_opening()
        data = (json.dumps(json.loads((ROOT / "examples" / "result.json").read_text())) + "\n").encode()
        asked = []

        def issue(transport, config, number, now, clock, record=None):
            asked.append((transport, number, record))
            if raised is not None:
                raise raised
            return copy.deepcopy(OPENED), [], {"paused": None}, told
        environ = {"QA_LEAD_APP_KEY": "q", "RUN_DIGEST": "sha256:" + hashlib.sha256(data).hexdigest()}
        with unittest.mock.patch.object(apply_step.work, "issue", issue):
            code, printed, ended, calls = self.go(environ, record=record, run_name=name, item=HOME + "#7",
                                                  result=data if result else None, a_job=a_job)
        return code, printed, ended, dict(calls, issue=asked, record=record)

    def test_an_openings_push_goes_through_its_roles_own_app_on_the_branch_its_issue_told(self):  # decision 0219
        # The opening's issue is read again once, through its own App's token of the issue's reads, and `job` is given
        # the branch that read told, the commit admitted, and the Run's own folder to fetch its bundle from.
        told = {"branch": "factory-work/issue-7-1", "branch_head": None, "runs": {"runs": []}}
        seen = []

        def holding(effects, base, transport, repo, fetch=None):
            try:    # the Run's result folder, here one that holds no bundle, never no folder at all
                fetch(shared.BUNDLE_ARTIFACT, "sha256:" + "0" * 64)
            except (apply_step.bundle.NotHandedOver, apply_step.bundle.Unfetched) as err:
                seen.append((base, transport, repo, fetch, type(err)))
            return None

        def a_job(admit, result, read_, write, mint, role, config, now, held=None):
            seen.append(read_())
            seen.append(held({"push_commits": ["e9"]}))
            mint({"contents": "write"})     # the push's token, minted through the same App
            return apply_step._ended(admit["run"], admit["release"], (None, None))
        with unittest.mock.patch.object(apply_step.bundle, "held", holding):
            code, printed, ended, calls = self.opened(told, a_job=a_job)
        self.assertEqual((code, ended["outcome"]), (0, None), printed)
        self.assertEqual(([n for n, _ in calls["minted"]], calls["granted"]),
                         (["combsmith-sf-qa-lead"] * 2, [(apply_step.apply.ISSUE_READS, "read")]))
        self.assertEqual(calls["issue"], [("the read transport", 7, calls["record"])])
        work, = calls["work"]
        self.assertEqual((work["login"], work["reader"], work["branch"], work["branch_head"], work["runs"]),
                         ("combsmith-sf-qa-lead[bot]", "the read transport", told["branch"], None, told["runs"]))
        self.assertTrue(apply_step.apply._given(dict(work, reader=Recording({})), OPENED["item"]), work)
        # Its push and its hold fetch the bundle from the Run's own result folder.
        self.assertIs(work["fetch"], seen[1][3])
        # No diff, and the head is the commit the Run was admitted for, where its push lands and is held to the list.
        facts, head, runs, context, diff = seen[0]
        self.assertEqual((facts["content_id"], head, diff()), (ASKED, BASE_HEAD, b""))
        self.assertEqual((seen[1][:3], seen[1][4], seen[2]),
                         ((BASE_HEAD, "the read transport", HOME), apply_step.bundle.NotHandedOver, None))

    def test_an_opening_is_given_no_work_where_it_has_no_result_or_no_branch_told(self):  # issue 838
        # No Result: the issue is not read before `job`, which refuses the Run unread.
        code, printed, ended, calls = self.opened(result=False)
        self.assertEqual((code, calls["issue"], calls["work"]), (0, [], [None]), printed)
        # No branch told: no work, so `job` refuses a push or an opening, `work_not_given`.
        code, printed, ended, calls = self.opened(None)
        self.assertEqual((code, len(calls["issue"]), calls["work"]), (0, 1, [None]), printed)
        # A pull request's Run is read with the pull request's reads, and given no work.
        data = (json.dumps(json.loads((ROOT / "examples" / "result.json").read_text())) + "\n").encode()
        built = []
        with unittest.mock.patch.object(apply_step.work, "work", lambda *a: built.append(a)):
            code, printed, ended, calls = self.go({"RUN_DIGEST": "sha256:" + hashlib.sha256(data).hexdigest()},
                                                  result=data)
        self.assertEqual((calls["granted"], calls["work"], built), ([(apply_step.apply.READS, "read")], [None], []),
                         printed)

    def test_an_opening_whose_issue_moved_or_went_unread_is_told_apart(self):  # issue 838
        for raised, want in ((reread.facts_.Moved("moved"), ("superseded", "issue_moved")),
                             (github.Unanswered("no answer"), ("environment", "facts_unreadable"))):
            code, printed, ended, calls = self.opened(raised=raised)
            self.assertEqual((code, ended["outcome"], ended["reason"], calls["job"]), (0,) + want + ([],), printed)

    # The author Role's implementing Run on issue 7's draft 11 (I-29), its issue's one read telling the draft's head, and
    # the contract a person approved as that read kept it.
    MOVED = "0a1b2c3d4e5f60718293a4b5c6d7e8f9a0b1c2d3"
    BUNDLE = ("diff --git a/held/x.py b/held/x.py\nnew file mode 100644\nindex 0000000..1111111\n--- /dev/null\n"
              "+++ b/held/x.py\n@@ -0,0 +1 @@\n+x\n").encode()
    PUSH = {"push_commits": [{"bundle": {"artifact": shared.BUNDLE_ARTIFACT,
                                         "digest": "sha256:" + hashlib.sha256(BUNDLE).hexdigest()}}]}

    def implemented(self, head=None, pulled=None, raised=None, ref="factory-work/issue-7-1", onto="main", state="open",
                    draft=True):
        """The Run applied, its issue read again telling draft 11 at `head` on `ref`, or raising `raised`, the draft's
        own read giving `pulled`, `onto`, `state` and `draft`, with what each read was asked."""
        record, name = an_opening("dev-lead", "implement", pull_request=11, branch_head=Reader.DRAFT)
        data = (json.dumps(json.loads((ROOT / "examples" / "result.json").read_text())) + "\n").encode()
        drafts = {11: {"head": {"sha": head or Reader.DRAFT, "ref": ref}, "contract": "approved",
                       "judged": Reader.KEPT[11]}}
        told = {"branch": "factory-work/issue-7-1", "branch_head": None, "runs": {"runs": []}, "drafts": drafts}
        asked, seen = {"issue": [], "pulls": [], "listed": [], "folders": []}, []
        patches, a_job, environ = self.authored("implement", "dev-lead", data, asked, seen)

        def issue(transport, config, number, now, clock, record=None):
            asked["issue"].append((transport, number))
            if raised is not None:
                raise raised
            return copy.deepcopy(OPENED), [], {"paused": None}, copy.deepcopy(told)

        def pull_read(transport, repo, number):
            asked["pulls"].append((transport, repo, number))
            return {"head": {"sha": pulled or head or Reader.DRAFT}, "state": state, "draft": draft,
                    "base": {"sha": BASE_HEAD, "ref": onto, "repo": {"default_branch": "main"}}}
        with contextlib.ExitStack() as stack:
            for patch in patches + [unittest.mock.patch.object(apply_step.work, "issue", issue),
                                    unittest.mock.patch.object(apply_step.pull, "read", pull_read)]:
                stack.enter_context(patch)
            code, printed, ended, calls = self.go(environ, record=record, run_name=name, item=HOME + "#7", result=data,
                                                  a_job=a_job)
        return code, printed, ended, dict(calls, seen=seen, **asked)

    def authored(self, intent: str, author: str, data: bytes, asked: dict, seen: list, role="dev-lead",
                 bundled=None) -> tuple:
        """The patches, `job` and environment of `role`'s Run of `intent`, the Kernel naming `author`: its App and
        manifest, a base list holding `BUNDLE`'s path, and its bundle, that one or `bundled`, from its folder."""
        loaded, read_json = apply_step.configuration.load, apply_step.steps.read_json
        manifest = json.loads((ROOT / "roles" / "qa-lead.json").read_text())
        manifest = dict(manifest, name=role, app="combsmith-sf-" + role,
                        intents=[dict(manifest["intents"][0], name=intent, permitted_effects=["push_commits"])])

        def load(*a):
            config = loaded(*a)
            app = dict(config["apps"]["qa-lead"], name="combsmith-sf-" + role,
                       key={"environment": apply_step.ENVIRONMENT, "secret": "DEV_LEAD_APP_KEY"})
            return dict(config, apps=dict(config["apps"], **{role: app}),
                        kernel=dict(config["kernel"], author_role=author))

        def listed_at(transport, repo, sha):
            # The base holds the pushed path on its list; the head, which a Role pushed, does not.
            asked["listed"].append((transport, repo, sha))
            return (["held/**"] if sha == BASE_HEAD else ["elsewhere/**"]), None

        def a_job(admit, result, read_, write, mint, role, config, now, held=None):
            seen.append(read_())
            seen.append(held(self.PUSH))
            return apply_step._ended(admit["run"], admit["release"], (None, None))

        def fetched_from(base, folder):
            asked["folders"].append(folder)
            return lambda artifact, digest: self.BUNDLE if bundled is None else bundled
        patches = [unittest.mock.patch.object(apply_step.configuration, "load", load),
                   unittest.mock.patch.object(apply_step.steps, "read_json", lambda root, path: copy.deepcopy(manifest)
                                              if path == "roles/%s.json" % role else read_json(root, path)),
                   unittest.mock.patch.object(apply_step.bundle.rules, "listed_at", listed_at),
                   unittest.mock.patch.object(apply_step.bundle, "fetched_from", fetched_from)]
        return patches, a_job, {"DEV_LEAD_APP_KEY": "d", "RUN_DIGEST": "sha256:" + hashlib.sha256(data).hexdigest()}

    def test_an_implementing_runs_push_lands_on_its_draft_held_at_the_drafts_base(self):  # I-29, decision 0188
        code, printed, ended, calls = self.implemented()
        self.assertEqual((code, ended["outcome"]), (0, None), printed)
        # Through the author's own App, granted the issue's reads, and its issue read once for all of it.
        self.assertEqual(([n for n, _ in calls["minted"]], calls["granted"]),
                         (["combsmith-sf-dev-lead"], [(apply_step.apply.ISSUE_READS, "read")]))
        self.assertEqual(calls["issue"], [("the read transport", 7)])
        # Its work is the draft's branch, head and approved contract as that one read told them.
        work, = calls["work"]
        self.assertEqual((work["login"], work["reader"], work["branch"], work["branch_head"], work["judged"]),
                         ("combsmith-sf-dev-lead[bot]", "the read transport", "factory-work/issue-7-1", Reader.DRAFT,
                          Reader.KEPT[11]))
        self.assertEqual((work["fetch"]("result", "any"), calls["folders"]), (self.BUNDLE, ["result"]))
        # The push's parent is the draft's head; it is held to the list at the draft's base, never at that head.
        facts, head, runs, context, diff = calls["seen"][0]
        self.assertEqual((head, diff()), (Reader.DRAFT, b""))
        self.assertEqual((calls["pulls"], calls["listed"]),
                         ([("the read transport", HOME, 11)], [("the read transport", HOME, BASE_HEAD)]))
        self.assertEqual(calls["seen"][1], ("item", "push_protected"))

    def test_an_implementing_run_whose_draft_or_issue_moved_is_told_apart(self):  # I-29
        # The parent is the head the one read told, even where it moved from the one admitted, which `job` refuses.
        code, printed, ended, calls = self.implemented(head=self.MOVED)
        self.assertEqual((code, calls["seen"][0][1], calls["work"][0]["branch_head"]), (0, self.MOVED, self.MOVED),
                         printed)
        # A draft whose own read shows another head, a base retargeted from the default branch, or one closed or
        # marked ready, is a head that moved.
        for over in ({"pulled": self.MOVED}, {"onto": "factory-work/issue-7-2"},
                     {"state": "closed"}, {"draft": False}):
            code, printed, ended, calls = self.implemented(**over)
            self.assertEqual((code, ended["outcome"], ended["reason"]), (0, "superseded", "head_moved"), (printed, over))
        # One the read did not choose, or read short, is given no work, which `job` refuses (decision 2625).
        code, printed, ended, calls = self.implemented(head=self.MOVED, pulled=Reader.DRAFT, ref="factory-work/issue-8-1")
        self.assertEqual((code, ended["outcome"], calls["work"], calls["seen"][0][1]), (0, None, [None], Reader.DRAFT),
                         printed)
        # An issue that moved under its own read stays one.
        code, printed, ended, calls = self.implemented(raised=reread.facts_.Moved("moved"))
        self.assertEqual((code, ended["outcome"], ended["reason"], calls["listed"]),
                         (0, "superseded", "issue_moved", []), printed)

    # The author Role's fix on pull request 42, which the Factory opened for issue 41, admitted on two Lens gates at the
    # head its pass read the facts at (issue 2572).
    FIXED = "factory-work/issue-41-2"

    def fixed(self, head=HEAD, pulled=None, onto="main", state="open", draft=False, read_head=HEAD, number=42,
              author="dev-lead", intent="fix-findings", result="result.json", role="dev-lead", bundled=None, facts=None,
              tokens=None):
        """The fix of `role` applied: its pull request read again at `head` telling `number`, its own read giving
        `pulled`, `onto`, `state` and `draft`, its pass entry `read_head`. With `tokens`, each mint's transport, the real
        job applies `bundled` on `facts`."""
        record = copy.deepcopy(RECORD)
        entry = record["pull_requests"][0]
        entry["decision"].update(state="addressing", reason="findings_open", evidence=["PRRT_kw14"], attention="working")
        entry["decision"]["admit"] = dict(entry["decision"]["admit"], role=role, intent=intent)
        if read_head is not None:
            entry["read_head"] = read_head
        assert not shared.errors(record, "pass"), shared.errors(record, "pass")
        name = "sf %s#42 %s %s %s %s" % (HOME, intent, role, CONTENT, RUN)
        said = result if isinstance(result, dict) else json.loads((ROOT / "examples" / result).read_text())
        data = (json.dumps(said) + "\n").encode()
        telling = {"branch": self.FIXED, "branch_head": head, "runs": {"runs": []}, "judged": None, "number": number,
                "facts": {"opened_for": 41, "acceptance": None, "complete": {"acceptance": True}}}
        asked, seen = {"item": [], "pulls": [], "listed": [], "folders": []}, []
        patches, a_job, environ = self.authored(intent, author, data, asked, seen, role, bundled)

        def item(transport, config, number_, now, clock, record=None, told=None):
            asked["item"].append((transport, number_, told is not None))
            if told is not None:
                told.update(copy.deepcopy(telling))
            return facts or {"content_id": CONTENT}, head, [], {"paused": False}

        def pull_read(transport, repo, number_):
            asked["pulls"].append((transport, repo, number_))
            return {"head": {"sha": pulled or head}, "state": state, "draft": draft,
                    "base": {"sha": BASE_HEAD, "ref": onto, "repo": {"default_branch": "main"}}}

        with contextlib.ExitStack() as stack:
            for patch in patches + [unittest.mock.patch.object(apply_step.reread, "item", item),
                                    unittest.mock.patch.object(apply_step.pull, "read", pull_read)]:
                stack.enter_context(patch)
            code, printed, ended, calls = self.go(environ, record=record, run_name=name, result=data, a_job=a_job, tokens=tokens)
        return code, printed, ended, dict(calls, seen=seen, **asked)

    def test_a_fixs_push_lands_on_its_pull_requests_head_held_at_its_base(self):  # issue 2572
        code, printed, ended, calls = self.fixed()
        self.assertEqual((code, ended["outcome"]), (0, None), printed)
        # Through the author's own App, granted a pull request's reads and the grant its push reads, its pull request
        # read again once for all of it.
        self.assertEqual(([n for n, _ in calls["minted"]], calls["granted"]),
                         (["combsmith-sf-dev-lead"], [(apply_step.apply.FIX_READS, "read")]))
        self.assertEqual(apply_step.apply.FIX_READS, apply_step.apply.READS + apply_step.apply.GRANT_READS)
        self.assertEqual(calls["item"], [("the read transport", 42, True)])
        # Its work is the pull request's branch and head as that one read told them, its bundle the Run's own.
        work, = calls["work"]
        self.assertEqual((work["login"], work["reader"], work["branch"], work["branch_head"], work["judged"]),
                         ("combsmith-sf-dev-lead[bot]", "the read transport", self.FIXED, HEAD, None))
        self.assertEqual((work["fetch"]("result", "any"), calls["folders"]), (self.BUNDLE, ["result"]))
        # The push is held to the list at the pull request's base, read once more at the hold, never at its head.
        self.assertEqual(calls["seen"][0][1], HEAD)
        self.assertEqual((calls["pulls"], calls["listed"]),
                         ([("the read transport", HOME, 42)], [("the read transport", HOME, BASE_HEAD)]))
        self.assertEqual(calls["seen"][1], ("item", "push_protected"))

    def test_an_allowed_fix_moves_its_pull_requests_branch_from_its_head(self):  # issue 2755
        from adapters import base, rules
        from harness import apply, push
        from tests import test_apply
        from tests.test_harness import granting
        bundled = test_apply.newly("added.txt", "new").encode()
        shown = [apply.finding_id("pr-review", {"type": "thread", "key": "PRRT_kw14"})]
        result = test_apply.result(run=RUN, release=RELEASE, findings=[], coverage=[], shown=test_apply.showing(*shown),
                                   dispositions=[{"finding": shown[0], "proposal": {"outcome": "fixed"}}],
                                   effects={"push_commits": [test_apply.push_effect(bundled)]})
        facts = test_apply.the_facts(content_id=CONTENT, threads=[support.thread("PRRT_kw14")])

        def applied(head):
            # The job's and the push's own checks run, on reads stood in for; the Kernel asked again is test_apply's.
            live, reading, reads = Branch(head), Branch(head), []
            with unittest.mock.patch.object(apply, "_superseded", lambda *a: None), \
                    unittest.mock.patch.object(base, "on_default", lambda *a: ("neither", BASE_HEAD)), \
                    unittest.mock.patch.object(rules, "workflows_at", lambda *a: ({}, None)), granting(reads):
                self.assertEqual(push._home(), {"repo": HOME, "branch": "main"})
                code, printed, ended, calls = self.fixed(result=result, bundled=bundled, facts=facts, tokens=[reading, live])
            self.assertEqual(code, 0, printed)
            # No git data request is sent by the token it read with.
            self.assertEqual(reading.asked, [])
            return live, ended, calls, [r[1:] for r in reads if r[0] == "check_suites"], reading
        live, ended, calls, suites, reading = applied(HEAD)
        self.assertEqual((ended["outcome"], ended["reason"]), (None, None), calls["applied"])
        # The grant is read through the read token, at the base and at the head its Decision was made on.
        self.assertEqual(suites, [(reading, HOME, BASE_HEAD), (reading, HOME, HEAD)])
        # One ref is written, the pull request's own branch, moved without force to a commit whose one parent is the head.
        refs = [(method, path, body) for method, path, body in live.asked if method != "GET" and "/git/ref" in path]
        self.assertEqual(refs, [("PATCH", "/repos/%s/git/refs/heads/%s" % (HOME, self.FIXED),
                                 {"sha": Branch.MADE, "force": False})])
        self.assertEqual([body["parents"] for method, path, body in live.asked
                          if method == "POST" and path.endswith("/git/commits")], [[HEAD]])
        self.assertEqual([(e["type"], e["state"], e["key"], e["branch"]) for e in calls["applied"]["effects"]],
                         [("push_commits", "applied", Branch.MADE, self.FIXED)])
        # A branch that no longer stands at that head is written nothing.
        live, ended, _, _, _ = applied(Apply.MOVED)
        self.assertEqual((ended["outcome"], {method for method, _, _ in live.asked}), ("superseded", {"GET"}))

    def test_the_contract_writers_fix_is_granted_no_push_read(self):  # issue 2755
        # Were the contract writer the author Role, `work.fixing` gives its fix no work, so its token asks a pull
        # request's reads alone; it is told as a fix is, and its head is still held to its Decision's.
        writer = {"author": "qa-lead", "role": "qa-lead"}
        code, printed, ended, calls = self.fixed(**writer)
        self.assertEqual((code, ended["outcome"], calls["work"]), (0, None, [None]), printed)
        self.assertEqual(calls["granted"], [(apply_step.apply.READS, "read")])
        self.assertEqual(calls["item"], [("the read transport", 42, True)])
        code, printed, ended, calls = self.fixed(head=Apply.MOVED, **writer)
        self.assertEqual((code, ended["outcome"], ended["reason"], calls["job"]), (0, "superseded", "head_moved", []),
                         printed)

    def test_a_fix_whose_pull_request_moved_is_superseded(self):  # issue 2572
        # A head not the one its pass read the facts at, or a pass entry that names none, moved since the Decision.
        for over in ({"head": Apply.MOVED}, {"read_head": Apply.MOVED}, {"read_head": None},
                     {"head": Apply.MOVED, "result": "result.failed.json"}):
            code, printed, ended, calls = self.fixed(**over)
            self.assertEqual((code, ended["outcome"], ended["reason"], calls["job"]), (0, "superseded", "head_moved", []),
                             (printed, over))
        # One whose own read at the hold shows another head, a base retargeted from the default branch, or one closed or
        # turned back to a draft, is a head that moved.
        for over in ({"pulled": Apply.MOVED}, {"onto": "factory-work/issue-41-3"}, {"state": "closed"}, {"draft": True}):
            code, printed, ended, calls = self.fixed(**over)
            self.assertEqual((code, ended["outcome"], ended["reason"]), (0, "superseded", "head_moved"), (printed, over))
        # A read that told another pull request's number gives no work, which `job` refuses (decision 2625).
        code, printed, ended, calls = self.fixed(number=43)
        self.assertEqual((code, ended["outcome"], calls["work"]), (0, None, [None]), printed)
        # Another Role's Run of the same name is no fix: read again as a review is, told nothing, given no work.
        code, printed, ended, calls = self.fixed(author="qa-lead")
        self.assertEqual((code, calls["item"], calls["work"]), (0, [("the read transport", 42, False)], [None]), printed)
        # Nor is the author Role's Run of another Intent: minted a pull request's reads alone, told nothing.
        code, printed, ended, calls = self.fixed(intent="adjudicate-findings")
        self.assertEqual((code, calls["granted"], calls["item"]),
                         (0, [(apply_step.apply.READS, "read")], [("the read transport", 42, False)]), printed)

    def test_apply_reads_with_reads(self):
        code, printed, ended, calls = self.go()
        self.assertEqual((code, ended["outcome"]), (0, None), printed)
        (name, wanted), = calls["minted"]
        self.assertEqual((name, set(wanted.values())), ("combsmith-sf-pr-review", {"read"}))
        # Its token is asked for apply's reads, as reads, and nothing else.
        self.assertEqual(calls["granted"], [(apply_step.apply.READS, "read")])
        (admit, result, config), = calls["job"]
        self.assertEqual((admit["run"], admit["content_id"], result), (RUN, CONTENT, None))
        self.assertEqual((config["github_run"], config["app"]["name"]), ("4242", "combsmith-sf-pr-review"))
        self.assertEqual(config["kernel"]["lifecycle"], json.loads((ROOT / "lifecycle" / "pull_request.json").read_text()))
        # The reviewers a Finding may be adopted from are the ones the configuration names advisory (decision 0145).
        self.assertEqual(config["advisory"], written_for(json.loads((ROOT / "config" / "harness.json").read_text()))["advisory"])
        self.assertTrue(config["advisory"])
        # The Task's diff is built again cut at the Kernel's own bound, as the read step's Task was (issue 327).
        defaults = json.loads((ROOT / "config" / "defaults.json").read_text())
        self.assertEqual(config["max_diff_characters"], defaults["limits"]["max_diff_characters"])
        # A read token GitHub did not revoke ends the Run the Factory's; a mint refused ends it so too, nothing read.
        self.assertEqual(self.go(revoked=False)[2]["reason"], "token_not_revoked")
        code, _, ended, calls = self.go(mint_refuses="read_not_granted")
        self.assertEqual((ended["outcome"], ended["reason"], calls["job"]), ("environment", "read_not_granted", []))
        # The Result is the one `run` reported, by its digest, and none of other bytes.
        data = (json.dumps(json.loads((ROOT / "examples" / "result.json").read_text())) + "\n").encode()
        digest = "sha256:" + hashlib.sha256(data).hexdigest()
        _, _, _, calls = self.go({"RUN_DIGEST": digest}, result=data)
        self.assertEqual(calls["job"][0][1], json.loads(data))
        _, _, _, calls = self.go(result=data)
        self.assertIsNone(calls["job"][0][1])
        # No more of the file is read than a Result may be (decision 1953): one of the most bytes is taken.
        most = data.ljust(shared.RESULT_LARGEST)
        _, _, _, calls = self.go({"RUN_DIGEST": "sha256:" + hashlib.sha256(most).hexdigest()}, result=most)
        self.assertEqual(calls["job"][0][1], json.loads(data))
        # Nor is a larger file cut to the bound: a byte past it is refused, whether the digest is the whole file's or
        # the first bytes'.
        for said in (most + b" ", most):
            _, _, _, calls = self.go({"RUN_DIGEST": "sha256:" + hashlib.sha256(said).hexdigest()}, result=most + b" ")
            self.assertIsNone(calls["job"][0][1], len(said))
        # Nor is a link at the Result's name followed.
        _, _, _, calls = self.go({"RUN_DIGEST": digest}, result=data, linked=True)
        self.assertIsNone(calls["job"][0][1])
        # Nor is the Result read from a folder that is a link, as `verify` reads none.
        _, _, _, calls = self.go({"RUN_DIGEST": digest}, result=data, linked_folder=True)
        self.assertIsNone(calls["job"][0][1])
        # A pull request that changed while it was read again is a change under the Run; one that cannot be read, not.
        staged = github.Unanswered("no answer")
        staged.stage, staged.part = "snapshot", "timeline"
        for raised, want in ((reread.facts_.Moved("moved"), ("superseded", "head_moved")),
                             (github.Unanswered("no answer"), ("environment", "facts_unreadable")),
                             # Named by the read again's stage and the snapshot's part (pull request 688, the dry run).
                             (staged, ("environment", "snapshot_timeline_unreadable"))):
            def reading(*a, raised=raised, **k):
                raise raised
            with unittest.mock.patch.object(reread, "item", reading):
                code, _, ended, _ = self.go(a_job=lambda admit, result, read_, *a: read_())
            self.assertEqual((ended["outcome"], ended["reason"]), want, raised)
        # A fault of the read's own code is told its stage (decision 0187), and apply still fails on it as it did: by
        # no read's code, and with no outcome of its own.
        def faulty(*a, **k):
            with shared.staged("context"):
                raise TypeError("an answer no adapter expected")
        with unittest.mock.patch.object(reread, "item", faulty):
            code, printed, ended, _ = self.go(a_job=lambda admit, result, read_, *a: read_())
        self.assertEqual((code, printed, ended), (1, "step_failed\n", None))
        # Apply asks the read again for no part of the Pause: it reads its Pause in the context, in its own order, as
        # it did (decision 0192).
        asked_for = []

        def plain(*a, **k):
            asked_for.append(k)
            raise reread.facts_.Moved("moved")
        with unittest.mock.patch.object(reread, "item", plain):
            self.go(a_job=lambda admit, result, read_, *a: read_())
        # It hands the read again the pass record that admitted the Run, whose outcomes are not read again.
        self.assertEqual(asked_for, [{"record": RECORD}])
        # A record that cannot be read is the environment's; a Decision of another item, no Decision of this Run's.
        code, _, ended, calls = self.go(record=github.Unanswered)
        self.assertEqual((ended["outcome"], ended["reason"], calls["job"]), ("environment", "record_unreadable", []))
        elsewhere = copy.deepcopy(RECORD)
        for e in elsewhere["pull_requests"]:
            if e["run"] == RUN:
                e["decision"]["item"]["number"] = 43
        code, _, ended, calls = self.go(record=elsewhere)
        self.assertEqual((ended["outcome"], ended["reason"], calls["job"]), ("superseded", "no_decision", []))
        # A Run of another Release than the pass that admitted it writes nothing.
        code, _, ended, calls = self.go({"RELEASE": "factory/v0.3.2"})
        self.assertEqual((ended["outcome"], ended["reason"], calls["job"]), ("environment", "release_differs", []))
        self.assertEqual(self.go({"RELEASE": "v1"})[:3], (1, "release_untagged\n", None))
        # No Decision for this Run: superseded, and the job is never asked.
        code, _, ended, calls = self.go(record=None)
        self.assertEqual((ended["outcome"], ended["reason"], calls["job"], calls["revoked"]),
                         ("superseded", "no_decision", [], 1))

    def test_apply_holds_a_push_to_the_list_at_the_base_its_pull_request_was_read_at(self):  # issue 139
        # The step gives apply its hold: the base commit from a read of the pull request at the head its facts were read
        # at, and the list read through the read token at that commit, never one the head names.
        asked = []

        def read_pull(transport, repo, number):
            asked.append(("read", transport, repo, number))
            return {"head": {"sha": HEAD}, "base": {"sha": "b" * 40}}

        def holding(effects, base, transport, repo, fetch=None):
            asked.append(("held", effects, base, transport, repo))
            return "item", "push_protected"

        def a_job(admit, result, read_, write, mint, role, config, now, held):
            read_()
            return apply_step._ended(admit["run"], admit["release"], held({"push_commits": ["e9"]}))
        with unittest.mock.patch.object(apply_step.pull, "read", read_pull), \
                unittest.mock.patch.object(apply_step.bundle, "held", holding), \
                unittest.mock.patch.object(reread, "item", lambda *a, **k: ("facts", HEAD, [], {})):
            code, _, ended, _ = self.go(a_job=a_job)
        self.assertEqual((code, ended["outcome"], ended["reason"]), (0, "item", "push_protected"))
        self.assertEqual(asked, [("read", "the read transport", HOME, 42),
                                 ("held", {"push_commits": ["e9"]}, "b" * 40, "the read transport", HOME)])
        # A pull request that moved from the head its facts were read at is a change under the Run.
        with unittest.mock.patch.object(apply_step.pull, "read", read_pull):
            with self.assertRaises(reread.facts_.Moved):
                apply_step.base_at("t", HOME, 42, "c" * 40)

    def test_apply_reads_the_diff_again_at_the_head_its_facts_were_read_at(self):  # issue 567
        asked = []
        first = {"head": {"sha": HEAD}}

        def read_pull(transport, repo, number):
            asked.append(("read", transport, repo, number))
            return first

        def change(transport, pull_, base_head):
            asked.append(("change", transport, pull_, base_head))
            return b"the diff"
        with unittest.mock.patch.object(apply_step.pull, "read", read_pull), \
                unittest.mock.patch.object(apply_step.pull, "base", lambda t, p: {"head": "b" * 40}), \
                unittest.mock.patch.object(apply_step.pull, "change", change):
            self.assertEqual(apply_step.change_at("t", HOME, 42, HEAD), b"the diff")
            self.assertEqual(asked, [("read", "t", HOME, 42), ("change", "t", first, "b" * 40)])
            # A pull request whose head is not the facts' has moved under the Run: its diff is not read.
            del asked[:]
            with self.assertRaises(apply_step.Moved):
                apply_step.change_at("t", HOME, 42, "c" * 40)
            self.assertEqual(asked, [("read", "t", HOME, 42)])

    def test_apply_writes_through_its_roles_allowlist_on_the_item_read_again(self):
        # The job's callbacks, as `apply` calls them: the item read again through the read token; a write token minted
        # from the key with what the Effects need; and each write held to the Role's allowlist on the admitted item.
        seen = {"reread": [], "role_write": []}
        # The facts of the content admitted, so the diff is read again of it.
        facts = dict(support.facts(), threads=[support.thread("T1")], content_id=CONTENT)

        def a_job(admit, result, read_, write, mint, role, config, now, held):
            read_()[4]()
            transport, revoke = mint({"pull_requests": "write"})
            write(transport, "comment", {"on": "item"})
            revoke()
            return apply_step._ended(admit["run"], admit["release"], (None, None))

        def item(transport, config, number, now, clock, record=None):
            seen["reread"].append((transport, number))
            return facts, HEAD, [], support.context()

        def change_at(transport, repo, number, head):
            seen["change"].append((transport, repo, number, head))
            return b"the diff"
        seen["change"] = []

        def role_write(transport, item_, kind, req, login):
            seen["role_write"].append((transport, item_, kind, login))
            return {"state": "applied", "key": "IC_x"}
        with unittest.mock.patch.object(reread, "item", item), \
                unittest.mock.patch.object(apply_step, "change_at", change_at), \
                unittest.mock.patch.object(effects, "role_write", role_write):
            code, printed, ended, calls = self.go(job=None, a_job=a_job)
        self.assertEqual((code, ended["outcome"]), (0, None), printed)
        self.assertEqual(seen["reread"], [("the read transport", 42)])
        # The diff is read again through the read token, at the head the facts were read at (issue 567).
        self.assertEqual(seen["change"], [("the read transport", HOME, 42, HEAD)])
        self.assertEqual([wanted for _, wanted in calls["minted"]][1], {"pull_requests": "write"})
        (transport, item_, kind, login), = seen["role_write"]
        self.assertIsInstance(transport, effects.Allowed)
        self.assertEqual((item_, kind, login), (dict(support.ITEM), "comment", "combsmith-sf-pr-review[bot]"))
        # Held: the allowlist refuses a write on another item.
        with self.assertRaises(github.Unanswered):
            transport.send(github.request("POST", "/repos/%s/issues/43/comments" % HOME, body={"body": "x"}))
        # The diff is read when `apply` asks for it, and not before: the item read again reads none.
        del seen["change"][:]
        with unittest.mock.patch.object(reread, "item", item), \
                unittest.mock.patch.object(apply_step, "change_at", change_at), \
                unittest.mock.patch.object(effects, "role_write", role_write):
            def reads_only(admit, result, read_, *a):
                read_()
                return apply_step._ended(admit["run"], admit["release"], (None, None))
            self.go(job=None, a_job=reads_only)
        self.assertEqual(seen["change"], [])

    def test_the_last_step_leaves_the_outcome(self):
        kept = {"schema": "outcome/1", "run": RUN, "release": RELEASE, "outcome": "item", "reason": "uncovered"}
        with tempfile.TemporaryDirectory() as d:
            os.mkdir(os.path.join(d, "applied"))
            pathlib.Path(d, "applied", "outcome.json").write_text(json.dumps(kept))
            # A Run that did not succeed concludes so, by its code, once its outcome is written.
            self.assertEqual(ran(outcome.step, [NAME, "applied", "o1"], {"RELEASE": RELEASE}, d), (1, "uncovered\n"))
            self.assertEqual(json.loads(pathlib.Path(d, "o1", "outcome.json").read_text()), kept)
            os.mkdir(os.path.join(d, "fine"))
            pathlib.Path(d, "fine", "outcome.json").write_text(json.dumps(dict(kept, outcome=None, reason=None)))
            self.assertEqual(ran(outcome.step, [NAME, "fine", "o0"], {"RELEASE": RELEASE}, d), (0, "outcome none\n"))
            for folder, release in (("nothing", RELEASE), ("applied", "factory/v0.3.2")):
                out = "o-%s-%s" % (folder, release[-1])
                self.assertEqual(ran(outcome.step, [NAME, folder, out], {"RELEASE": release}, d), (1, "apply_failed\n"))
                said = json.loads(pathlib.Path(d, out, "outcome.json").read_text())
                self.assertEqual((said["run"], said["outcome"], said["reason"]), (RUN, "environment", "apply_failed"))
            self.assertEqual(ran(outcome.step, ["not a name", "applied", "o3"], {"RELEASE": RELEASE}, d),
                             (1, "run_unreadable\n"))

    def test_a_failed_download_names_the_environment_where_apply_named_no_fault(self):
        fine = {"schema": "outcome/1", "run": RUN, "release": RELEASE, "outcome": None, "reason": None,
                "engine_started": True}
        item = dict(fine, outcome="item", reason="uncovered")
        moved = {"schema": "outcome/1", "run": RUN, "release": RELEASE, "outcome": "superseded", "reason": "release_moved"}
        failed = dict(fine, outcome="environment", reason="download_failed")
        # Named here, not read from outcome.DOWNLOADS, so that a name dropped there is caught.
        words = ("RESULT_DOWNLOAD", "READER_DOWNLOAD", "ADVICE_DOWNLOAD")
        with tempfile.TemporaryDirectory() as d:
            for folder, kept in (("fine", fine), ("item", item), ("unstarted", dict(fine, engine_started=False)),
                                 ("moved", moved), ("another", dict(fine, run="r_000009Z")),
                                 ("run_failed", dict(fine, outcome="environment", reason="run_failed"))):
                os.mkdir(os.path.join(d, folder))
                pathlib.Path(d, folder, "outcome.json").write_text(json.dumps(kept))
            outs = iter(range(1000))

            def said(folder, downloads, task=()):
                out = "o%d" % next(outs)
                code = ran(outcome.step, [NAME, folder, out, *task], dict(downloads, RELEASE=RELEASE), d)
                return code, json.loads(pathlib.Path(d, out, "outcome.json").read_text())
            for word in words:
                # All three handed, as the workflow hands them, the one that failed wherever it falls.
                downloads = {**{other: "success" for other in words}, "READER_DOWNLOAD": "skipped", word: "failure"}
                # A failed download, where apply named no fault, is GitHub's, and whether the Engine started is kept.
                self.assertEqual(said("fine", downloads), ((1, "download_failed\n"), failed))
                self.assertEqual(said("unstarted", downloads),
                                 ((1, "download_failed\n"), dict(failed, engine_started=False)))
                # A download that succeeded, was skipped or cancelled, or says nothing, says nothing.
                for value in ("success", "skipped", "cancelled", "", "Failure"):
                    self.assertEqual(said("fine", dict(downloads, **{word: value})), ((0, "outcome none\n"), fine))
                # A fault apply named stands, and so does the reader's superseded Run.
                self.assertEqual(said("item", downloads), ((1, "uncovered\n"), item))
                self.assertEqual(said("run_failed", downloads, ("moved",)), ((1, "release_moved\n"), moved))
                # No outcome apply recorded, or another Run's, is still this Run's apply_failed.
                apply_failed = {"schema": "outcome/1", "run": RUN, "release": RELEASE, "outcome": "environment",
                                "reason": "apply_failed"}
                for folder in ("nothing", "another"):
                    self.assertEqual(said(folder, downloads), ((1, "apply_failed\n"), apply_failed))

    def test_a_failed_upload_names_the_environment_where_apply_named_no_fault(self):  # decision 2251
        fine = {"schema": "outcome/1", "run": RUN, "release": RELEASE, "outcome": None, "reason": None,
                "engine_started": True}
        item = dict(fine, outcome="item", reason="uncovered")
        failed = dict(fine, outcome="environment", reason="upload_failed")
        # Named here, not read from outcome.UPLOADS, so that a name dropped there is caught.
        words = ("COST_UPLOAD", "APPLIED_UPLOAD")
        with tempfile.TemporaryDirectory() as d:
            for folder, kept in (("fine", fine), ("item", item), ("unstarted", dict(fine, engine_started=False))):
                os.mkdir(os.path.join(d, folder))
                pathlib.Path(d, folder, "outcome.json").write_text(json.dumps(kept))
            outs = iter(range(1000))

            def said(folder, handed):
                out = "o%d" % next(outs)
                code = ran(outcome.step, [NAME, folder, out], dict(handed, RELEASE=RELEASE), d)
                return code, json.loads(pathlib.Path(d, out, "outcome.json").read_text())
            for word in words:
                uploads = {**{other: "success" for other in words}, word: "failure"}
                # A failed upload, where apply named no fault, is GitHub's, and whether the Engine started is kept.
                self.assertEqual(said("fine", uploads), ((1, "upload_failed\n"), failed))
                self.assertEqual(said("unstarted", uploads), ((1, "upload_failed\n"), dict(failed, engine_started=False)))
                for value in ("success", "skipped", "cancelled", "", "Failure"):
                    self.assertEqual(said("fine", dict(uploads, **{word: value})), ((0, "outcome none\n"), fine))
                # A fault apply named stands; a failed download is told before a failed upload.
                self.assertEqual(said("item", uploads), ((1, "uncovered\n"), item))
                self.assertEqual(said("fine", dict(uploads, ADVICE_DOWNLOAD="failure")),
                                 ((1, "download_failed\n"), dict(fine, outcome="environment", reason="download_failed")))
                self.assertEqual(said("nothing", uploads)[0], (1, "apply_failed\n"))
            # An act hands only its applied upload (issue 2276): alone it is still read, and nothing handed is no fault.
            self.assertEqual(said("fine", {"APPLIED_UPLOAD": "failure"}), ((1, "upload_failed\n"), failed))
            self.assertEqual(said("fine", {}), ((0, "outcome none\n"), fine))
            self.assertEqual(said("fine", {"APPLIED_UPLOAD": "success"}), ((0, "outcome none\n"), fine))


class Approve(unittest.TestCase):
    def test_the_approver_holds_to_its_item(self):
        seen = []

        reread_through, asked_for = [], []

        def a_job(record, run_, read_, port, config, now):
            seen.append((record, run_, port, config))
            read_()
            return approve_step.approve._records(run_, config["release"], "applied", "PRR_x", None)

        def item(transport, *a, **k):
            reread_through.append(transport)
            asked_for.append(k)
            return None
        with tempfile.TemporaryDirectory() as d, \
                unittest.mock.patch.object(passes, "find", lambda transport, *a: (seen.append(transport), RECORD)[1]), \
                unittest.mock.patch.object(approve_step.approve, "job", a_job), \
                unittest.mock.patch.object(reread, "item", item):
            code, printed = ran(approve_step.step, [NAME, ITEM, PASS, "approved"],
                                {"RELEASE": RELEASE, approve_step.TOKEN: "t", "GITHUB_RUN_ID": "9"}, d,
                                lambda: 0, lambda token: ("live", token))
            self.assertEqual(code, 0, printed)
            done = json.loads(pathlib.Path(d, "approved", "applied.json").read_text())
        found, (record, run_, port, config) = seen
        self.assertIsInstance(found, effects.Approving)
        # The item is read again through the approver's token held to its item, too.
        self.assertEqual([type(t) for t in reread_through], [effects.Approving])
        # And asked for the Pause by name, so a Pause the port could not read says which read it was (decision 0192).
        self.assertEqual(asked_for, [{"name_pause": True, "record": RECORD}])
        self.assertEqual((record, run_, config["approver"], config["github_run"]), (RECORD, RUN, "donpetry-bot", "9"))
        self.assertEqual(done["effects"][0]["state"], "applied")
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(ran(approve_step.step, [NAME, ITEM, PASS, "o"], {}, d), (1, "release_untagged\n"))
        # A record that cannot be read, or a Decision not the run-name's: nothing asked, and the step fails by its code.
        elsewhere = copy.deepcopy(RECORD)
        for e in elsewhere["pull_requests"]:
            if e["run"] == RUN:
                e["decision"]["item"]["number"] = 43

        def unread(*a):
            raise github.Unanswered("no answer")
        for found, want in ((unread, "record_unreadable"), (lambda *a: elsewhere, "not_the_decision"),
                            (lambda *a: dict(RECORD, release="factory/v0.3.2"), "release_differs")):
            asked = []
            with tempfile.TemporaryDirectory() as d, \
                    unittest.mock.patch.object(passes, "find", found), \
                    unittest.mock.patch.object(approve_step.approve, "job", lambda *a: asked.append(a)):
                code, printed = ran(approve_step.step, [NAME, ITEM, PASS, "o"],
                                    {"RELEASE": RELEASE, approve_step.TOKEN: "t"}, d, lambda: 0, lambda token: "live")
                ended = json.loads(pathlib.Path(d, "o", "outcome.json").read_text())
            self.assertEqual((code, printed, ended["reason"], asked), (1, want + "\n", want, []), want)

    def test_an_approving_run_finds_its_act_by_its_run_name_and_approves(self):  # pull request 688, the fourth dry run
        # The pass names the approving Run by its Intent, `issue-approval`, and records its act by the Kernel's action,
        # `issue_approval`. The step finds the one by the other, in a record that holds an admission too, and the job,
        # run whole on it, sends the approval of the head read again and nothing else.
        out = tc.passed(tc.reads(pulls=[tc.pr(1), tc.pr(42)], runs=[tc.run(number=42)]))
        record, (reviewing, approving) = out["record"], out["dispatch"]
        named = records.named(approving["name"])
        self.assertEqual((named["intent"], named["item"], named["role"]), ("issue-approval", ta.ITEM, "pr-review"))
        entry, = [e for e in record["pull_requests"] if e["run"] == approving["run"]]
        self.assertEqual((entry["decision"]["outcome"], entry["decision"]["action"]), ("act", "issue_approval"))
        now = datetime.datetime.strptime(record["now"], "%Y-%m-%dT%H:%M:%SZ").replace(
            tzinfo=datetime.timezone.utc).timestamp()

        def go(name, item=ITEM, found=record, context=record["context"], raised=None):
            sent = ta.GitHub()

            def read_again(*a, **k):
                if raised is not None:
                    raise raised
                return (copy.deepcopy(entry["facts"]), ta.HEAD, copy.deepcopy(record["runs"]), copy.deepcopy(context))
            with tempfile.TemporaryDirectory() as d, \
                    unittest.mock.patch.object(passes, "find", lambda *a: copy.deepcopy(found)), \
                    unittest.mock.patch.object(reread, "item", read_again):
                code, printed = ran(approve_step.step, [name, item, record["pass"], "approved"],
                                    {"RELEASE": RELEASE, approve_step.TOKEN: "t", "GITHUB_RUN_ID": "9"}, d,
                                    lambda: now, lambda token: sent)
                ended = json.loads(pathlib.Path(d, "approved", "outcome.json").read_text())
                done = json.loads(pathlib.Path(d, "approved", "applied.json").read_text())
            return code, printed, ended["outcome"], done["effects"][0]["state"], sent.writes()
        approval = ("POST", ta.PULL + "/reviews", {"commit_id": ta.HEAD, "event": "APPROVE"})
        self.assertEqual(go(approving["name"]), (0, "approval applied\n", None, "applied", [approval]))
        # A run-name that is not the act's own, part by part, finds no Decision, and nothing is written: the Run id of
        # the record's admission, another content, another Role than the owner, another item, and another Intent.
        mine = approving["name"]
        for name, item in ((mine.replace(approving["run"], reviewing["run"]), ITEM),
                           (mine.replace("sha256:aaaa", "sha256:bbbb"), ITEM),
                           (mine.replace(" pr-review ", " security-review "), ITEM),
                           (mine.replace("#42 ", "#1 "), "%s#1" % HOME),
                           (mine.replace(" issue-approval ", " review-change "), ITEM)):
            self.assertNotEqual(name, mine)
            self.assertEqual(go(name, item), (1, "not_the_decision\n", "superseded", "refused", []), name)
        # An act that names no content is no run-name's: the record is read, and nothing is written.
        bare = copy.deepcopy(record)
        for e in bare["pull_requests"]:
            if e["run"] == approving["run"]:
                del e["decision"]["content_id"]
        self.assertEqual(shared.errors(bare, "pass"), [])
        self.assertEqual(go(mine, found=bare), (1, "not_the_decision\n", "superseded", "refused", []))
        # A Pause the approver's token may not read is handed back unread by the Pause's port, never raised; the step
        # ends by the Pause's own code, and nothing is written (pull request 688, the fifth dry run).
        class Refusing:
            def send(self, req):
                return {"status": 403, "body": {}, "headers": {}}
        unread, _ = reread.pass_.human_pause(reread.pause_.read(Refusing(), HOME.split("/")[0], [HOME]), [HOME])
        self.assertIsNone(unread)
        self.assertEqual(go(mine, context=dict(record["context"], paused=unread)),
                         (1, "pause_unreadable\n", "environment", "refused", []))
        # Asked by name, the read again raises that Pause as a read of its own stage, its part the port's, and the step
        # ends by the code of both: which read GitHub refused, and nothing GitHub said (decision 0192, after the
        # seventh dry run stopped at the code above).
        from controller import configuration
        with unittest.mock.patch.object(reread.records, "runs", lambda *a, **k: copy.deepcopy(tc.listed([]))), \
                unittest.mock.patch.object(reread.facts_, "snapshot", lambda *a, **k: (entry["facts"], "t", ta.HEAD)), \
                self.assertRaises(github.Unanswered) as named:
            reread.item(Refusing(), configuration.load(ROOT, RELEASE, "pr-review"), 42, record["now"],
                        lambda: record["now"], name_pause=True)
        self.assertEqual((named.exception.stage, named.exception.part), ("pause", "org_refused"))
        self.assertEqual(go(mine, raised=named.exception),
                         (1, "pause_org_refused_unreadable\n", "environment", "refused", []))


class Diff(unittest.TestCase):
    def test_the_diff_is_the_bytes_github_sent(self):
        pulled = {"number": 42, "head": {"sha": HEAD, "repo": {"full_name": HOME}},
                  "base": {"repo": {"full_name": HOME}, "sha": "b" * 40}}

        class Answer:
            def __init__(self, status, body):
                self.status, self.body, self.sent = status, body, []

            def send(self, req):
                self.sent.append(req)
                return {"status": self.status, "headers": {}, "body": self.body}
        got = Answer(200, DIFF.decode())
        self.assertEqual(read.pull.change(got, pulled, "b" * 40), DIFF)
        self.assertEqual(got.sent[0]["accept"], github.DIFF)
        for status, body in ((200, ""), (200, None), (404, "x")):
            with self.assertRaises(github.Unanswered, msg=(status, body)):
                read.pull.change(Answer(status, body), pulled, "b" * 40)


class Keys(unittest.TestCase):
    def test_a_token_is_minted_from_a_key_alone(self):
        for key in (None, ""):
            with self.assertRaisesRegex(identity.Refused, "^key_unreadable$"):
                identity.from_key({"app_id": 1}, HOME, {"contents": "read"}, key, 0, lambda t: None)
        # The pr-review App, expanded on 2026-10-27, is granted every read apply makes again, each at read (decision 0054).
        apps = json.loads((ROOT / "config" / "apps.json").read_text())
        self.assertEqual(set(identity.granted(apps["apps"]["pr-review"], apps["needs"], apply_step.apply.READS,
                                              "read").values()), {"read"})


class ControllerKey(unittest.TestCase):
    def test_the_controller_mints_from_its_key(self):
        config = json.loads((ROOT / "config" / "controller.json").read_text())
        self.assertEqual(effects.controller_token({}, config, 0), (None, None))
        asked = []
        with unittest.mock.patch.object(identity, "from_key",
                                        lambda app, repo, wanted, key, now, connect: asked.append((app["name"], repo,
                                                                                                   wanted, key)) or
                                        ("t", lambda: True)):
            effects.controller_token({"CONTROLLER_APP_KEY": "k"}, config, 0)
        # The status's checks: write, the tracking issue's issues: write and the Pause's variables read, each granted
        # the App on 2026-10-27.
        self.assertEqual(asked, [("combsmith-sf-controller", HOME, {"actions_variables": "read", "checks": "write",
                                                                    "issues": "write"}, "k")])
        # A need that still waits on its grant is not minted for, and the rest are.
        asked.clear()
        with unittest.mock.patch.object(effects, "CONTROLLER_NEEDS", effects.CONTROLLER_NEEDS + ("effect:dequeue_merge",)), \
                unittest.mock.patch.object(identity, "from_key",
                                           lambda app, repo, wanted, key, now, connect: asked.append(wanted) or
                                           ("t", lambda: True)):
            effects.controller_token({"CONTROLLER_APP_KEY": "k"}, config, 0)
        self.assertEqual(asked, [{"actions_variables": "read", "checks": "write", "issues": "write"}])
        # The workflow's form, with no argument: the pass's own folder, `pass/`, and written.json into it.
        out = tc.passed(tc.reads(pulls=[]))
        with tempfile.TemporaryDirectory() as d:
            os.mkdir(os.path.join(d, "pass"))
            pathlib.Path(d, "pass", "pass.json").write_text(json.dumps(out["record"]))
            pathlib.Path(d, "pass", "writes.json").write_text(json.dumps(writes_.plan(out)))
            # With the Controller's account set the tracking issue is the Controller's to write, so it is told what that
            # write came to: this is the step's form, not that write.
            with contextlib.redirect_stdout(io.StringIO()), \
                    unittest.mock.patch.object(effects, "tracking", lambda *a, **k: ("applied", None, None)):
                self.assertEqual(effects.main([], {}, d), 0)
            self.assertTrue(pathlib.Path(d, "pass", "written.json").is_file())
        # The step fails when GitHub did not revoke the token, and only then.
        out = tc.passed(tc.reads(pulls=[]))
        with tempfile.TemporaryDirectory() as d:
            pathlib.Path(d, "pass.json").write_text(json.dumps(out["record"]))
            pathlib.Path(d, "writes.json").write_text(json.dumps(writes_.plan(out)))

            class Quiet:
                def send(self, req):
                    return {"status": 404, "headers": {}, "body": None}
            for revoked, code in ((True, 0), (False, 1)):
                with contextlib.redirect_stdout(io.StringIO()), \
                        unittest.mock.patch.object(effects, "tracking", lambda *a, **k: ("applied", None, None)):
                    self.assertEqual(effects.main(["pass.json", "writes.json", "."], {}, d,
                                                  mint=lambda e, c: (Quiet(), lambda: revoked)), code, revoked)


class Reread(unittest.TestCase):
    def setUp(self):
        # Most tests read through a stand-in transport: the item's creation is then unread, so no floor (issue 1742).
        def unread(*a):
            raise github.Unanswered("no creation")
        patched = unittest.mock.patch.object(reread.pull, "read", unread)
        patched.start()
        self.addCleanup(patched.stop)

    def floor_told(self, answer, record=RECORD, asked=None):
        """The floor the read again hands `records.runs`, its item's read answering `answer`."""
        from controller import configuration
        config = configuration.load(ROOT, RELEASE, "pr-review")
        told = []

        def pulled(transport, repo, number):
            (asked if asked is not None else []).append((transport, repo, number))
            if isinstance(answer, Exception):
                raise answer
            return answer
        with unittest.mock.patch.object(reread.pull, "read", pulled), \
                unittest.mock.patch.object(reread.records, "runs", lambda *a, **k: told.append(k) or tc.listed([])), \
                unittest.mock.patch.object(reread.facts_, "snapshot", lambda *a, **k: (support.facts(), "t", HEAD)), \
                unittest.mock.patch.object(reread.pause_, "read", lambda *a: {"org": None, "repos": {HOME: None}}):
            reread.item("t", config, 42, support.NOW, lambda: "2026-10-13T13:00:00Z", record=record)
        return told[-1]["floor"]

    def test_the_read_again_hands_its_own_items_creation_as_the_floor(self):  # issue 1742
        asked = []

        def item(answer):
            return self.floor_told(answer, asked=asked)
        old, new = "2026-07-01T00:00:00Z", "2026-10-10T00:00:00Z"
        self.assertEqual(item({"number": 42, "created_at": old}), "2026-05-27T00:00:00Z")
        self.assertEqual(asked, [("t", HOME, 42)])
        # A newer item's floor stands at now less `BEHIND`, for the context's reads over other items' Runs.
        self.assertEqual(item({"number": 42, "created_at": new}), "2026-08-27T13:00:00Z")
        # A creation unread, or no time, hands no floor: the whole list is read, as before.
        for answer in (github.Unanswered("no"), {"number": 42}, {"number": 42, "created_at": "yesterday"}, ["x"],
                       {"number": 43, "created_at": old}):
            self.assertIsNone(item(answer), answer)
        # Any other fault of that read stops the act, named as the pull request's read, not the run list's (0187).
        with self.assertRaises(KeyError) as named:
            item(KeyError("status"))
        self.assertEqual(named.exception.stage, "pull")

    def test_the_read_again_reads_down_to_the_unnamed_runs_its_pass_counted(self):  # record 1794
        made = {"number": 42, "created_at": "2026-10-10T00:00:00Z"}
        unnamed = {"run": "123", "created_at": "2026-06-01T00:00:00Z", "status": "completed"}
        record = copy.deepcopy(RECORD)
        record["context"]["unidentified_runs"] = [dict(unnamed, run="124", created_at="2026-09-01T00:00:00Z"), unnamed,
                                                  dict(unnamed, run="125", created_at="2026-08-01T00:00:00Z")]
        self.assertEqual(self.floor_told(made, record), "2026-06-01T00:00:00Z")
        self.assertIsNone(self.floor_told(made, dict(record, schema="act/1")))
        record["context"]["unidentified_runs"] = []
        self.assertEqual(self.floor_told(made, record), "2026-08-27T13:00:00Z")
        # The pass's unnamed Runs unread, or one with no time, hand no floor: the whole list is read.
        for seen in (None, "x", [unnamed, dict(unnamed, created_at=None)], ["123"]):
            record["context"]["unidentified_runs"] = seen
            self.assertIsNone(self.floor_told(made, record), seen)
        self.assertIsNone(self.floor_told(made, {"context": None}))
        self.assertIsNone(self.floor_told(made, None))

    def test_a_fix_is_told_its_branch_head_runs_and_contract_from_the_one_read(self):  # issue 2572
        from controller import configuration
        config = configuration.load(ROOT, RELEASE, "pr-review")
        branch, kept = "factory-work/issue-41-2", ({"schema": "acceptance/1"}, "acceptance/41.json")
        made = {"number": 42, "created_at": "2026-10-10T00:00:00Z",
                "head": {"ref": branch, "sha": HEAD, "repo": {"full_name": HOME}}}

        pulls = []

        def told(answer=made, keeps=True):
            def snapshot(*a, **k):
                if keeps:
                    k["contracts"]["approved"] = kept
                return support.facts(), "t", HEAD
            got = {}
            with unittest.mock.patch.object(reread.pull, "read", lambda *a: pulls.append(a) or copy.deepcopy(answer)), \
                    unittest.mock.patch.object(reread.records, "runs", lambda *a, **k: tc.listed([])), \
                    unittest.mock.patch.object(reread.facts_, "snapshot", snapshot), \
                    unittest.mock.patch.object(reread.pause_, "read", lambda *a: {"org": None, "repos": {HOME: None}}):
                reread.item("t", config, 42, support.NOW, lambda: support.NOW, told=got)
            return got
        self.assertEqual(told(), {"branch": branch, "branch_head": HEAD, "facts": support.facts(), "runs": tc.listed([]),
                                  "judged": kept, "number": 42})
        # The branch is the one pull request read's, the floor's: no second read tells it.
        self.assertEqual(pulls, [("t", HOME, 42)])
        self.assertIsNone(told(keeps=False)["judged"])
        # A branch read of another pull request, at another head, from another repo, or not read, is told as none.
        for head in ({"ref": branch, "sha": "a" * 40, "repo": {"full_name": HOME}},
                     {"ref": branch, "sha": HEAD, "repo": {"full_name": "someone/fork"}},
                     {"ref": branch, "sha": HEAD, "repo": None}, {"ref": branch, "sha": HEAD},
                     {"ref": branch, "sha": HEAD, "repo": HOME}, {"ref": branch, "sha": HEAD, "repo": [HOME]}, None):
            self.assertEqual([told(dict(made, head=head))[k] for k in ("branch", "branch_head")], [None, HEAD], head)
        self.assertIsNone(told(dict(made, number=43))["branch"])
        self.assertIsNone(told(["x"])["branch"])

    def test_a_factory_pull_request_is_told_how_its_issue_stands_at_the_act(self):  # decision 0232, issue 964
        # The read again joins the issue a pull request the Factory opened was opened for, as the pass does: its state
        # and own label events by the issues port, through the read's own transport, told by the account reader the
        # pull request is read with, and `issue_stands` filled by the Kernel's `stands`. So an approval the pass issued
        # with the issue open is still wanted at the act; one whose issue a person held or closed since, or that cannot
        # be read or moved while read, is not.
        from controller import configuration
        from kernel.decide import still_wanted
        from tests import test_decide as td
        config = configuration.load(ROOT, RELEASE, "pr-review")
        ours = support.facts(**dict(td.AGENT, opened_for=41))
        del ours["issue_stands"]         # the facts port gives no word of how an issue stands (decision 0232)
        person = {"kind": "human", "name": "don-petry", "can_write": True}
        hold = {"label": "factory:hold", "action": "labeled", "by": person, "at": "2026-10-11T12:00:00Z"}
        open_ = {"state": "open", "label_events": [], "complete": {"timeline": True}}
        held = dict(open_, label_events=[hold])
        closed = {"state": "closed", "label_events": [], "complete": {"timeline": False}}
        asked, readers = [], []
        transport = object()

        def again(stood, facts=ours, at="stood"):
            def snapshot(transport, repo, number, identities, who, *a, **k):
                readers.append(who)
                return copy.deepcopy(facts), "t", HEAD

            def read(through, repo, number, accounts, *since):
                asked.append((through is transport, repo, number, accounts is readers[-1]))
                given = stood.pop(0) if type(stood) is list else stood
                if isinstance(given, Exception):
                    raise given
                return copy.deepcopy(given)
            with unittest.mock.patch.object(reread.records, "runs", lambda *a, **k: copy.deepcopy(tc.listed([]))), \
                    unittest.mock.patch.object(reread.facts_, "snapshot", snapshot), \
                    unittest.mock.patch.object(reread.pause_, "read", lambda *a: {"org": None, "repos": {HOME: None}}), \
                    unittest.mock.patch.object(reread.issues_, at, read):
                return reread.item(transport, config, 42, support.NOW, lambda: support.NOW)[0]
        decided = td.go(dict(ours, issue_stands="open"), td.REVIEWED)
        self.assertEqual((decided["outcome"], decided["action"]), ("act", "issue_approval"))
        got = again(open_)
        self.assertEqual((got["issue_stands"], asked), ("open", [(True, HOME, 41, True)]))
        self.assertTrue(still_wanted(decided, td.go(got, td.REVIEWED)))
        # An issue that moved once while read is read once more, as the pass reads it, and the act stands (record 2197).
        del asked[:]
        moved = reread.facts_.Moved("moved")
        moved.seen, moved.told = "2026-10-11T12:00:00Z", []
        got = again([moved, open_], at="_stood")
        self.assertEqual((got["issue_stands"], asked), ("open", [(True, HOME, 41, True)] * 2))
        self.assertTrue(still_wanted(decided, td.go(got, td.REVIEWED)))
        # A person's Hold on the issue, or its close, stops the act; so does an issue GitHub did not answer for, or one
        # that moved while it was read, each null.
        for stood, stands, reason in ((held, "held", "issue_stopped"), (closed, "closed", "issue_stopped"),
                                      (github.Unanswered("no"), None, "issue_stands_unreadable"),
                                      (reread.facts_.Moved("moved"), None, "issue_stands_unreadable")):
            got = again(stood)
            self.assertEqual(got["issue_stands"], stands, stood)
            self.assertEqual(td.go(got, td.REVIEWED)["reason"], reason, stood)
            self.assertFalse(still_wanted(decided, td.go(got, td.REVIEWED)), stood)
        # A fault of the issue read's own code is told its stage and raised, as every read's is (decision 0187).
        with self.assertRaises(TypeError) as raised:
            again(TypeError("an answer no adapter expected"))
        self.assertEqual(getattr(raised.exception, "stage", None), "issue_stood")
        # A pull request opened for no issue asks nothing, and its facts are as the snapshot gave them.
        del asked[:]
        plain = support.facts()
        self.assertEqual((again(held, plain), asked), (plain, []))

    def test_a_runs_records_read_keeps_the_outcomes_its_pass_read(self):
        # A Run reads the run list again, in `read` and in `apply`, and an outcome its pass record already read is kept,
        # not downloaded again: an outcome is written once, by its attempt's last step. A Run that failed after the
        # pass, or whose outcome the pass read as none, is read as before; nothing is kept from what is no pass record.
        done = dict(tc.run(name="r_01JA6Z", status="completed", conclusion="failure", outcome="environment"),
                    engine_started=True)
        other = dict(tc.run(name="r_01JA7B", number=43, status="completed", conclusion="failure", outcome="item",
                            at="2026-10-11T12:30:00Z"), engine_started=False)
        bare = tc.run(name="r_01JA7A", status="completed", conclusion="failure", outcome=None, at="2026-10-11T12:20:00Z")
        record = dict(RECORD, runs=[done, bare, other])
        self.assertEqual(shared.errors(record, "pass"), [])
        key, key2 = (done["run"], done["started_at"]), (other["run"], other["started_at"])
        self.assertEqual(reread.held(record), {"kept": {key: "environment", key2: "item"},
                                               "engines": {key: {"engine_started": True}, key2: {"engine_started": False}}})
        # Nothing is kept from what is no whole pass record, however much like one it holds runs.
        for nothing in (None, False, {"schema": "pass/1"}, {"schema": "pass/1", "runs": [done]},
                        dict(record, schema="pass/2")):
            self.assertEqual(reread.held(nothing), {"kept": {}, "engines": {}}, nothing)
        # The read again hands the records port what the record holds, and the reader does too.
        told = []
        from controller import configuration
        config = configuration.load(ROOT, RELEASE, "pr-review")
        with unittest.mock.patch.object(reread.records, "runs", lambda *a, **k: told.append(k) or tc.listed([])), \
                unittest.mock.patch.object(reread.facts_, "snapshot", lambda *a, **k: (support.facts(), "t", HEAD)), \
                unittest.mock.patch.object(reread.pause_, "read", lambda *a: {"org": None, "repos": {HOME: None}}):
            reread.item("t", config, 42, support.NOW, lambda: support.NOW, record=record)
            reread.item("t", config, 42, support.NOW, lambda: support.NOW)
        self.assertEqual([(k["kept"], k["engines"]) for k in told],
                         [({key: "environment", key2: "item"},
                           {key: {"engine_started": True}, key2: {"engine_started": False}}), ({}, {})])
        # Given a record, the read again still asks no job and only this item's Runs, as without one (decision 0199).
        self.assertEqual([(k["began"], k["on"]) for k in told], [({}, {"repo": HOME, "type": "pull_request", "number": 42})] * 2)

    def test_the_item_is_read_again(self):
        listed = tc.listed([tc.run(status="in_progress")])
        facts = support.facts()
        whole = []

        def snapshot(transport, repo, number, identities, who, runs_whole, clock, with_head=False, opener=None, *,
                     recorded, opened, contracts):
            whole.append((runs_whole, recorded, contracts))
            return facts, "t", HEAD
        from controller import configuration
        config = configuration.load(ROOT, RELEASE, "pr-review")
        for short in (dict(listed, complete=False), {"runs": "x"}):
            with unittest.mock.patch.object(reread.records, "runs", lambda *a, **k: copy.deepcopy(short)), \
                    unittest.mock.patch.object(reread.facts_, "snapshot", snapshot), \
                    unittest.mock.patch.object(reread.pause_, "read", lambda *a: {"org": None, "repos": {HOME: None}}):
                if short.get("runs") == "x":
                    with self.assertRaises(github.Unanswered) as raised:
                        reread.item("t", config, 42, support.NOW, lambda: support.NOW)
                    self.assertEqual(getattr(raised.exception, "stage", None), "run_records")
                else:
                    self.assertIsNone(reread.item("t", config, 42, support.NOW, lambda: support.NOW)[3]["active_runs"])
        # Each read GitHub did not answer is named by its stage, and a snapshot's part is kept (pull request 688).
        def no(*a, **k):
            err = github.Unanswered("what GitHub said")
            if a and a[0] == "part":
                err.part = "timeline"
            raise err
        fine = {"runs": lambda *a, **k: copy.deepcopy(listed), "snapshot": lambda *a, **k: (facts, "t", HEAD),
                "pause": lambda *a: {"org": None, "repos": {HOME: None}}}
        for target, name, standin, want in ((reread.records, "runs", no, ("run_records", None)),
                                            (reread.applied, "recorded", no, ("lens_records", None)),
                                            (reread.applied, "opened", no, ("opened_records", None)),
                                            (reread.facts_, "snapshot", lambda *a, **k: no("part"), ("snapshot", "timeline")),
                                            (reread.pause_, "read", no, ("pause", None))):
            with unittest.mock.patch.object(reread.records, "runs", fine["runs"]), \
                    unittest.mock.patch.object(reread.facts_, "snapshot", fine["snapshot"]), \
                    unittest.mock.patch.object(reread.pause_, "read", fine["pause"]), \
                    unittest.mock.patch.object(target, name, standin), self.assertRaises(github.Unanswered) as raised:
                reread.item("t", config, 42, support.NOW, lambda: support.NOW)
            self.assertEqual((getattr(raised.exception, "stage", None), getattr(raised.exception, "part", None)), want)
        # A fault of the read's own code is told its stage too, and so is the context's building, which reads nothing:
        # the approving act records every fault of the read again, and one left unnamed no log can find (decision 0187).
        def odd(*a, **k):
            raise TypeError("an answer no adapter expected")
        for target, name, want in ((reread.records, "runs", "run_records"), (reread.applied, "recorded", "lens_records"),
                                   (reread.applied, "opened", "opened_records"), (reread.facts_, "snapshot", "snapshot"),
                                   (reread.pause_, "read", "pause"), (reread.reads_, "configured", "context"),
                                   (reread.pass_, "context_of", "context")):
            with unittest.mock.patch.object(reread.records, "runs", fine["runs"]), \
                    unittest.mock.patch.object(reread.facts_, "snapshot", fine["snapshot"]), \
                    unittest.mock.patch.object(reread.pause_, "read", fine["pause"]), \
                    unittest.mock.patch.object(target, name, odd), self.assertRaises(TypeError) as raised:
                reread.item("t", config, 42, support.NOW, lambda: support.NOW)
            self.assertEqual(getattr(raised.exception, "stage", None), want, name)
        # A list read short holds the threads to nothing recorded, and they are not whole (issue 338).
        # A fresh dict keeps the approved contract, outside the facts (issue 2572).
        self.assertEqual(whole, [(False, ({}, False, []), {}), (False, ({}, False, []), {})])
        asked_ = []
        with unittest.mock.patch.object(reread.records, "runs", lambda *a, **k: copy.deepcopy(listed)), \
                recorded_spy(reread, asked_), \
                unittest.mock.patch.object(reread.facts_, "snapshot", lambda *a, **k: (facts, "t", HEAD)), \
                unittest.mock.patch.object(reread.pause_, "read",
                                           lambda transport, org, repos: {"org": None, "repos": {HOME: None}}):
            got = reread.item("t", config, 42, support.NOW, lambda: support.NOW)
        self.assertEqual(got[:3], (facts, HEAD, listed["runs"]))
        # What the item's model Lenses recorded is read from that list, held to the authority table (issue 338).
        self.assertEqual(asked_, [{"repo": HOME, "numbers": [42], "lenses": {"pr-review"}, "authority": AUTHORITY}])
        self.assertEqual((got[3]["paused"], got[3]["active_runs"], got[3]["passes_since"]), (False, 1, None))
        # What the opening Runs recorded is read for the configured Role and handed to the snapshot (issue 342).
        made, seen, given = {"named": {26: [("r_01JA7Q", 36)]}, "unreadable": set(), "whole": True}, [], []
        with unittest.mock.patch.object(reread.records, "runs", lambda *a, **k: copy.deepcopy(listed)), \
                unittest.mock.patch.object(reread.facts_, "snapshot",
                                           lambda *a, **k: given.append(k["opened"]) or (facts, "t", HEAD)), \
                unittest.mock.patch.object(reread.applied, "opened",
                                           lambda transport, repo, runs, role: seen.append(role) or made), \
                unittest.mock.patch.object(reread.facts_, "opener_role", lambda kernel: "dev-lead"), \
                unittest.mock.patch.object(reread.pause_, "read",
                                           lambda transport, org, repos: {"org": None, "repos": {HOME: None}}):
            reread.item("t", config, 42, support.NOW, lambda: support.NOW)
        self.assertEqual((seen, len(given)), (["dev-lead"], 1))
        self.assertIs(given[0], made)
        # The pull request is read with the App that opens pull requests, as the pass reads it (issue 295).
        told = []
        with unittest.mock.patch.object(reread.records, "runs", lambda *a, **k: copy.deepcopy(listed)), \
                unittest.mock.patch.object(reread.facts_, "snapshot",
                                           lambda *a, **k: told.append(k.get("opener", "not told")) or (facts, "t", HEAD)), \
                unittest.mock.patch.object(reread.facts_, "opener_of", lambda *a: (12, "Bot")), \
                unittest.mock.patch.object(reread.pause_, "read",
                                           lambda transport, org, repos: {"org": None, "repos": {HOME: None}}):
            reread.item("t", config, 42, support.NOW, lambda: support.NOW)
        self.assertEqual(told, [(12, "Bot")])
        # The Pause is read again, on the org and the item's repo, and a Pause or one unreadable is the context's.
        asked = []

        def runs(transport, repo, branch, workflows, dispatcher, **k):
            asked.append(workflows)
            began.append(k)
            return copy.deepcopy(listed)
        began = []
        for paused, want in (({"org": "true", "repos": {HOME: None}}, True), ({"org": None, "repos": {HOME: "true"}}, True),
                             ({"org": None, "repos": {HOME: "maybe"}}, None)):
            with unittest.mock.patch.object(reread.records, "runs", runs), \
                    unittest.mock.patch.object(reread.facts_, "snapshot", lambda *a, **k: (facts, "t", HEAD)), \
                    unittest.mock.patch.object(reread.pause_, "read", lambda transport, org, repos: (
                        asked.append((org, list(repos))), paused)[1]):
                self.assertIs(reread.item("t", config, 42, support.NOW, lambda: support.NOW)[3]["paused"], want, paused)
        self.assertEqual(asked[:2], [["run.yml", "approve.yml"], ("combsmith", [HOME])])
        # The read asks the records port when this item's Runs began, with nothing kept, and no other item's, so
        # that the act decides on its item's records as the pass does (decision 0199).
        self.assertEqual(began[0], {"began": {}, "on": {"repo": HOME, "type": "pull_request", "number": 42},
                                    "kept": {}, "engines": {}, "floor": None})
        # Asked for the Pause by name, a Pause the port could not read is raised as a read of the `pause` stage, its
        # part the port's for the first scope unreadable, the org's before the repo's (decision 0192). Not asked, as
        # apply reads it, the same Pause is the context's and nothing is raised.
        entry = {"name": reread.pause_.NAME, "value": "false"}
        clear, unset = (200, {"total_count": 1, "variables": [entry]}), (200, {"total_count": 0, "variables": []})

        class Answering:
            def __init__(self, org, repo):
                self.org, self.repo = org, repo

            def send(self, req):
                status, body = self.org if "/organization-variables" in req["path"] else self.repo
                return {"status": status, "headers": {}, "body": body}
        patched = lambda runs=listed: (
            unittest.mock.patch.object(reread.records, "runs", lambda *a, **k: copy.deepcopy(runs)),
            unittest.mock.patch.object(reread.facts_, "snapshot", lambda *a, **k: (facts, "t", HEAD)))
        for org, repo, want in (((403, {}), (200, entry), "org_refused"), ((404, {}), (200, entry), "org_refused"),
                                (unset, (200, entry), "org_unnamed"), ((500, {}), (200, entry), "org"),
                                (clear, (403, {}), "repo_refused"), (clear, (500, {}), "repo"),
                                ((403, {}), (403, {}), "org_refused"), (unset, (500, {}), "org_unnamed"),
                                ((500, {}), (403, {}), "org")):
            a, b = patched()
            with a, b, self.assertRaises(github.Unanswered) as raised:
                reread.item(Answering(org, repo), config, 42, support.NOW, lambda: support.NOW, name_pause=True)
            self.assertEqual((raised.exception.stage, raised.exception.part), ("pause", want), (org, repo))
            a, b = patched()
            with a, b:
                self.assertIsNone(reread.item(Answering(org, repo), config, 42, support.NOW, lambda: support.NOW)[3]["paused"])
        # A scope that pauses is a Pause whatever else could not be read, and a value that is no Pause is one the port
        # read: neither is raised, and each is the context's as before. A Pause read clear raises nothing.
        for org, repo, want in (((403, {}), (200, dict(entry, value="true")), True),
                                ((200, {"total_count": 1, "variables": [dict(entry, value="true")]}), (403, {}), True),
                                (clear, (200, dict(entry, value="maybe")), None), (clear, (200, entry), False),
                                (clear, (404, {}), False)):
            a, b = patched()
            with a, b:
                got = reread.item(Answering(org, repo), config, 42, support.NOW, lambda: support.NOW, name_pause=True)
            self.assertIs(got[3]["paused"], want, (org, repo))
        # Run records that cannot be read are named first, as they are read first.
        a, b = patched({"runs": "x"})
        with a, b, self.assertRaises(github.Unanswered) as raised:
            reread.item(Answering((403, {}), (403, {})), config, 42, support.NOW, lambda: support.NOW, name_pause=True)
        self.assertEqual((raised.exception.stage, getattr(raised.exception, "part", None)), ("run_records", None))


if __name__ == "__main__":
    unittest.main()
