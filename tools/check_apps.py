"""The Apps' permissions: each serves a need, as the table of needs maps it, and the reader writes nothing.

A need is a code. `effect:` is an Effect a Result requests and `apply` makes; `write:` is a write
the Controller makes that is not an Effect; `read:` is something read. The table in
`config/apps.json` maps each need to one permission and level, or says what it waits on.
No App holds, and no need maps to, what `_refused` refuses; the release App holds `workflows` (EXCEPT).
No App or need holds at write what READ_ONLY names.
A write serves a read too.

The data is held to what GitHub granted (decision 0035). Trial P-39's fixtures record each App's registration, the
org's installations as GitHub listed them, and the repos each installation reaches. Each fixture's verdict is
`pass`, each read was answered 200, and each list was read whole: one page, each item once, as many as it counts.
The repos an installation reaches are read no earlier than it last changed, by the date GitHub's answer carries and
the installations' read records. For each App, its registration and its installation are of its `app_id` and its
name, with exactly the permissions and levels here and no events; the installation is on `selected` repos; and it
reaches exactly `installed_on`. Anything short fails; no key is stored. Each App's key is kept in
the environment of the one job that holds it (design §4.9): the Controller's in the poller's, the reader's in
`run`'s, the queue App's in the queue step's (issue 381), the release App's in the release job's (ruling 4′ of issue
197), and each Role's in `apply`'s. A job that names an
environment reads every secret in it, so no other job's environment may hold a key, and `run`, which reads untrusted
text, never holds one that writes. The secret is named for the App.
"""
from __future__ import annotations

import datetime
import email.utils
import json
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent
READER = "reader"
PREFIX = "combsmith-sf-"
WRITES = ("effect:", "write:")
FACT = "read:facts."
# Permissions no Factory App holds. Without `workflows` GitHub refuses an App's push under
# .github/workflows/, so a Role cannot change what a required Lens runs; with `security_events` an App could upload to
# code scanning under CodeQL's tool and category, and might stand for CodeQL's verdict (design, trial P-36).
NEVER = ("workflows", "security_events",  # and, whatever the schema allows (issue 2073):
         "environments",        # where the Apps' keys are kept
         "secrets",             # sets the secrets a workflow reads
         "repository_hooks",    # sends events anywhere
         "secret_scanning_alerts",  # at read, returns the secret values found
         "dependabot_secrets",  # the secrets Dependabot's runs read
         "members",             # team membership makes a code owner (decision 0108)
         "team_discussions",    # an organization permission without the prefix
         "packages",            # publishes or deletes the packages the repo's runs pull
         "attestations",        # signs a build's provenance in the repo's name
         "pages",               # builds and publishes the repo's site
         "single_file",         # reads or writes a file by its path, whatever the App's contents
         "repository_advisories",  # drafts and publishes the repo's security advisories
         "vulnerability_alerts",   # reads and dismisses the repo's Dependabot alerts
         "merge_queues",        # changes what the merge queue holds and merges
         "custom_properties",   # sets the properties a ruleset may target
         "repository_custom_properties",  # the same, by GitHub's other name
         "code_quality",        # might stand for a tool's verdict
         "artifact_metadata",   # signs provenance, as attestations
         "copilot_requests",    # asks Copilot in the repo's name
         "models",              # calls GitHub's models in the org's name
         "drives",              # GitHub documents no effect for it
         "discussions",         # writes the repo's discussions
         "repository_projects")  # changes the repo's projects
