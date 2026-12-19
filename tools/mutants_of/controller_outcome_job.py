"""The mutants of `controller/outcome_job.py`: tools/mutants.py runs them."""

TARGETS = ("controller/outcome_job.py",)
EXPIRING = ("tests.test_outcome_job.OutcomeJob.test_a_date_past_the_bound_calls_a_person_from_its_seventy_sixth_day",)
TOLD = ("tests.test_outcome_job.OutcomeJob.test_each_date_not_written_tells_one_code_and_a_file_written_none",)
REFUSED = ("tests.test_outcome_job.OutcomeJob.test_a_refused_date_tells_its_own_code",)
SCHEMA = ("tests.test_outcome_job.OutcomeJob.test_a_handoff_outside_its_schema_or_naming_a_date_twice_sends_nothing",)
HANDED = ("tests.test_outcome_job.OutcomeJob.test_the_files_are_sent_at_the_reads_moment_and_stage",)
F = "controller/outcome_job.py"
MUTANTS = [
    # The outcome job's join (issue 2004).
    ("a date past the bound in its last days calls no person", F,
     "EXPIRING if code == outcome_reads.PAST_BOUND and days.expiring(date, now) else code", "code", EXPIRING),
    ("every date past the bound calls a person", F,
     "code == outcome_reads.PAST_BOUND and days.expiring(date, now)", "code == outcome_reads.PAST_BOUND", EXPIRING),
    ("a date the read skipped tells nothing", F,
     'found = {skip["date"]: skip["code"] for skip in _held(document)["skipped"]}', "found = {}", TOLD),
    ("the dates not written are told in another order", F, "for date in sorted(found)]", "for date in found]", TOLD),
    ("what is told is read outside its schema", F, 'for skip in _held(document)["skipped"]}',
     'for skip in document["skipped"]}', SCHEMA),
    ("a file created or already there tells a code", F, "        if state == view.FAILED:\n",
     "        if True:\n", TOLD),
    ("a refused date tells nothing", F, "found.update(dict.fromkeys(refused, REFUSED))", "found.update({})", REFUSED),
    ("a handoff outside its schema is handed on", F, '    if errors(document, "outcome-handoff"):', "    if False:",
     SCHEMA),
    ("a handoff naming no date is handed on", F, "        days.path(stage, date)      # refuses what is no date",
     "        pass", SCHEMA),
    ("a handoff with a date not due at its moment is handed on", F,
     "    if any(days.due(stage, made, date, date) != [date] for date in whole):", "    if False:", HANDED),
    ("a handoff made at no moment is handed on", F, "    if later is None or later < 0:", "    if later < 0:", HANDED),
    ("a handoff made a second later than it is handed is handed on", F, "later < 0:", "later < -1:", HANDED),
    ("a handoff made as it is handed is refused", F, "later < 0:", "later <= 0:", HANDED),
    ("a handoff naming a date twice is handed on", F, "    if len(set(dates)) != len(dates):",
     "    if False:", SCHEMA),
    ("what is read is handed on outside its schema", F, '    return checked({"schema": SCHEMA,',
     '    return dict({"schema": SCHEMA,', SCHEMA),
    ("the files are sent at another moment than the read's", F,
     "return stage, made, {", "return stage, now, {", HANDED),
]
