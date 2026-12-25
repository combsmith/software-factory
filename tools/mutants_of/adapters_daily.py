"""The mutants of `adapters/daily.py`: tools/mutants.py runs them."""

TARGETS = ("adapters/daily.py",)
TESTS = ('tests.test_adapters.DailyMutants',)
MUTANTS = [
    # Issue 2531: the latest completed daily full mutant run, read as a fact, and anything else unread.
    ("the list is of the called file", 'adapters/daily.py',
     'WORKFLOW = "mutants-daily.yml"', 'WORKFLOW = "mutants-all.yml"', TESTS),
    ("the list is asked of any event", 'adapters/daily.py',
     '&event=%s&status=completed&per_page=1" % (\n        repo, WORKFLOW, branch, EVENT)',
     '&status=completed&per_page=1" % (\n        repo, WORKFLOW, branch)', TESTS),
    ("a daily list not answered 200 is read", 'adapters/daily.py',
     'answer.get("body") if answer.get("status") == 200 else None', 'answer.get("body")', TESTS),
    ("a list of no run is read", 'adapters/daily.py',
     ' or type(total) is not int or total < 1:', ' or type(total) is not int:', TESTS),
    ("a daily list's count that is a boolean is read", 'adapters/daily.py',
     'type(total) is not int', 'not isinstance(total, int)', TESTS),
    ("an id that is a boolean is read", 'adapters/daily.py',
     'type(ident) is not int or ident < 1', 'not isinstance(ident, int) or ident < 1', TESTS),
    ("a run of another event is read", 'adapters/daily.py',
     '            or row.get("event") != EVENT or row.get("status") != "completed"',
     '            or row.get("status") != "completed"', TESTS),
    ("a run not completed is read", 'adapters/daily.py',
     ' or row.get("status") != "completed" or row.get("head_branch") != branch',
     ' or row.get("head_branch") != branch', TESTS),
    ("a run of another branch is read", 'adapters/daily.py',
     ' or row.get("head_branch") != branch\n', '\n', TESTS),
    ("a run of a fork's head is read", 'adapters/daily.py',
     ' or _name(row.get("head_repository")) != repo', '', TESTS),
    ("a conclusion GitHub has no word for is read", 'adapters/daily.py',
     ' or conclusion not in CONCLUSIONS):', '):', TESTS),
    ("a branch that could name another path is asked", 'adapters/daily.py',
     ' and BRANCH.fullmatch(branch) and ".." not in branch):', '):', TESTS),
    ("the unread fact handed back is the constant itself", 'adapters/daily.py',
     '    except Unanswered:\n        return dict(UNREAD)', '    except Unanswered:\n        return UNREAD', TESTS),
]