ORG = "organization_"                    # reaches past the repos an App is installed on
SPACES = "codespaces"                    # runs a machine with the repo's secrets, or reads or sets them
ENTERPRISE = "enterprise_"               # reaches past the org
# The one App that holds one of them. A tag on a commit that touches .github/workflows/ needs `workflows` (ruling 4′ of
# issue 197), and every Release is such a commit in time. Only release.yml names its key, whose every line
# tools/check_workflows.py holds; factory-release's deployment branches, main's alone, are a setting nothing here reads
# (decision 0114).
EXCEPT = {"workflows": "release"}
# Held at read at most; each says what it does at write (decision 2187; issue 2221 for statuses).
READ_ONLY = {
    "actions": "re-runs, cancels or dispatches workflows and changes their artifacts",
    "administration": "changes the repo's settings and rulesets",
    "actions_variables": "sets or clears the Pause and the release switch",
    "statuses": "sets a commit status under a required context's name, which might stand for a Lens's verdict",
}
# An App that pushes a change may not report on it: harness/push_loop.py takes each App config/apps.json lists for
# the Factory's own reporter (issue 2393). `statuses` is held at read at most anyway.
PUSH = "effect:push_commits"
REPORTS = ("checks", "statuses", "deployments")
REPO = re.compile(r"^[a-z0-9][a-z0-9-]*/[a-z0-9][a-z0-9._-]*$")
# What trial P-39 recorded: in trials/P-39.json or a fixture of it, as P-39.grants.json and P-39.reach.json. Each read
# is found by its call: the org's installations, an App's registration, and the repos an installation reaches.
TRIAL = "P-39"
CODE_OWNER = "@combsmith/org-leads"     # as `.github/CODEOWNERS` names it, and `tools/check_rulesets.py` holds it
INSTALLATIONS = "GET /orgs/combsmith/installations"
REGISTRATION = "GET /apps/"
REACH = "GET /installation/repositories"
# A read that lists: the field its list is in, and the field each item of it is known by.
LISTS = {"installations": ("installations", "app_id"), "reach": ("repositories", "full_name")}
# The job that holds each App's key (design §4.9), and the environment each job names (decision 0035). Every App not
# named here is a Role's, whose key `apply` holds; so several Roles' keys share apply's environment, and nothing else.
HOLDER = {"controller": "poller", READER: "run", "queue": "queue", "release": "release"}
ROLE_HOLDER = "apply"
ENVIRONMENT = {"poller": "factory-poller", "apply": "factory-apply", "run": "factory-run",
               "queue": "factory-queue", "release": "factory-release"}


def _kind(call) -> str:
    """Which of P-39's reads a call is: installations, registration or reach; or "" for none of them."""
    if not isinstance(call, str):
        return ""
    if call == INSTALLATIONS:
        return "installations"
    if call.startswith(REGISTRATION):
        return "registration"
    if call == REACH or call.startswith(REACH + "?"):
        return "reach"
    return ""


def _short(kind: str, body: dict, headers) -> str:
    """Why a read that lists cannot be held to the data, or "" if it was read whole: one page, each item once."""
    field, key = LISTS[kind]
    listed = body.get(field)
    if not isinstance(listed, list):
        return "holds no list of %s" % field
    if isinstance(headers, dict) and any(str(name).lower() == "link" for name in headers):
        return "has a link header, so it is one page of more"
    keys = [item.get(key) if isinstance(item, dict) else None for item in listed]
    twice = sorted({str(k) for k in keys if keys.count(k) > 1})
    if twice:
        return "lists %s%s more than once" % ("App " if kind == "installations" else "", ", ".join(twice))
    if body.get("total_count") != len(set(map(str, keys))):
        return "lists %d of the %s it counts" % (len(listed), body.get("total_count"))
    return ""


