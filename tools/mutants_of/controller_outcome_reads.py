"""The mutants of `controller/outcome_reads.py`: tools/mutants.py runs them."""

TARGETS = ("controller/outcome_reads.py",)
SKIPPED = ("tests.test_outcome_reads.OutcomeReads.test_a_date_skipped_leaves_the_next_written",)
LENSES = ("tests.test_outcome_reads.OutcomeReads.test_each_item_is_read_with_the_lenses_its_line_keeps",)
CODES = ("tests.test_outcome_reads.OutcomeReads.test_a_fault_is_told_by_its_status_alone",)
HELD = ("tests.test_outcome_reads.OutcomeReads.test_after_a_refused_token_or_no_answer_the_later_dates_are_held_back",)
BOUND = ("tests.test_outcome_reads.OutcomeReads.test_a_date_past_the_bound_or_left_out_by_the_walk_is_skipped",)
WALK = ("tests.test_outcome_reads.OutcomeReads.test_a_walk_that_raises_gives_each_due_date_its_code",)
HORIZON = ("tests.test_outcome_reads.OutcomeReads.test_a_date_past_the_horizon_is_told_and_never_walked",)
F = "controller/outcome_reads.py"
MUTANTS = [
    # The outcome job's read of each due date (issue 2004).
    ("an item is read with no accounts", F, "now, lenses, owner, accounts, item,", "now, lenses, owner, None, item,",
     LENSES),
    ("an item is read with no end", F, "now, lenses, owner, accounts, item,", "now, lenses, owner, accounts, {},",
     LENSES),
    ("a date with an item unread is read as whole", F,
     "                codes[date] = code(fault)\n                stopped = codes[date] in STOPS\n"
     "        found[date] = ([], False)",
     "                codes[date] = code(fault)\n                stopped = codes[date] in STOPS\n"
     "        found[date] = ([], True)", SKIPPED),
    ("a date skipped stops the dates after it", F, "                stopped = codes[date] in STOPS",
     "                stopped = True", SKIPPED + HELD),
    ("a date past the bound is read as an empty whole day", F, "        items = ended.get(date)\n",
     "        items = ended.get(date)\n        if items is closed.PAST_BOUND:\n            items = []\n", BOUND),
    ("a date left out by the walk is read as an empty whole day", F, "        items = ended.get(date)\n", "        items = ended.get(date, [])\n", BOUND),
    ("a refused token reads on", F, "                stopped = codes[date] in STOPS",
     "                stopped = False", HELD),
    ("a date held back is given the stopping code", F, "            codes[date] = HELD_BACK",
     "            codes[date] = codes[dates[dates.index(date) - 1]]", HELD),
    ("a 403 is no refused token", F, "    if status in (401, 403):", "    if status == 401:", CODES),
    ("a 5xx is no unavailable GitHub", F, "    if status == 429 or 500 <= status <= 599:", "    if status == 429:",
     CODES + HELD),
    ("a 429 is no unavailable GitHub", F, "    if status == 429 or 500 <= status <= 599:",
     "    if 500 <= status <= 599:", CODES),
    ("a status past 599 is an unavailable GitHub", F, "    if status == 429 or 500 <= status <= 599:",
     "    if status == 429 or 500 <= status:", CODES),
    ("a status that is no number is told", F, "    if type(status) is not int:", "    if status is None:", CODES),
    ("an item whose Runs were not read whole is read as whole", F, "    if got is None:",
     "    if got is None:\n        got = [], [], True\n    if False:", CODES),
    ("an item's line keeps Lenses other than those read", F,
     "read[\"overridden\"], findings, runs, lenses, every_run_read=every_run_read)",
     "read[\"overridden\"], findings, runs, list(lenses) + [\"other\"], every_run_read=every_run_read)", LENSES),
    ("an item's line is told it merged by an override", F, "read[\"overridden\"], findings, runs,",
     "True, findings, runs,", LENSES),
    ("an item's line is told no final content", F, "item[\"ended\"], item[\"final\"],", "item[\"ended\"], None,",
     LENSES),
    ("an item's line is told every Run was read", F, "every_run_read=every_run_read)", "every_run_read=True)",
     LENSES),
    ("a walk that raises tells no code", F,
     "        return {date: ([], False) for date in dates}, dict(codes, **dict.fromkeys(dates, code(fault)))",
     "        return {date: ([], False) for date in dates}, codes", WALK),
    ("a date past the horizon is not told", F,
     "    codes = dict.fromkeys(days.past(STAGE, now, first, last), days.PAST_RETENTION)", "    codes = {}", HORIZON),
    ("the outcome job walks a date past the horizon", F, "    dates = days.due(STAGE, now, first, last)",
     "    dates = sorted(set(days.due(STAGE, now, first, last)) | set(days.past(STAGE, now, first, last)))", HORIZON),
    ("a refused token alone stops the read", F, "                stopped = codes[date] in STOPS",
     "                stopped = codes[date] == TOKEN_REFUSED", ("tests.test_outcome_reads.OutcomeReads.test_after_a_refused_token_or_no_answer_the_later_dates_are_held_back",)),
    ("no answer from GitHub alone stops the read", F, "                stopped = codes[date] in STOPS",
     "                stopped = codes[date] == UNAVAILABLE", ("tests.test_outcome_reads.OutcomeReads.test_after_a_refused_token_or_no_answer_the_later_dates_are_held_back",)),
    ("a 401 is no refused token", F, "    if status in (401, 403):", "    if status in (403,):", ("tests.test_outcome_reads.OutcomeReads.test_a_fault_is_told_by_its_status_alone",)),
    ("a 500 is no unavailable GitHub", F, "    if status == 429 or 500 <= status <= 599:",
     "    if status == 429 or 500 < status <= 599:", ("tests.test_outcome_reads.OutcomeReads.test_a_fault_is_told_by_its_status_alone",)),
    ("a 599 is no unavailable GitHub", F, "    if status == 429 or 500 <= status <= 599:",
     "    if status == 429 or 500 <= status < 599:", ("tests.test_outcome_reads.OutcomeReads.test_a_fault_is_told_by_its_status_alone",)),
    ("a 4xx below 500 is an unavailable GitHub", F, "    if status == 429 or 500 <= status <= 599:",
     "    if status == 429 or 499 <= status <= 599:", ("tests.test_outcome_reads.OutcomeReads.test_a_fault_is_told_by_its_status_alone",)),
    ("a walk that raises reads its dates as whole", F, "        return {date: ([], False) for date in dates}, ",
     "        return {date: ([], True) for date in dates}, ", ("tests.test_outcome_reads.OutcomeReads.test_a_walk_that_raises_gives_each_due_date_its_code",)),
    ("a walk that raises drops the dates past the horizon", F,
     "dict(codes, **dict.fromkeys(dates, code(fault)))", "dict.fromkeys(dates, code(fault))",
     ("tests.test_outcome_reads.OutcomeReads.test_a_walk_that_raises_gives_each_due_date_its_code",)),
]
