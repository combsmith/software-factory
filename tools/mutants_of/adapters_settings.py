"""The mutants of `adapters/settings.py`: tools/mutants.py runs them."""

TARGETS = ("adapters/settings.py",)
MUTANTS = [
    # Issue 1901: a repo's settings that decision 0239's push grant rests on, a fact or a code, never a guess.
    ("a setting in another case is read", 'adapters/settings.py',
     'return word if type(word) is str and word in words else None',
     'return word if type(word) is str and word.lower() in words else None', ('tests.test_settings.TokenDefault.test_a_default_token_permission_not_read_whole_is_unreadable', 'tests.test_settings.ScanSetup.test_a_default_setup_not_read_whole_is_unreadable')),
    ("a setting GitHub refused is read", 'adapters/settings.py',
     'if answer["status"] != 200 or not isinstance(body, dict):', 'if not isinstance(body, dict):',
     ('tests.test_settings.TokenDefault.test_a_default_token_permission_not_read_whole_is_unreadable', 'tests.test_settings.ScanSetup.test_a_default_setup_not_read_whole_is_unreadable')),
    ("a setting that is no object is read", 'adapters/settings.py',
     'if answer["status"] != 200 or not isinstance(body, dict):', 'if answer["status"] != 200:',
     ('tests.test_settings.TokenDefault.test_a_default_token_permission_not_read_whole_is_unreadable', 'tests.test_settings.ScanSetup.test_a_default_setup_not_read_whole_is_unreadable')),
    ("a setting never answered raises", 'adapters/settings.py',
     '    try:\n        answer = transport.send(request("GET", path))\n    except Unanswered:\n        return None\n',
     '    answer = transport.send(request("GET", path))\n', ('tests.test_settings.TokenDefault.test_a_default_token_permission_not_read_whole_is_unreadable', 'tests.test_settings.ScanSetup.test_a_default_setup_not_read_whole_is_unreadable')),
    ("a token default is asked of what names no repo", 'adapters/settings.py',
     '                  TOKEN_DEFAULTS) if _askable(repo) else None', '                  TOKEN_DEFAULTS)',
     ('tests.test_settings.TokenDefault.test_a_repo_that_names_no_repo_is_never_asked',)),
    ("a scan setup is asked of what names no repo", 'adapters/settings.py',
     '                   SCAN_STATES) if _askable(repo) else None', '                   SCAN_STATES)',
     ('tests.test_settings.ScanSetup.test_a_repo_that_names_no_repo_is_never_asked_for_its_setup',)),
    ("a repo of a dot is asked", 'adapters/settings.py',
     ' and repo.split("/")[1] not in (".", "..")', '', ('tests.test_settings.TokenDefault.test_a_repo_that_names_no_repo_is_never_asked',)),
    ("the scan setup is read from another field", 'adapters/settings.py',
     '"/repos/%s/code-scanning/default-setup" % repo, "state",', '"/repos/%s/code-scanning/default-setup" % repo, "status",',
     ('tests.test_settings.ScanSetup.test_code_scannings_default_setup_is_read_as_p36_recorded_it',)),
]
