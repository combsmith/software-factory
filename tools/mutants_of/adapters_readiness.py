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
     '    if listed is None:\n        return None, None\n', '    if body is None:\n        return None, None\n', RULE_READ),
    ("a branch without a review rule is unread", 'adapters/readiness.py',
     ' else dict(found[0]) if found else {}\n', ' else dict(found[0]) if found else None\n', RULE),
    ("the scanning tools are not required checks", 'adapters/readiness.py',
     ' \\\n        + [tool for *_, tools in listed for tool in tools]\n', '\n', CHECKS),
    ("a repo that names none is asked", 'adapters/readiness.py',
     '    if not settings._askable(repo):\n        return facts\n', '', ASKED),
    ("the files are read at the default branch by name", 'adapters/readiness.py',
     '    branch, sha = head\n', '    branch, sha = head\n    sha = branch\n', HEAD),
]
