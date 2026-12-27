"""The mutants of `adapters/outcome_step.py`: tools/mutants.py runs them."""

TARGETS = ("adapters/outcome_step.py",)
TRAILING = ("tests.test_outcome_step.OutcomeStep.test_with_no_dates_it_reads_the_last_three_days_under_the_jobs_own_token",)
ENVIRONED = ("tests.test_outcome_step.OutcomeStep.test_with_no_arguments_it_reads_the_dates_its_environment_gives",)
GIVEN = ("tests.test_outcome_step.OutcomeStep.test_given_two_dates_it_reads_those_and_anything_else_reads_nothing",)
EXPIRING = ("tests.test_outcome_step.OutcomeStep.test_a_date_past_the_bound_in_its_last_days_fails_the_step_with_its_code",)
NOTHING = ("tests.test_outcome_step.OutcomeStep.test_with_no_token_or_a_handoff_already_there_nothing_is_read",)
SKIPPED = ("tests.test_outcome_step.OutcomeStep.test_a_date_skipped_for_a_fault_fails_the_step_and_the_handoff_is_written",)
FAULT = ("tests.test_outcome_step.OutcomeStep.test_a_fault_prints_a_code_and_never_its_text",)
MUTANTS = [
    # Issue 2004: the outcome read's step, under the job's own token, writing the handoff once.
    ("the trailing read takes two days", 'adapters/outcome_step.py',
     'TRAILING = 3 ', 'TRAILING = 2 ', TRAILING),
    ("the trailing read ends today", 'adapters/outcome_step.py',
     '.date() - datetime.timedelta(days=1)\n', '.date()\n', TRAILING),
    ("the Runs are read in another branch", 'adapters/outcome_step.py',
     'controller["home"]["branch"], facts.run_files_of', '"next", facts.run_files_of', TRAILING),
    ("the dates of the environment are never read", 'adapters/outcome_step.py',
     '    argv = argv or [environ[name] for name in DATES if environ.get(name)]\n', '', ENVIRONED),
    ("the dates of the environment win over arguments given", 'adapters/outcome_step.py',
     'argv = argv or [environ[name]', 'argv = [environ[name]', ENVIRONED),
    ("one date given is read", 'adapters/outcome_step.py',
     'len(argv) == 2 and all(', 'len(argv) in (1, 2) and all(', GIVEN),
    ("a date not as a file is named is read", 'adapters/outcome_step.py',
     'all(days.path(outcome_reads.STAGE, d) for d in argv)', 'True', GIVEN),
    ("dates given the wrong way round are read", 'adapters/outcome_step.py',
     'and argv[0] <= argv[1] else None', 'and True else None', GIVEN),
    ("a refused handoff is told as a failed read", 'adapters/outcome_step.py',
     '    except Refused:\n        code = "handoff_refused"\n', '', FAULT),
    ("an empty token is used", 'adapters/outcome_step.py',
     'if not isinstance(token, str) or not token:', 'if not isinstance(token, str):', NOTHING),
    ("a handoff already there is read over", 'adapters/outcome_step.py',
     '    if os.path.lexists(os.path.join(str(out), HANDOFF)):\n', '    if False:\n', NOTHING),
    ("a date skipped for a fault passes the step", 'adapters/outcome_step.py',
     'skip["code"] not in WAITS', 'skip["code"] == outcome_job.EXPIRING', SKIPPED),
    ("a date past the bound in its last days passes the step", 'adapters/outcome_step.py',
     'WAITS = (outcome_reads.PAST_BOUND, days.PAST_RETENTION)',
     'WAITS = (outcome_reads.PAST_BOUND, days.PAST_RETENTION, outcome_job.EXPIRING)', EXPIRING),
    ("a date past the bound before its last days fails the step", 'adapters/outcome_step.py',
     'WAITS = (outcome_reads.PAST_BOUND, days.PAST_RETENTION)', 'WAITS = (days.PAST_RETENTION,)', EXPIRING),
    ("a date past the horizon fails the step", 'adapters/outcome_step.py',
     'WAITS = (outcome_reads.PAST_BOUND, days.PAST_RETENTION)', 'WAITS = (outcome_reads.PAST_BOUND,)', SKIPPED),
    ("the dates skipped are not told", 'adapters/outcome_step.py',
     'print("\\n".join(lines + ["read"]))', 'print("read")', EXPIRING),
    ("a fault of the read stops the step with no code", 'adapters/outcome_step.py',
     '    except Exception:       # a message could quote what GitHub answered: a code alone\n        code = "read_failed"\n',
     '', FAULT),
]
