"""Every step that mints a token mints it for every read and write its code can reach (slice 1's dry runs, the Factory
Builder's sweep of 2026-11-10). Each step's code is walked statically, from its entry, through every function and
class of `adapters/`, the Harness and the Controller that it calls, to each function that builds a request of
GitHub's itself. Each of those is named here by the permissions, and the levels, GitHub asks for its request, and the
step's token, minted from `config/apps.json` as the step mints it, must hold each one. A function the walk reaches
that builds a request no table names fails it, so a read added anywhere a step reaches is classed before it ships."""
from __future__ import annotations

import ast
import json
import pathlib
import tempfile
import unittest
import unittest.mock

from adapters import effects, identity
from controller import __main__ as pass_main
from harness import apply, queue_step, read
from tools import check_workflows, jsonschema_lite

ROOT = pathlib.Path(__file__).resolve().parent.parent
APPS = json.loads((ROOT / "config" / "apps.json").read_text())
# The approving token's repository grants, as the org owner read them (config/machine-user.json, issue 1018).
TOKEN = json.loads((ROOT / "config" / "machine-user.json").read_text())["token"]
GRANTS = TOKEN["permissions"]["repository"]
APPROVER = next(row for row in json.loads((ROOT / "config" / "credential-ages.json").read_text())["credentials"]
                if row["name"] == "APPROVER_TOKEN")
PACKAGES = ("adapters", "harness", "controller", "release")
READ, WRITE = {"level": "read"}, {"level": "write"}

