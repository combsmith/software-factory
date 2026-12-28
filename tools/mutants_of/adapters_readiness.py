"""The mutants of `adapters/readiness.py`: tools/mutants.py runs them."""

TARGETS = ("adapters/readiness.py",)
READY = ("tests.test_readiness.Read.test_a_ready_repos_facts_are_read_as_the_comparison_takes_them",)
ASKED = ("tests.test_readiness.Read.test_a_repo_that_names_none_is_never_asked",)
HEAD = ("tests.test_readiness.Read.test_every_file_is_read_at_the_default_branchs_head",)
ABSENT = ("tests.test_readiness.Scripts.test_a_script_github_says_is_absent_is_missing",)
SCRIPT = ("tests.test_readiness.Scripts.test_a_script_not_read_as_one_file_is_unread",)
PATH = ("tests.test_readiness.Scripts.test_a_script_named_by_no_file_path_is_never_asked",)
FIRST = ("tests.test_readiness.CodeOwners.test_the_first_code_owners_file_github_finds_is_read",)
NONE = ("tests.test_readiness.CodeOwners.test_no_code_owners_file_is_no_owner",)
OWNERLESS = ("tests.test_readiness.CodeOwners.test_a_pattern_without_an_owner_is_read_as_owned_by_none",)
OWNERS = ("tests.test_readiness.CodeOwners.test_a_code_owners_file_not_read_whole_is_unread_never_the_next",)
RULE = ("tests.test_readiness.ReviewRule.test_the_review_rules_parameters_are_read_as_github_gives_them",)
RULE_READ = ("tests.test_readiness.ReviewRule.test_a_review_rule_not_read_whole_or_given_twice_is_unread",)
CHECKS = ("tests.test_readiness.RequiredChecks.test_each_required_check_and_scanning_tool_is_named",)
REFUSED = ("tests.test_readiness.Read.test_one_read_refused_leaves_only_its_own_facts_unread",)
SWITCH = ("tests.test_readiness.Scanning.test_a_scanning_status_not_shown_as_a_switch_is_unread",)
SHOWN = ("tests.test_readiness.Scanning.test_secret_scanning_and_push_protection_are_each_read_as_the_repo_shows_them",)
FORK = ("tests.test_readiness.ForkApproval.test_the_fork_approval_policy_is_read_and_any_other_answer_is_unread",)
OWN_LIST = ("tests.test_readiness.Environments."
            "test_an_environments_own_branches_are_read_only_where_its_policy_lists_them",)
