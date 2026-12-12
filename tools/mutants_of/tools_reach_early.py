"""The mutants of `tools/reach_early.py`: tools/mutants.py runs them."""

STALE = ("tests.test_reach_early.Stale.test_a_mutant_whose_text_is_not_in_its_target_once_is_named_on_its_line",)
UNREAD = ("tests.test_reach_early.Stale.test_a_runner_that_prints_no_list_of_mutants_is_unreadable",)
ROWS = ("tests.test_reach_early.Unheld.test_a_row_later_judges_is_named_on_its_own_line_once",)
PARTS = ("tests.test_reach_early.Unheld.test_a_part_that_cannot_be_read_is_named_and_the_other_judged_all_the_same",)
REPORT = ("tests.test_reach_early.Report.test_each_line_named_is_a_warning_and_the_last_line_is_codes_alone",)
MAIN = ("tests.test_reach_early.Main.test_a_pull_request_s_head_is_read_and_the_job_stays_green",)
EVENT = ("tests.test_reach_early.Main.test_any_event_but_a_pull_request_reads_nothing",)

TARGETS = ("tools/reach_early.py",)
MUTANTS = [
    ("a mutant found twice is not stale", "tools/reach_early.py",
     "        if texts[target].count(old) != 1:\n", "        if texts[target].count(old) < 1:\n", STALE),
    ("a stale mutant is named on the first line of its file", "tools/reach_early.py",
     '"line": _line(texts[owner], json.dumps(name)[1:-1])}', '"line": 1}', STALE),
    ("the runner's first line is read as its list", "tools/reach_early.py",
     "json.loads(lines[-1]) if done.returncode", "json.loads(lines[0]) if done.returncode", UNREAD),
    ("an empty list of mutants is read", "tools/reach_early.py",
     "    if not (isinstance(found, list) and found and all(\n", "    if not (isinstance(found, list) and all(\n",
     UNREAD),
    ("a row later could not judge is named", "tools/reach_early.py",
     "        if said.endswith(UNLISTED):\n", "        if False:\n", ROWS),
    ("a row is named once for each fault", "tools/reach_early.py",
     "        if (rel, line) not in seen:\n", "        if True:\n", ROWS),
    ("a row is named on the line above it", "tools/reach_early.py",
     "    return heads[0] + body[at - 1] + 1 if", "    return heads[0] + body[at - 1] if", ROWS),
    ("a runner that cannot be read hides the rows", "tools/reach_early.py",
     "        findings += stale(head, read(head))\n    except Unreadable as err:\n        unread.append",
     "        findings += stale(head, read(head))\n    except Unreadable as err:\n        return {'findings': [], 'unread': []}\n        unread.append",
     PARTS),
    ("rows that cannot be read go unsaid", "tools/reach_early.py",
     '        unread.append("rows_unreadable")\n', "        pass\n", PARTS),
    ("the summary leaves out that silence is not clean", "tools/reach_early.py",
     'summary = ["## reach early (advisory)", "", SILENCE, ""]', 'summary = ["## reach early (advisory)", ""]', REPORT),
    ("a warning names no line", "tools/reach_early.py",
     '"::warning file=%s,line=%d::%s" % (f["path"], f["line"], f["code"])',
     '"::warning file=%s::%s" % (f["path"], f["code"])', REPORT),
    ("a head that cannot be exported fails the job", "tools/reach_early.py",
     "    except Exception as err:    # advisory", "    except OSError as err:    # advisory", MAIN),
    ("the working tree is read, not the head", "tools/reach_early.py",
     "        export(root, head or \"HEAD\", work)\n        found = check(work)\n",
     "        export(root, head or \"HEAD\", work)\n        found = check(root)\n", MAIN),
    ("every event reads the head", "tools/reach_early.py",
     '    if event and event != "pull_request":\n', "    if False:\n", EVENT),
]
