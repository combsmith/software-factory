"""The mutants of `.github/workflows/reach.yml`, `tools/reach_run.py`: tools/mutants.py runs them."""

REACHED = ("tests.test_reach_run.Select.test_a_class_that_reaches_a_changed_module_at_any_remove_is_run_and_one_that_does_not_is_not",)
THROUGH = ("tests.test_reach_run.Select.test_a_class_reached_through_a_helper_or_a_dotted_name_is_run",)
BOUND = ("tests.test_reach_run.Select.test_a_class_reached_through_a_name_assigned_at_the_top_or_a_dotted_import_is_run",)
DATA = ("tests.test_reach_run.Select.test_a_class_naming_a_changed_file_of_data_is_run",)
INHERITED = ("tests.test_reach_run.Select.test_a_class_that_inherits_its_tests_is_run_and_a_mixin_of_tests_alone_is_not",)
EDITED = ("tests.test_reach_run.Select.test_a_changed_test_module_runs_first_its_touched_classes_or_whole_where_a_line_outside_them_is",)
HUNKS = ("tests.test_reach_run.Select.test_the_lines_a_hunk_touches_are_the_heads",)
BUDGET = ("tests.test_reach_run.Run.test_no_run_begins_past_the_budget_and_what_was_not_run_is_said",)
RED = ("tests.test_reach_run.Run.test_a_failed_test_is_red_on_the_line_that_defines_it",)
ENV = ("tests.test_reach_run.Run.test_the_heads_tests_are_given_only_the_names_passed_and_a_tmpdir_of_their_own",)
AWAY = ("tests.test_reach_run.Run.test_a_process_that_leaves_the_runs_session_does_not_hold_it_open_and_one_left_in_it_is_killed",)
GONE = ("tests.test_reach_run.Run.test_a_session_already_gone_still_gives_the_runs_status",)
CUT = ("tests.test_reach_run.Run.test_a_run_past_its_time_is_cut_and_its_session_killed",)
LINKED = ("tests.test_reach_run.Select.test_a_linked_module_is_not_read",)
SHAS = ("tests.test_reach_run.Main.test_a_pull_request_s_commits_are_whole_ones_and_never_read_as_options",)
FAILED = ("tests.test_reach_run.Main.test_a_run_that_fails_is_said_on_the_last_line",)
MAIN = ("tests.test_reach_run.Main.test_a_change_s_red_test_is_named_and_the_job_stays_green",)
UNSELECTED = ("tests.test_reach_run.Main.test_a_selection_that_fails_says_not_selected_and_runs_nothing",)
EVENT = ("tests.test_reach_run.Main.test_any_event_but_a_pull_request_runs_nothing",)
JOB = ("tests.test_reach_run.Job.test_each_job_runs_the_bases_tool_last_with_no_secret_and_no_job_needs_it",)