# Each function that builds a request of GitHub's itself, by the permissions and levels its requests take, as GitHub's
# documentation names each endpoint's fine-grained permission.
R, W = "read", "write"
RAW = {
    "adapters.acceptance._closing": {"pull_requests": R, "issues": R},   # a pull request's closing issues
    "adapters.acceptance.labelled": {"issues": R},
    "adapters.contract._entry": {"contents": R},    # the approved contract and what it protects, at a commit (0184)
    "adapters.artifacts._listed": {"actions": R}, "adapters.artifacts.read": {"actions": R},
    "adapters.candidate.timed_head": {"actions": R},   # the eval's scheduled runs, for a timed cut (issue 2657)
    # A work branch's pull requests, by the head filter, then the next opening's branch by its ref (issue 1059).
    "adapters.branches._opened": {"pull_requests": R}, "adapters.branches.work_head": {"contents": R},
    # The head's rollup, with each check suite's App and workflow run, and the pull request's place in the queue.
    "adapters.checks._read": {"pull_requests": R, "checks": R, "actions": R},
    "adapters.daily._listed": {"actions": R},          # the daily full mutant run's latest, for the pass (issue 2531)
    "adapters.edits.last_edited_at": {"pull_requests": R},
    "adapters.linked.joined": {"issues": R, "pull_requests": R},       # the pull requests that close an issue
    "adapters.effects._check": {"checks": W}, "adapters.effects._comment": {"pull_requests": W},
    "adapters.effects._review": {"pull_requests": W}, "adapters.effects._threads": {"pull_requests": R},
    "adapters.effects._dispatch": {"actions": W}, "adapters.effects.open_issues": {"issues": R},
    # The approving act's own requests: the approval, sent and read back, its reviews and its pull request read; and
    # who the token is, `GET /user`, which takes no grant of the repo's.
    "adapters.effects.approve": {"pull_requests": W}, "adapters.effects.approval_of": {"pull_requests": R},
    "adapters.effects._open_at": {"pull_requests": R}, "adapters.effects.approver_of": {},
    "adapters.effects.tracking": {"issues": W}, "adapters.effects.write_status": {"checks": W},
    # An installation's token, asked by the App's own key, and revoked by itself: no grant of the repo's.
    "adapters.identity.mint": {}, "adapters.identity.revoke": {},
    "adapters.items.open_pull_requests": {"pull_requests": R}, "adapters.items.open_issues": {"issues": R},
    "adapters.issues.own": {"issues": R}, "adapters.issues.edits": {"issues": R},  # an issue, and its edits by GraphQL
    "adapters.issues.default_branch": {"metadata": R, "contents": R},  # the repo's default branch, then its ref (0226)
    "adapters.passes.find": {"actions": R}, "adapters.passes.records": {"actions": R},
    "adapters.passes.behind": {"actions": R},   # the records behind a pass that lists none, for the Runs cache (1491)
    "adapters.passes.started": {"actions": R}, "adapters.passes.written": {"actions": R},
    # FACTORY_PAUSED, the repo's and the org's through the repo.
    "adapters.pause._org_value": {"actions_variables": R}, "adapters.pause._value": {"actions_variables": R},
    "adapters.pull.read": {"pull_requests": R}, "adapters.pull.base": {"contents": R},
    "adapters.pull.blobs": {"contents": R},                            # a compare's files, a binary file's blob ids
    "adapters.pull.change": {"contents": R}, "adapters.pull.changed_paths": {"contents": R},
    "adapters.pull.diff": {"contents": R},
    "adapters.pull.last_push": {"contents": R},                        # a branch's activity (decision 0048, P-47)
    # The queue App's port: the pull request, its threads and its place in the queue, read before each write; and its
    # writes, as config/apps.json's needs name them.
    "adapters.queue.pull": {"pull_requests": R}, "adapters.queue.threads": {"pull_requests": R},
    "adapters.queue.queued": {"pull_requests": R}, "adapters.queue.enqueue": {"contents": W},
    "adapters.queue.dequeue": {"contents": W}, "adapters.queue.resolve": {"contents": W},
    "adapters.records._began": {"actions": R},                         # a run's jobs, for when it began (0193)
    "adapters.records._below": {"actions": R},                         # the count of runs below the floor (1742)
    "adapters.records._slice": {"actions": R},
    "adapters.rules._file_at": {"contents": R},                        # a file at the base: what a push may not touch
    "adapters.seen._check_runs": {"pull_requests": R, "checks": R},    # its head, its checks, then its suites' count
    "adapters.seen._page": {"issues": R, "pull_requests": R},         # a timeline's page, read back to since (1009)
    "adapters.seen._threads": {"pull_requests": R},
    "adapters.seen._state": {"issues": R},                            # an issue that left, by its own read (0235)
    "adapters.seen._unread": {"issues": R},                           # a transferred issue's timeline and comments (1670)
    "adapters.seen.repo_read": {"metadata": R},                       # the repo itself, before a deleted issue ends (1145)
    "adapters.seen.pushes": {"contents": R},                           # the repo's activity, as P-47 reads a branch's
    "adapters.tags._ours": {"contents": R}, "adapters.tags._page": {"contents": R},
    "adapters.texts.issues": {"issues": R}, "adapters.threads._read": {"pull_requests": R},
    "adapters.texts.findings": {"pull_requests": R},                   # a review thread and its first comment (issue 856)
    "adapters.timeline.Accounts": {"metadata": R},                     # a login's permission on the repo
    "adapters.timeline._content": {"contents": R},                     # a commit's content, compared with its base
    "adapters.timeline._paged": {"issues": R, "pull_requests": R},     # the timeline, and the reviews
    "harness.head.fetch": {"contents": R}, "harness.head.tree": {"contents": R},
    # A push's git objects, read and made; where its branch and commit stand; the draft it opens (issue 838).
    "adapters.push.make_blob": {"contents": W}, "adapters.push.make_commit": {"contents": W},
    "adapters.push.make_tree": {"contents": W}, "adapters.push.read_blob": {"contents": R},
    "adapters.push.read_branch": {"contents": R}, "adapters.push.read_commit": {"contents": R},
    "adapters.push.read_tree": {"contents": R}, "adapters.rules.workflows_at": {"contents": R},
    "adapters.base.beyond": {"contents": R}, "adapters.base.on_default": {"contents": R},
    "adapters.base.stands_at": {"contents": R},
    "adapters.opening._open": {"pull_requests": W}, "adapters.opening.close": {"pull_requests": W},
    "adapters.view.create": {"contents": W},
    # Decision 0239's grant, by GitHub's "Permissions required for GitHub Apps": both settings under Administration alone.
    "adapters.settings._field": {"administration": R}, "adapters.settings.rules_listed": {"metadata": R},
    "adapters.settings.rulesets": {"metadata": R},                    # the repo's rulesets, its organisation's among them
    "adapters.settings.protected_checks": {"administration": R}, "adapters.settings.pattern_checks": {"administration": R},
    "adapters.settings._body": {"checks": R, "statuses": R, "deployments": R},
    "adapters.settings.workflow_runs": {"actions": R},               # a commit's Actions runs (issue 1930)
    # The outcome job's reads of a closed item (issue 2004).
    "adapters.closed._closed_page": {"pull_requests": R}, "adapters.closed._commit": {"checks": R},
    "adapters.closed._final": {"contents": R}, "adapters.closed._opened": {"contents": R},
    "adapters.closed.override": {"actions": R}, "adapters.closed.places": {"pull_requests": R},
    "adapters.closed.compared": {"contents": R},
    "adapters.later._references": {"pull_requests": R, "issues": R},   # a later merge's closing issues (issue 1675)
    "adapters.readiness._file": {"contents": R},       # a Consumer repo's file at its default branch's head (issue 401)
    # GitHub lists the repo's read under Metadata, but shows security_and_analysis only to an admin's view: the field's
    # visibility, not the endpoint, sets the grant, so Administration is asked too (issue 401).
    "adapters.readiness.scanning": {"metadata": R, "administration": R},
    "adapters.readiness.environments": {"actions": R}, "adapters.readiness._branches": {"actions": R},
    "adapters.readiness.apps": {"organization_administration": R},   # the organisation's installations
}
# How many requests each of those builds itself: one more, in a function already classed, is classed again first.
SITES = {
    "adapters.acceptance._closing": 1,
    "adapters.acceptance.labelled": 1,
    "adapters.contract._entry": 1,
    "adapters.artifacts._listed": 1,
    "adapters.artifacts.read": 1,
    "adapters.candidate.timed_head": 1,
    "adapters.branches._opened": 1,
    "adapters.closed._closed_page": 1,
    "adapters.closed._commit": 1,
    "adapters.closed._final": 1,
    "adapters.closed._opened": 3,
    "adapters.closed.override": 1,
    "adapters.closed.places": 1,
    "adapters.closed.compared": 2,
    "adapters.later._references": 1,
    "adapters.branches.work_head": 1,
    "adapters.checks._read": 2,       # its two queries, the second with each suite's branch: the same reads
    "adapters.daily._listed": 1,
    "adapters.edits.last_edited_at": 1,
    "adapters.effects._check": 3,
    "adapters.effects._comment": 3,
    "adapters.effects._dispatch": 1,
    "adapters.effects._review": 3,
    "adapters.effects._threads": 1,
    "adapters.effects._open_at": 1,
    "adapters.effects.approval_of": 1,
    "adapters.effects.approve": 2,
    "adapters.effects.approver_of": 1,
    "adapters.effects.open_issues": 1,
    "adapters.effects.tracking": 3,
    "adapters.effects.write_status": 3,
    "adapters.identity.mint": 2,
    "adapters.identity.revoke": 1,
    "adapters.issues.default_branch": 2,
    "adapters.issues.edits": 1,
    "adapters.issues.own": 1,
    "adapters.items.open_issues": 1,
    "adapters.items.open_pull_requests": 1,
    "adapters.linked.joined": 1,
    "adapters.passes.behind": 1,
    "adapters.passes.find": 1,
    "adapters.passes.records": 1,
    "adapters.passes.started": 1,
    "adapters.passes.written": 1,
    "adapters.pause._org_value": 1,
    "adapters.pause._value": 1,
    "adapters.pull.base": 1,
    "adapters.pull.blobs": 1,
    "adapters.pull.change": 1,
    "adapters.pull.changed_paths": 1,
    "adapters.pull.diff": 1,
    "adapters.pull.last_push": 1,
    "adapters.pull.read": 1,
    "adapters.queue.dequeue": 1,
    "adapters.queue.enqueue": 1,
    "adapters.queue.pull": 1,
    "adapters.queue.queued": 1,
    "adapters.queue.resolve": 1,
    "adapters.queue.threads": 1,
    "adapters.records._began": 1,
    "adapters.records._below": 1,
    "adapters.records._slice": 1,
    "adapters.rules._file_at": 1,
    "adapters.seen._check_runs": 3,
    "adapters.seen._page": 1,
    "adapters.seen._state": 1,
    "adapters.seen._unread": 1,
    "adapters.seen._threads": 1,
    "adapters.seen.repo_read": 1,
    "adapters.seen.pushes": 1,
    "adapters.tags._ours": 1,
    "adapters.tags._page": 1,
    "adapters.texts.findings": 1,
    "adapters.texts.issues": 1,
    "adapters.threads._read": 1,
    "adapters.timeline.Accounts": 1,
    "adapters.timeline._content": 1,
    "adapters.timeline._paged": 1,
    "harness.head.fetch": 1,
    "harness.head.tree": 1,
    "adapters.push.make_blob": 1, "adapters.push.make_commit": 1, "adapters.push.make_tree": 1,
    "adapters.push.read_blob": 1, "adapters.push.read_branch": 1, "adapters.push.read_commit": 1,
    "adapters.push.read_tree": 1, "adapters.rules.workflows_at": 1, "adapters.base.beyond": 1,
    "adapters.base.on_default": 1, "adapters.base.stands_at": 1, "adapters.opening._open": 3, "adapters.opening.close": 3,
    "adapters.view.create": 1,
    "adapters.settings._field": 1, "adapters.settings.rules_listed": 1, "adapters.settings._body": 1,
    "adapters.settings.workflow_runs": 1, "adapters.settings.protected_checks": 1, "adapters.settings.pattern_checks": 1,
    "adapters.settings.rulesets": 1,
    "adapters.readiness._file": 1, "adapters.readiness.scanning": 1, "adapters.readiness.environments": 1,
    "adapters.readiness._branches": 1, "adapters.readiness.apps": 1,
}
# Every request the approving act can reach, through the machine user's token: one more, a mint among them, is seen.
APPROVING = [
    "adapters.acceptance._closing",
    "adapters.acceptance.labelled",
    "adapters.artifacts._listed",
    "adapters.artifacts.read",
    "adapters.checks._read",
    "adapters.contract._entry",                # the contract a person approved, for a labelled issue (issue 2570)
    "adapters.edits.last_edited_at",
    "adapters.effects._open_at",
    "adapters.effects.approval_of",
    "adapters.effects.approve",
    "adapters.effects.approver_of",
    "adapters.issues.own",                     # how the issue a Factory pull request was opened for stands (0232)
    "adapters.passes.find",
    "adapters.pause._org_value",
    "adapters.pause._value",
    "adapters.pull.base",
    "adapters.pull.blobs",
    "adapters.pull.changed_paths",
    "adapters.pull.diff",
    "adapters.pull.last_push",
    "adapters.pull.read",
    "adapters.records._began",
    "adapters.records._below",
    "adapters.records._slice",
    "adapters.threads._read",
    "adapters.timeline.Accounts",
    "adapters.timeline._content",
    "adapters.timeline._paged",
]
# A request of GitHub's, built where it is sent: whatever function builds one reads or writes GitHub itself.
REQUESTS = {"request", "download", "tarball"}