QUOTED = ("tests.test_readiness.Environments.test_an_environments_name_is_quoted_whole_in_its_path",)
WHOLE = ("tests.test_readiness.Environments.test_environments_not_read_whole_are_unread",)
APPS = ("tests.test_readiness.Apps.test_apps_not_read_whole_are_unread",)
INSTALLED = ("tests.test_readiness.Apps.test_each_installed_apps_slug_and_permissions_are_read",)
MUTANTS = [
    # Issue 401: a Consumer repo's facts, each read or None, never guessed.
    ("a 404 of any message is an absent file", 'adapters/readiness.py',
     '    if answer["status"] == 404 and type(said) is str and said == ABSENT:\n',
     '    if answer["status"] == 404:\n', SCRIPT),
    ("an object of another type is a file", 'adapters/readiness.py',
     'all(type(word) is str for word in found) or found != ("file", path):\n',
     'all(type(word) is str for word in found) or found[1] != path:\n', SCRIPT),
    ("an object of another path is the file", 'adapters/readiness.py',
     'all(type(word) is str for word in found) or found != ("file", path):\n',
     'all(type(word) is str for word in found) or found[0] != "file":\n', SCRIPT),
    ("a file refused is read", 'adapters/readiness.py',
     '    if answer["status"] != 200 or not all(type(word) is str',
     '    if not all(type(word) is str', SCRIPT),
    ("a file whose size disagrees is read", 'adapters/readiness.py',
     '        return data.decode("utf-8") if len(data) == size else None\n',
     '        return data.decode("utf-8")\n', OWNERS),
    ("a file in no known encoding is read", 'adapters/readiness.py',
     '    if body.get("encoding") != "base64" or type(content) is not str',
     '    if type(content) is not str', OWNERS),
    ("an absent script is present", 'adapters/readiness.py',
     '        found[path] = got is not False\n', '        found[path] = True\n', ABSENT),
    ("a script unread is absent", 'adapters/readiness.py',
     '        if got is None:\n            return None\n        found[path]',
     '        if False:\n            return None\n        found[path]', SCRIPT),
    ("a script path of dot parts is asked", 'adapters/readiness.py',
     '        got = _file(transport, repo, path, sha) if type(path) is str and FILE.fullmatch(path) else None\n',
     '        got = _file(transport, repo, path, sha) if type(path) is str and path else None\n', PATH),
    ("an escape in a code owners line is read", 'adapters/readiness.py',
     '        if "\\\\" in line or any(', '        if any(', OWNERS),
    ("a line is broken on any space Python knows", 'adapters/readiness.py',
     '    for line in text.split("\\n"):\n', '    for line in text.splitlines():\n', OWNERS),
    ("a space other than a space or a tab is read", 'adapters/readiness.py',
     ' or any(c not in " \\t" and (c.isspace() or ord(c) < 0x20) for c in line):\n', ':\n', OWNERS),
    ("a line's carriage return is kept", 'adapters/readiness.py',
     '        line = line[:-1] if line.endswith("\\r") else line\n', '', READY),
    ("a hash past a line's start is read", 'adapters/readiness.py',
     '        if "#" in line:\n            return None\n', '', OWNERS),
    ("a pattern without an owner is dropped", 'adapters/readiness.py',
     '        lines.append([words[0], words[1:]])\n',
     '        lines.append([words[0], words[1:]]) if len(words) > 1 else None\n', OWNERLESS),
    ("the last code owners file found is read", 'adapters/readiness.py',
     '        if got is False:\n            continue\n',
     '        if got is False or path != CODE_OWNERS[-1]:\n            continue\n', FIRST),
    ("a code owners file unread passes to the next", 'adapters/readiness.py',
     '        if got is False:\n            continue\n', '        if not got:\n            continue\n', OWNERS),
    ("no code owners file is unread", 'adapters/readiness.py', '    return []\n\n\ndef rules(',
     '    return None\n\n\ndef rules(', NONE),
    ("two review rules read as the first", 'adapters/readiness.py',
     '    review = None if len(found) > 1 or not all(', '    review = None if not all(', RULE_READ),
    ("a review rule of a page whose rules are not read is read", 'adapters/readiness.py',
     '    if listed is None:\n        return None, None\n', '    listed = listed or ()\n', RULE_READ),
    ("a branch without a review rule is unread", 'adapters/readiness.py',
     ' else dict(found[0]) if found else {}\n', ' else dict(found[0]) if found else None\n', RULE),
    ("the scanning tools are not required checks", 'adapters/readiness.py',
     ' \\\n        + [tool for *_, tools in listed for tool in tools]\n', '\n', CHECKS),
    ("a repo that names none is asked", 'adapters/readiness.py',
     '    if not settings._askable(repo):\n        return facts\n', '', ASKED),
    ("the files are read at the default branch by name", 'adapters/readiness.py',
     '    branch, sha = head\n', '    branch, sha = head\n    sha = branch\n', HEAD),
    # Issue 401, part 3b: scanning, fork approval, environments and Apps, each whole or None.
    ("any scanning status is read", 'adapters/readiness.py',
     '    return tuple(word if type(word) is str and word in SWITCHES else None for word in found)\n',
     '    return tuple(word if type(word) is str else None for word in found)\n', SWITCH),
    ("a scanning read refused is read", 'adapters/readiness.py',
     '    if answer["status"] != 200 or type(shown) is not dict:\n        return None, None\n',
     '    if type(shown) is not dict:\n        return None, None\n', SWITCH),
    ("push protection is read from secret scanning", 'adapters/readiness.py',
     'SCANNING = ("secret_scanning", "secret_scanning_push_protection")\n',
     'SCANNING = ("secret_scanning", "secret_scanning")\n', SHOWN),
    ("any fork approval word is read", 'adapters/readiness.py',
     '                                             "approval_policy", FORK_POLICIES)\n',
     '                                             "approval_policy", ("never",) + FORK_POLICIES)\n', FORK),
    ("a full page of a list is read", 'adapters/readiness.py',
     ' or len(listed) >= settings.PAGE or settings._more(answer):\n', ' or settings._more(answer):\n', WHOLE),
    ("a list whose count disagrees is read", 'adapters/readiness.py',
     '    if type(count) is not int or count != len(listed) or', '    if type(count) is not int or', WHOLE),
    ("a list with a next page is read", 'adapters/readiness.py',
     ' or len(listed) >= settings.PAGE or settings._more(answer):\n', ' or len(listed) >= settings.PAGE:\n', WHOLE),
    ("a list refused is read", 'adapters/readiness.py',
     '    listed = body.get(key) if answer["status"] == 200 and type(body) is dict else None\n',
     '    listed = body.get(key) if type(body) is dict else None\n', WHOLE),
    ("an environment's slash is kept in its path", 'adapters/readiness.py',
     'urllib.parse.quote(name, safe="")', 'urllib.parse.quote(name)', QUOTED),
    ("a name no path carries stops the read", 'adapters/readiness.py',
     '    except (Unanswered, UnicodeError):     # a name no path can carry is unread\n',
     '    except Unanswered:\n', QUOTED),
    ("a branch policy without its type is read", 'adapters/readiness.py',
     '    return found if all(type(word) is str for one in found for word in one) else None\n',
     '    return found\n', WHOLE),
    ("every environment's branches are read", 'adapters/readiness.py',
     '        branches = _branches(transport, repo, name) if own else []\n',
     '        branches = _branches(transport, repo, name)\n', OWN_LIST),
    ("an environment's branches unread are none", 'adapters/readiness.py',
     '        if branches is None:\n            return None\n        found[name]',
     '        branches = branches or []\n        found[name]', WHOLE),
    ("a refused environments read empties the list", 'adapters/readiness.py',
     '                         "environments")\n    except Unanswered:\n        return None\n    if listed is None:\n'
     '        return None\n', '                         "environments")\n    except Unanswered:\n        return None\n'
     '    if listed is None:\n        return {}\n', REFUSED),
    ("an environment named twice is read once", 'adapters/readiness.py',
     ' or name in ("", ".", "..") or name in found or ', ' or name in ("", ".", "..") or ', WHOLE),
    ("an environment named by dots is read", 'adapters/readiness.py',
     ' or name in ("", ".", "..") or name in found or ', ' or not name or name in found or ', WHOLE),
    ("an environment without its bypass is read", 'adapters/readiness.py',
     ' or name in found or type(bypass) is not bool \\\n', ' or name in found \\\n', WHOLE),
    ("an environment's absent policy is any branch", 'adapters/readiness.py',
     'one.get("deployment_branch_policy", 0)', 'one.get("deployment_branch_policy")', WHOLE),
    ("an environment of any policy is read", 'adapters/readiness.py',
     '                or not (policy is None or type(policy) is dict):\n', '                or False:\n', WHOLE),
    ("an App's levels are not held to words", 'adapters/readiness.py',
     '               and all(type(key) is str and type(level) is str for key, level in app["permissions"].items())\n',
     '\n', APPS),
    ("an App without its slug is read", 'adapters/readiness.py',
     '    if not all(type(app.get("slug")) is str and type(app.get("permissions")) is dict\n',
     '    if not all(type(app.get("permissions")) is dict\n', APPS),
    ("an App's permissions are dropped", 'adapters/readiness.py',
     '    return [dict(app, permissions=dict(app["permissions"])) for app in found]\n',
     '    return [dict(app, permissions={}) for app in found]\n', READY),
    ("the Apps of the repo's own name are asked", 'adapters/readiness.py',
     '% (repo.split("/")[0], settings.PAGE))), "installations")', '% (repo, settings.PAGE))), "installations")', INSTALLED),
]
