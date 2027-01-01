"""The mutants of `harness/work.py`: tools/mutants.py runs them."""

READ = ("tests.test_work.Read.test_the_issue_is_read_again_as_the_pass_reads_it",)
NO_BRANCH = ("tests.test_work.Read.test_no_branch_told_tells_no_work",)
FLOOR = ("tests.test_work.Read.test_the_issues_own_creation_is_the_floor",)
STAGES = ("tests.test_work.Read.test_each_read_that_fails_is_named_by_its_stage",)
ADMITTED = ("tests.test_work.Work.test_the_push_lands_on_the_admitted_commit",)
GIVEN = ("tests.test_work.Work.test_an_opening_is_given_the_branch_its_one_read_told",)
REFUSED = ("tests.test_work.Work.test_anything_but_the_contract_writers_opening_is_given_no_work",)

DRAFTS = ("tests.test_work.Read.test_each_drafts_head_word_and_approved_contract_come_from_the_one_read",)
IMPLEMENTING = ("tests.test_work.Work.test_an_implementing_run_is_given_the_contract_a_person_approved",)
FACTS = ("tests.test_work.Read.test_the_readers_step_reads_the_facts_alone",)
FIXING = ("tests.test_work.Fixing.test_a_fix_is_given_its_pull_requests_branch_and_the_contract_a_person_approved",)
FIX_BRANCH = ("tests.test_work.Fixing.test_a_fix_is_given_only_the_work_branch_of_the_issue_its_pull_request_was_opened_for",)
FIX_ROLE = ("tests.test_work.Fixing.test_only_the_author_roles_fix_on_a_pull_request_is_given_work",)

