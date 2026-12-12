"""The mutants of `tools/reach_run.py`: tools/mutants.py runs them."""

REACHED = ("tests.test_reach_run.Select.test_a_class_that_reaches_a_changed_module_at_any_remove_is_run_and_one_that_does_not_is_not",)
THROUGH = ("tests.test_reach_run.Select.test_a_class_reached_through_a_helper_or_a_dotted_name_is_run",)
DATA = ("tests.test_reach_run.Select.test_a_class_naming_a_changed_file_of_data_is_run",)
EDITED = ("tests.test_reach_run.Select.test_a_changed_test_module_runs_first_its_touched_classes_or_whole_where_a_line_outside_them_is",)
HUNKS = ("tests.test_reach_run.Select.test_the_lines_a_hunk_touches_are_the_heads",)
BUDGET = ("tests.test_reach_run.Run.test_no_run_begins_past_the_budget_and_what_was_not_run_is_said",)
RED = ("tests.test_reach_run.Run.test_a_failed_test_is_red_on_the_line_that_defines_it",)
ENV = ("tests.test_reach_run.Run.test_the_heads_tests_are_given_none_of_the_files_the_job_hands_a_step",)
MAIN = ("tests.test_reach_run.Main.test_a_change_s_red_test_is_named_and_the_job_stays_green",)
UNSELECTED = ("tests.test_reach_run.Main.test_a_selection_that_fails_says_not_selected_and_runs_nothing",)
EVENT = ("tests.test_reach_run.Main.test_any_event_but_a_pull_request_runs_nothing",)

TARGETS = ("tools/reach_run.py",)
MUTANTS = [
    ("a module reached at a second remove is not", "tools/reach_run.py",
     "            todo.extend(importers.get(name, ()))\n", "            pass\n", REACHED),
    ("the modules of SLOW are run", "tools/reach_run.py",
     '        if dotted.rpartition(".")[2] in SLOW:\n', "        if False:\n", REACHED),
    ("a helper does not carry a change to its callers", "tools/reach_run.py",
     "            grown, helpers = bool(more), helpers | more\n", "            grown, helpers = False, helpers\n", THROUGH),
    ("a dotted name into a changed module is not seen", "tools/reach_run.py",
     "        if chain and any(p in modules for p in _prefixes(chain)):\n",
     "        if False and any(p in modules for p in _prefixes(chain)):\n", THROUGH),
    ("a module naming a changed file reaches nothing", "tools/reach_run.py",
     "        if data and _names_a_file(_strings(tree), data):\n", "        if False:\n", DATA),
    ("a touched line outside the classes runs only the classes", "tools/reach_run.py",
     "            if parsed is None or any(not any(", "            if parsed is None or False and any(not any(", EDITED),
    ("a test module that does not parse runs nothing", "tools/reach_run.py",
     "            if parsed is None or any(not any(", "            if any(not any(", EDITED),
    ("the edited classes run last", "tools/reach_run.py",
     "    return first + then\n", "    return then + first\n", EDITED),
    ("a removal touches no line", "tools/reach_run.py",
     "if count else (start, start + 1))", "if count else ())", HUNKS),
    ("a removed file is read as touched", "tools/reach_run.py",
     '            rel = line[6:] if line.startswith("+++ b/") else None\n', "            rel = line[6:]\n", HUNKS),
    ("a run begins past the budget", "tools/reach_run.py",
     "        if clock() > deadline:\n", "        if False:\n", BUDGET),
    ("a run that was cut is said as run", "tools/reach_run.py",
     '"cut" if status is None else "ran"', '"ran"', BUDGET),
    ("a run that was cut is red", "tools/reach_run.py",
     "    if status in (0, None):\n", "    if status == 0:\n", RED),
    ("a failure named by its class alone is red on the class", "tools/reach_run.py",
     'not DOTTED.fullmatch(name) else said + "." + name', 'not DOTTED.fullmatch(name) else said', RED),
    ("a run that fails naming no test is not red", "tools/reach_run.py",
     "    if not found:\n        rel, line = _where(tree, test)\n", "    if False:\n        rel, line = _where(tree, test)\n",
     RED),
    ("the head's tests are given the step's files", "tools/reach_run.py",
     "    env = {k: v for k, v in os.environ.items() if k not in STEP_FILES}\n", "    env = dict(os.environ)\n", ENV),
    ("the head's tests run unlike the shards", "tools/reach_run.py",
     "    env.update(AS_THE_SHARDS)\n", "", ENV),
    ("the summary leaves out that silence is not clean", "tools/reach_run.py",
     '"## reach early: tests (advisory)", "", SILENCE, ""]', '"## reach early: tests (advisory)", ""]', MAIN),
    ("a warning names no line", "tools/reach_run.py",
     '"::warning file=%s,line=%d::%s" % (f["path"], f["line"], f["code"])',
     '"::warning file=%s::%s" % (f["path"], f["code"])', MAIN),
    ("a selection that fails another way fails the job", "tools/reach_run.py",
     "    except Exception as err:    # a selection", "    except NotSelected as err:    # a selection", UNSELECTED),
    ("a pull request without its commits reads the checkout", "tools/reach_run.py",
     "        if event and not (base and head):\n", "        if False:\n", UNSELECTED),
    ("another event is read as a pull request", "tools/reach_run.py",
     '    if event and event != "pull_request":\n', "    if False:\n", EVENT),
]