def _reads(root: pathlib.Path) -> tuple:
    """({kind: [(fixture, who asked, body)]} for each read P-39 recorded, and "answered_at": {the id of a reach read's
    body: the date GitHub's answer carries}, one to each read; [problems with the fixtures])."""
    reads, problems = {"installations": [], "registration": [], "reach": [], "answered_at": {}}, []
    paths = sorted((root / "trials").glob(TRIAL + ".json")) + sorted((root / "trials").glob(TRIAL + ".*.json"))
    for path in paths:
        rel = "trials/" + path.name
        try:
            data = json.loads(path.read_text())
        except (OSError, ValueError) as err:
            problems.append("%s cannot be read, so no App can be held to it: %s" % (rel, err))
            continue
        data = data if isinstance(data, dict) else {}
        if data.get("verdict") != "pass":
            problems.append("%s: its verdict is %s; P-39 passes only if each of its fixtures does, and no App's key is "
                            "stored until then, so correct the registration and run %s again"
                            % (rel, data.get("verdict"), TRIAL))
        exchanges = data.get("exchanges")
        for exchange in exchanges if isinstance(exchanges, list) else []:
            request = exchange.get("request") if isinstance(exchange, dict) else None
            kind = _kind(request.get("call")) if isinstance(request, dict) else ""
            if not kind:
                continue
            response = exchange.get("response") if isinstance(exchange.get("response"), dict) else {}
            body = response.get("body")
            if response.get("status") != 200 or not isinstance(body, dict):
                problems.append("%s: its read %s was answered %s, not 200, so it holds nothing GitHub granted; run %s "
                                "again" % (rel, request.get("call"), response.get("status"), TRIAL))
                continue
            short = _short(kind, body, response.get("headers")) if kind in LISTS else ""
            if short:
                problems.append("%s: its read %s %s; a list not read whole cannot be held to the data, so run %s "
                                "again" % (rel, request.get("call"), short, TRIAL))
                continue
            asker = request.get("as") if isinstance(request.get("as"), dict) else {}
            reads[kind].append((rel, asker.get("name"), body))
            if kind == "reach":
                headers = response.get("headers") if isinstance(response.get("headers"), dict) else {}
                dated = [v for k, v in headers.items() if str(k).lower() == "date"]
                reads["answered_at"][id(body)] = dated[0] if len(dated) == 1 else None
    if not reads["installations"]:
        problems.append("no fixture of trial %s in trials/ records %s, so no App's permissions can be held to what "
                        "GitHub granted; run %s and add its fixture" % (TRIAL, INSTALLATIONS, TRIAL))
    return reads, problems


def _levels(permissions) -> dict:
    return dict(permissions) if isinstance(permissions, dict) else {}


def _differ(app: str, want: dict, have: dict, seen: str) -> list:
    """Each permission whose level in the data differs from GitHub's, as `seen` says where."""
    return ["%s: %s is %s in the data and %s %s; they must agree exactly, so correct the registration and run %s again"
            % (app, name, want.get(name) or "absent", have.get(name) or "absent", seen, TRIAL)
            for name in sorted(set(want) | set(have)) if want.get(name) != have.get(name)]


def _when(value):
    """An ISO 8601 time with its offset, as GitHub and a fixture's ran_at write it, or None if it cannot be read."""
    if not isinstance(value, str):
        return None
    try:
        when = datetime.datetime.fromisoformat(value[:-1] + "+00:00" if value.endswith("Z") else value)
    except ValueError:
        return None
    return when if when.tzinfo is not None else None


def _answered(value):
    """The date of GitHub's answer, as its date header writes it, or None if it cannot be read."""
    if not isinstance(value, str):
        return None
    try:
        when = email.utils.parsedate_to_datetime(value)
    except (TypeError, ValueError, IndexError):
        return None
    if when.tzinfo is None:     # "-0000", a zone the date does not know, reads with none
        return None
    return when


def _stale(app: str, reached: list, installations: list, answered_at: dict) -> list:
    """Each read of the repos the App reaches that GitHub answered before its installation last changed, or whose
    date cannot be read: what it reached then is not what the installation holds now. The date is GitHub's own, on
    the answer, never one a fixture writes by hand."""
    problems = []
    for fixture, body in reached:
        said = answered_at.get(id(body))
        read = _answered(said)
        for listed, installation in installations:
            changed = _when(installation.get("updated_at"))
            if read is None or changed is None:
                problems.append("%s: when GitHub answered its reach in %s, or when its installation last changed in "
                                "%s, cannot be read, so what it reaches cannot be held to the installation; run %s "
                                "again"
                                % (app, fixture, listed, TRIAL))
            elif read < changed:
                problems.append("%s: GitHub answered its reach in %s at %s, before its installation last changed at %s "
                                "in %s; run tools/trial_p39_reach.sh again"
                                % (app, fixture, said, installation.get("updated_at"), listed))
    return problems