TARGETS = ("harness/work.py",)
MUTANTS = [
    # Issue 838: the issue is read again as the pass read it, through the Run's own credential (decision 0064).
    ("the issue's Runs are listed as a pull request's", 'harness/work.py',
     '"type": "issue", "number": number}', '"type": "pull_request", "number": number}', READ),
    ("the issue's Runs are not held to the record that admitted the Run", 'harness/work.py',
     '**reread.held(record),\n', '\n', READ),
    ("the record before is not handed to the issues port", 'harness/work.py',
     'earlier=[record] if valid else None,', 'earlier=None,', READ),
    ("what is no pass record is handed as the record before", 'harness/work.py',
     'earlier=[record] if valid else None,', 'earlier=[record],', READ),
    ("the default branch's head is not read", 'harness/work.py',
     'base_head=issues_.default_head(transport, home),', 'base_head=None,', READ),
    ("the Controller's own App is not named to the port", 'harness/work.py',
     'controller=(own_app["id"], own_app["type"]) if own_app else None,', 'controller=None,', READ),
    ("the work's read of the issue keeps no draft's contract", 'harness/work.py', ', contracts=contracts)', ')', DRAFTS),
    # Issue 1742: the run list is read down to the issue's own creation.
    ("the run list is read with no floor", 'harness/work.py', 'floor=bottom)', 'floor=None)', FLOOR),
    ("the record's unnamed Runs are not held to the floor", 'harness/work.py',
     '        seen = record["context"].get("unidentified_runs") if valid else None\n',
     '        seen = [] if valid else None\n', FLOOR),
    # Issue 901: the issue is read with the pass's own account reader, and refused where it is.
    ("the issue is read with an account reader not the pass's", 'harness/work.py',
     '        identities, who, refused = entry.reader(transport, config)\n',
     '        identities, who, refused = entry.reader(transport, config)\n'
     '        who = type(who)(transport, home, who.approver, who.lenses, who.factory, who.queue)\n', READ),
    ("an issue the pass's reader refuses is read", 'harness/work.py', '        if refused:\n', '        if False:\n', STAGES),
    # Decision 0187: each read that fails is named by its stage.
    ("the tracking issue is told as the item's own fault", 'harness/work.py',
     '        except issues_.Tracking:\n', '        except ValueError:\n', STAGES),
    ("run records unread are not refused", 'harness/work.py',
     '    if not listed_:\n', '    if False:\n', STAGES),
    ("a failed issue facts read is named as the run records'", 'harness/work.py',
     'shared.staged("issue_facts")', 'shared.staged("run_records")', STAGES),
    ("a failed floor read is named as the run records'", 'harness/work.py',
     'shared.staged("issue")', 'shared.staged("run_records")', STAGES),
    # Decision 1208: the work names the branch the one read told, or none.
    ("a read that told no branch tells work", 'harness/work.py',
     'told = None if named is None else {', 'told = {', NO_BRANCH),
    ("the work names no head", 'harness/work.py',
     '"branch_head": facts["branch_head"], "runs": listed,', '"branch_head": None, "runs": listed,', READ),
    ("the work names the Runs as the context reads them", 'harness/work.py',
     '"runs": listed,\n', '"runs": runs,\n', READ),
    # I-29: the one read tells each draft's head, its contract's word and the contract a person approved, kept apart.
    ("the drafts are told no contract kept", 'harness/work.py', '"judged": contracts.get(p["number"])}',
     '"judged": None}', DRAFTS),
    ("a draft whose head was not read is told", 'harness/work.py', ' for p in facts["linked"] if "head" in p}',
     ' for p in facts["linked"]}', DRAFTS),
    ("the drafts are told no word", 'harness/work.py', '"contract": p.get("contract"),', '"contract": "approved",',
     DRAFTS),
    # Decision 0226: a push lands on the admitted commit.
    ("the admission's base head is put before its branch head", 'harness/work.py',
     'for part in ("branch_head", "base_head"):', 'for part in ("base_head", "branch_head"):', ADMITTED),
    ("what is no commit is the admitted one", 'harness/work.py',
     'if isinstance(sha, str) and apply.sending.SHA.fullmatch(sha):', 'if sha:', ADMITTED),
    # Not given (work_not_given): anything but the contract writer's own opening or the author Role's implementing Run.
    ("an implementing Run is given work", 'harness/work.py',
     '    if "pull_request" in admit:\n        return implementing(', '    if False:\n        return implementing(',
     REFUSED),
    ("another Role's opening is given work", 'harness/work.py',
     '    if role["name"] != contracted.ROLE:\n        return None\n', '', REFUSED),
    ("an opening admitted for another Role is given work", 'harness/work.py',
     ' or admit.get("role") != role["name"] \\\n', ' \\\n', REFUSED),
    ("a Role with no name is given work", 'harness/work.py', ' or not role.get("name") or ', ' or ', REFUSED),
    ("an opening on no issue is given work", 'harness/work.py',
     ' \\\n            or (admit.get("item") or {}).get("type") != "issue":', ':', REFUSED),
    ("an App with no name is given a login", 'harness/work.py', '    if login is None:\n        return None\n', '',
     REFUSED),
    ("an opening's work names no branch", 'harness/work.py', '"branch": told["branch"], "branch_head": told["branch_head"], "login": login,\n            "judged": None,',
     '"branch": None, "branch_head": told["branch_head"], "login": login,\n            "judged": None,', GIVEN),
    ("an opening is told a contract judged", 'harness/work.py', '"judged": None,', '"judged": [],', GIVEN),
    ("the login is the App's name alone", 'harness/work.py', 'name + "[bot]" if', 'name if', GIVEN),
    # Issue 838: the reader's step takes the facts alone, and the branch they tell.
    ("the facts alone tell no branch", 'harness/work.py', '    return facts, listed, named\n', '    return facts, listed, None\n',
     FACTS),
    # I-29: the author Role's implementing Run is given its draft and the contract a person approved, as the read kept it.
    ("an implementing Run is judged by no contract", 'harness/work.py', '    judged = draft.get("judged")\n',
     '    judged = None\n', IMPLEMENTING),
    ("a contract in another word is judged as none asked", 'harness/work.py', 'judged is None if word == "none" else',
     'judged is None if word != "approved" else', IMPLEMENTING),
    ("a contract kept beside the word none is read past", 'harness/work.py', 'judged is None if word == "none" else',
     'True if word == "none" else', IMPLEMENTING),
    ("a contract the read did not keep judges the push", 'harness/work.py',
     'word == "approved" and _judges(judged, admit["item"])', 'word == "approved"', IMPLEMENTING),
    ("what is no pair judges the push", 'harness/work.py',
     'if type(judged) is not tuple or len(judged) != 2 or type(judged[0]) is not dict:',
     'if not judged or len(judged) != 2:', IMPLEMENTING),
    ("a contract from another file judges the push", 'harness/work.py',
     'judged[1] == contracted.FOLDER + str(item["number"]) + contracted.SUFFIX and ', '', IMPLEMENTING),
    ("another issue's contract judges the push", 'harness/work.py', ' and judged[0].get("item") == item', '',
     IMPLEMENTING),
    ("an implementing Run's work names the next opening's branch", 'harness/work.py', '"branch": head["ref"],',
     '"branch": told["branch"],', IMPLEMENTING),
    ("an implementing Run's work names the next opening's head", 'harness/work.py', '"branch_head": head["sha"],',
     '"branch_head": told["branch_head"],', IMPLEMENTING),
    ("a draft not told on the issue's work branch is given work", 'harness/work.py',
     '    if not rule.draft_head({"head": head}, admit["item"]["number"]):\n        return None\n', '', IMPLEMENTING),
    ("the work names another draft than the admitted one", 'harness/work.py', 'drafts.get(number)',
     'next(iter(drafts.values()), None)', IMPLEMENTING),
    ("what is no draft's number names a draft", 'harness/work.py', ' and type(number) is int else', ' else',
     IMPLEMENTING),
    ("the contract writer implements", 'harness/work.py', 'if role_name == contracted.ROLE or role_name != author',
     'if role_name != author', IMPLEMENTING),
    ("a Role the Kernel names no author implements", 'harness/work.py',
     ' or role_name != author or ', ' or ', IMPLEMENTING),
    ("another Intent on a draft is given work", 'harness/work.py',
     ' or admit.get("intent") != rule.IMPLEMENT:', ':', IMPLEMENTING),
    # Issue 2572: a fix's work is its pull request's branch and the contract a person approved, from one read.
    ("a fix is given another Intent's work", 'harness/work.py', ' or admit.get("intent") != FIX ', ' ', FIX_ROLE),
    ("a fix is given work on an issue", 'harness/work.py',
     '            or (admit.get("item") or {}).get("type") != "pull_request":\n        return None\n    login, number',
     '            or False:\n        return None\n    login, number', FIX_ROLE),
    ("the contract writer fixes", 'harness/work.py', 'role.get("name") in (None, contracted.ROLE) or',
     'role.get("name") is None or', FIX_ROLE),
    ("a Role the Kernel names no author fixes", 'harness/work.py', ' or role["name"] != author \\\n',
     ' \\\n', FIX_ROLE),
    ("a fix admitted for another Role is given work", 'harness/work.py',
     '            or admit.get("role") != author or ', '            or ', FIX_ROLE),
    ("a fix with no App is given work", 'harness/work.py', '    if login is None or type(number)',
     '    if type(number)', FIX_ROLE),
    ("a fix is given work told no facts", 'harness/work.py', '    if not isinstance(facts, dict) or role.get(',
     '    if facts is None or role.get(', FIX_ROLE),
    ("a fix's contract read short is read as none asked", 'harness/work.py', ' and whole if asked is None',
     ' if asked is None', FIXING),
    ("a fix on a pull request opened for no issue is given work", 'harness/work.py',
     ' or type(number) is not int or ', ' or ', FIX_BRANCH),
    ("a fix is given another issue's branch", 'harness/work.py',
     'not rule.work_branch_of(told.get("branch"), number)', 'not isinstance(told.get("branch"), str)', FIX_BRANCH),
    ("a fix is given a head that is no commit", 'harness/work.py',
     '\\\n            or not rule.is_commit(told.get("branch_head")):', ':', FIX_BRANCH),
    ("a fix is judged by no contract", 'harness/work.py', '"judged": judged, "runs": told["runs"]}',
     '"judged": None, "runs": told["runs"]}', FIXING),
    ("a fix's contract the read did not keep is read past", 'harness/work.py',
     '    if not (judged is None and whole if asked is None else', '    if not (whole if asked is None else', FIXING),
    ("a fix's approved contract is not asked to be kept", 'harness/work.py',
     ' and asked.get("approved") is not None\n            and _judges(', ' and judged is None\n            or _judges(',
     FIXING),
    ("a fix on an unapproved contract is given work", 'harness/work.py',
     ' and asked.get("approved") is not None\n', '\n', FIXING),
    ("another issue's contract judges a fix", 'harness/work.py',
     '_judges(judged, dict(admit["item"], type="issue", number=number))',
     '_judges(judged, dict(judged[0]["item"]) if type(judged) is tuple and type(judged[0]) is dict else {})', FIXING),
    ("a fix's branch is not the one the read told", 'harness/work.py',
     '"branch": told["branch"], "branch_head": told["branch_head"], "login": login,\n            "judged": judged',
     '"branch": "factory-work/issue-%d-1" % number, "branch_head": told["branch_head"], "login": login,\n            "judged": judged',
     FIXING),
    # Issue 2572: a fix is given work only on the pull request it was admitted for, and only for a named author.
    ("a fix is given work on another pull request", 'harness/work.py',
     '            or told.get("number") != admit["item"].get("number") \\\n', '', FIX_BRANCH),
    ("a Kernel that names its author blank fixes", 'harness/work.py', ' or not author \\\n', ' \\\n', FIX_ROLE),
]
