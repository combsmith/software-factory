"""The release workflow, `.github/workflows/release.yml`, held to its shape by `tools/check_workflows.py`'s
`release_problems` (#197's ruling 4′), and the version a cut asked with none is of. Each counter-example below is the
live file changed in one way, and the check names that way."""
from __future__ import annotations

import json
import pathlib
import tempfile
import unittest

from release import cut, move
from tools import check_workflows

ROOT = pathlib.Path(__file__).resolve().parent.parent
LIVE = (ROOT / ".github" / "workflows" / "release.yml").read_text()
STEP_ENV = "          RELEASE_TOKEN: ${{ steps.mint.outputs.token }}\n"
LAST_COMMAND = "          - rollback-stable\n"
UPLOAD_STEP = "      - if: always()\n        uses: actions/upload-artifact@"
ACCOUNTS = json.loads((ROOT / "config" / "controller.json").read_text())["accounts"]
DISPATCHER = "github.actor_id == '%d'" % ACCOUNTS["maintainer"]["id"]


def caught(problems: list, words: str) -> bool:
    return len(problems) == 1 and words in problems[0]


def hooks(maintainer) -> dict:
    """The live config/hooks.json with the Maintainer's opener at id `maintainer`."""
    held = json.loads((ROOT / "config" / "hooks.json").read_text())
    return dict(held, openers=[dict(one, id=maintainer) if one["login"] == ACCOUNTS["maintainer"]["login"] else one
                               for one in held["openers"]])



def _compact(text: str) -> str:
    """release.yml with its steps written in YAML's compact form: each item at the indent of `steps:`."""
    head, _, rest = text.partition("    steps:\n")
    return head + "    steps:\n" + "\n".join(line[2:] if line.startswith("      ") else line for line in rest.split("\n"))

