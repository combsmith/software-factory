"""The mutants of `harness/work.py`: tools/mutants.py runs them."""

READ = ("tests.test_work.Read.test_the_issue_is_read_again_as_the_pass_reads_it",)
NO_BRANCH = ("tests.test_work.Read.test_no_branch_told_tells_no_work",)
FLOOR = ("tests.test_work.Read.test_the_issues_own_creation_is_the_floor",)
STAGES = ("tests.test_work.Read.test_each_read_that_fails_is_named_by_its_stage",)
ADMITTED = ("tests.test_work.Work.test_the_push_lands_on_the_admitted_commit",)
GIVEN = ("tests.test_work.Work.test_an_opening_is_given_the_branch_its_one_read_told",)
REFUSED = ("tests.test_work.Work.test_anything_but_the_contract_writers_opening_is_given_no_work",)

FACTS = ("tests.test_work.Read.test_the_readers_step_reads_the_facts_alone",)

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
     'controller=(own_app["id"], own_app["type"]) if own_app else None)', 'controller=None)', READ),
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
     '"branch_head": facts["branch_head"], "runs": listed}', '"branch_head": None, "runs": listed}', READ),
    ("the work names the Runs as the context reads them", 'harness/work.py',
     '"runs": listed}', '"runs": runs}', READ),
    # Decision 0226: a push lands on the admitted commit.
    ("the admission's base head is put before its branch head", 'harness/work.py',
     'for part in ("branch_head", "base_head"):', 'for part in ("base_head", "branch_head"):', ADMITTED),
    ("what is no commit is the admitted one", 'harness/work.py',
     'if isinstance(sha, str) and apply.sending.SHA.fullmatch(sha):', 'if sha:', ADMITTED),
    # Not given (work_not_given): anything but the contract writer's own opening.
    ("an implementing Run is given work", 'harness/work.py',
     ' or "pull_request" in admit or ', ' or ', REFUSED),
    ("another Role's opening is given work", 'harness/work.py',
     ' or role.get("name") != contracted.ROLE:', ':', REFUSED),
    ("an opening admitted for another Role is given work", 'harness/work.py',
     'if admit.get("role") != role["name"] or ', 'if ', REFUSED),
    ("an opening on no issue is given work", 'harness/work.py',
     ' or (admit.get("item") or {}).get("type") != "issue":', ':', REFUSED),
    ("an App with no name is given a login", 'harness/work.py',
     '    if not (isinstance(name, str) and name):\n        return None\n', '', REFUSED),
    ("an opening's work names no branch", 'harness/work.py', '"branch": told["branch"],', '"branch": None,', GIVEN),
    ("an opening is told a contract judged", 'harness/work.py', '"judged": None,', '"judged": [],', GIVEN),
    ("the login is the App's name alone", 'harness/work.py', 'name + "[bot]"', 'name', GIVEN),
    # Issue 838: the reader's step takes the facts alone, and the branch they tell.
    ("the facts alone tell no branch", 'harness/work.py', '    return facts, listed, named\n', '    return facts, listed, None\n',
     FACTS),
]
