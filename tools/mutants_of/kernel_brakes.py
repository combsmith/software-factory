"""The mutants of `kernel/brakes.py`: tools/mutants.py runs them."""

# Written out, not imported from common.py: this file is protected and common.py is not (issue 1636).
ROUNDS_OWN = ("tests.test_issue.Outcomes.test_the_implementing_rounds_have_a_limit_of_their_own_read_from_no_other_key",)
PERSON_RUN = ('tests.test_decide.Ceilings.test_a_run_that_ended_person_holds_the_item_and_calls_a_person_and_spends_no_attempt',)
ROUNDS_APART = ("tests.test_decide.Ceilings.test_the_approval_and_queue_loops_are_held_at_max_attempts_never_at_the_rounds_key",)
LAPS = ("tests.test_decide.Ceilings.test_the_laps_of_a_lenss_rejecting_reviews_are_held_at_max_rounds",)
TARGETS = ("kernel/brakes.py",)
MUTANTS = [
    # The implementing Run while the draft the Factory opened fails its checks (slice 2's S9, issue 825, decision 0217).
    ("the implementing rounds are unbounded", "kernel/brakes.py",
     'if len(rounds) >= bound:', 'if False:',
     ("tests.test_issue.Outcomes.test_while_the_factorys_draft_fails_its_checks_another_implementing_run_is_admitted",)),
    ("max_implementing_rounds rounds admit one more", "kernel/brakes.py",
     'if len(rounds) >= bound:', 'if len(rounds) > bound:',
     ("tests.test_issue.Outcomes.test_while_the_factorys_draft_fails_its_checks_another_implementing_run_is_admitted",)),
    ("every Run counts as an implementing round", "kernel/brakes.py", 'r["intent"] == t.IMPLEMENT and ', '',
     ("tests.test_issue.Outcomes.test_while_the_factorys_draft_fails_its_checks_another_implementing_run_is_admitted",)),
    ("the implementing rounds hold only at the bound", "kernel/brakes.py",
     'if len(rounds) >= bound:', 'if len(rounds) == bound:',
     ("tests.test_issue.Outcomes.test_while_the_factorys_draft_fails_its_checks_another_implementing_run_is_admitted",)),
    ("an implementing Run in flight counts as a round", "kernel/brakes.py",
     'r["intent"] == t.IMPLEMENT and r["status"] == "completed"]', 'r["intent"] == t.IMPLEMENT]',
     ("tests.test_issue.Outcomes.test_while_the_factorys_draft_fails_its_checks_another_implementing_run_is_admitted",)),
    ("the implementing rounds' Hold leaves the State", "kernel/brakes.py",
     'return _decision(facts, t.HELD, "attempts_exhausted", [r["run"] for r in rounds], t.HOLD)',
     'return _decision(facts, "in_progress", "attempts_exhausted", [r["run"] for r in rounds], t.HOLD)',
     ("tests.test_issue.Outcomes.test_while_the_factorys_draft_fails_its_checks_another_implementing_run_is_admitted",)),
    ("the implementing rounds' Hold names no Run", "kernel/brakes.py",
     '"attempts_exhausted", [r["run"] for r in rounds], t.HOLD)', '"attempts_exhausted", [], t.HOLD)',
     ("tests.test_issue.Outcomes.test_while_the_factorys_draft_fails_its_checks_another_implementing_run_is_admitted",)),
    # The Pause, read where it can be, and the limit on attempts.
    ("a pause admits a Run", "kernel/brakes.py",
     "    pause = paused(_decision, facts, state, evidence, context)\n    if pause:\n",
     "    pause = paused(_decision, facts, state, evidence, context)\n    if False:\n",
     ("tests.test_decide.Readability",)),
    ("a pause lets an approval or a merge through", "kernel/brakes.py",
     "    stopped = paused(_decision, facts, state, evidence, context)\n    if stopped:\n",
     "    stopped = paused(_decision, facts, state, evidence, context)\n    if False:\n",
     ("tests.test_decide.Readability",)),
    ("an unreadable pause is read as no pause", "kernel/brakes.py",
     'if context.get("paused") is False:', 'if not context.get("paused"):', ("tests.test_decide.Readability",)),
    ("attempts are unlimited", "kernel/brakes.py",
     '    if len(attempts) >= limits["max_attempts"]:\n', "    if False:\n",
     ("tests.test_decide.AReviewThatReported",)),
    ("a Run GitHub limited is an attempt", "kernel/brakes.py",
     'and (r.get("outcome") == "item" or', 'and (r.get("outcome") in ("item", "github_capacity") or',
     ('tests.test_decide.GitHubsLimit.test_a_run_github_limited_is_no_attempt',)),
    ("a Run GitHub limited spends no Run", "kernel/brakes.py",
     ' and r not in apart]', ' and r not in apart and r.get("outcome") != "github_capacity"]',
     ('tests.test_decide.GitHubsLimit.test_a_run_github_limited_is_no_attempt',)),
    ("capacity faults count as attempts", "kernel/brakes.py",
     '            and (r.get("outcome") == "item" or (r.get("outcome") is None and r["conclusion"] in t.RAN_AND_DIED))]',
     "            ]", ("tests.test_decide.AReviewThatReported",)),
    # Issue 286's ruling: a Run that ran and left no outcome is an attempt; one cancelled, or that never ran, is none.
    ("a Run that ran and left no outcome is no attempt", "kernel/brakes.py",
     ' or (r.get("outcome") is None and r["conclusion"] in t.RAN_AND_DIED))]', ")]",
     ("tests.test_decide.AReviewThatReported.test_a_run_that_ran_and_left_no_outcome_is_an_attempt",)),
    # Issue 595: an approval killed with no outcome counts toward max_attempts, in the Kernel and in the simulator.
    ("an approval killed with no outcome is no attempt", "kernel/brakes.py",
     'r.get("outcome") is None and r["conclusion"] in t.RAN_AND_DIED',
     'r.get("outcome") is None and r["conclusion"] in t.RAN_AND_DIED and intent != t.ISSUE_APPROVAL',
     ("tests.test_decide.Ceilings.test_an_approval_that_ran_and_left_no_outcome_is_an_attempt",
      "tests.test_simulator.Simulation.test_an_approval_killed_with_no_outcome_is_bounded")),
    ("a Run cancelled with no outcome is an attempt", "kernel/brakes.py",
     'r.get("outcome") is None and r["conclusion"] in t.RAN_AND_DIED', 'r.get("outcome") is None',
     ("tests.test_decide.AReviewThatReported.test_a_review_run_that_failed_has_not_reported",
      "tests.test_decide.AReviewThatReported.test_a_run_that_ran_and_left_no_outcome_is_an_attempt")),
    ("a Run with any outcome but the item's is an attempt", "kernel/brakes.py",
     'r.get("outcome") is None and r["conclusion"] in t.RAN_AND_DIED', 'r.get("outcome") != "item" and r["conclusion"] in t.RAN_AND_DIED',
     ("tests.test_decide.AReviewThatReported.test_a_run_that_ran_and_left_no_outcome_is_an_attempt",)),
    ("rounds are unlimited", "kernel/brakes.py",
     '        if len(rounds) >= limits["max_rounds"]:\n', "        if False:\n", ("tests.test_decide.Ceilings",)),
    ("the run ceiling is ignored", "kernel/brakes.py",
     '    if len(_spent(recent)) >= limits["max_runs_per_item"]:\n', "    if False:\n",
     ("tests.test_decide.AReviewThatReported",)),
    ("a landed approval counts toward the Run ceiling", "kernel/brakes.py",
     '[r for r in recent if not (r["intent"] in (t.ISSUE_APPROVAL, t.RESOLVE_THREAD, t.ENQUEUE_MERGE, t.DEQUEUE_MERGE)\n                                      and r["conclusion"] == "success") and r not in apart]',
     '[r for r in recent if r not in apart]', ("tests.test_decide.Ceilings",)),
    # Issue 2685, decision 2646: a landed mark ready is braked as an approval is, but spends a Run.
    ("a landed mark ready spends no Run", "kernel/brakes.py",
     '(t.ISSUE_APPROVAL, t.RESOLVE_THREAD, t.ENQUEUE_MERGE, t.DEQUEUE_MERGE)\n                                      and r["conclusion"] == "success")',
     '(t.ISSUE_APPROVAL, t.RESOLVE_THREAD, t.ENQUEUE_MERGE, t.DEQUEUE_MERGE, t.MARK_READY)\n                                      and r["conclusion"] == "success")',
     ("tests.test_decide.Ceilings.test_a_landed_mark_ready_spends_a_run_where_a_landed_approval_spends_none",)),
    # Issue 757: a Role's Run that ended environment or never started is counted apart from the Run ceiling.
    ("a Run that ended environment counts toward the Run ceiling", "kernel/brakes.py",
     '                                      and r["conclusion"] == "success") and r not in apart]',
     '                                      and r["conclusion"] == "success")]', ("tests.test_decide.Ceilings.test_a_run_that_spent_no_model_is_counted_apart_from_the_run_ceiling",)),
    ("a Run that ended environment is bound by nothing", "kernel/brakes.py",
     '    if len(_outside(recent)) >= limits["max_environment_runs_per_item"]:\n', "    if False:\n",
     ("tests.test_decide.Ceilings.test_a_run_that_spent_no_model_is_counted_apart_from_the_run_ceiling",)),
    ("the bound apart holds one Run late", "kernel/brakes.py",
     '    if len(_outside(recent)) >= limits["max_environment_runs_per_item"]:\n',
     '    if len(_outside(recent)) > limits["max_environment_runs_per_item"]:\n', ("tests.test_decide.Ceilings.test_a_run_that_spent_no_model_is_counted_apart_from_the_run_ceiling",)),
    ("an act's job that ended environment is counted apart", "kernel/brakes.py",
     '    return [r for r in recent if r["intent"] not in (t.ISSUE_APPROVAL, t.RESOLVE_THREAD, t.ENQUEUE_MERGE, t.DEQUEUE_MERGE)\n            and (',
     '    return [r for r in recent if (', ("tests.test_decide.Ceilings.test_a_run_that_spent_no_model_is_counted_apart_from_the_run_ceiling",)),
    ("a Run that failed before its Engine step is not counted apart", "kernel/brakes.py",
     '            and ((r.get("outcome") == "environment" and r.get("engine_started") is False)\n                 or (',
     '            and ((', ("tests.test_decide.Ceilings.test_a_run_that_spent_no_model_is_counted_apart_from_the_run_ceiling",)),
    ("a Run that never started counts toward the Run ceiling", "kernel/brakes.py",
     ' or (r.get("never_ran") is not None and r.get("outcome") is None))]', ')]', ("tests.test_decide.Ceilings.test_a_run_that_spent_no_model_is_counted_apart_from_the_run_ceiling",)),
    ("a word beside an outcome is counted apart", "kernel/brakes.py",
     '(r.get("never_ran") is not None and r.get("outcome") is None)', 'r.get("never_ran") is not None',
     ("tests.test_decide.Ceilings.test_a_run_that_spent_no_model_is_counted_apart_from_the_run_ceiling",)),
    ("a Run that reached the Engine is counted apart", "kernel/brakes.py",
     ' and r.get("engine_started") is False)\n', ')\n', ("tests.test_decide.Ceilings.test_a_run_that_spent_no_model_is_counted_apart_from_the_run_ceiling",)),
    ("a Run that does not say whether it reached the Engine is counted apart", "kernel/brakes.py",
     'r.get("engine_started") is False)', 'r.get("engine_started") is not True)', ("tests.test_decide.Ceilings.test_a_run_that_spent_no_model_is_counted_apart_from_the_run_ceiling",)),
    ("a resolution's job that spent no model is counted apart", "kernel/brakes.py",
     'r["intent"] not in (t.ISSUE_APPROVAL, t.RESOLVE_THREAD, t.ENQUEUE_MERGE, t.DEQUEUE_MERGE)\n            and ((',
     'r["intent"] not in (t.ISSUE_APPROVAL, t.ENQUEUE_MERGE, t.DEQUEUE_MERGE)\n            and ((', ("tests.test_decide.Ceilings.test_a_run_that_spent_no_model_is_counted_apart_from_the_run_ceiling",)),
    ("an enqueue's job that spent no model is counted apart", "kernel/brakes.py",
     'r["intent"] not in (t.ISSUE_APPROVAL, t.RESOLVE_THREAD, t.ENQUEUE_MERGE, t.DEQUEUE_MERGE)\n            and ((',
     'r["intent"] not in (t.ISSUE_APPROVAL, t.RESOLVE_THREAD, t.DEQUEUE_MERGE)\n            and ((', ("tests.test_decide.Ceilings.test_a_run_that_spent_no_model_is_counted_apart_from_the_run_ceiling",)),
    ("a dequeue's job that spent no model is counted apart", "kernel/brakes.py",
     'r["intent"] not in (t.ISSUE_APPROVAL, t.RESOLVE_THREAD, t.ENQUEUE_MERGE, t.DEQUEUE_MERGE)\n            and ((',
     'r["intent"] not in (t.ISSUE_APPROVAL, t.RESOLVE_THREAD, t.ENQUEUE_MERGE)\n            and ((', ("tests.test_decide.Ceilings.test_a_run_that_spent_no_model_is_counted_apart_from_the_run_ceiling",)),
    ("a Run of any outcome that failed before its Engine step is counted apart", "kernel/brakes.py",
     '(r.get("outcome") == "environment" and r.get("engine_started") is False)', '(r.get("engine_started") is False)', ("tests.test_decide.Ceilings.test_a_run_that_spent_no_model_is_counted_apart_from_the_run_ceiling",)),
    ("a Run with no outcome is counted apart as one that never started", "kernel/brakes.py",
     '(r.get("never_ran") is not None and r.get("outcome") is None)', '(r.get("outcome") is None)', ("tests.test_decide.Ceilings.test_a_run_that_spent_no_model_is_counted_apart_from_the_run_ceiling",)),
    ("an approval's job that spent no model is counted apart", "kernel/brakes.py",
     'r["intent"] not in (t.ISSUE_APPROVAL, t.RESOLVE_THREAD, t.ENQUEUE_MERGE, t.DEQUEUE_MERGE)\n            and ((',
     'r["intent"] not in (t.RESOLVE_THREAD, t.ENQUEUE_MERGE, t.DEQUEUE_MERGE)\n            and ((', ("tests.test_decide.Ceilings.test_a_run_that_spent_no_model_is_counted_apart_from_the_run_ceiling",)),
    ("the bound apart is named before the Run ceiling", "kernel/brakes.py",
     '    # The Run ceiling is the cost ceiling (FR-39). A landed approval spent no model, and is counted as an act.\n',
     '    # The Run ceiling is the cost ceiling (FR-39). A landed approval spent no model, and is counted as an act.\n'
     '    if len(_outside(recent)) >= limits["max_environment_runs_per_item"]:\n'
     '        return _decision(facts, t.HELD, "environment_ceiling", [], t.HOLD)\n', ("tests.test_decide.Ceilings.test_a_run_that_spent_no_model_is_counted_apart_from_the_run_ceiling",)),
    # Issue 962: a conflict the base's next move clears at once, and the platform's ending of a ceiling Hold.
    ("an approval that did not land is free of the Run ceiling", "kernel/brakes.py",
     'not (r["intent"] in (t.ISSUE_APPROVAL, t.RESOLVE_THREAD, t.ENQUEUE_MERGE, t.DEQUEUE_MERGE)\n                                      and r["conclusion"] == "success")', 'r["intent"] not in (t.ISSUE_APPROVAL, t.RESOLVE_THREAD, t.ENQUEUE_MERGE, t.DEQUEUE_MERGE)',
     ("tests.test_decide.Ceilings",)),
    ("an approval that keeps failing for the environment is issued for ever", "kernel/brakes.py",
     '    if len(_spent(since)) >= limits["max_runs_per_item"]:\n', "    if False:\n", ("tests.test_decide.Ceilings",)),
    ("an approval that does not land is issued for ever", "kernel/brakes.py",
     '    failed = _attempts(since, intent)\n    if len(failed) >= limits["max_attempts"]:\n', '    failed = _attempts(since, intent)\n    if False:\n', ("tests.test_decide.Ceilings",)),
    ("a failed model Run counts as an approval attempt", "kernel/brakes.py",
     "_attempts(since, intent)",
     '[r for r in since if r["status"] == "completed" and r["conclusion"] != "success" and r.get("outcome") == "item"]',
     ("tests.test_decide.Ceilings",)),
    ("an approval's failed attempts stop an enqueue", "kernel/brakes.py",
     '    if action in run_acts:\n        held = approval_ceilings(_decision, facts, since, limits, run_acts[action])', '    if action in run_acts or action == "enqueue":\n        held = approval_ceilings(_decision, facts, since, limits, run_acts.get(action, t.ISSUE_APPROVAL))', ("tests.test_decide.Ceilings",)),
    ("acts are unlimited", "kernel/brakes.py",
     '    if readable and acts + _landed(acted) >= limits["max_acts_per_item"]:\n', "    if False:\n", ("tests.test_decide.Classes",)),
    ("the act ceiling is reached one act late", "kernel/brakes.py",
     'acts + _landed(acted) >= limits["max_acts_per_item"]', 'acts + _landed(acted) > limits["max_acts_per_item"]', ("tests.test_decide.Classes",)),
    ("an enqueue is not held to the act ceiling", "kernel/brakes.py",
     '    if readable and acts + _landed(acted) >= limits["max_acts_per_item"]:\n',
     '    if readable and acts + _landed(acted) >= limits["max_acts_per_item"] and action == "issue_approval":\n',
     ("tests.test_decide.Ceilings",)),
    ("an unreadable count of acts is read as none", "kernel/brakes.py",
     '    acts = facts.get("acts_since_writer")\n', '    acts = facts.get("acts_since_writer") or 0\n',
     ("tests.test_decide.Ceilings",)),
    ("a count of acts that is not a whole number is trusted", "kernel/brakes.py",
     "readable = type(acts) is int and acts >= 0", "readable = isinstance(acts, int) and acts >= 0",
     ("tests.test_decide.Ceilings",)),
    ("a negative count of acts is trusted", "kernel/brakes.py",
     "readable = type(acts) is int and acts >= 0", "readable = type(acts) is int", ("tests.test_decide.Ceilings",)),
    # The order of the brakes: a spent count and the act ceiling hold before the Pause is read, and an unreadable
    # count of acts defers after it.
    ("a spent count waits behind the Pause", "kernel/brakes.py",
     '    held = run_ceilings(_decision, facts, evidence, intent, recent, limits)\n'
     '    if held:\n'
     '        return held\n'
     '    pause = paused(_decision, facts, state, evidence, context)\n'
     '    if pause:\n'
     '        return pause\n',
     '    pause = paused(_decision, facts, state, evidence, context)\n'
     '    if pause:\n'
     '        return pause\n'
     '    held = run_ceilings(_decision, facts, evidence, intent, recent, limits)\n'
     '    if held:\n'
     '        return held\n', ("tests.test_decide.Ceilings",)),
    ("an approval's spent count waits behind the Pause", "kernel/brakes.py",
     '    if action in run_acts:\n'
     '        held = approval_ceilings(_decision, facts, since, limits, run_acts[action])\n'
     '        if held:\n'
     '            return held\n'
     '    if action == "enqueue":\n'
     '        held = enqueue_ceilings(_decision, facts, since, limits)\n'
     '        if held:\n'
     '            return held\n'
     '    acts = facts.get("acts_since_writer")\n'
     '    readable = type(acts) is int and acts >= 0\n'
     '    if readable and acts + _landed(acted) >= limits["max_acts_per_item"]:\n'
     '        return _decision(facts, t.HELD, "act_ceiling", [], t.HOLD)\n'
     '    stopped = paused(_decision, facts, state, evidence, context)\n'
     '    if stopped:\n'
     '        return stopped\n',
     '    if action == "enqueue":\n'
     '        held = enqueue_ceilings(_decision, facts, since, limits)\n'
     '        if held:\n'
     '            return held\n'
     '    acts = facts.get("acts_since_writer")\n'
     '    readable = type(acts) is int and acts >= 0\n'
     '    if readable and acts + _landed(acted) >= limits["max_acts_per_item"]:\n'
     '        return _decision(facts, t.HELD, "act_ceiling", [], t.HOLD)\n'
     '    stopped = paused(_decision, facts, state, evidence, context)\n'
     '    if stopped:\n'
     '        return stopped\n'
     '    if action in run_acts:\n'
     '        held = approval_ceilings(_decision, facts, since, limits, run_acts[action])\n'
     '        if held:\n'
     '            return held\n',
     ("tests.test_decide.Ceilings",)),
    ("the act ceiling waits behind the Pause", "kernel/brakes.py",
     '    if readable and acts + _landed(acted) >= limits["max_acts_per_item"]:\n'
     '        return _decision(facts, t.HELD, "act_ceiling", [], t.HOLD)\n'
     '    stopped = paused(_decision, facts, state, evidence, context)\n'
     '    if stopped:\n'
     '        return stopped\n',
     '    stopped = paused(_decision, facts, state, evidence, context)\n'
     '    if stopped:\n'
     '        return stopped\n'
     '    if readable and acts + _landed(acted) >= limits["max_acts_per_item"]:\n'
     '        return _decision(facts, t.HELD, "act_ceiling", [], t.HOLD)\n',
     ("tests.test_decide.Ceilings",)),
    ("an unreadable count of acts defers before the Pause", "kernel/brakes.py",
     '    stopped = paused(_decision, facts, state, evidence, context)\n'
     '    if stopped:\n'
     '        return stopped\n'
     '    if not readable:\n'
     '        return _decision(facts, state, "acts_unreadable", evidence, t.DEFER)\n',
     '    if not readable:\n'
     '        return _decision(facts, state, "acts_unreadable", evidence, t.DEFER)\n'
     '    stopped = paused(_decision, facts, state, evidence, context)\n'
     '    if stopped:\n'
     '        return stopped\n',
     ("tests.test_decide.Ceilings",)),
    # Issue 838: a Run that ended on a code only a person can mend, its fault `person`, holds the item for a person.
    ("a Run that ended person is an attempt", 'kernel/brakes.py',
     '(r.get("outcome") == "item" or (r.get("outcome") is None', '(r.get("outcome") in ("item", "person") or (r.get("outcome") is None',
     PERSON_RUN),
    # Issue 381: the queue App's grant, and each resolution it lands counted as an act.
    ('a resolution that keeps failing is decided again', 'kernel/brakes.py',
     '    run_acts = {"issue_approval": t.ISSUE_APPROVAL, "resolve_thread": t.RESOLVE_THREAD}',
     '    run_acts = {"issue_approval": t.ISSUE_APPROVAL}', ('tests.test_decide.Ceilings.test_each_landed_resolution_counts_toward_the_act_ceiling',)),
    ("a resolution's attempts are an approval's", 'kernel/brakes.py',
     '    run_acts = {"issue_approval": t.ISSUE_APPROVAL, "resolve_thread": t.RESOLVE_THREAD}',
     '    run_acts = {"issue_approval": t.ISSUE_APPROVAL, "resolve_thread": t.ISSUE_APPROVAL}', ('tests.test_decide.Ceilings.test_each_landed_resolution_counts_toward_the_act_ceiling',)),
    ('a landed resolution is no act', 'kernel/brakes.py',
     'if readable and acts + _landed(acted) >= limits["max_acts_per_item"]:',
     'if readable and acts >= limits["max_acts_per_item"]:', ('tests.test_decide.Ceilings.test_each_landed_resolution_counts_toward_the_act_ceiling',)),
    ('any Run that landed is a resolution', 'kernel/brakes.py',
     'return sum(1 for r in since if r["intent"] == t.RESOLVE_THREAD and r["status"] == "completed"',
     'return sum(1 for r in since if r["status"] == "completed"', ('tests.test_decide.Ceilings.test_each_landed_resolution_counts_toward_the_act_ceiling',)),
    ('a resolution that did not land counts as an act', 'kernel/brakes.py',
     '\n               and r["conclusion"] == "success")',
     '\n               )', ('tests.test_decide.Ceilings.test_each_landed_resolution_counts_toward_the_act_ceiling',)),
    ('a landed resolution spends a Run', 'kernel/brakes.py',
     't.ISSUE_APPROVAL, t.RESOLVE_THREAD, t.ENQUEUE_MERGE, t.DEQUEUE_MERGE)\n                                      and r["conclusion"] == "success")',
     't.ISSUE_APPROVAL, t.ENQUEUE_MERGE, t.DEQUEUE_MERGE)\n                                      and r["conclusion"] == "success")', ('tests.test_decide.Ceilings.test_each_landed_resolution_counts_toward_the_act_ceiling',)),
    # Issue 381, the queue step's first part: each queue act a dispatched Run of the queue workflow once it is named.
    ("an enqueue's attempts are reached one late", 'kernel/brakes.py',
     '    failed = _attempts(since, t.ENQUEUE_MERGE)\n    if len(failed) >= limits["max_attempts"]:',
     '    failed = _attempts(since, t.ENQUEUE_MERGE)\n    if len(failed) > limits["max_attempts"]:', ('tests.test_decide.Ceilings.test_a_queue_job_spends_no_run_when_it_lands_and_is_held_by_its_own_when_it_does_not',)),
    ("an enqueue's Run ceiling is reached one late", 'kernel/brakes.py',
     'and r["conclusion"] != "success"]\n    if len(unlanded) >= limits["max_runs_per_item"]:\n        return _decision(facts, t.HELD, "run_ceiling", [], t.HOLD)\n    return None\n\n\ndef dequeue_ceiling',
     'and r["conclusion"] != "success"]\n    if len(unlanded) > limits["max_runs_per_item"]:\n        return _decision(facts, t.HELD, "run_ceiling", [], t.HOLD)\n    return None\n\n\ndef dequeue_ceiling', ('tests.test_decide.Ceilings.test_a_queue_job_spends_no_run_when_it_lands_and_is_held_by_its_own_when_it_does_not',)),
    ("a dequeue's Run ceiling is reached one late", 'kernel/brakes.py',
     '    unlanded = [r for r in since if r["intent"] == t.DEQUEUE_MERGE and r["status"] == "completed" and r["conclusion"] != "success"]\n    if len(unlanded) >= limits["max_runs_per_item"]:',
     '    unlanded = [r for r in since if r["intent"] == t.DEQUEUE_MERGE and r["status"] == "completed" and r["conclusion"] != "success"]\n    if len(unlanded) > limits["max_runs_per_item"]:', ('tests.test_decide.Ceilings.test_a_queue_job_spends_no_run_when_it_lands_and_is_held_by_its_own_when_it_does_not',)),
    ('other Runs spent hold a dequeue', 'kernel/brakes.py',
     'unlanded = [r for r in since if r["intent"] == t.DEQUEUE_MERGE and r["status"] == "completed"',
     'unlanded = [r for r in since if r["status"] == "completed"', ('tests.test_decide.Ceilings.test_a_queue_job_spends_no_run_when_it_lands_and_is_held_by_its_own_when_it_does_not',)),
    ('a landed enqueue spends a Run', 'kernel/brakes.py',
     't.ISSUE_APPROVAL, t.RESOLVE_THREAD, t.ENQUEUE_MERGE, t.DEQUEUE_MERGE)\n                                      and r["conclusion"] == "success")',
     't.ISSUE_APPROVAL, t.RESOLVE_THREAD, t.DEQUEUE_MERGE)\n                                      and r["conclusion"] == "success")', ('tests.test_decide.Ceilings.test_a_queue_job_spends_no_run_when_it_lands_and_is_held_by_its_own_when_it_does_not',)),
    ('a landed dequeue spends a Run', 'kernel/brakes.py',
     't.ISSUE_APPROVAL, t.RESOLVE_THREAD, t.ENQUEUE_MERGE, t.DEQUEUE_MERGE)\n                                      and r["conclusion"] == "success")',
     't.ISSUE_APPROVAL, t.RESOLVE_THREAD, t.ENQUEUE_MERGE)\n                                      and r["conclusion"] == "success")', ('tests.test_decide.Ceilings.test_a_queue_job_spends_no_run_when_it_lands_and_is_held_by_its_own_when_it_does_not',)),
    ('an enqueue that keeps failing is decided again', 'kernel/brakes.py',
     '    if action == "enqueue":\n        held = enqueue_ceilings(',
     '    if False:\n        held = enqueue_ceilings(', ('tests.test_decide.Ceilings.test_a_queue_job_spends_no_run_when_it_lands_and_is_held_by_its_own_when_it_does_not',)),
    ("an enqueue's attempts are unbounded", 'kernel/brakes.py',
     '    failed = _attempts(since, t.ENQUEUE_MERGE)\n    if len(failed) >= limits["max_attempts"]:',
     '    failed = _attempts(since, t.ENQUEUE_MERGE)\n    if False:', ('tests.test_decide.Ceilings.test_a_queue_job_spends_no_run_when_it_lands_and_is_held_by_its_own_when_it_does_not',)),
    ('an enqueue failing for the environment is unbounded', 'kernel/brakes.py',
     'and r["conclusion"] != "success"]\n    if len(unlanded) >= limits["max_runs_per_item"]:\n        return _decision(facts, t.HELD, "run_ceiling", [], t.HOLD)\n    return None\n\n\ndef dequeue_ceiling',
     'and r["conclusion"] != "success"]\n    if False:\n        return _decision(facts, t.HELD, "run_ceiling", [], t.HOLD)\n    return None\n\n\ndef dequeue_ceiling', ('tests.test_decide.Ceilings.test_a_queue_job_spends_no_run_when_it_lands_and_is_held_by_its_own_when_it_does_not',)),
    ('other Runs spent hold an enqueue', 'kernel/brakes.py',
     'unlanded = [r for r in since if r["intent"] == t.ENQUEUE_MERGE and r["status"] == "completed"',
     'unlanded = [r for r in since if r["status"] == "completed"', ('tests.test_decide.Ceilings.test_a_queue_job_spends_no_run_when_it_lands_and_is_held_by_its_own_when_it_does_not',)),
    ("implementing rounds read max_attempts", "kernel/brakes.py",
     'bound = limits.get("max_implementing_rounds")', 'bound = limits.get("max_attempts")', ROUNDS_OWN),
    ("another loop reads the rounds' key", "kernel/brakes.py",  # where it is a whole number, so no missing key kills it
     '    if len(attempts) >= limits["max_attempts"]:\n',
     '    if len(attempts) >= (limits.get("max_implementing_rounds") if type(limits.get("max_implementing_rounds")) is int '
     'else limits["max_attempts"]):\n',
     ROUNDS_OWN),
    ("a missing implementing rounds limit falls back to max_attempts", "kernel/brakes.py",
     'limits.get("max_implementing_rounds")', 'limits.get("max_implementing_rounds", limits.get("max_attempts"))', ROUNDS_OWN),
    ("an implementing rounds limit that is there is read whatever it is", "kernel/brakes.py",
     '    if not (type(bound) is int and bound >= 1):\n', '    if bound is None:\n', ROUNDS_OWN),
    ("an implementing rounds limit of a bool is read", "kernel/brakes.py",
     'if not (type(bound) is int and', 'if not (isinstance(bound, int) and', ROUNDS_OWN),
    ("an implementing rounds limit of nothing is read", "kernel/brakes.py",
     'type(bound) is int and bound >= 1)', 'type(bound) is int and bound >= 0)', ROUNDS_OWN),
    ("an implementing Run that failed by the item is no round", "kernel/brakes.py",
     'r["intent"] == t.IMPLEMENT and r["status"] == "completed"]',
     'r["intent"] == t.IMPLEMENT and r["status"] == "completed" and r["conclusion"] == "success"]', ROUNDS_OWN),
    ("another loop is held at the lower of the two keys", "kernel/brakes.py",
     '    if len(attempts) >= limits["max_attempts"]:\n',
     '    if len(attempts) >= min(limits["max_attempts"], limits.get("max_implementing_rounds") or 99):\n', ROUNDS_OWN),
    ("the implementing rounds' old comparison is put back", "kernel/brakes.py",
     'if len(rounds) >= bound:', 'if len(rounds) >= limits["max_attempts"]:', ROUNDS_OWN),
    ("a Run that spent no model is no implementing round", "kernel/brakes.py",
     'r["intent"] == t.IMPLEMENT and r["status"] == "completed"]',
     'r["intent"] == t.IMPLEMENT and r["status"] == "completed" and r.get("outcome") != "environment"]', ROUNDS_OWN),
    ("another loop is held where the rounds' key cannot be read", "kernel/brakes.py",
     '    attempts = _attempts(recent, intent)\n',
     '    if type(limits.get("max_implementing_rounds")) is not int:\n        return _decision(facts, t.HELD, "limits_unreadable", [], t.HOLD)\n    attempts = _attempts(recent, intent)\n',
     ROUNDS_OWN),
    ("the approval loop reads the rounds' key", "kernel/brakes.py",
     '    failed = _attempts(since, intent)\n    if len(failed) >= limits["max_attempts"]:',
     '    failed = _attempts(since, intent)\n    if len(failed) >= limits["max_implementing_rounds"]:', ROUNDS_APART),
    ("the enqueue loop reads the rounds' key", "kernel/brakes.py",
     '    failed = _attempts(since, t.ENQUEUE_MERGE)\n    if len(failed) >= limits["max_attempts"]:',
     '    failed = _attempts(since, t.ENQUEUE_MERGE)\n    if len(failed) >= limits["max_implementing_rounds"]:', ROUNDS_APART),
    ("the adjudication loop reads the rounds' key", "kernel/brakes.py",
     'if len(rounds) >= limits["max_rounds"]:', 'if len(rounds) >= limits["max_implementing_rounds"]:',
     ("tests.test_decide.Ceilings.test_the_rulings_are_held_at_max_rounds_never_at_the_rounds_key",)),
    ("an implementing rounds limit of one is unreadable", "kernel/brakes.py",
     'type(bound) is int and bound >= 1)', 'type(bound) is int and bound > 1)', ROUNDS_OWN),
    ("an implementing rounds limit of a fraction is read", "kernel/brakes.py",
     'if not (type(bound) is int and', 'if not (type(bound) in (int, float) and', ROUNDS_OWN),
    ("the approval loop is held at the lower of the two keys", "kernel/brakes.py",
     '    failed = _attempts(since, intent)\n    if len(failed) >= limits["max_attempts"]:',
     '    failed = _attempts(since, intent)\n    if len(failed) >= min(limits["max_attempts"], limits.get("max_implementing_rounds") or 99):',
     ROUNDS_APART),
    ("the enqueue loop is held at the lower of the two keys", "kernel/brakes.py",
     '    failed = _attempts(since, t.ENQUEUE_MERGE)\n    if len(failed) >= limits["max_attempts"]:',
     '    failed = _attempts(since, t.ENQUEUE_MERGE)\n    if len(failed) >= min(limits["max_attempts"], limits.get("max_implementing_rounds") or 99):',
     ROUNDS_APART),
    ("the approval loop is held where the rounds' key cannot be read", "kernel/brakes.py",
     '    failed = _attempts(since, intent)\n',
     '    if type(limits.get("max_implementing_rounds")) is not int:\n        return _decision(facts, t.HELD, "limits_unreadable", [], t.HOLD)\n    failed = _attempts(since, intent)\n',
     ROUNDS_APART),
    ("the enqueue loop is held where the rounds' key cannot be read", "kernel/brakes.py",
     '    failed = _attempts(since, t.ENQUEUE_MERGE)\n',
     '    if type(limits.get("max_implementing_rounds")) is not int:\n        return _decision(facts, t.HELD, "limits_unreadable", [], t.HOLD)\n    failed = _attempts(since, t.ENQUEUE_MERGE)\n',
     ROUNDS_APART),
    # Issue 1140: the attempts brake holds with the rounds' key missing, the limit waits on the eligibility guards, and
    # every failed attempt counts.
    ("the approval loop skips its attempts where the rounds' key is missing", "kernel/brakes.py",
     '    failed = _attempts(since, intent)\n    if len(failed) >= limits["max_attempts"]:',
     '    failed = _attempts(since, intent)\n    if "max_implementing_rounds" in limits and len(failed) >= limits["max_attempts"]:',
     ROUNDS_APART),
    ("the enqueue loop skips its attempts where the rounds' key is missing", "kernel/brakes.py",
     '    failed = _attempts(since, t.ENQUEUE_MERGE)\n    if len(failed) >= limits["max_attempts"]:',
     '    failed = _attempts(since, t.ENQUEUE_MERGE)\n    if "max_implementing_rounds" in limits and len(failed) >= limits["max_attempts"]:',
     ROUNDS_APART),
    ("only the latest failed attempt counts", "kernel/brakes.py",
     '    attempts = _attempts(recent, intent)\n', '    attempts = _attempts(recent, intent)[-1:]\n', ROUNDS_OWN),
    ("another loop skips its attempts where the rounds' key is missing", "kernel/brakes.py",
     '    attempts = _attempts(recent, intent)\n',
     '    attempts = _attempts(recent, intent) if "max_implementing_rounds" in limits else []\n', ROUNDS_OWN),
    # Issue 2724: the laps of a Lens's rejecting reviews are bounded by max_rounds.
    ("the laps of a Lens's rejecting reviews are unbounded", "kernel/brakes.py",
     'if len(laps) >= limits["max_rounds"]:', 'if False:', LAPS),
    ("max_rounds laps admit one more fix", "kernel/brakes.py",
     'if len(laps) >= limits["max_rounds"]:', 'if len(laps) > limits["max_rounds"]:', LAPS),
    ("a fix that failed starts the laps", "kernel/brakes.py",
     '    fixed = [r["started_at"] for r in done\n', '    fixed = [r["started_at"] for r in recent\n', LAPS),
    ("once a fix succeeded, the laps start at the earliest one tried", "kernel/brakes.py",
     '            and fixed and r["started_at"] > min(fixed)]',
     '            and fixed and r["started_at"] > min(x["started_at"] for x in recent if x["intent"] == "fix-findings")]', LAPS),
    ("the laps hold only at the ceiling, not past it", "kernel/brakes.py",
     'if len(laps) >= limits["max_rounds"]:', 'if len(laps) == limits["max_rounds"]:', LAPS),
    ("the laps are held at the implementing rounds' key", "kernel/brakes.py",
     'if len(laps) >= limits["max_rounds"]:', 'if len(laps) >= limits["max_implementing_rounds"]:', LAPS),
    ("a review before any fix is a lap", "kernel/brakes.py",
     '            and fixed and r["started_at"] > min(fixed)]', '            ]', LAPS),
    ("another Lens's review is a lap", "kernel/brakes.py",
     'r["intent"] == "review-change" and r["role"] == owner\n', 'r["intent"] == "review-change"\n', LAPS),
    ("a review that failed is a lap", "kernel/brakes.py",
     'done = [r for r in recent if r["status"] == "completed" and r["conclusion"] == "success"]',
     'done = [r for r in recent if r["status"] == "completed"]', LAPS),
    ("a fix before its Finding was opened is a fix of it", "kernel/brakes.py",
     'if r["intent"] == "fix-findings" and opened and r["started_at"] > min(opened)]',
     'if r["intent"] == "fix-findings"]', LAPS),
    ("a fix for any reason meets the laps", "kernel/brakes.py",
     '    if reason != "findings_open":\n        return None\n    opened', '    opened', LAPS),
    ("the laps are counted from the last thread opened", "kernel/brakes.py",
     'r["started_at"] > min(opened)]', 'r["started_at"] > max(opened)]', LAPS),
    ("an adjudication is a lap", "kernel/brakes.py",
     'laps = [r for r in done if r["intent"] == "review-change" and r["role"] == owner',
     'laps = [r for r in done if r["role"] == owner', LAPS),
    ("the laps start at the oldest thread still open", "kernel/brakes.py",
     'for th in facts["threads"] if th["opened_by"]["kind"] == "lens"]',
     'for th in facts["threads"] if th["id"] in evidence]', LAPS),
]