TARGETS = (".github/workflows/reach.yml", "tools/reach_run.py",)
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
    ("a dotted import reaches only its first part", "tools/reach_run.py",
     "                bound.setdefault(alias.name, alias.name)", "                pass", BOUND),
    ("a name assigned at the top does not carry a change", "tools/reach_run.py",
     "    targets = node.targets if isinstance(node, ast.Assign) else", "    targets = [] if isinstance(node, ast.Assign) else",
     BOUND),
    ("a class naming a changed file does not reach it", "tools/reach_run.py",
     "inner.value in modules or (data and _names_a_file({inner.value}, data))):", "inner.value in modules):", DATA),
    ("a module naming a changed file reaches nothing", "tools/reach_run.py",
     "        if data and _names_a_file(_strings(tree), data):\n", "        if False:\n", DATA),
    ("a touched line outside the classes runs only the classes", "tools/reach_run.py",
     "            if parsed is None or not edited or any(not any(",
     "            if parsed is None or not edited or False and any(not any(", EDITED),
    ("a test module that does not parse runs nothing", "tools/reach_run.py",
     "            if parsed is None or not edited or any(not any(", "            if not edited or any(not any(", EDITED),
    ("a changed test module with no lines read runs no class", "tools/reach_run.py",
     "            if parsed is None or not edited or any(not", "            if parsed is None or any(not", EDITED),
    ("an added line that reads as a header ends the file's hunks", "tools/reach_run.py",
     '        if line.startswith("+++ ") and before.startswith("--- "):', '        if line.startswith("+++ "):', HUNKS),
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
    ("a name outside tests/ is red where it names", "tools/reach_run.py",
     'if rel.startswith("tests/") and (tree / rel).is_file()', "if (tree / rel).is_file()", RED),
    ("a name no file can have loses the run", "tools/reach_run.py",
     "        except OSError:     # a name the head's", "        except ValueError:     # a name the head's", RED),
    ("a run that fails naming no test is not red", "tools/reach_run.py",
     "    if not found:\n        rel, line = _where(tree, test)\n", "    if False:\n        rel, line = _where(tree, test)\n",
     RED),
    ("the head's tests are given the whole environment", "tools/reach_run.py",
     "        env = {k: os.environ[k] for k in PASSED if k in os.environ}\n", "        env = dict(os.environ)\n", ENV),
    ("the head's tests run unlike the shards", "tools/reach_run.py",
     "        env.update(AS_THE_SHARDS, TMPDIR=", "        env.update(TMPDIR=", ENV),
    ("the head's tests share the runner's TMPDIR", "tools/reach_run.py",
     ', TMPDIR=str(scratch / "tmp"))\n', ")\n", ENV),
    ("a process left in the session outlives a run that passed", "tools/reach_run.py",
     "            os.killpg(child.pid, signal.SIGKILL)    # whatever", "            0 and os.killpg(child.pid, 9)    # whatever",
     AWAY),
    ("a run past its time is not cut", "tools/reach_run.py",
     "            status = child.wait(timeout=seconds)\n", "            status = child.wait()\n", CUT),
    ("a session already gone loses the run", "tools/reach_run.py",
     "        except OSError:\n            pass\n", "        except subprocess.TimeoutExpired:\n            pass\n", GONE),
    ("a linked module is read in select", "tools/reach_run.py",
     'if path.suffix != ".py" or path.is_symlink():', 'if path.suffix != ".py":', LINKED),
    ("a linked module is read for a line", "tools/reach_run.py",
     "(tree / rel).is_file() and not (tree / rel).is_symlink():", "(tree / rel).is_file():", LINKED),
    ("the test run's summary leaves out that silence is not clean", "tools/reach_run.py",
     '"## reach early: tests (advisory)", "", SILENCE, ""]', '"## reach early: tests (advisory)", ""]', MAIN),
    ("a red test's warning names no line", "tools/reach_run.py",
     '"::warning file=%s,line=%d::%s" % (f["path"], f["line"], f["code"])',
     '"::warning file=%s::%s" % (f["path"], f["code"])', MAIN),
    ("a selection that fails another way fails the job", "tools/reach_run.py",
     "    except Exception as err:    # a selection", "    except NotSelected as err:    # a selection", UNSELECTED),
    ("a pull request without its commits reads the checkout", "tools/reach_run.py",
     "        if event and not all(HEX.fullmatch(", "        if False and not all(HEX.fullmatch(", UNSELECTED),
    ("a pull request is read at the checkout", "tools/reach_run.py",
     '        base, head = (base, head) if event else ("origin/main", "HEAD")\n', '        base, head = ("origin/main", "HEAD")\n',
     MAIN),
    ("a commit need not be whole", "tools/reach_run.py",
     "not all(HEX.fullmatch(sha", "not all(HEX.match(sha", SHAS),
    ("a commit may be read as an option", "tools/reach_run.py",
     '"fetch", "--no-tags", "--end-of-options", "origin"', '"fetch", "--no-tags", "origin"', SHAS),
    ("a run that fails loses the last line", "tools/reach_run.py",
     "    except Exception as err:    # advisory", "    except ImportError as err:    # advisory", FAILED),
    ("another event is read as a pull request", "tools/reach_run.py",
     '    if event and event != "pull_request":\n', "    if False:\n", EVENT),
    ("the early job checks out the head", ".github/workflows/reach.yml",
     "          ref: ${{ github.event.pull_request.base.sha || github.event.merge_group.base_sha }}\n"
     "      - run: python3 -m tools.reach_early\n", "      - run: python3 -m tools.reach_early\n", JOB),
    ("the job that runs the head's tests checks out the head", ".github/workflows/reach.yml",
     "          ref: ${{ github.event.pull_request.base.sha || github.event.merge_group.base_sha }}\n"
     "      - run: python3 -m tools.reach_run\n", "      - run: python3 -m tools.reach_run\n", JOB),
    ("a step runs after the head's tests", ".github/workflows/reach.yml",
     "      - run: python3 -m tools.reach_run\n        timeout-minutes: 8\n",
     "      - run: python3 -m tools.reach_run\n        timeout-minutes: 8\n      -\n        run: make checks\n",
     JOB),
    ("the head's tests are run beside a token", ".github/workflows/reach.yml",
     "      BASE_SHA: ${{ github.event.pull_request.base.sha || github.event.merge_group.base_sha }}\n",
     "      BASE_SHA: ${{ github.event.pull_request.base.sha || github.event.merge_group.base_sha }}\n"
     "      CONTEXT: ${{ toJSON(github) }}\n",
     JOB),
    ("a run may be cut past the step's time", "tools/reach_run.py",
     "RUN_SECONDS = 3 * 60    #", "RUN_SECONDS = 4 * 60    #", JOB),
    ("the workflow's token may write", ".github/workflows/reach.yml",
     "permissions: {}\n", "permissions: write-all\n", JOB),
    ("the head's tests are given the base as the head", ".github/workflows/reach.yml",
     "      BASE_SHA: ${{ github.event.pull_request.base.sha || github.event.merge_group.base_sha }}\n"
     "      HEAD_SHA: ${{ github.event.pull_request.head.sha || github.event.merge_group.head_sha }}\n",
     "      BASE_SHA: ${{ github.event.pull_request.base.sha || github.event.merge_group.base_sha }}\n"
     "      HEAD_SHA: ${{ github.event.pull_request.base.sha || github.event.merge_group.base_sha }}\n",
     JOB),
    ("the early scan is cut before its own limit", ".github/workflows/reach.yml",
     "      - run: python3 -m tools.reach_early\n        timeout-minutes: 6\n",
     "      - run: python3 -m tools.reach_early\n        timeout-minutes: 1\n", JOB),
    ("a test method only a base defines is not seen", "tools/reach_run.py",
     "any(tests for _, tests in both) or any(", "False or any(", INHERITED),
    ("a class of test methods that is no TestCase is run", "tools/reach_run.py",
     "    return {key for key in classes if all(kind(key))}\n", "    return {key for key in classes if kind(key)[1]}\n",
     INHERITED),
    ("a base in another test module is not found", "tools/reach_run.py",
     'name.endswith("TestCase") else (paths.get(module), name))', 'name.endswith("TestCase") else (None, name))', INHERITED),
    ("a cycle of bases is followed for ever", "tools/reach_run.py",
     "        known[key] = (False, False)     # a cycle of bases ends here\n", "        pass\n", INHERITED),
    ("a base that reaches a change does not carry it to its subclasses", "tools/reach_run.py",
     "            more = {name for node in parsed.body if _defines(node) - helpers",
     '            more = {name for node in parsed.body if (rel, getattr(node, "name", "")) not in cases and _defines(node) - helpers',
     INHERITED),
]
