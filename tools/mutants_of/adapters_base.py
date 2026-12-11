"""The mutants of `adapters/base.py`: tools/mutants.py runs them."""

# Where an opening admission's commit stands on the default branch at the push (issue 838, decision 0242).
BASE_CASES = ('tests.test_adapters.Base.test_the_admitted_sha_is_the_head_an_ancestor_of_it_or_neither',)
BASE_UNREAD = ('tests.test_adapters.Base.test_a_comparison_that_cannot_be_read_is_none_of_the_three',)
BASE_TOLD = ('tests.test_adapters.Base.test_a_head_or_a_sha_that_cannot_be_read_is_none_of_the_three_and_nothing_is_compared',)
ONE = ('tests.test_adapters.Beyond.test_a_commit_one_beyond_the_default_head_gives_the_files_it_changed',)
NOT_ONE = ('tests.test_adapters.Beyond.test_a_commit_not_one_beyond_the_default_head_is_refused',)
ONE_UNREAD = ('tests.test_adapters.Beyond.test_a_comparison_or_its_files_that_cannot_be_read_opens_nothing',)
STANDS = ('tests.test_adapters.Beyond.test_the_work_branch_stands_at_the_commit_another_or_none',)
BASE_PY = 'adapters/base.py'

TARGETS = (BASE_PY,)
MUTANTS = [
    # The three cases, told apart by the default branch's head and GitHub's comparison of the admitted sha with it.
    ("the default head is read as an ancestor", BASE_PY, '        return HEAD, head\n', '        return ANCESTOR, head\n', BASE_CASES),
    ("a third case goes on", BASE_PY, 'GOES_ON = (HEAD, ANCESTOR)', 'GOES_ON = (HEAD, ANCESTOR, NEITHER)', BASE_CASES),
    ("a head behind the admitted sha is untold", BASE_PY, 'status == BEHIND and base.get("sha") == head', 'False', BASE_CASES),
    ("a head apart from the admitted sha is untold", BASE_PY, 'status == APART and _sha(base.get("sha"))', 'False', BASE_CASES),
    ("the comparison is asked the other way round", BASE_PY, '% (repo, admitted, head)', '% (repo, head, admitted)', BASE_CASES),
    # What cannot be read is none of the three.
    ("a head ahead of another merge base is an ancestor", BASE_PY, ' and base.get("sha") == admitted', '', BASE_UNREAD),
    ("a comparison of another status than 200 is read", BASE_PY, ' and answer.get("status") == 200', '', BASE_UNREAD),
    ("a comparison not read is neither", BASE_PY, '        return NEITHER, head\n    return None, head\n', '        return NEITHER, head\n    return NEITHER, head\n', BASE_UNREAD),
    ("a comparison not answered is neither", BASE_PY, '    except Unanswered:\n        return None, head\n', '    except Unanswered:\n        return NEITHER, head\n', BASE_UNREAD),
    ("a head behind another merge base is neither", BASE_PY, ' and base.get("sha") == head and counts', ' and counts', BASE_UNREAD),
    ("a head apart from the admitted sha's own history is neither", BASE_PY, ' and base.get("sha") not in (admitted, head) \\\n', ' \\\n', BASE_UNREAD),
    ("a merge base of no sha beside a head apart is neither", BASE_PY, ' and _sha(base.get("sha")) and base', ' and base', BASE_UNREAD),
    ("an unread head is compared", BASE_PY, '    if not _sha(head):\n        return None, None\n', '', BASE_TOLD),
    ("an ancestor is read whatever its counts", BASE_PY, ' and base.get("sha") == admitted and counts == (True, False):', ' and base.get("sha") == admitted:', BASE_UNREAD),
    ("a head behind is read whatever its counts", BASE_PY, ' and base.get("sha") == head and counts == (False, True) \\\n', ' and base.get("sha") == head \\\n', BASE_UNREAD),
    ("a head apart is read whatever its counts", BASE_PY, '            and counts == (True, True):\n', '            and True:\n', BASE_UNREAD),
    ("a count of a bool is read", BASE_PY, 'return said > 0 if type(said) is int and', 'return said > 0 if isinstance(said, int) and', BASE_UNREAD),
    ("a count below none is read", BASE_PY, ' and said >= 0 else None', ' else None', BASE_UNREAD),
    ("an admitted sha of any letters is read", BASE_PY, 'SHA = re.compile(r"[0-9a-f]{40}")', 'SHA = re.compile(r"[0-9a-z]{40}")', BASE_TOLD),
    ("a head that shares a prefix is the head", BASE_PY, '    if head == admitted:\n', '    if head[:7] == admitted[:7]:\n', BASE_CASES),
    ("a merge base of another shape is read", BASE_PY, ' if isinstance(body.get("merge_base_commit"), dict) else {}', ' or {}', BASE_UNREAD),
    # A sha or a repo told wrongly asks nothing.
    ("an admitted sha told wrongly is asked", BASE_PY, 'if not (_repo(repo) and _sha(admitted)):', 'if not _repo(repo):', BASE_TOLD),
    ("a repo told wrongly is asked", BASE_PY, 'if not (_repo(repo) and _sha(admitted)):', 'if not _sha(admitted):', BASE_TOLD),
    ("an admitted sha of another kind is read", BASE_PY, 'return type(said) is str and SHA.fullmatch', 'return isinstance(said, str) and SHA.fullmatch', BASE_TOLD),
    ("a repo of another kind is read", BASE_PY, 'return type(said) is str and REPO.fullmatch', 'return isinstance(said, str) and REPO.fullmatch', BASE_TOLD),
    ("a repo of a parent's name is read", BASE_PY, ' and said.split("/")[1] not in (".", "..")', '', BASE_TOLD),
    ("a repo named for its own folder is read", BASE_PY, 'not in (".", "..")', 'not in ("..",)', BASE_TOLD),
    # An opening that pushes nothing: its commit one beyond the default head, and the files it changes (decision 0239).
    ("a commit compared the other way round is read", BASE_PY, '% (repo, default, commit)))', '% (repo, commit, default)))', ONE),
    ("a comparison behind the default head is one beyond", BASE_PY, 'not in (AHEAD, APART)', 'not in (AHEAD, APART, BEHIND)', NOT_ONE),
    ("a comparison of a commit diverged is refused", BASE_PY, 'not in (AHEAD, APART)', 'not in (AHEAD,)', ONE),
    ("a count of a bool is one", BASE_PY, 'type(body.get("ahead_by")) is not int or ', '', NOT_ONE),
    ("a count of two is one", BASE_PY, 'or body["ahead_by"] != 1', 'or body["ahead_by"] > 2', NOT_ONE),
    ("two commits are read as one", BASE_PY, 'and len(commits) == 1 and isinstance(commits[0], dict)', 'and isinstance(commits[0], dict)', NOT_ONE),
    ("a comparison of another commit is the work's", BASE_PY, '            or top.get("sha") != commit or', '            or', NOT_ONE),
    ("a merge is one commit", BASE_PY, 'if len(parents) == 1 and isinstance(parents[0], dict)', 'if parents and isinstance(parents[0], dict)', NOT_ONE),
    ("a parent not the merge base is read", BASE_PY, ' or not isinstance(base, dict) or base.get("sha") != parent:', ' or not isinstance(base, dict):', NOT_ONE),
    ("a parent of no sha is read", BASE_PY, ' or not _sha(parent) or', ' or', NOT_ONE),
    ("a comparison of another status than 200 is one", BASE_PY, ' or answer.get("status") != 200 or not', ' or not', ONE_UNREAD),
    ("a comparison of no body is one", BASE_PY, ' or not isinstance(answer.get("body"), dict):', ':', ONE_UNREAD),
    ("a comparison not answered is one", BASE_PY, '    except Unanswered:\n        return None, ONE_UNREAD\n', '    except Unanswered:\n        return (["x"], []), None\n', ONE_UNREAD),
    ("a sha told wrongly is compared", BASE_PY, 'if not (_repo(repo) and _sha(default) and _sha(commit)):', 'if not _repo(repo):', ONE_UNREAD),
    ("a list a comparison may have cut is whole", BASE_PY, 'not 0 < len(rows) < COMPARED', 'not 0 < len(rows) <= COMPARED', ONE_UNREAD),
    ("an empty list is a change", BASE_PY, 'not 0 < len(rows) < COMPARED', 'not len(rows) < COMPARED', ONE_UNREAD),
    ("one file is no change", BASE_PY, 'not 0 < len(rows) < COMPARED', 'not 1 < len(rows) < COMPARED', ONE),
    ("commits of another kind are counted", BASE_PY, 'if type(commits) is list and len(commits) == 1', 'if len(commits) == 1', NOT_ONE),
    ("parents of another kind are counted", BASE_PY, 'if type(top.get("parents")) is list else []', 'if top.get("parents") else []', NOT_ONE),
    ("a row of no name is read", BASE_PY, '        if not (type(name) is str and name) or status', '        if status', ONE_UNREAD),
    ("a row of an unknown status is read", BASE_PY, ' or status not in STATUSES', '', ONE_UNREAD),
    ("a move with no old name is read", BASE_PY, '(moved and not (type(before) is str and before)) or ', '', ONE_UNREAD),
    ("an old name on no move is read", BASE_PY, ' or (not moved and before is not None):', ':', ONE_UNREAD),
    ("a renamed path's old name is dropped", BASE_PY, '        if moved:\n            previous.append(before)\n', '', ONE),
    ("a path listed twice is read", BASE_PY, 'if len(set(paths)) == len(paths) else None', 'if paths else None', ONE_UNREAD),
    ("files that cannot be read are refused as not one", BASE_PY, '(changed, None) if changed is not None else (None, ONE_UNREAD)', '(changed, None) if changed is not None else (None, NOT_ONE)', ONE_UNREAD),
    ("a commit ahead of another parent is one beyond", BASE_PY, '    if body.get("status") == AHEAD and parent != default:\n        return None, NOT_ONE\n', '', NOT_ONE),
    ("a status of another kind is looked up", BASE_PY, '        status = status if type(status) is str else None\n', '', ONE_UNREAD),
    ("a name of another kind is read", BASE_PY, 'if not (type(name) is str and name)', 'if not name', ONE_UNREAD),
    ("an old name of another kind is read", BASE_PY, '(moved and not (type(before) is str and before))', '(moved and not before)', ONE_UNREAD),
    ("no answer at all is a comparison", BASE_PY, '    if not isinstance(answer, dict) or answer.get("status") != 200', '    if answer.get("status") != 200', ONE_UNREAD),
    # The work branch's head, read by its ref, is the commit an earlier opening pushed.
    ("a branch at another commit stands at the commit", BASE_PY, '    return None if head["sha"] == commit else ELSEWHERE', '    return None', STANDS),
    ("no branch stands at the commit", BASE_PY, '    if answer["status"] == 404:\n        return ELSEWHERE\n', '    if answer["status"] == 404:\n        return None\n', STANDS),
    ("a ref of another answer is read", BASE_PY, 'answer.get("status") not in (200, 404)', 'answer.get("status") == 500 and False', STANDS),
    ("a ref of another name is read", BASE_PY, '    if ref.get("ref") != "refs/heads/" + branch or head.get("type")', '    if head.get("type")', STANDS),
    ("a tag is a branch head", BASE_PY, ' or head.get("type") != "commit" or not _sha(head.get("sha")):', ' or not _sha(head.get("sha")):', STANDS),
    ("a ref of no sha is read", BASE_PY, ' or not _sha(head.get("sha")):\n        return ONE_UNREAD\n    return None if', ':\n        return ONE_UNREAD\n    return None if', STANDS),
    ("a ref not answered stands", BASE_PY, '    except Unanswered:\n        return ONE_UNREAD\n    if not isinstance(answer, dict) or answer.get("status") not in', '    except Unanswered:\n        return None\n    if not isinstance(answer, dict) or answer.get("status") not in', STANDS),
    ("a branch of any name is asked", BASE_PY, 'type(branch) is str and BRANCH.fullmatch(branch) and', 'type(branch) is str and', STANDS),
    ("a ref of no answer is read", BASE_PY, '    if not isinstance(answer, dict) or answer.get("status") not in (200, 404)', '    if answer.get("status") not in (200, 404)', STANDS),
]