def imports(tree) -> dict:
    """Each name a module imports from the packages walked: a module by its dotted name, or a name of one, `m:name`."""
    names = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module in PACKAGES:
            for alias in node.names:
                names[alias.asname or alias.name] = "%s.%s" % (node.module, alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module and node.module.split(".")[0] in PACKAGES:
            for alias in node.names:
                names[alias.asname or alias.name] = "%s:%s" % (node.module, alias.name)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.split(".")[0] in PACKAGES:
                    # `import a.b` binds `a`, through which `a.b.f` is reached; `import a.b as c` binds `c` to `a.b`.
                    names[alias.asname or alias.name.split(".")[0]] = alias.name if alias.asname else alias.name.split(".")[0]
    return names


def dotted_name(node) -> list:
    """`a.b.c` as `["a", "b", "c"]`, for a name and the attributes on it; empty for anything else."""
    parts = []
    while isinstance(node, ast.Attribute):
        parts.insert(0, node.attr)
        node = node.value
    return [node.id] + parts if isinstance(node, ast.Name) else []


def resolve(module: str, rest: list) -> tuple:
    """`(module, name)` for `module.rest...`: the deepest module of the packages walked the dotted name holds, and the
    function or class named after it."""
    for depth in range(len(rest), -1, -1):
        candidate = ".".join([module] + rest[:depth])
        if (ROOT / (candidate.replace(".", "/") + ".py")).exists() and depth < len(rest):
            return candidate, ".".join(rest[depth:])
    return module, ".".join(rest)


def requests_in(dotted: str, name: str) -> int:
    """How many requests of GitHub's `name` of the module `dotted` builds itself, in its own body."""
    tree = ast.parse((ROOT / (dotted.replace(".", "/") + ".py")).read_text())
    names = imports(tree)
    defined = {n.name: n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
    count = 0
    for node in ast.walk(defined[name]):
        if not isinstance(node, ast.Call):
            continue
        chain = dotted_name(node.func)
        if not chain or chain[0] not in names:
            continue
        target = names[chain[0]]
        if ":" in target:
            module, function_ = target.split(":")[0], ".".join([target.split(":")[1]] + chain[1:])
        else:
            module, function_ = resolve(target, chain[1:])
        count += module == "adapters.github" and function_ in REQUESTS
    return count


def reached(dotted: str, function: str) -> set:
    """Each function that builds a request of GitHub's itself, by its dotted name, that `function` of the module
    `dotted` can reach, through every function and class it calls of the packages walked."""
    leaves, seen = set(), set()

    def follow(dotted, name):
        if (dotted, name) in seen:
            return
        seen.add((dotted, name))
        path = ROOT / (dotted.replace(".", "/") + ".py")
        if not path.exists():
            return
        tree = ast.parse(path.read_text())
        names = imports(tree)
        defined = {n.name: n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
        if name not in defined:
            return
        for node in ast.walk(defined[name]):
            if not isinstance(node, ast.Call):
                continue
            called = node.func
            chain = dotted_name(called)
            if isinstance(called, ast.Attribute) and chain and chain[0] in names:
                target = names[chain[0]]
                if ":" in target:
                    module, function_ = target.split(":")[0], ".".join([target.split(":")[1]] + chain[1:])
                else:
                    module, function_ = resolve(target, chain[1:])
            elif isinstance(called, ast.Name) and called.id in defined:
                module, function_ = dotted, called.id
            elif isinstance(called, ast.Name) and called.id in names and ":" in names[called.id]:
                module, function_ = names[called.id].split(":")
            else:
                continue
            if module == "adapters.github":
                if function_ in REQUESTS:
                    leaves.add("%s.%s" % (dotted, name))
                continue
            follow(module, function_.split(".")[0])      # a function, or the class whose method is called
    follow(dotted, function)
    return leaves


def walked(entry) -> set:
    """What a step's entry reaches: one `(module, function)`, or a tuple of them for a step not yet wired as one."""
    return reached(*entry) if isinstance(entry[0], str) else set().union(*[reached(*one) for one in entry])


def taken(leaf: str) -> dict:
    """What `leaf` takes, `{permission: level}`."""
    return RAW.get(leaf, {})


def role_minted(role: str, names) -> dict:
    """The read token `apply` mints from `role`'s own App, or nothing while that App cannot grant `names`."""
    if role not in APPS["apps"]:
        return {}
    return identity.granted(APPS["apps"][role], APPS["needs"], names, "read")


def effects_minted() -> dict:
    """The Controller's token for its writes step, as `adapters/effects.controller_token` asks the mint for it, observed
    at the mint, never worked out beside it."""
    asked = []
    with unittest.mock.patch.object(effects.identity, "from_key",
                                    lambda app, repo, wanted, key, now, connect: asked.append(wanted) or ("t", None)):
        effects.controller_token({"CONTROLLER_APP_KEY": "a key"}, {"home": {"repo": "combsmith/software-factory"}}, 0)
    (wanted,) = asked
    return wanted


def job_granted(workflow: str, job: str) -> dict:
    """The token `workflow`'s `job` is granted, read from the file, each permission as the token's needs name it, and
    metadata, which every job's token holds."""
    entries, _ = check_workflows.read((ROOT / ".github" / "workflows" / workflow).read_text())
    held = {e["key"].replace("-", "_"): e["value"] for e in entries if e["path"] == ["jobs", job, "permissions"]}
    return dict(held, metadata="read")


# Each step that mints a token: its entry; the permissions it mints, from `config/apps.json` as the step mints them; and
# the reads and writes it makes through another token than the one it mints, each with the token.
GRANT = ("adapters.settings._field", "adapters.settings.rules_listed", "adapters.settings.rulesets",
         "adapters.settings.protected_checks", "adapters.settings.pattern_checks", "adapters.settings._body")
EFFECTS = dict.fromkeys(("adapters.effects._check", "adapters.effects._comment", "adapters.effects._review",
                         "adapters.effects._threads", "adapters.opening._open", "adapters.opening.close",
                         "adapters.push.make_blob", "adapters.push.make_tree", "adapters.push.make_commit"),
                        "each Effect's own token, minted from that Effect's need (harness/apply.py)")
STEPS = {
    "the reader": (("harness.read", "step"),
                   lambda: read.wanted({"app": APPS["apps"]["reader"], "needs": APPS["needs"]}), {}),
    # One step mints by its Run's item: a pull request's reads through pr-review's App, an issue's through qa-lead's.
    # Only an issue's opening, its implementing Run and a fix are given `work`, and so reach the push's grant (2755).
    "apply's read again": (("harness.apply_step", "written"),
                           lambda: identity.granted(APPS["apps"]["pr-review"], APPS["needs"], apply.READS, "read"),
                           dict(EFFECTS, **dict.fromkeys(GRANT, "an issue's opening, its implementing Run and a fix "
                                                               "alone: read through their Role's App"))),
    "an issue's apply": (("harness.apply_step", "written"), lambda: role_minted("qa-lead", apply.ISSUE_READS), EFFECTS),
    "the queue App's act": (("harness.queue_step", "written"),
                            lambda: dict(identity.granted(APPS["apps"]["queue"], APPS["needs"], queue_step.READS, "read"),
                                         **identity.granted(APPS["apps"]["queue"], APPS["needs"], queue_step.NEEDS, "write")),
                            dict.fromkeys(("adapters.passes.find", "adapters.artifacts._listed", "adapters.artifacts.read"),
                                          "the pass record, read through the job's own token, `GITHUB_TOKEN`, before any "
                                          "is minted")),
    "the pass": (("controller.__main__", "main"),
                 lambda: pass_main.wanted({"app": APPS["apps"]["controller"], "needs": APPS["needs"]}), {}),
    "the pass's writes": (("adapters.effects", "main"), effects_minted,
                          {"adapters.effects._dispatch": "the pass job's own token, `WORKFLOW_TOKEN`, with actions: write"}),
    # The outcome read runs under the job's own token, as its workflow grants it (issue 2004). The view's dated files:
    # no App mints one yet, so they are owed (issue 1686).
    "the outcome read": (("adapters.outcome_step", "main"), lambda: job_granted(check_workflows.OUTCOMES, "read"), {}),
    "the view's files": (("controller.publish", "publish"), lambda: {}, {}),
}
# The approving act's reads its token lacks, by level (issue 1018): owed, not ruled, as are private Consumers.
APPROVING_OWED = {
    ("adapters.artifacts._listed", "actions", R), ("adapters.artifacts.read", "actions", R),
    ("adapters.passes.find", "actions", R), ("adapters.records._began", "actions", R),
    ("adapters.records._below", "actions", R), ("adapters.records._slice", "actions", R),
    ("adapters.checks._read", "actions", R), ("adapters.checks._read", "checks", R),
}
# The token's reach, owed too: decision 0055 says this repo alone.
REACH_OWED = "all"

# What a step is owed, by the issue that holds it, while that step is not live: the permissions its App does not grant
# yet. An issue's apply is owed none: qa-lead's App is granted apply.ISSUE_READS (#1862).
OWED = {"the view's files": {"contents"}}


def short(held: dict, leaf: str) -> set:
    """Each permission `leaf` takes that `held` does not hold at its level."""
    return {(leaf, permission) for permission, level in taken(leaf).items()
            if permission not in held or identity.LEVELS.index(held[permission]) < identity.LEVELS.index(level)}


class TokenNeeds(unittest.TestCase):
    def test_every_read_a_step_can_reach_is_named(self):
        # A function the walk reaches that no table names is a read no token was checked for: it is classed before it
        # ships, a request built outside adapters/ among them.
        for step, (entry, _, _) in STEPS.items():
            unknown = sorted(walked(entry) - set(RAW))
            self.assertEqual(unknown, [], step)

    def test_each_classed_function_builds_the_requests_it_was_classed_for(self):
        # A request added inside a function already classed is seen: the count of requests it builds is pinned, so the
        # function is classed again before its new request ships.
        self.assertEqual(set(SITES), set(RAW))
        for leaf, count in SITES.items():
            module, name = leaf.rsplit(".", 1)
            self.assertEqual(requests_in(module, name), count, leaf)

    def test_a_request_through_a_dotted_import_is_reached(self):
        # `import adapters.github` and `adapters.github.request(...)` is reached as the request it builds.
        with tempfile.TemporaryDirectory() as folder, unittest.mock.patch(__name__ + ".ROOT", pathlib.Path(folder)):
            for package in ("adapters", "harness"):
                pathlib.Path(folder, package).mkdir()
            pathlib.Path(folder, "adapters", "github.py").write_text("")
            pathlib.Path(folder, "harness", "probe.py").write_text(
                "import adapters.github\n\n\ndef step(transport):\n"
                "    return transport.send(adapters.github.request(\"GET\", \"/repos/a/b/actions/secrets\"))\n")
            self.assertEqual(reached("harness.probe", "step"), {"harness.probe.step"})
            self.assertEqual(requests_in("harness.probe", "step"), 1)

    def test_each_step_mints_every_permission_its_reads_take(self):
        # Slice 1's third dry run stopped in apply as pause_unreadable: apply's token held no actions_variables for the
        # Pause its read again reads. Each step's token is held here to every read and write its code can reach, each at
        # its level.
        for step, (entry, minted, other) in STEPS.items():
            held = minted()
            missing = {permission for _, permission in
                       set().union(*[short(held, leaf) for leaf in walked(entry) - set(other)])}
            owed = OWED.get(step, set())
            self.assertEqual(sorted(missing - owed), [], step)
            # An owed gap that is closed is no longer owed: its exception is taken out with it.
            self.assertEqual(sorted(owed - missing), [], step)
        # An owed step is not live: its App is not registered.
        if "the view's files" in OWED:
            self.assertNotIn("combsmith-sf-view", [app.get("name") for app in APPS["apps"].values()])

    def test_applys_read_again_gives_the_job_its_work(self):
        # `job` is given the `work` an opening's push and draft read the grant through (issue 838).
        tree = ast.parse((ROOT / "harness" / "apply_step.py").read_text())
        calls = [node for node in ast.walk(tree) if isinstance(node, ast.Call) and dotted_name(node.func) == ["apply", "job"]]
        self.assertEqual(len(calls), 1)
        self.assertEqual(([type(arg) for arg in calls[0].args if isinstance(arg, ast.Starred)], len(calls[0].args),
                          [keyword.arg for keyword in calls[0].keywords]), ([], 8, ["held", "work"]))

    def test_an_issues_apply_granted_its_reads_holds_every_read_it_reaches(self):
        # The grant the Maintainer gives qa-lead's App is apply.ISSUE_READS: each read the walk reaches is held by it,
        # at read alone (issue 1862).
        entry, _, other = STEPS["an issue's apply"]
        app = {"permissions": {}}
        for name in apply.ISSUE_READS:
            need = APPS["needs"][name]
            app["permissions"].setdefault(need["permission"], {"level": need["level"], "needs": []})["needs"].append(name)
        held = identity.granted(app, APPS["needs"], apply.ISSUE_READS, "read")
        self.assertEqual(sorted(set().union(*[short(held, leaf) for leaf in walked(entry) - set(other)])), [])
        self.assertEqual(sorted(held), ["actions", "actions_variables", "administration", "checks", "contents",
                                        "deployments", "issues", "metadata", "pull_requests", "statuses"])
        self.assertEqual(set(held.values()), {"read"})

    def test_a_fix_granted_its_reads_holds_every_read_it_reaches(self):
        # The author Role's App, granted apply.FIX_READS, holds each read the walk reaches, its push's grant among them,
        # at read alone (issue 2572). No App is registered for it yet: the grant is the Maintainer's.
        entry, _, other = STEPS["an issue's apply"]
        app = {"permissions": {}}
        for name in apply.FIX_READS:
            need = APPS["needs"][name]
            app["permissions"].setdefault(need["permission"], {"level": need["level"], "needs": []})["needs"].append(name)
        held = identity.granted(app, APPS["needs"], apply.FIX_READS, "read")
        self.assertEqual(sorted(set().union(*[short(held, leaf) for leaf in walked(entry) - set(other)])), [])
        self.assertEqual(set(held.values()), {"read"})

    def test_qa_leads_key_reaches_no_workflow_while_no_role_opens(self):
        # qa-lead's App is registered before any Role opens a pull request: while the intent names no Role, no workflow
        # names its key, as tools/check_workflows.py holds the row's workflows to the files that name it (issue 1852).
        defaults = json.loads((ROOT / "config" / "defaults.json").read_text())
        rows = json.loads((ROOT / "config" / "credential-ages.json").read_text())["credentials"]
        key = APPS["apps"]["qa-lead"]["key"]["secret"]
        self.assertIsNone(defaults["issues"]["intents"]["open-pull-request"])
        self.assertEqual([row["workflows"] for row in rows if row["name"] == key], [[]])

    def test_an_app_may_hold_each_permission_a_need_names(self):
        # A need's permission is one an App's grant may name: an App, here the controller's, granted apply.ISSUE_READS is
        # valid apps/1.
        schema = json.loads((ROOT / "schemas" / "apps.schema.json").read_text())
        self.assertEqual(set(schema["$defs"]["app"]["properties"]["permissions"]["properties"]),
                         set(schema["$defs"]["permission"]["enum"]))
        config = json.loads(json.dumps(APPS))
        permissions = config["apps"]["controller"]["permissions"]
        for name in apply.ISSUE_READS:
            need = APPS["needs"][name]
            permissions.setdefault(need["permission"], {"level": "read", "needs": []})["needs"].append(name)
        self.assertEqual(jsonschema_lite.validate(config, schema), [])

    def test_a_write_is_held_at_its_level(self):
        # A read grant is not a write's: the level is held, not the permission's name alone.
        self.assertEqual(short({"contents": "read"}, "adapters.queue.enqueue"), {("adapters.queue.enqueue", "contents")})
        self.assertEqual(short({"contents": "write"}, "adapters.queue.enqueue"), set())
        self.assertEqual(short({"contents": "write"}, "harness.head.fetch"), set())

    def test_the_walk_reaches_the_reads_each_step_is_known_to_make(self):
        # The walk is no check if it reaches nothing: each step reaches the reads its own code names, and a request built
        # in a step's own module is reached as that function's.
        self.assertTrue({"adapters.passes.find", "adapters.checks._read", "adapters.texts.issues", "harness.head.fetch"}
                        <= reached("harness.read", "step"))
        self.assertTrue({"adapters.passes.find", "adapters.checks._read", "adapters.pause._value"}
                        <= reached("harness.apply_step", "written"))
        # The read again reads the issue a Factory pull request was opened for, as the pass joins it (decision 0232,
        # issue 964): apply's token holds issues: read for it, and the approving act's reads name it.
        self.assertIn("adapters.issues.own", reached("harness.reread", "issue_stood"))
        self.assertIn("adapters.issues.own", reached("harness.apply_step", "written"))
        self.assertIn("adapters.issues.own", reached("harness.approve_step", "written"))
        self.assertTrue({"adapters.queue.pull", "adapters.queue.enqueue"} <= reached("harness.queue_step", "written"))
        self.assertTrue({"adapters.items.open_pull_requests", "adapters.items.open_issues", "adapters.issues.own", "adapters.linked.joined",
                         "adapters.checks._read", "adapters.pause._value",
                         "adapters.seen._check_runs"} <= reached("controller.__main__", "main"))
        self.assertTrue({"adapters.pause._value", "adapters.effects.open_issues", "adapters.effects.write_status"}
                        <= reached("adapters.effects", "main"))
        self.assertEqual(reached("controller.publish", "publish"), {"adapters.view.create"})
        self.assertEqual(reached("controller.outcome_job", "handed"), set())
        self.assertTrue({"adapters.closed._closed_page", "adapters.closed.places", "adapters.closed.override"}
                        <= reached("controller.outcome_job", "derived"))

    def test_the_approving_act_mints_no_token(self):
        # Its reads and its one write go through the machine user's token, which the workflow gives it: no App's token is
        # minted, by from_key or by mint itself, so there is none to hold here (harness/approve_step.py).
        # Every request it makes is pinned, so a new one, a mint among them, fails here.
        self.assertEqual(sorted(reached("harness.approve_step", "written")), APPROVING)
        self.assertIn("adapters.identity.mint", reached("harness.read", "step"))     # as the reader's step mints one

    def test_the_approving_act_is_held_to_its_tokens_grants(self):
        # Each request the act reaches is held to its token's grants; the gap is owed exactly, by its level.
        leaves = reached("harness.approve_step", "written")
        self.assertEqual(leaves - set(RAW), set())
        missing = {(leaf, permission, taken(leaf)[permission]) for leaf in leaves for _, permission in short(GRANTS, leaf)}
        self.assertEqual(sorted(missing - APPROVING_OWED), [])
        self.assertEqual(sorted(APPROVING_OWED - missing), [])
        # The approval itself is a write: a read grant would not send it.
        self.assertEqual(short({"pull_requests": "read"}, "adapters.effects.approve"),
                         {("adapters.effects.approve", "pull_requests")})
        # A narrowed reach is taken out of the owed reach with it.
        self.assertEqual(TOKEN["repository_selection"], REACH_OWED)

    def test_the_tokens_grants_were_read_after_its_last_rotation(self):
        # A rotation after the read leaves the grants of a token that is gone.
        self.assertGreaterEqual(TOKEN["read_on"], APPROVER["rotated_on"])
        self.assertEqual(TOKEN["expires_on"], APPROVER["expires_on"])

if __name__ == "__main__":
    unittest.main()