def _granted(app: str, entry: dict, reads: dict) -> list:
    """Each way what GitHub registered, installed and reached for the App differs from the data."""
    app_id, name = entry.get("app_id"), entry.get("name")
    if type(app_id) is not int:
        return ["%s: has no app_id that is a whole number; give GitHub's id for the App" % app]
    permissions = entry.get("permissions") if isinstance(entry.get("permissions"), dict) else {}
    want = {need: (grant.get("level") if isinstance(grant, dict) else None) for need, grant in permissions.items()}
    problems, installations = [], []
    for fixture, _, body in reads["installations"]:
        listed = body.get("installations") if isinstance(body.get("installations"), list) else []
        installation = next((i for i in listed if isinstance(i, dict) and i.get("app_id") == app_id), None)
        if installation is None:
            problems.append("%s: %s records no installation of App %d; install it, or correct app_id"
                            % (app, fixture, app_id))
            continue
        installations.append((fixture, installation))
        if installation.get("app_slug") != name:
            problems.append("%s: App %d is installed as %s in %s, and the data names it %s; correct app_id or the name"
                            % (app, app_id, installation.get("app_slug"), fixture, name))
        problems += _differ(app, want, _levels(installation.get("permissions")), "as GitHub granted it in " + fixture)
        if installation.get("events") != []:
            problems.append("%s: its installation in %s receives the events %s; the data asks for none, so take "
                            "them out of the registration" % (app, fixture, installation.get("events")))
        if installation.get("repository_selection") != "selected":
            problems.append("%s: its installation in %s has the selection %s; install it on selected repos only"
                            % (app, fixture, installation.get("repository_selection")))
    registered = [(fixture, body) for fixture, _, body in reads["registration"] if body.get("slug") == name]
    if not registered:
        problems.append("%s: no fixture of trial %s records %s%s, so the App's registration is unread; run %s again"
                        % (app, TRIAL, REGISTRATION, name, TRIAL))
    for fixture, body in registered:
        if body.get("id") != app_id:
            problems.append("%s: %s is registered as App %s in %s, and the data says %d; correct app_id"
                            % (app, name, body.get("id"), fixture, app_id))
        problems += _differ(app, want, _levels(body.get("permissions")), "as the App is registered in " + fixture)
        if body.get("events") != []:
            problems.append("%s: the App is registered in %s for the events %s; the data asks for none, so take "
                            "them out of the registration" % (app, fixture, body.get("events")))
    reached = [(fixture, body) for fixture, asker, body in reads["reach"] if asker == name]
    if not reached:
        problems.append("%s: no fixture of trial %s records %s read as %s, so which repos it reaches is unread; run "
                        "%s again" % (app, TRIAL, REACH, name, TRIAL))
    installed_on = entry.get("installed_on") if isinstance(entry.get("installed_on"), list) else []
    for fixture, body in reached:
        listed = body.get("repositories") if isinstance(body.get("repositories"), list) else []
        repos = sorted(str(r.get("full_name")) for r in listed if isinstance(r, dict))
        if body.get("repository_selection") != "selected":
            problems.append("%s: its installation reaches repos by the selection %s in %s; install it on selected "
                            "repos only" % (app, body.get("repository_selection"), fixture))
        if repos != sorted(str(r) for r in installed_on):
            problems.append("%s: its installation reaches %s in %s, and installed_on names %s; they must agree "
                            "exactly" % (app, ", ".join(repos) or "no repo", fixture,
                                         ", ".join(sorted(str(r) for r in installed_on)) or "none"))
    return problems + _stale(app, reached, installations, reads["answered_at"])