class Shape(unittest.TestCase):
    def test_the_live_file_is_the_shape_and_keeps_every_other_rule(self):
        self.assertEqual(check_workflows.release_problems(LIVE), [])
        # It is spared the shim rule alone, which a workflow that moves the Release cannot keep: every other holds.
        self.assertEqual([rule for rule, _ in check_workflows.lint(LIVE)], ["shim", "shim"])
        self.assertEqual(check_workflows.SHAPED["release.yml"], ("shim",))
        self.assertEqual(check_workflows.run(), [])

    def test_each_counter_example_is_refused_for_its_one_fault(self):
        mint_with = "          permission-checks: read\n"
        cases = {
            "a second job": (LIVE + "  other:\n    runs-on: ubuntu-24.04\n    timeout-minutes: 5\n    permissions:\n"
                             "      contents: read\n    steps:\n      - run: make verify\n", "holds the job release and no other"),
            "another environment": (LIVE.replace("environment: factory-release", "environment: factory-next"),
                                    "runs on the environment factory-release"),
            "a job that writes": (LIVE.replace("    permissions:\n      contents: read\n",
                                               "    permissions:\n      contents: write\n"),
                                  "granted contents: read and nothing else"),
            "a checkout of a ref an output names": (LIVE.replace("        with:\n          persist-credentials: false\n",
                                                                 "        with:\n          ref: ${{ steps.mint.outputs.ref }}\n"
                                                                 "          persist-credentials: false\n"),
                                                    "its checkout step is given under with"),
            "a token for every repo": (LIVE.replace("          repositories: software-factory\n", ""),
                                       "its mint step is given under with"),
            "a token with more": (LIVE.replace(mint_with, mint_with + "          permission-administration: write\n"),
                                  "its mint step is given under with"),
            "another action mints": (LIVE.replace("64ab729a6294000f5aa4a4bc0b73d1f32bc45510 # v3.3.0",
                                                  "0000000000000000000000000000000000000000 # v3.2.0"),
                                     "its steps are mint, checkout, step"),
            "the token beside the job": (LIVE.replace("    environment: factory-release\n",
                                                      "    environment: factory-release\n    env:\n"
                                                      "      KEY: ${{ secrets.RELEASE_APP_KEY }}\n"),
                                         "its job has exactly"),
            "a step more": (LIVE + "      - run: make verify\n", "its steps are mint, checkout, step"),
            "the step given more": (LIVE.replace(STEP_ENV, STEP_ENV + "          GH_TOKEN: ${{ steps.mint.outputs.token }}\n"),
                                    "its step step is given under env"),
            "the schedule ungated": (LIVE.replace(" && vars.FACTORY_RELEASE_AUTO == 'true' && (vars.FACTORY_PAUSED == '' "
                                                  "|| vars.FACTORY_PAUSED == 'false')", ""),
                                     "only when FACTORY_RELEASE_AUTO is true"),
            "a cut under a Pause": (LIVE.replace(" && (vars.FACTORY_PAUSED == '' || vars.FACTORY_PAUSED == 'false')", ""),
                                    "only when FACTORY_RELEASE_AUTO is true"),
            # Record 2113: a dispatch is the Maintainer's account's alone, by its id, and the job runs on a first
            # attempt alone, for a re-run keeps the dispatcher's id; a refused dispatch reaches no schedule.
            "a dispatch by any account": (LIVE.replace(" && " + DISPATCHER, ""), "on the Maintainer's dispatch"),
            "a dispatch by the workflow's own token": (LIVE.replace(DISPATCHER, "github.actor_id == '%d'"
                                                                    % ACCOUNTS["workflow_token"]["id"]),
                                                       "on the Maintainer's dispatch"),
            "a re-run": (LIVE.replace("github.run_attempt == '1' && ", ""), "on a first attempt"),
            "a refused dispatch on the schedule's branch": (LIVE.replace("(github.event_name == 'schedule' && ", "("),
                                                            "on the Maintainer's dispatch"),
            "one cancelling another": (LIVE.replace("cancel-in-progress: false", "cancel-in-progress: true"),
                                       "never cancels one in progress"),
            "an input more": (LIVE.replace("      to:\n", "      force:\n        required: false\n        type: string\n"
                                                         "      to:\n"), "runs on workflow_dispatch, with the inputs"),
            "a version required": (LIVE.replace("      version:\n        required: false\n",
                                                "      version:\n        required: true\n"),
                                   "runs on workflow_dispatch, with the inputs"),
            "a command more": (LIVE.replace(LAST_COMMAND, LAST_COMMAND + "          - delete\n"),
                               "runs on workflow_dispatch, with the inputs"),
            "a command more past a blank line": (LIVE.replace(LAST_COMMAND, LAST_COMMAND + "\n          - delete\n"),
                                                 "runs on workflow_dispatch, with the inputs"),
            "a command more past a comment": (LIVE.replace(LAST_COMMAND, LAST_COMMAND + "          # more\n          - delete\n"),
                                              "runs on workflow_dispatch, with the inputs"),
            "no rollback of stable": (LIVE.replace(LAST_COMMAND, ""), "runs on workflow_dispatch, with the inputs"),
            "a machine of its own": (LIVE.replace("runs-on: ubuntu-24.04", "runs-on: linux-1"),
                                     "runs on GitHub's own runner"),
            "a longer run": (LIVE.replace("timeout-minutes: 15", "timeout-minutes: 120"), "runs on GitHub's own runner"),
            "another schedule": (LIVE.replace('"41 6 * * 1-5"', '"41 * * * *"'), "runs on workflow_dispatch, with the inputs"),
            "another name": (LIVE.replace("name: sf-release", "name: factory"), "it holds name: sf-release"),
            "a step with a key more": (LIVE.replace("      - run: python3 -m release.move\n",
                                                    "      - run: python3 -m release.move\n        shell: bash\n"),
                                       "its step step has exactly"),
            "the mint named otherwise": (LIVE.replace("      - id: mint\n", "      - id: token\n"),
                                         "its mint step has exactly"),
            # A step that is a bare text, which the reading by keys keeps no entry of, and a `with:` given a text
            # beside its keys (Muse's read of #358).
            "a step of text": (LIVE.replace("    steps:\n", "    steps:\n      - justastring\n", 1),
                               "its steps are"),
            "a step of text, its list at the key's indent": (_compact(LIVE).replace("    steps:\n",
                                                                                  "    steps:\n    - justastring\n", 1),
                                                             "its steps are"),
            "a with given a text": (LIVE.replace('\n        with:\n', '\n        with: x\n', 1), "has a with: it is not given"),
            # An empty `with:` on the step that takes none, and a step of text after the steps' keys (Argon's read of
            # #379).
            "an empty with on a step that takes none": (LIVE.replace(UPLOAD_STEP, "        with:\n" + UPLOAD_STEP),
                                                        "its step step has exactly env, run"),
            # Issue 531: the step's exchanges are uploaded whatever stopped it, as one artifact kept 90 days, and
            # nothing prints them.
            "the exchanges kept only when the step succeeds": (LIVE.replace(UPLOAD_STEP, UPLOAD_STEP.replace(
                "      - if: always()\n        uses:", "      - uses:")), "its upload step has exactly"),
            "the exchanges printed": (LIVE.replace(UPLOAD_STEP, "      - run: cat release-exchanges.json\n" + UPLOAD_STEP),
                                      "its steps are mint, checkout, step, upload"),
            "the exchanges under another name": (LIVE.replace("name: release-exchanges", "name: exchanges"),
                                                 "its upload step is given under with"),
            "the exchanges kept 30 days": (LIVE.replace("retention-days: 90", "retention-days: 30"),
                                           "its upload step is given under with"),
            "a file of the exchanges not named": (LIVE.replace("          RELEASE_EXCHANGES: ${{ github.workspace }}\n", ""),
                                                  "its step step is given under env"),
            # A bare item beside the steps' mappings is not the narrow form at all (issue 371): it stands under no key
            # without a value, where a YAML reader could take it for more of the last step's command.
            "a step of text after the last step": (LIVE + "      - justastring\n", "is not in the narrow form"),
            # One under a key with no value but keys after it is no YAML at all, which no reader would run; the reading
            # of the steps still counts it, past the first step's keys. Any YAML that puts a text past a step's keys is
            # refused as form before that reading, so only this holds it (the Claude review of #392).
            "a step of text under a step's key": (LIVE.replace("        with:\n", "        with:\n          - justastring\n", 1),
                                                  "its steps are"),
            # A checkout at another pin, and a release step that runs another command, are no step of the job's (Argon's
            # read of #358).
            "a checkout at another pin": (LIVE.replace(check_workflows.CHECKOUT[0], "actions/checkout@" + "0" * 40, 1),
                                          "its steps are"),
            "a step that runs another command": (LIVE.replace("run: " + check_workflows.RELEASE_STEP,
                                                              "run: python3 -m release.cut", 1), "its steps are"),
        }
        # What each step is given under `with:` and `env:` is what its keys allow there, so one given neither is refused
        # for a key of its own.
        for kind, keys in check_workflows.RELEASE_STEP_KEYS.items():
            self.assertEqual(set(check_workflows.RELEASE_GIVEN[kind]), keys & {"with", "env"}, kind)
        for why, (text, words) in sorted(cases.items()):
            with self.subTest(why=why):
                self.assertNotEqual(text, LIVE, why)
                self.assertTrue(caught(check_workflows.release_problems(text), words),
                                (why, check_workflows.release_problems(text)))

    def test_the_dispatch_offers_each_command_the_step_runs_and_no_other(self):  # issue 2573
        # A bare rollback stays on next; promote and rollback-stable move stable.
        options = LIVE.split("        options:\n", 1)[1].split("      version:\n", 1)[0]
        self.assertEqual(tuple(line.strip()[2:] for line in options.splitlines()), move.COMMANDS)
        self.assertEqual(move.COMMANDS, ("cut", "move", "rollback", "promote", "rollback-stable"))

    def test_the_dispatcher_is_the_maintainer_the_configuration_names(self):
        # Record 2113: the id is read from config/controller.json. Another Maintainer there passes a file that names
        # him and refuses the live file; an id that is none, no account's or another account's refuses any.
        mine = ACCOUNTS["maintainer"]["id"]
        cases = [(mine + 1, None, None), (mine + 1, LIVE, "on the Maintainer's dispatch"),
                 (None, None, "names no Maintainer's account"), (0, None, "names no Maintainer's account"),
                 (True, None, "names no Maintainer's account"),
                 (ACCOUNTS["workflow_token"]["id"], None, "another account's id"),
                 (ACCOUNTS["approver"]["id"], None, "another account's id"),
                 (ACCOUNTS["lenses"][0]["id"], None, "another account's id"),
                 ("role", None, "another account's id"), ("lens", None, "another account's id"),
                 ("{", None, "names no Maintainer's account"), ("", None, "names no Maintainer's account")]
        for maintainer, release, said in cases:
            with self.subTest(maintainer=maintainer, said=said):
                with tempfile.TemporaryDirectory() as d:
                    root = pathlib.Path(d)
                    (root / "config").mkdir()
                    (root / ".github" / "workflows").mkdir(parents=True)
                    named = LIVE.replace(DISPATCHER, "github.actor_id == '%s'" % maintainer)
                    (root / ".github" / "workflows" / "release.yml").write_text(LIVE if release else named)
                    if maintainer == "{":
                        (root / "config" / "controller.json").write_text("{")
                    elif maintainer != "":       # "" leaves the file out
                        held = json.loads((ROOT / "config" / "controller.json").read_text())
                        if maintainer in ("role", "lens"):  # an id held alone in a dict, or a list, of accounts
                            if maintainer == "role":
                                held["accounts"]["roles"]["a-role"] = {"id": mine + 2}
                            else:
                                held["accounts"]["lenses"].append({"lens": "a-lens", "id": mine + 2})
                            maintainer = mine + 2
                            named = LIVE.replace(DISPATCHER, "github.actor_id == '%s'" % maintainer)
                            (root / ".github" / "workflows" / "release.yml").write_text(named)
                        held["accounts"]["maintainer"]["id"] = maintainer
                        (root / "config" / "controller.json").write_text(json.dumps(held))
                    (root / "config" / "hooks.json").write_text(json.dumps(hooks(maintainer)))     # the list moves too
                    found = [p for p in check_workflows.run(root) if p.startswith(".github/workflows/release.yml: ")]
                    if said is None:
                        self.assertEqual(found, [])
                    else:
                        self.assertTrue(caught(found, said), found)

    def test_the_dispatchers_id_is_the_opener_the_hooks_list_names(self):  # issue 2174
        # The id moved in config/controller.json and release.yml together is refused unless the hooks' list of openers
        # names the Maintainer's login at that id too; an App the list adds beside him changes nothing (decision 0102).
        mine = ACCOUNTS["maintainer"]["id"]
        app = {"login": "an-app[bot]", "id": mine + 5, "is": "an App"}
        his = [one for one in hooks(mine + 1)["openers"] if one["login"] == ACCOUNTS["maintainer"]["login"]]
        login = dict(hooks(mine + 1), openers=[dict(one, login="another") if one in his else one
                                               for one in hooks(mine + 1)["openers"]])
        twice = dict(hooks(mine + 1), openers=hooks(mine + 1)["openers"] + his)
        for listed, said in ((hooks(mine + 1), None), (dict(hooks(mine + 1), openers=hooks(mine + 1)["openers"] + [app]), None),
                             (hooks(mine), "names no opener"), (login, "names no opener"), (twice, "names no opener"),
                             ("{", "names no opener"), ({}, "names no opener"), (None, "names no opener")):
            with self.subTest(listed=listed):
                with tempfile.TemporaryDirectory() as d:
                    root = pathlib.Path(d)
                    (root / "config").mkdir()
                    (root / ".github" / "workflows").mkdir(parents=True)
                    named = LIVE.replace(DISPATCHER, "github.actor_id == '%s'" % (mine + 1))
                    (root / ".github" / "workflows" / "release.yml").write_text(named)
                    held = json.loads((ROOT / "config" / "controller.json").read_text())
                    held["accounts"]["maintainer"]["id"] = mine + 1
                    (root / "config" / "controller.json").write_text(json.dumps(held))
                    if listed is not None:          # None leaves the file out
                        (root / "config" / "hooks.json").write_text(listed if isinstance(listed, str) else json.dumps(listed))
                    found = [p for p in check_workflows.run(root) if p.startswith(".github/workflows/release.yml: ")]
                    if said is None:
                        self.assertEqual(found, [])
                    else:
                        self.assertTrue(caught(found, said), found)

    def test_a_login_that_is_no_text_or_is_empty_names_no_opener(self):  # issue 2297
        # A null login would equal an opener with none, an empty one an empty login, and a number the same number.
        mine = ACCOUNTS["maintainer"]["id"]
        for login in (None, "", 5):
            for opener in ({"id": mine + 1}, {"login": login, "id": mine + 1}):
                with self.subTest(login=login, opener=opener):
                    with tempfile.TemporaryDirectory() as d:
                        root = pathlib.Path(d)
                        (root / "config").mkdir()
                        (root / ".github" / "workflows").mkdir(parents=True)
                        named = LIVE.replace(DISPATCHER, "github.actor_id == '%s'" % (mine + 1))
                        (root / ".github" / "workflows" / "release.yml").write_text(named)
                        held = json.loads((ROOT / "config" / "controller.json").read_text())
                        held["accounts"]["maintainer"].update(id=mine + 1, login=login)
                        (root / "config" / "controller.json").write_text(json.dumps(held))
                        (root / "config" / "hooks.json").write_text(json.dumps(dict(hooks(mine), openers=[opener])))
                        found = [p for p in check_workflows.run(root) if p.startswith(".github/workflows/release.yml: ")]
                        self.assertTrue(caught(found, "names no opener"), found)

    def test_only_release_yml_names_the_release_jobs_environment_key_token_or_step(self):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            for rel in (".github/workflows", "examples/workflows", "docs/standards", "config"):
                (root / rel).mkdir(parents=True)
            for rel in ("examples/workflows/verify.yml", ".github/workflows/verify.yml", "docs/standards/workflows.md",
                        "config/defaults.json", ".github/workflows/release.yml"):
                (root / rel).write_text((ROOT / rel).read_text())
            # Each of the four the release job alone may name, named in another workflow (Muse's read of #358).
            verify = (ROOT / ".github" / "workflows" / "verify.yml").read_text()
            for named in ("RELEASE_TOKEN: ${{ secrets.X }}", "KEY: ${{ secrets.RELEASE_APP_KEY }}",
                          "WHERE: factory-release", "STEP: python3 -m release.move"):
                with self.subTest(named=named):
                    planted = verify.replace("      - run: make tests\n", "      - run: make tests\n        env:\n"
                                             "          %s\n" % named, 1)
                    (root / ".github" / "workflows" / "verify.yml").write_text(planted)
                    found = [p for p in check_workflows.run(root) if "release.yml's alone" in p]
                    self.assertEqual(len(found), 1, check_workflows.run(root))


class Version(unittest.TestCase):
    def test_a_cut_asked_with_no_version_is_of_the_next_patch_or_the_majors_first(self):
        refs = {"factory/v0.1.0": "a" * 40, "factory/v0.2.3": "b" * 40, "factory/v1.0.0": "c" * 40,
                "factory/v0-next": "b" * 40}
        self.assertEqual(cut.next_version("factory/v1-next", refs), "factory/v1.0.1")
        # A later major's Release exists: no cut of v0 is newer than it, so none is named.
        self.assertIsNone(cut.next_version("factory/v0-next", refs))
        refs.pop("factory/v1.0.0")
        self.assertEqual(cut.next_version("factory/v0-next", refs), "factory/v0.2.4")
        self.assertEqual(cut.next_version("factory/v0-next", {}), "factory/v0.1.0")
        self.assertEqual(cut.next_version("factory/v2-next", refs), "factory/v2.1.0")
        for name in ("factory/v0.2.3", "main", None):
            with self.subTest(name=name):
                self.assertIsNone(cut.next_version(name, refs))


if __name__ == "__main__":
    unittest.main()
