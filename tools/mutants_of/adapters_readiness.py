"""The mutants of `adapters/readiness.py`: tools/mutants.py runs them."""

TARGETS = ("adapters/readiness.py",)
READY = ("tests.test_readiness.Read.test_a_ready_repos_facts_are_read_as_the_comparison_takes_them",)
ASKED = ("tests.test_readiness.Read.test_a_repo_that_names_none_is_never_asked",)
HEAD = ("tests.test_readiness.Read.test_every_file_is_read_at_the_default_branchs_head",)
BRANCH = ("tests.test_readiness.Read.test_a_branch_no_rule_may_name_is_never_asked_for_its_rules",)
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
     '        if "\\\\" in line:\n', '        if False:\n', OWNERS),
    ("an inline comment is an owner", 'adapters/readiness.py',
     '        cut = next((at for at, word in enumerate(words) if word.startswith("#")), len(words))\n',
     '        cut = len(words)\n', READY),
    ("a pattern without an owner is dropped", 'adapters/readiness.py',
     '            lines.append([words[0], words[1:cut]])\n',
     '            lines.append([words[0], words[1:cut]]) if cut > 1 else None\n', OWNERLESS),
    ("the last code owners file found is read", 'adapters/readiness.py',
     '        if got is False:\n            continue\n',
     '        if got is False or path != CODE_OWNERS[-1]:\n            continue\n', FIRST),
    ("a code owners file unread passes to the next", 'adapters/readiness.py',
     '        if got is False:\n            continue\n', '        if not got:\n            continue\n', OWNERS),
    ("no code owners file is unread", 'adapters/readiness.py', '    return []\n\n\ndef review_rule',
     '    return None\n\n\ndef review_rule', NONE),
    ("two review rules read as the first", 'adapters/readiness.py',
     '    if len(found) > 1 or not all(', '    if not all(', RULE_READ),
    ("a review rule on a page that names a next is read", 'adapters/readiness.py',
     'len(body) >= settings.PAGE or settings._more(answer) \\\n', 'len(body) >= settings.PAGE \\\n', RULE_READ),
    ("a review rule on a full page is read", 'adapters/readiness.py',
     'len(body) >= settings.PAGE or settings._more(answer) \\\n', 'settings._more(answer) \\\n', RULE_READ),
    ("a branch without a review rule is unread", 'adapters/readiness.py',
     '    return dict(found[0]) if found else {}\n', '    return dict(found[0]) if found else None\n', RULE),
    ("the scanning tools are not required checks", 'adapters/readiness.py',
     ' + [tool for *_, tools in rules for tool in tools]\n', '\n', CHECKS),
    ("a repo that names none is asked", 'adapters/readiness.py',
     '    if not settings._askable(repo):\n        return facts\n', '', ASKED),
    ("the files are read at the default branch by name", 'adapters/readiness.py',
     '    branch, sha = head\n', '    branch, sha = head\n    sha = branch\n', HEAD),
    ("a branch no rule may name is asked for its rules", 'adapters/readiness.py',
     '    if settings._named(branch):\n', '    if branch:\n', BRANCH),
]