def _secret(app: str) -> str:
    """The name of the secret that holds the App's key: CONTROLLER_APP_KEY for controller."""
    return re.sub(r"[^A-Z0-9]", "_", app.upper()) + "_APP_KEY"


def _keys(apps: dict) -> list:
    """Each App whose key is not kept in the environment of the job that holds it, or not under its own name."""
    problems = []
    for app, entry in sorted(apps.items()):
        key = entry.get("key") if isinstance(entry, dict) else None
        environment = key.get("environment") if isinstance(key, dict) else None
        if not isinstance(environment, str) or not environment:
            problems.append("%s: names no environment its key is kept in; give it a key of environment and secret"
                            % app)
            continue
        job = HOLDER.get(app, ROLE_HOLDER)
        if environment != ENVIRONMENT[job]:
            problems.append("%s: its key is kept in %s, and the %s job holds it; a job reads every secret in the "
                            "environment it names, so keep it in %s" % (app, environment, job, ENVIRONMENT[job]))
        if key.get("secret") != _secret(app):
            problems.append("%s: its key is kept as %s; name it %s, for the App"
                            % (app, key.get("secret"), _secret(app)))
    return problems


def fields(schema: dict) -> set:
    """What a read of facts/1 may name: each of its fields, and each property of one of its definitions as
    definition.property, such as actor.can_write, which every actor the facts carry holds (decision 0048)."""
    properties = schema.get("properties") if isinstance(schema, dict) else None
    definitions = schema.get("$defs", {}) if isinstance(schema, dict) else None
    if not isinstance(properties, dict) or not isinstance(definitions, dict):
        raise ValueError("its properties and $defs are not each an object")
    named = set(properties)
    for name, definition in definitions.items():
        inner = definition.get("properties", {}) if isinstance(definition, dict) else {}
        if not isinstance(inner, dict):
            raise ValueError("the properties of $defs.%s are not an object" % name)
        named.update("%s.%s" % (name, prop) for prop in inner)
    return named


def _refused(name) -> bool:
    """Whether no App may hold the permission, at any level; each caller applies EXCEPT."""
    return name in NEVER or name.startswith(ORG) or name.startswith(SPACES) or name.startswith(ENTERPRISE)


def _table(needs: dict, facts: set) -> list:
    problems = []
    for code, entry in sorted(needs.items()):
        entry = entry if isinstance(entry, dict) else {}
        mapped = "permission" in entry or "level" in entry
        if mapped and "waits_on" in entry:
            problems.append("%s both maps to a permission and waits; keep one" % code)
        elif not mapped and "waits_on" not in entry:
            problems.append("%s maps to no permission and waits on nothing; map it or say what it waits on" % code)
        elif mapped and not ("permission" in entry and "level" in entry):
            problems.append("%s maps to a permission with no level, or a level with no permission; give both" % code)
        permission = entry.get("permission")
        if isinstance(permission, str) and _refused(permission) and permission not in EXCEPT:
            problems.append("%s maps to %s, which no Factory App may hold; take the need out" % (code, permission))
        if isinstance(permission, str) and permission in READ_ONLY and entry.get("level") == "write":
            problems.append("%s maps to %s at write, which %s; no Factory App may hold it at write, so map it at read "
                            "or take the need out" % (code, permission, READ_ONLY[permission]))
        if code.startswith(FACT) and code[len(FACT):] not in facts:
            problems.append("%s reads a field facts/1 does not have; name a field in schemas/facts.schema.json, or a "
                            "property of one of its definitions as definition.property" % code)
    return problems


def _grant(app: str, name: str, grant, needs: dict) -> list:
    problems = []
    grant = grant if isinstance(grant, dict) else {}
    level, served = grant.get("level"), grant.get("needs")
    served = served if isinstance(served, list) else []
    for need in [n for n in served if not isinstance(n, str)]:
        problems.append("%s: %s lists the need %r, which is not a code; write each need as a string" % (app, name, need))
    served = [n for n in served if isinstance(n, str)]
    writes = [n for n in served if n.startswith(WRITES)]
    if not served:
        problems.append("%s: %s names no Effect, write or read that needs it; state the need or remove the "
                        "permission" % (app, name))
    if level not in ("read", "write"):
        problems.append("%s: %s has the level %r; GitHub's levels are read and write" % (app, name, level))
    if app == READER:
        if level == "write":
            problems.append("reader: %s is write; the reader App writes nothing, so make it read" % name)
        for need in writes:
            problems.append("reader: %s serves %s; the reader App writes nothing, so move the need to the App of "
                            "the Role that makes it" % (name, need))
    elif level == "write" and served and not writes:
        problems.append("%s: %s is write and only a read needs it; make it read" % (app, name))
    for need in served:
        entry = needs.get(need)
        if not isinstance(entry, dict):
            problems.append("%s: %s serves %s, which is not in the table of needs; add it there first"
                            % (app, name, need))
        elif "waits_on" in entry:
            problems.append("%s: %s serves %s, which waits on %s; take the need out until it is settled"
                            % (app, name, need, entry["waits_on"]))
        elif entry.get("permission") != name:
            problems.append("%s: %s serves %s, which the table maps to %s; move the need there"
                            % (app, name, need, entry.get("permission")))
        elif entry.get("level") == "write" and level != "write":
            problems.append("%s: %s is %s and serves %s, which the table maps to %s write; make it write or move "
                            "the need" % (app, name, level, need, name))
    return problems


def machine_user(root: pathlib.Path, code_owner: str = CODE_OWNER) -> list:
    """The machine user `config/machine-user.json` records is the approver the configuration names, by login and by id, a
    member of the team the code owners file names, and that team has write on this repo (issue 89). What the file records is compared with
    GitHub by `tools/machine_user_drift.sh`, by hand; nothing here reads GitHub."""
    try:
        held = json.loads((root / "config" / "machine-user.json").read_text())
        approver = json.loads((root / "config" / "defaults.json").read_text())["approver"]
        trusted = json.loads((root / "config" / "controller.json").read_text())["accounts"]["approver"]["id"]
        home = json.loads((root / "config" / "rulesets.json").read_text())["repo"]
        repos = {row["repo"]: row for row in held["repos"]}
        login, team, teams, owners = held["login"], held["code_owner_team"], held["teams"], held["code_owners"]
        if not isinstance(teams, list) or not isinstance(owners, list) or not isinstance(held["org_role"]["teams"], list):
            raise TypeError("teams and code_owners are lists")
    except (OSError, ValueError, KeyError, TypeError) as err:
        return ["config/machine-user.json cannot be read, so the machine user's role cannot be checked: %r" % err]
    problems = []
    if login != approver:
        problems.append("config/machine-user.json records %s, and config/defaults.json's approver is %s" % (login, approver))
    if held.get("id") != trusted:
        problems.append("config/machine-user.json records id %s, and config/controller.json's approver is %s" % (held.get("id"), trusted))
    if "@%s/%s" % (held.get("org"), team) != code_owner:
        problems.append("config/machine-user.json names the code owners' team %s, and the code owners file names %s"
                        % (team, code_owner))
    if login not in owners:
        problems.append("config/machine-user.json: %s is not among %s's members it records" % (login, team))
    if team not in held["org_role"]["teams"]:
        problems.append("config/machine-user.json: %s holds no org role, so it has no write" % team)
    if team not in teams:
        problems.append("config/machine-user.json: %s is not a member of %s, so its approval is no code owner's" % (login, team))
    if not isinstance(repos.get(home), dict) or repos[home].get("team_permission") != "push":
        problems.append("config/machine-user.json: %s has no write on %s, so it counts as no code owner there" % (team, home))
    return problems


def run(root: pathlib.Path = ROOT) -> list:
    try:
        table = json.loads((root / "config" / "apps.json").read_text())
    except (OSError, ValueError) as err:
        return ["config/apps.json cannot be read: %s" % err]
    apps = table.get("apps") if isinstance(table, dict) else None
    if not isinstance(apps, dict) or not apps:
        return ["config/apps.json names no Apps; give each App its permissions under apps"]
    try:
        facts = fields(json.loads((root / "schemas" / "facts.schema.json").read_text()))
    except (OSError, ValueError, KeyError) as err:
        return ["schemas/facts.schema.json cannot be read, so no read of a fact can be checked: %s" % err]
    needs = table.get("needs")
    if not isinstance(needs, dict):
        return ["config/apps.json has no table of needs; map each need under needs"]
    problems = _table(needs, facts)
    holders = {}
    for app, entry in sorted(apps.items()):
        entry = entry if isinstance(entry, dict) else {}
        if entry.get("name") != PREFIX + app:
            problems.append("%s: the App is named %s; name it %s%s" % (app, entry.get("name"), PREFIX, app))
        repos = entry.get("installed_on") if isinstance(entry.get("installed_on"), list) else []
        if not repos or not all(isinstance(r, str) and REPO.match(r) for r in repos):
            problems.append("%s: installed_on is not a list of named repos; until a Consumer repo is served "
                            "(slice 3), install each App on named repos only, never the whole org" % app)
        for repo in sorted({r for r in repos if repos.count(r) > 1}, key=str):
            problems.append("%s: %s is named twice in installed_on; name each repo once" % (app, repo))
        permissions = entry.get("permissions")
        if not isinstance(permissions, dict):
            problems.append("%s: no permissions can be read; give the App an object of permissions" % app)
            continue
        pushes = any(isinstance(g, dict) and isinstance(g.get("needs"), list) and PUSH in g["needs"]
                     for g in permissions.values())
        for name, grant in sorted(permissions.items()):
            if _refused(name) and EXCEPT.get(name) != app:
                problems.append("%s: holds %s; no Factory App %smay, at any level: take it out"
                                % (app, name, "but the %s App " % EXCEPT[name] if name in EXCEPT else ""))
            if name in READ_ONLY and isinstance(grant, dict) and grant.get("level") == "write":
                problems.append("%s: holds %s at write, which %s; no Factory App may, so make it read"
                                % (app, name, READ_ONLY[name]))
            if pushes and name in REPORTS and isinstance(grant, dict) and grant.get("level") == "write":
                problems.append("%s: pushes commits and holds %s at write; an App that pushes a change may not report "
                                "on it, so make it read" % (app, name))
            problems += _grant(app, name, grant, needs)
            # Needs that are not a list hold no write, as _grant reads them (issue 2400).
            served = grant.get("needs") if isinstance(grant, dict) else None
            for need in served if isinstance(served, list) else []:
                if isinstance(need, str) and need.startswith(WRITES):
                    holders.setdefault(need, set()).add(app)
    for need, held in sorted(holders.items()):
        if len(held) > 1:
            problems.append("%s is held by %s; a write need belongs to one App" % (need, " and ".join(sorted(held))))
    # A write the table maps to a permission is made by some App, or it is an Effect no one can make (issue 381).
    for need in sorted(n for n, e in needs.items() if n.startswith(WRITES) and isinstance(e, dict) and "permission" in e):
        if need not in holders:
            problems.append("%s maps to a permission and no App holds it; give it to the App that makes it, or say "
                            "what it waits on" % need)
    problems += machine_user(root)
    reads, unread = _reads(root)
    problems += unread
    for app, entry in sorted(apps.items()):
        problems += _granted(app, entry if isinstance(entry, dict) else {}, reads)
    return problems + _keys(apps)
