"""The mutants of `kernel/issue.py`: tools/mutants.py runs them."""

from tools.mutants_of.common import ISSUE_PERSON_RUN, ROUNDS_OWN

# Decision 0232's tests: how an issue stands.
STANDS_READ = ('tests.test_issue.Stands.test_an_issue_stands_open_held_or_closed_from_its_state_and_its_own_labels',)
# Issue 838's tests: a Run that ended on a person's code holds the item, a pull request or an issue.
ISSUE_PERSON_IN_FLIGHT = ('tests.test_issue.Investigation.test_an_issues_run_that_ended_person_holds_the_issue_while_another_run_is_in_flight',)
HOLD_BEFORE_LABEL = ('tests.test_issue.WhatARunWrites.test_an_issues_hold_is_read_before_an_uncounted_label_is_removed',)
CEILING_LABEL = ('tests.test_issue.RemoveLabel.test_an_uncounted_label_waits_at_the_act_ceiling',)
STANDS_UNREAD = ('tests.test_issue.Stands.test_what_cannot_be_read_gives_none',)
F849_KERNEL = ("tests.test_issue.Unreadable.test_a_timeline_past_the_ports_bound_defers_on_its_own_code_and_calls_a_person",)
LASTING_ISSUE = ("tests.test_issue.Unreadable.test_a_deferral_on_facts_read_short_calls_a_person_once_it_lasts",)

# An issue's State (kernel/issue.py, decision 0028). Each is run against tests.test_issue first.
ISSUE_PY = "kernel/issue.py"
ISSUE_TESTS = ("tests.test_issue",)
HEAD_HOLD = ("tests.test_issue.Opening.test_a_work_branch_head_no_opening_run_pushed_holds_the_issue_for_a_person",)
WORK_TOLD = ("tests.test_issue.Opening.test_the_work_branch_is_read_as_a_commit_as_no_branch_or_not_told_and_only_no_branch_carries_a_base",)  # issue 1059
MERGE_UNDER_STOP_TESTS = ("tests.test_issue.Done.test_a_merge_read_while_a_person_closed_or_held_the_issue_is_never_done",)
PLATFORM_CLOSE_TESTS = ("tests.test_issue.Done.test_a_platform_close_keeps_the_state_a_person_set",)
CLOSE_TIME_TESTS = ("tests.test_issue.Done.test_a_close_or_a_reopening_without_its_time_cannot_be_read",)
# What an issue's Run in flight counts, and the ceilings asked of the Run its State wants.
ISSUE_DONE = '            done = [r for r in since_writer(mine, facts) if r["status"] == "completed"]\n'
ISSUE_CEILINGS = "            held = brakes.run_ceilings(_decision, facts, evidence, wanted[1], done, limits)\n"
F849_BROKEN = ("tests.test_issue.Unreadable.test_a_chain_of_spans_the_records_broke_defers_on_its_own_code_and_calls_a_person",)
# I-29 at the implementing admission: the contract a person approved, unchanged at the draft's head.
I29 = ("tests.test_issue.Outcomes.test_no_implementing_run_is_admitted_on_a_contract_no_person_approved",)
# Decision 2646: the Factory's draft is marked ready by an act, once its checks pass at a told head.
MARK = ("tests.test_issue.Outcomes.test_the_factorys_draft_is_marked_ready_once_its_checks_pass_at_a_told_head",)
TAKEN_BACK = ("tests.test_issue.Outcomes.test_no_implementing_round_is_admitted_on_a_draft_a_person_took_back",)
UNNAMED_MARK = ("tests.test_issue.UnidentifiedRuns.test_an_unidentified_run_defers_the_mark_ready_once_the_brakes_let_it_through",)
STILL_MARKED = ("tests.test_issue.StillMarked.test_only_the_same_mark_ready_at_the_same_head_is_still_wanted",)
TARGETS = ('kernel/issue.py',)
MUTANTS = [
    # The module's own sets: the lists an issue is read in full by, the reasons and States that call a person or
    # nobody, the kinds of App an issue may declare and the classes of pull request that move it.
    # Row 1: done. Issue 227, the Maintainer's ruling: a merge read while a person closed or held the issue is never
    # done, and the reason names the contradiction.
    ("an issue's merged_while_held calls nobody", ISSUE_PY, '    "merged_while_held",\n', "", MERGE_UNDER_STOP_TESTS),
    ("an issue's merged_while_declined calls nobody", ISSUE_PY, '    "merged_while_declined",\n', "",
     MERGE_UNDER_STOP_TESTS),
    # Issue 522: a platform close keeps the State a person set, not served or held, where the facts place it at the
    # merge; what carries no time leaves no terminal State.
    ("an issue's merged_while_hands_off calls nobody", ISSUE_PY, '    "merged_while_hands_off",\n', "",
     PLATFORM_CLOSE_TESTS),
    # The next opening's branch, told as a commit, as no branch, or not told (decision 0242, issue 1059).
    ("a branch not told defers every decision on the issue", ISSUE_PY,
     'ISSUE_READ_IN_FULL = ("linked", "runs", "timeline")', 'ISSUE_READ_IN_FULL = ("branch", "linked", "runs", "timeline")',
     ("tests.test_issue.Opening.test_the_work_branch_is_read_as_a_commit_as_no_branch_or_not_told_and_only_no_branch_carries_a_base",)),
    # A head no opening Run of the issue recorded pushing holds the issue for a person (the head match, 2026-11-25).
    ("a head the Factory never pushed calls no one", ISSUE_PY,
     '    "limits_unreadable",\n    "branch_not_pushed",\n', '    "limits_unreadable",\n', HEAD_HOLD),
    # Who each reason and State calls: one mutant to an entry.
    ("an issue's human_hold calls nobody", ISSUE_PY, '    "human_hold",\n', "", ISSUE_TESTS),
    ("an issue's linked_twice calls nobody", ISSUE_PY, '    "linked_twice",\n', "", ISSUE_TESTS),
    # I-29: a contract no person approved, or one changed since, holds the issue for a person.
    ("an issue's contract_not_approved calls nobody", ISSUE_PY, '    "contract_not_approved",\n', "", I29),
    ("an issue's contract_changed calls nobody", ISSUE_PY, '    "contract_changed",\n', "", I29),
    ("an issue's acceptance_lapsed calls nobody", ISSUE_PY, '    "acceptance_lapsed",\n', "", ISSUE_TESTS),
    ("an issue's attempts_exhausted calls nobody", ISSUE_PY, '    "attempts_exhausted",\n', "", ISSUE_TESTS),
    ("an issue's run_ceiling calls nobody", ISSUE_PY, '    "run_ceiling",\n', "", ISSUE_TESTS),
    ("an issue's environment_ceiling calls nobody", ISSUE_PY, '    "environment_ceiling",\n', "",
     ("tests.test_issue.Attention.test_each_reason_and_state_calls_whom_it_should",)),
    ("an issue's act_ceiling calls nobody", ISSUE_PY, '    "act_ceiling",\n', "", ISSUE_TESTS),
    ("an issue's triage_stands calls nobody", ISSUE_PY, '    "triage_stands",\n', "", ISSUE_TESTS),
    ("an issue's judged calls nobody", ISSUE_PY, '    "judged",\n', "", ISSUE_TESTS),
    ("an issue's ready_removed calls nobody", ISSUE_PY, '    "ready_removed",\n', "", ISSUE_TESTS),
    ("an issue's no_statement calls nobody", ISSUE_PY, '    "no_statement",\n', "", ISSUE_TESTS),
    ("an issue's intent_undeclared calls nobody", ISSUE_PY, '    "intent_undeclared",\n', "", ISSUE_TESTS),
    ("an issue's label_unreadable calls nobody", ISSUE_PY, '    "label_unreadable",\n', "", ISSUE_TESTS),
    ("an issue's issues_unreadable calls nobody", ISSUE_PY, '    "issues_unreadable",\n', "", ISSUE_TESTS),
    ("an issue's intents_unreadable calls nobody", ISSUE_PY, '    "intents_unreadable",\n', "", ISSUE_TESTS),
    ("an issue's intents_share_a_role calls nobody", ISSUE_PY, '    "intents_share_a_role",\n', "", ISSUE_TESTS),
    ("an issue's intents_share_an_app calls nobody", ISSUE_PY, '    "intents_share_an_app",\n', "", ISSUE_TESTS),
    ("an issue in DONE calls attention", ISSUE_PY, "    DONE,\n", "", ISSUE_TESTS),
    ("an issue in DECLINED calls attention", ISSUE_PY, "    DECLINED,\n", "", ISSUE_TESTS),
    ("an issue in t.NOT_SERVED calls attention", ISSUE_PY, "    t.NOT_SERVED,\n", "", ISSUE_TESTS),
    ("an issue in IN_REVIEW calls attention", ISSUE_PY, "    IN_REVIEW,\n", "", ISSUE_TESTS),
    ("an issue's not_accepted calls attention", ISSUE_PY, '    "not_accepted",\n', "", ISSUE_TESTS),
    ("an issue's triage_removed calls attention", ISSUE_PY, '    "triage_removed",\n', "", ISSUE_TESTS),
    # An issue's wait past its State's limit (design §4.1, decision 0034).
    ("a writer's pull request moves nothing", ISSUE_PY,
     'MOVING_CLASSES = ("agent", "maintainer")', 'MOVING_CLASSES = ("agent",)', ISSUE_TESTS),
    # Issue 267: a merge is read as it stood at the merge, by the close of the issue the timeline names it the closer of.
    ("an issue's limits_unreadable calls nobody", ISSUE_PY, '    "limits_unreadable",\n', "", ISSUE_TESTS),
    # Issue 280: an outsider's merge never makes an issue done.
    ("an issue's closed_by_outsider_merge calls nobody", ISSUE_PY, '    "closed_by_outsider_merge",\n', "", ISSUE_TESTS),
    # Issue 1025: each stage of a pass is timed in the log alone.
    ("the queue App is read as an issue's declared App", 'kernel/issue.py',
     'APP_KINDS = ("app", "lens")', 'APP_KINDS = ("app", "lens", "queue")',
     ('tests.test_issue.Counts.test_only_an_app_is_read_as_the_declared_app',
      'tests.test_issue.Investigation.test_once_its_record_has_expired_the_readiness_apps_label_or_comment_stands_in')),
    # Issue 1251: removing an uncounted label is braked as any act (decision 1255 narrows 0003), and while it waits
    # the issue reads as if the label did not stand.
    ("an issue's Run that ended person is nobody's to see", 'kernel/issue.py', '    "run_needs_person",\n', '',
     ISSUE_PERSON_RUN),
    # Decision 0234: an issue's timeline and its linked pull requests' are read to a bound, and past it the issue defers on
    # its own code and calls a person.
    ("a timeline past the port's bound calls no one", 'kernel/issue.py',
     '    "human_hold",\n    "timeline_bounded",\n', '    "human_hold",\n', F849_KERNEL),
    # Issue 1313: an issue's deferral on facts read short calls a person once it lasts, by its own Lifecycle's bounds.
    ("an issue's lasting deferral needs no person", 'kernel/issue.py', '    "facts_incomplete_lasting",\n', '', LASTING_ISSUE),
    # The owed Muse reads of issues 608 and 626's changes: a Run in the approval's own second, the records always given,
    # and the plan's heads placed by heads_place.
    ("a broken chain calls no one", 'kernel/issue.py',
     '    "timeline_bounded",\n    "spans_broken",\n', '    "timeline_bounded",\n', ('tests.test_issue.Unreadable.test_a_chain_of_spans_the_records_broke_defers_on_its_own_code_and_calls_a_person', 'tests.test_adapters.KeywordSpans.test_a_record_that_left_the_issue_out_by_its_budget_is_passed_over_for_it_alone', 'tests.test_adapters.Linked.test_a_chain_of_spans_the_records_broke_while_something_names_the_issue_is_said')),
    # The control labels the Kernel reads on an issue: the pull request's, as terms.py lists them, so that one added
    # there is read here too, and factory:triage and factory:ready.
    # What is read short or cannot be read, before row 1.
    ("an issue's control labels are not read from terms.py", ISSUE_PY,
     "    return tuple(t.CONTROL_LABELS) + (LABEL_TRIAGE, LABEL_READY)\n", "    return (LABEL_TRIAGE, LABEL_READY)\n",
     ISSUE_TESTS),
    # Names of the issue's lists that were not read in full.
    # What is read short or cannot be read, before row 1.
    ("an issue's flag that is not exactly true counts as whole", ISSUE_PY,
     "if flags.get(name) is not True]", "if not flags.get(name, True)]", ISSUE_TESTS),
    # Whether a pull request that closes the issue can be read whole.
    # What is read short or cannot be read, before row 1.
    ("a linked pull request numbered 1 cannot be read", ISSUE_PY,
     'entry["number"] >= 1', 'entry["number"] > 1', ISSUE_TESTS),
    ("a linked pull request's closing time is not read", ISSUE_PY,
     'for when in ("merged_at", "closed_at")', 'for when in ("merged_at",)', ISSUE_TESTS),
    # Issue 551: a link by hand and a type change, each read whole with its time, and two links by hand before the
    # first merge's second leave the issue held (decision 0132's same second aside).
    ("a pull request's link events are not read", ISSUE_PY,
     'readable_draft_events(entry, config) and readable_link_events(entry) and', 'readable_draft_events(entry, config) and',
     ('tests.test_issue.Unreadable.test_an_unreadable_linked_pull_request_defers',)),
    # Issue 672: a linked pull request's closes and reopenings, read whole, and a rival read as it stood at the merge.
    ("a pull request's close events are not read", ISSUE_PY,
     'and readable_close_events(entry, config) and readable_events(', 'and readable_events(', ('tests.test_issue.Unreadable.test_an_unreadable_linked_pull_request_defers',)),
    # Issue 552: a closing keyword's link stood at the merge where a span of it, as the passes saw it, covered the
    # merge's second; rows 4 to 7 read the links as they stand.
    ("a pull request's keyword is not read", ISSUE_PY,
     ' and readable_keyword(entry)\n',
     '\n',
     ('tests.test_issue.Unreadable.test_an_unreadable_linked_pull_request_defers',)),
    # Issue 554: a draft event before its pull request opened is no chronology.
    ("a linked pull request's draft events are not read", ISSUE_PY,
     '    return (readable_draft_events(entry, config) and readable_link_events(entry) and readable_keyword(entry)\n',
     '    return (readable_link_events(entry) and readable_keyword(entry)\n', ("tests.test_issue.Unreadable.test_an_unreadable_linked_pull_request_defers",)),
    # An issue's wait past its State's limit (design §4.1, decision 0034).
    ("a link with no opening time is read", ISSUE_PY,
     '    if not is_time(entry.get("opened_at")):\n', "    if False:\n", ISSUE_TESTS),
    ("a link that closed before it opened is read", ISSUE_PY,
     "    if closed_on is not None and closed_on < opened_on:\n", "    if False:\n", ISSUE_TESTS),
    ("a link that closed in the second it opened cannot be read", ISSUE_PY,
     "closed_on is not None and closed_on < opened_on", "closed_on is not None and closed_on <= opened_on",
     ISSUE_TESTS),
    ("a link that merged before it opened is read", ISSUE_PY,
     "not (opened_on <= merged_on and merged_on <= closed_on)", "not merged_on <= closed_on", ISSUE_TESTS),
    ("a link that merged in the second it opened cannot be read", ISSUE_PY,
     "not (opened_on <= merged_on and merged_on <= closed_on)",
     "not (opened_on < merged_on and merged_on <= closed_on)", ISSUE_TESTS),
    ("a link that merged after it closed is read", ISSUE_PY,
     "not (opened_on <= merged_on and merged_on <= closed_on)", "not opened_on <= merged_on", ISSUE_TESTS),
    ("a link that merged in the second it closed cannot be read", ISSUE_PY,
     "not (opened_on <= merged_on and merged_on <= closed_on)",
     "not (opened_on <= merged_on and merged_on < closed_on)", ISSUE_TESTS),
    # Issue 267: a merge is read as it stood at the merge, by the close of the issue the timeline names it the closer of.
    ("a close of the issue before the merge is read", ISSUE_PY,
     "(is_time(closer) and merged_on is not None and merged_on <= closer)", "(is_time(closer) and merged_on is not None)",
     ISSUE_TESTS),
    ("a close of the issue by an unmerged link is read", ISSUE_PY,
     "(is_time(closer) and merged_on is not None and merged_on <= closer)",
     "(is_time(closer) and (merged_on is None or merged_on <= closer))", ISSUE_TESTS),
    ("a close of the issue that is no time is read", ISSUE_PY,
     "(is_time(closer) and merged_on is not None and merged_on <= closer)",
     "(isinstance(closer, str) and merged_on is not None and merged_on <= closer)", ISSUE_TESTS),
    ("a link without its close of the issue is read as one that closed nothing", ISSUE_PY,
     '    closer = entry.get("closed_issue_at", "")\n', '    closer = entry.get("closed_issue_at")\n', ISSUE_TESTS),
    # Whether a pull request's closing keyword can be read: whether its references name the issue by one now, and each
    # time it stood as the passes saw it, a span from when it was first seen to when it was first seen gone, or open
    # while it stands: in order, none before the pull request opened, each ending no earlier than it began and before
    # the next began, and only the last open: a keyword standing now with every span ended was put back since the last
    # pass that saw it, and one taken out with its last span open was taken out since.
    # Issue 552: a closing keyword's link stood at the merge where a span of it, as the passes saw it, covered the
    # merge's second; rows 4 to 7 read the links as they stand.
    ('a keyword of any kind is read', ISSUE_PY,
     'type(entry.get("keyword")) is bool and isinstance(spans, list)',
     'isinstance(spans, list)',
     ('tests.test_issue.Unreadable.test_an_unreadable_linked_pull_request_defers',)),
    ('keyword spans that are no list are read', ISSUE_PY,
     ' and isinstance(spans, list)):',
     '):',
     ('tests.test_issue.Unreadable.test_an_unreadable_linked_pull_request_defers',)),
    ("a span's seen time may be anything", ISSUE_PY,
     'is_time(span.get("seen_at")) and "gone_at" in span',
     '"gone_at" in span',
     ('tests.test_issue.Unreadable.test_an_unreadable_linked_pull_request_defers',)),
    ('a span without its end is read', ISSUE_PY,
     ' and "gone_at" in span\n',
     '\n',
     ('tests.test_issue.Unreadable.test_an_unreadable_linked_pull_request_defers',)),
    ("a span's end may be anything", ISSUE_PY,
     '(span["gone_at"] is None or is_time(span["gone_at"]) and span["gone_at"] >= span["seen_at"])',
     'True',
     ('tests.test_issue.Unreadable.test_an_unreadable_linked_pull_request_defers',)),
    ('a span may end before it began', ISSUE_PY,
     ' and span["gone_at"] >= span["seen_at"]) for span in spans)',
     ') for span in spans)',
     ('tests.test_issue.Unreadable.test_an_unreadable_linked_pull_request_defers',)),
    ('a keyword may be seen before the pull request opened', ISSUE_PY,
     'if spans and entry["opened_at"] > spans[0]["seen_at"]:',
     'if False:',
     ('tests.test_issue.Unreadable.test_an_unreadable_linked_pull_request_defers',)),
    ('a keyword seen in the opening second is refused', ISSUE_PY,
     'entry["opened_at"] > spans[0]["seen_at"]',
     'entry["opened_at"] >= spans[0]["seen_at"]',
     ('tests.test_issue.Unreadable.test_an_unreadable_linked_pull_request_defers',)),
    ('a span left open before another is read', ISSUE_PY,
     'if any(span["gone_at"] is None or later["seen_at"] <= span["gone_at"]',
     'if any(later["seen_at"] <= span["gone_at"] if span["gone_at"] is not None else False',
     ('tests.test_issue.Unreadable.test_an_unreadable_linked_pull_request_defers',)),
    ('overlapping spans are read', ISSUE_PY,
     ' or later["seen_at"] <= span["gone_at"] for span, later',
     ' for span, later',
     ('tests.test_issue.Unreadable.test_an_unreadable_linked_pull_request_defers',)),
    ('a span begun in the second the last ended is read', ISSUE_PY,
     'later["seen_at"] <= span["gone_at"]',
     'later["seen_at"] < span["gone_at"]',
     ('tests.test_issue.Unreadable.test_an_unreadable_linked_pull_request_defers',)),
    ('a span ended in the second it began is refused', ISSUE_PY,
     ' and span["gone_at"] >= span["seen_at"]) for span in spans)',
     ' and span["gone_at"] > span["seen_at"]) for span in spans)',
     ('tests.test_issue.Unreadable.test_an_unreadable_linked_pull_request_defers',)),
    ('a pull request listed for nothing is read', ISSUE_PY,
     '    return entry["keyword"] or bool(spans) or bool(entry["link_events"]) or entry["closed_issue_at"] is not None\n',
     '    return True\n',
     ('tests.test_issue.Unreadable.test_an_unreadable_linked_pull_request_defers',)),
    ('a keyword once seen is listed for nothing', ISSUE_PY,
     ' or bool(spans) or',
     ' or',
     ('tests.test_issue.Unreadable.test_an_unreadable_linked_pull_request_defers',)),
    ('a pull request linked by hand alone is refused', ISSUE_PY,
     ' or bool(entry["link_events"]) or entry["closed_issue_at"]',
     ' or entry["closed_issue_at"]',
     ('tests.test_issue.Unreadable.test_an_unreadable_linked_pull_request_defers',)),
    ('a closer whose keyword was taken out is refused', ISSUE_PY,
     ' or entry["closed_issue_at"] is not None\n',
     '\n',
     ('tests.test_issue.Unreadable.test_an_unreadable_linked_pull_request_defers',)),
    # Whether a pull request is linked to the issue now: by a closing keyword its references hold, or by hand.
    # Issue 552: a closing keyword's link stood at the merge where a span of it, as the passes saw it, covered the
    # merge's second; rows 4 to 7 read the links as they stand.
    ('a link by hand undone is still linked now', ISSUE_PY,
     'entry["keyword"] or bool(entry["link_events"]) and entry["link_events"][-1]["action"] == CONNECTED',
     'entry["keyword"] or bool(entry["link_events"])',
     ('tests.test_issue.Done.test_a_keyword_link_a_pass_saw_before_the_merge_is_a_link_at_it',)),
    ('a link by hand alone is no link now', ISSUE_PY,
     '    return entry["keyword"] or bool(entry["link_events"]) and entry["link_events"][-1]["action"] == CONNECTED\n',
     '    return entry["keyword"]\n',
     ('tests.test_issue.Done.test_a_keyword_link_a_pass_saw_before_the_merge_is_a_link_at_it',)),
    # Whether a pull request's closing keyword stood at `when`'s second, as the passes saw it: one span of it began
    # before that second and had not been seen gone before it (issue 552).
    # Issue 552: a closing keyword's link stood at the merge where a span of it, as the passes saw it, covered the
    # merge's second; rows 4 to 7 read the links as they stand.
    ("a keyword first seen in the merge's second stands before it", ISSUE_PY,
     'span["seen_at"] < when and',
     'span["seen_at"] <= when and',
     ('tests.test_issue.Done.test_a_keyword_link_a_pass_saw_before_the_merge_is_a_link_at_it',)),
    ('a keyword seen gone before the merge still stands', ISSUE_PY,
     '(span["gone_at"] is None or span["gone_at"] >= when)',
     'True',
     ('tests.test_issue.Done.test_a_keyword_link_a_pass_saw_before_the_merge_is_a_link_at_it',)),
    ("a keyword seen gone in the merge's second is no link at it", ISSUE_PY,
     'span["gone_at"] >= when)',
     'span["gone_at"] > when)',
     ('tests.test_issue.Done.test_a_keyword_link_a_pass_saw_before_the_merge_is_a_link_at_it',)),
    ('only the first span of a keyword is read', ISSUE_PY,
     'for span in entry["keyword_spans"])',
     'for span in entry["keyword_spans"][:1])',
     ('tests.test_issue.Done.test_a_keyword_link_a_pass_saw_before_the_merge_is_a_link_at_it',)),
    ('only the last span of a keyword is read', ISSUE_PY,
     'for span in entry["keyword_spans"])',
     'for span in entry["keyword_spans"][-1:])',
     ('tests.test_issue.Done.test_a_keyword_link_a_pass_saw_before_the_merge_is_a_link_at_it',)),
    # Whether a pull request's links to the issue by hand and unlinkings can be read: each one or the other, with its
    # time, in the order the issue's timeline lists them, two in one second among them; each a change of the link, so
    # the two alternate and the first is a link; none before the pull request opened, which nothing can link.
    # Issue 551: a link by hand and a type change, each read whole with its time, and two links by hand before the
    # first merge's second leave the issue held (decision 0132's same second aside).
    ('link events that are no list are read', ISSUE_PY,
     '    events = entry.get("link_events")\n    if not isinstance(events, list):\n        return False\n', '    events = entry.get("link_events") or []\n',
     ('tests.test_issue.Unreadable.test_an_unreadable_linked_pull_request_defers',)),
    ('a link event may be anything', ISSUE_PY,
     'isinstance(ev, dict) and ev.get("action") in LINK_ACTIONS and is_time(ev.get("at"))', 'isinstance(ev, dict) and "at" in ev',
     ('tests.test_issue.Unreadable.test_an_unreadable_linked_pull_request_defers',)),
    ('the first link event may be an unlinking', ISSUE_PY,
     'events[0]["action"] != CONNECTED or ', '',
     ('tests.test_issue.Unreadable.test_an_unreadable_linked_pull_request_defers',)),
    ('a link may be made before the pull request opened', ISSUE_PY,
     ' or entry["opened_at"] > events[0]["at"])', ')',
     ('tests.test_issue.Unreadable.test_an_unreadable_linked_pull_request_defers',)),
    ('a link in the opening second is refused', ISSUE_PY,
     'entry["opened_at"] > events[0]["at"]', 'entry["opened_at"] >= events[0]["at"]',
     ('tests.test_issue.Unreadable.test_an_unreadable_linked_pull_request_defers',)),
    ('link events may be out of order', ISSUE_PY,
     'return not any(later["at"] < ev["at"] or later["action"] == ev["action"] for', 'return not any(later["action"] == ev["action"] for',
     ('tests.test_issue.Unreadable.test_an_unreadable_linked_pull_request_defers',)),
    ('a link event may repeat the last', ISSUE_PY,
     'return not any(later["at"] < ev["at"] or later["action"] == ev["action"] for', 'return not any(later["at"] < ev["at"] for',
     ('tests.test_issue.Unreadable.test_an_unreadable_linked_pull_request_defers',)),
    # Whether a pull request's closes and reopenings can be read: each one or the other, by whom, read whole as a
    # label event's actor is, which a hold a person's close releases needs (issue 552), and with its time, in the
    # order its timeline lists them, two in one second among them; each a change, so the two alternate and the first
    # is a close; none before it opened; and the last its close now, closed at its closed_at, or none and open (issue
    # 672).
    # Issue 672: a linked pull request's closes and reopenings, read whole, and a rival read as it stood at the merge.
    ('a pull request with no close events has none', ISSUE_PY,
     '    events = entry.get("close_events")\n', '    events = entry.get("close_events", [])\n',
     ('tests.test_issue.Unreadable.test_an_unreadable_linked_pull_request_defers',)),
    ('close events that are no list are read', ISSUE_PY,
     '    events = entry.get("close_events")\n    if not isinstance(events, list):\n        return False\n',
     '    events = entry.get("close_events") or []\n', ('tests.test_issue.Unreadable.test_an_unreadable_linked_pull_request_defers',)),
    ('a close event may be anything', ISSUE_PY,
     'isinstance(ev, dict) and ev.get("action") in CLOSE_ACTIONS and is_time(ev.get("at"))', 'isinstance(ev, dict)', ('tests.test_issue.Unreadable.test_an_unreadable_linked_pull_request_defers',)),
    ("a close event's actor may be anything", ISSUE_PY,
     '\n               and whole_actor(ev.get("by"), config) for ev in events):', ' for ev in events):',
     ('tests.test_issue.Unreadable.test_an_unreadable_linked_pull_request_defers',)),
    ('the first close event may be a reopening', ISSUE_PY,
     'events[0]["action"] != CLOSED or not entry["opened_at"] <= events[0]["at"]', 'not entry["opened_at"] <= events[0]["at"]', ('tests.test_issue.Unreadable.test_an_unreadable_linked_pull_request_defers',)),
    ('a close may come before the pull request opened', ISSUE_PY,
     'events[0]["action"] != CLOSED or not entry["opened_at"] <= events[0]["at"]', 'events[0]["action"] != CLOSED', ('tests.test_issue.Unreadable.test_an_unreadable_linked_pull_request_defers',)),
    ('a close in the opening second is refused', ISSUE_PY,
     'not entry["opened_at"] <= events[0]["at"]', 'not entry["opened_at"] < events[0]["at"]',
     ('tests.test_issue.Stale.test_a_link_whose_opening_merge_and_close_are_out_of_order_defers',)),
    ('close events may be out of order or repeat the last', ISSUE_PY,
     '    if any(b["at"] < a["at"] or b["action"] == a["action"] for a, b in zip(events, events[1:])):\n        return False\n',
     '', ('tests.test_issue.Unreadable.test_an_unreadable_linked_pull_request_defers',)),
    ('an open pull request may end on a close', ISSUE_PY,
     '        return last is None or last["action"] != CLOSED\n', '        return True\n', ('tests.test_issue.Unreadable.test_an_unreadable_linked_pull_request_defers',)),
    ('a closed pull request need not end on its close', ISSUE_PY,
     '    return (last is not None and last["action"] == CLOSED\n', '    return (last is not None\n',
     ('tests.test_issue.Unreadable.test_an_unreadable_linked_pull_request_defers',)),
    ('a close long after closed_at is read', ISSUE_PY,
     '0 <= seconds(last["at"]) - seconds(entry["closed_at"]) < bound)', '0 <= seconds(last["at"]) - seconds(entry["closed_at"]))',
     ('tests.test_issue.Unreadable.test_an_unreadable_linked_pull_request_defers',)),
    ('an unreadable limit lets a close trail closed_at', ISSUE_PY,
     '    bound = lag if type(lag) is int and 1 <= lag else 1\n', '    bound = lag if type(lag) is int else 600\n',
     ('tests.test_issue.Unreadable.test_an_unreadable_linked_pull_request_defers',)),
    ('a close at the limit after closed_at is read', ISSUE_PY,
     '0 <= seconds(last["at"]) - seconds(entry["closed_at"]) < bound)', '0 <= seconds(last["at"]) - seconds(entry["closed_at"]) <= bound)',
     ('tests.test_issue.Unreadable.test_an_unreadable_linked_pull_request_defers',)),
    ('a merged pull request may be reopened and closed after its merge', ISSUE_PY,
     '    if merged is not None and len([ev for ev in events if ev["at"] >= merged]) != 1:\n', '    if False:\n',
     ('tests.test_issue.Unreadable.test_an_unreadable_linked_pull_request_defers',)),
    ('a close before closed_at is read', ISSUE_PY,
     '0 <= seconds(last["at"]) - seconds(entry["closed_at"]) < bound)', 'seconds(last["at"]) - seconds(entry["closed_at"]) < bound)',
     ('tests.test_issue.Unreadable.test_an_unreadable_linked_pull_request_defers',)),
    ('a close a second after closed_at is refused', ISSUE_PY,
     '0 <= seconds(last["at"]) - seconds(entry["closed_at"]) < bound)', '0 == seconds(last["at"]) - seconds(entry["closed_at"]))',
     ('tests.test_issue.Unreadable.test_an_unreadable_linked_pull_request_defers',)),
    # Whether a pull request stood closed before `when`'s second: its last close or reopening before it is a close.
    # Issue 551: a link by hand and a type change, each read whole with its time, and two links by hand before the
    # first merge's second leave the issue held (decision 0132's same second aside).
    ("a pull request closed in the merge's second is no link at it", ISSUE_PY,
     '    before = [ev for ev in entry["close_events"] if ev["at"] < when]', '    before = [ev for ev in entry["close_events"] if ev["at"] <= when]',
     ('tests.test_issue.Done.test_two_links_by_hand_before_the_merge_leave_the_issue_held',)),
    # Issue 672: a linked pull request's closes and reopenings, read whole, and a rival read as it stood at the merge.
    ('a reopening before the merge leaves the rival closed', ISSUE_PY,
     '    return bool(before) and before[-1]["action"] == CLOSED\n', '    return any(ev["action"] == CLOSED for ev in before)\n',
     ('tests.test_issue.Done.test_two_links_by_hand_before_the_merge_leave_the_issue_held',)),
    # Whether a person closed a pull request after `when`'s second, by a close that was not its merge's: a person's
    # close of a rival after the first merge releases the hold its link made, for good, as an unlinking does, so a
    # reopening since, by anyone, moves nothing (issue 552, ruling (2) (a)).
    # Issue 552, ruling (2) (a): a person's close of a rival, its event the lag after the merge's second, releases the
    # hold, for good.
    ("anyone's close of the rival after the merge releases the hold", ISSUE_PY,
     'CLOSED and is_person(ev["by"]) and', 'CLOSED and',
     ('tests.test_issue.Done.test_a_persons_close_of_the_rival_after_the_merge_releases_the_hold',)),
    ("an App's or a Lens's close of the rival after the merge releases the hold", ISSUE_PY,
     'CLOSED and is_person(ev["by"]) and', 'CLOSED and (is_person(ev["by"]) or ev["by"]["kind"] in APP_KINDS) and',
     ('tests.test_issue.Done.test_a_persons_close_of_the_rival_after_the_merge_releases_the_hold',)),
    ("a reopening after the merge releases the hold", ISSUE_PY,
     'return any(ev["action"] == CLOSED and is_person', 'return any(is_person',
     ('tests.test_issue.Done.test_a_persons_close_of_the_rival_after_the_merge_releases_the_hold',)),
    ("a merge's own close releases the hold", ISSUE_PY,
     ' and (merged is None or ev["at"] < merged)\n               and seconds', '\n               and seconds',
     ('tests.test_issue.Done.test_a_persons_close_of_the_rival_after_the_merge_releases_the_hold',)),
    ("a close in the merge's own second releases the hold", ISSUE_PY,
     '(merged is None or ev["at"] < merged)', '(merged is None or ev["at"] <= merged)',
     ('tests.test_issue.Done.test_a_persons_close_of_the_rival_after_the_merge_releases_the_hold',)),
    ("a merged pull request's earlier close by a person releases nothing", ISSUE_PY,
     '(merged is None or ev["at"] < merged)', 'merged is None',
     ('tests.test_issue.Done.test_a_persons_close_of_the_rival_after_the_merge_releases_the_hold',)),
    ("only a pull request's first close is read for a release", ISSUE_PY,
     'seconds(when) >= lag for ev in entry["close_events"])', 'seconds(when) >= lag for ev in entry["close_events"][:1])',
     ('tests.test_issue.Done.test_a_persons_close_of_the_rival_after_the_merge_releases_the_hold',)),
    ("a person's close after the merge is read once its pull request is reopened", ISSUE_PY,
     '    return any(ev["action"] == CLOSED and is_person',
     '    return entry["closed_at"] is not None and any(ev["action"] == CLOSED and is_person',
     ('tests.test_issue.Done.test_a_persons_close_of_the_rival_after_the_merge_releases_the_hold',)),
    ("a reopening by anyone but a person undoes a release", ISSUE_PY,
     '    return any(ev["action"] == CLOSED and is_person',
     '    return (entry["close_events"][-1]["action"] == CLOSED or is_person(entry["close_events"][-1]["by"])) and any(ev["action"] == CLOSED and is_person',
     ('tests.test_issue.Done.test_a_persons_close_of_the_rival_after_the_merge_releases_the_hold',)),
    ("a close's event is read as its time", ISSUE_PY,
     'seconds(ev["at"]) - seconds(when) >= lag for ev', 'ev["at"] > when for ev',
     ('tests.test_issue.Done.test_a_persons_close_of_the_rival_after_the_merge_releases_the_hold',)),
    ("a close at the lag after the merge releases nothing", ISSUE_PY,
     'seconds(ev["at"]) - seconds(when) >= lag for ev', 'seconds(ev["at"]) - seconds(when) > lag for ev',
     ('tests.test_issue.Done.test_a_persons_close_of_the_rival_after_the_merge_releases_the_hold',)),
    ("an unreadable limit lets a close a second after the merge release the hold", ISSUE_PY,
     '    if not (type(lag) is int and 1 <= lag):\n        return False\n    merged = entry["merged_at"]\n',
     '    lag = lag if type(lag) is int and 1 <= lag else 1\n    merged = entry["merged_at"]\n',
     ('tests.test_issue.Done.test_a_persons_close_of_the_rival_after_the_merge_releases_the_hold',)),
    # Whether a pull request stood linked to the issue by hand before `when`'s second: its last link or unlinking
    # before it is a link.
    # Issue 551: a link by hand and a type change, each read whole with its time, and two links by hand before the
    # first merge's second leave the issue held (decision 0132's same second aside).
    ("a link in the merge's second stands before it", ISSUE_PY,
     'before = [ev for ev in entry["link_events"] if ev["at"] < when]', 'before = [ev for ev in entry["link_events"] if ev["at"] <= when]',
     ('tests.test_issue.Done.test_two_links_by_hand_before_the_merge_leave_the_issue_held',)),
    ('an unlinking before the merge leaves the link', ISSUE_PY,
     'return bool(before) and before[-1]["action"] == CONNECTED', 'return bool(before)',
     ('tests.test_issue.Done.test_two_links_by_hand_before_the_merge_leave_the_issue_held',)),
    ('a link with no time stands before the merge', ISSUE_PY,
     'return bool(before) and before[-1]["action"] == CONNECTED', 'return not before or before[-1]["action"] == CONNECTED',
     ('tests.test_issue.Done.test_two_links_by_hand_before_the_merge_leave_the_issue_held',)),
    # Whether a pull request's conversions to a draft and markings ready can be read: each one or the other, with its
    # time, in the order the timeline lists them, which is the order they happened, two in one second among them; each
    # a change of the flag, so a conversion follows a marking ready and the other way round; and the last of them its
    # flag now, since a timeline that ends on a conversion leaves a draft (P-33); none before it opened, which no pull
    # request can have.
    # Issue 970: row 1 reads no linked pull request's draft flag at the merge, as it stood or as it stands.
    ("a flag that disagrees with its last event is read", ISSUE_PY,
     '    return not events or (events[-1]["action"] == DRAFTED) == entry["draft"]\n',
     '    return True\n', ("tests.test_issue.Done.test_a_linked_drafts_labels_leave_a_done_issue_done", "tests.test_issue.Unreadable.test_an_unreadable_linked_pull_request_defers")),
    # Issue 554: a draft event before its pull request opened is no chronology.
    ("a draft event before the pull request opened is read", ISSUE_PY,
     '    if events and events[0]["at"] < entry["opened_at"]:\n        return False\n', '',
     ("tests.test_issue.Unreadable.test_an_unreadable_linked_pull_request_defers",)),
    ("a draft event in the opening second is refused", ISSUE_PY, 'events[0]["at"] < entry["opened_at"]', 'events[0]["at"] <= entry["opened_at"]',
     ("tests.test_issue.Unreadable.test_draft_events_in_the_opening_second_and_after_the_close_are_read",)),
    ("a draft event that is no object is read", ISSUE_PY, 'isinstance(ev, dict) and ev.get("action") in DRAFT_ACTIONS',
     '(isinstance(ev, dict) or isinstance(ev, str)) and (ev.get("action") if isinstance(ev, dict) else ev) in DRAFT_ACTIONS', ("tests.test_issue.Unreadable.test_an_unreadable_linked_pull_request_defers",)),
    ("a draft event's time is read in any form", ISSUE_PY, 'in DRAFT_ACTIONS and is_time(ev.get("at")) for ev in events)',
     'in DRAFT_ACTIONS and bool(ev.get("at")) for ev in events)', ("tests.test_issue.Unreadable.test_an_unreadable_linked_pull_request_defers",)),
    ("a draft event after the pull request closed is refused", ISSUE_PY,
     '    if events and events[0]["at"] < entry["opened_at"]:\n',
     '    if events and (events[0]["at"] < entry["opened_at"] or (entry["closed_at"] is not None and events[-1]["at"] > entry["closed_at"])):\n',
     ("tests.test_issue.Unreadable.test_draft_events_in_the_opening_second_and_after_the_close_are_read",)),
    ("two draft events of one kind in a row are read", ISSUE_PY,
     ' or later["action"] == ev["action"] for ev, later in zip(events, events[1:])):\n        return False\n    return not events or (events[-1]', ' for ev, later in zip(events, events[1:])):\n        return False\n    return not events or (events[-1]', ("tests.test_issue.Done.test_a_linked_drafts_labels_leave_a_done_issue_done",)),
    ("draft events out of order are read", ISSUE_PY,
     '    if any(later["at"] < ev["at"] or later["action"]', '    if any(later["action"]', ("tests.test_issue.Done.test_a_linked_drafts_labels_leave_a_done_issue_done",)),
    ("the last draft event is the latest by time", ISSUE_PY,
     '    return not events or (events[-1]["action"] == DRAFTED) == entry["draft"]\n',
     '    return not events or (max(events, key=lambda ev: ev["at"])["action"] == DRAFTED) == entry["draft"]\n', ("tests.test_issue.Done.test_a_linked_drafts_labels_leave_a_done_issue_done",)),
    ("a draft event in words is read", ISSUE_PY, ' and ev.get("action") in DRAFT_ACTIONS and is_time(ev.get("at"))',
     ' and is_time(ev.get("at"))', ("tests.test_issue.Unreadable.test_an_unreadable_linked_pull_request_defers",)),
    ("a draft event with no time is read", ISSUE_PY, ' and ev.get("action") in DRAFT_ACTIONS and is_time(ev.get("at"))',
     ' and ev.get("action") in DRAFT_ACTIONS', ("tests.test_issue.Unreadable.test_an_unreadable_linked_pull_request_defers",)),
    # A content id in its one form, `sha256:` and as many lower-case hexadecimal digits as the schema allows, no fewer
    # than CONTENT_FEWEST has and no more than CONTENT_MOST; and when the content last changed.
    # What is read short or cannot be read, before row 1.
    ("a content id of too few digits is read", ISSUE_PY,
     "len(CONTENT_FEWEST) <= len(digits) <= len(CONTENT_MOST)", "len(digits) <= len(CONTENT_MOST)", ISSUE_TESTS),
    ("a content id of too many digits is read", ISSUE_PY,
     "len(CONTENT_FEWEST) <= len(digits) <= len(CONTENT_MOST)", "len(CONTENT_FEWEST) <= len(digits)", ISSUE_TESTS),
    # The issue's type, a name or null where it has none, given and never defaulted: the Consumer entry may leave it
    # out.
    # What is read short or cannot be read, before row 1.
    ("an issue's missing type is read as none", ISSUE_PY,
     '    if not ("type" in facts and (', "    if not ((", ISSUE_TESTS),
    # Issue 551: a link by hand and a type change, each read whole with its time, and two links by hand before the
    # first merge's second leave the issue held (decision 0132's same second aside).
    ("an issue's type events are not read", ISSUE_PY,
     '    return readable_type_events(facts)\n', '    return True\n',
     ('tests.test_issue.Unreadable.test_an_issues_type_changes_are_read_whole_or_defer',)),
    # Whether the changes of the issue's type can be read: each the type before and after, a name or null for none,
    # and a change, with its time, in the order the timeline lists them; each from the type the last left, and the
    # last leaving the type as it is now (issue 551).
    # Issue 551: a link by hand and a type change, each read whole with its time, and two links by hand before the
    # first merge's second leave the issue held (decision 0132's same second aside).
    ('type events that are no list are read', ISSUE_PY,
     '    events = facts.get("type_events")\n    if not isinstance(events, list):\n        return False\n', '    events = facts.get("type_events") or []\n',
     ('tests.test_issue.Unreadable.test_an_issues_type_changes_are_read_whole_or_defer',)),
    ("a type event's time may be anything", ISSUE_PY,
     'isinstance(ev, dict) and is_time(ev.get("at")) and all(', 'isinstance(ev, dict) and all(',
     ('tests.test_issue.Unreadable.test_an_issues_type_changes_are_read_whole_or_defer',)),
    ("a type event's names may be anything", ISSUE_PY,
     'name in ev and (ev[name] is None or (isinstance(ev[name], str) and ev[name] != "")) for name in names)', 'name in ev for name in names)',
     ('tests.test_issue.Unreadable.test_an_issues_type_changes_are_read_whole_or_defer',)),
    ('type events may be out of order', ISSUE_PY,
     'if any(later["at"] < ev["at"] or later["from"] != ev["to"]', 'if any(later["from"] != ev["to"]',
     ('tests.test_issue.Unreadable.test_an_issues_type_changes_are_read_whole_or_defer',)),
    ('a type event may not follow the last', ISSUE_PY,
     'if any(later["at"] < ev["at"] or later["from"] != ev["to"]', 'if any(later["at"] < ev["at"]',
     ('tests.test_issue.Unreadable.test_an_issues_type_changes_are_read_whole_or_defer',)),
    ('the last type event may leave another type', ISSUE_PY,
     '    return not events or events[-1]["to"] == facts["type"]\n', '    return True\n',
     ('tests.test_issue.Unreadable.test_an_issues_type_changes_are_read_whole_or_defer',)),
    # Issue 672: a linked pull request's closes and reopenings, read whole, and a rival read as it stood at the merge.
    ('a type change that changes nothing is read', ISSUE_PY,
     '    if any(ev["from"] == ev["to"] for ev in events):     # each changes the type, as a link event changes the link\n        return False\n', '',
     ('tests.test_issue.Unreadable.test_an_issues_type_changes_are_read_whole_or_defer',)),
    # Whether the configuration's `issues` block can be read whole: a date or null, two lists of names, and for each
    # label that lets work go an App's name or null.
    # What is read short or cannot be read, before row 1.
    ("an issues block's date is not read", ISSUE_PY,
     ' or is_time(issues.get("served_from")))', " or True)", ISSUE_TESTS),
    ("an issues block's labels left out are not read", ISSUE_PY,
     '            and readable_names(issues.get("left_out_labels")) and', "            and", ISSUE_TESTS),
    ("an issues block's types left out are not read", ISSUE_PY,
     ' and readable_names(issues.get("left_out_types"))):', "):", ISSUE_TESTS),
    ("an issues block's Apps are not read", ISSUE_PY,
     "    return isinstance(apps, dict) and all(", "    return True or all(", ISSUE_TESTS),
    ("an issues block's App may be any value", ISSUE_PY,
     '        name in apps and (apps[name] is None or (isinstance(apps[name], str) and apps[name] != ""))',
     "        name in apps", ISSUE_TESTS),
    # The events that added `name`, factory:triage or factory:ready, in the latest second any did; none if none did,
    # or if any removal came at or after them: these labels let work go, so a removal in the same second stops it.
    # Counts.
    ("a removal does not end ready or triage", ISSUE_PY,
     '    if any(ev["label"] == name and ev["action"] == "unlabeled"',
     '    if False and any(ev["label"] == name and ev["action"] == "unlabeled"', ISSUE_TESTS),
    ("a removal in the second of the latest add does not end it", ISSUE_PY,
     'ev["at"] >= last for ev in events', 'ev["at"] > last for ev in events', ISSUE_TESTS),
    ("the first add of ready or triage is read, not the latest", ISSUE_PY,
     'last = max(ev["at"] for ev in adds)', 'last = min(ev["at"] for ev in adds)', ISSUE_TESTS),
    # Whether `by` is the one Factory App the configuration declares for the label `name`.
    # Counts.
    ("any App counts as the declared one", ISSUE_PY,
     'by["kind"] in APP_KINDS and by["name"] == app', 'by["kind"] in APP_KINDS', ISSUE_TESTS),
    ("anyone named as the declared App counts", ISSUE_PY,
     'by["kind"] in APP_KINDS and by["name"] == app', 'by["name"] == app', ISSUE_TESTS),
    ("an App declared for one label counts for the other", ISSUE_PY,
     'app = config["issues"]["label_apps"].get(name)', 'app = config["issues"]["label_apps"].get(LABEL_READY)',
     ISSUE_TESTS),
    # Issue 1025: each stage of a pass is timed in the log alone.
    ("the queue App's label is the declared App's", 'kernel/issue.py',
     'by["kind"] in APP_KINDS and by["name"] == app', 'by["kind"] in ("app", "lens", "queue") and by["name"] == app',
     ('tests.test_issue.Counts.test_only_an_app_is_read_as_the_declared_app',)),
    # Whether the readiness Run behind a factory:ready the Factory added at `at` judged the issue's present content:
    # the latest readiness Run on the issue that started no later than the label completed, for this content.
    # Counts.
    ("a Factory ready whose readiness Run record expired counts on its time", ISSUE_PY,
     "    if not mine:\n        return False\n", "    if not mine:\n        return True\n", ISSUE_TESTS),
    ("a Run of any Intent judges readiness", ISSUE_PY,
     'if r["intent"] == JUDGE_READINESS and r["started_at"] <= at]', 'if r["started_at"] <= at]', ISSUE_TESTS),
    ("a readiness Run that started after the label is the one read", ISSUE_PY,
     ' and r["started_at"] <= at]', "]", ISSUE_TESTS),
    ("a readiness Run in the same second as the label is not read", ISSUE_PY,
     'r["started_at"] <= at]', 'r["started_at"] < at]', ISSUE_TESTS),
    ("a readiness Run still running has judged", ISSUE_PY,
     '    return all(r["status"] == "completed" and r["content_id"]', '    return all(r["content_id"]', ISSUE_TESTS),
    ("one readiness Run of that second agreeing is enough", ISSUE_PY,
     '    return all(r["status"] == "completed" and r["content_id"]',
     '    return any(r["status"] == "completed" and r["content_id"]', ISSUE_TESTS),
    ("another issue's Run judges this one's label", ISSUE_PY,
     "    mine = [r for r in runs_on(runs, facts) if", "    mine = [r for r in runs if", ISSUE_TESTS),
    # Issue 836, decision 0231: no issue rule reads when a Run's jobs began, so the records port asks no issue's Run.
    ('the readiness Run behind a label is dated by when its jobs began', 'kernel/issue.py',
     'if r["intent"] == JUDGE_READINESS and r["started_at"] <= at]',
     'if r["intent"] == JUDGE_READINESS and (r["began_at"] if r.get("began_at") else r["started_at"]) <= at]', ('tests.test_issue.RunStarts.test_an_issues_decision_is_the_same_whatever_began_at_its_runs_carry',)),
    ('the latest readiness Run is told by when its jobs began', 'kernel/issue.py',
     '    last = max(r["started_at"] for r in mine)\n',
     '    last = max((r["began_at"] if r.get("began_at") else r["started_at"]) for r in mine)\n', ('tests.test_issue.RunStarts.test_an_issues_decision_is_the_same_whatever_began_at_its_runs_carry',)),
    ('readiness Runs started in one second are tied by when their jobs began', 'kernel/issue.py',
     '               for r in mine if r["started_at"] == last)\n',
     '               for r in mine if (r.get("began_at") or r["started_at"]) == last)\n', ('tests.test_issue.RunStarts.test_an_issues_decision_is_the_same_whatever_began_at_its_runs_carry',)),
    # Whether the label `name` counts (I-41): factory:triage, factory:ready or factory:admit.
    # Counts.
    ("a label anyone added counts", ISSUE_PY,
     '    if not all(is_person(ev["by"]) or declared(ev["by"], name, config) for ev in placed):\n',
     "    if False:\n", ISSUE_TESTS),
    ("of adds in one second, the first listed is read", ISSUE_PY,
     '    if not all(is_person(ev["by"]) or declared(ev["by"], name, config) for ev in placed):\n',
     '    if not (is_person(placed[0]["by"]) or declared(placed[0]["by"], name, config)):\n', ISSUE_TESTS),
    ("triage and ready count from an earlier life", ISSUE_PY,
     'if name != t.LABEL_ADMIT and at <= facts["life_started_at"]:', "if False:", ISSUE_TESTS),
    ("a label added at a reopening counts", ISSUE_PY,
     'at <= facts["life_started_at"]', 'at < facts["life_started_at"]', ISSUE_TESTS),
    ("an admission lasts one life", ISSUE_PY,
     'if name != t.LABEL_ADMIT and at <= facts["life_started_at"]', 'if at <= facts["life_started_at"]', ISSUE_TESTS),
    ("ready and an admission count from before the last edit", ISSUE_PY,
     'if name != LABEL_TRIAGE and at <= facts["content_changed_at"]:', "if False:", ISSUE_TESTS),
    ("a label added at an edit counts", ISSUE_PY,
     'at <= facts["content_changed_at"]', 'at < facts["content_changed_at"]', ISSUE_TESTS),
    ("an edit ends triage", ISSUE_PY,
     'if name != LABEL_TRIAGE and at <= facts["content_changed_at"]', 'if at <= facts["content_changed_at"]',
     ISSUE_TESTS),
    ("a Factory ready counts for content its readiness Run did not judge", ISSUE_PY,
     '    if name == LABEL_READY and not all(is_person(ev["by"]) for ev in placed) and not judged_here(at, facts, runs):\n',
     "    if False:\n", ISSUE_TESTS),
    ("a person's ready is held to a readiness Run's content", ISSUE_PY,
     ' and not all(is_person(ev["by"]) for ev in placed) and not judged_here(', " and not judged_here(", ISSUE_TESTS),
    ("a person's add in the second of the App's excuses the App's", ISSUE_PY,
     ' and not all(is_person(ev["by"]) for ev in placed) and not judged_here(',
     ' and not any(is_person(ev["by"]) for ev in placed) and not judged_here(', ISSUE_TESTS),
    # Whether factory:triage or factory:ready stands as added in the present life by a person with write access or the
    # App declared for it, whatever else it needs to count.
    # Row 5, and accepted.
    ("a label from an earlier life is work begun", ISSUE_PY,
     ' and placed[0]["at"] > facts["life_started_at"]', "", ISSUE_TESTS),
    ("a label anyone added is work begun", ISSUE_PY,
     '            and all(is_person(ev["by"]) or declared(ev["by"], name, config) for ev in placed))',
     "            )", ISSUE_TESTS),
    # Whether a person with write access has ever admitted this outsider's pull request.
    # Linked.
    ("an admission anyone placed links an outsider's pull request", ISSUE_PY,
     'and ev["action"] == "labeled" and is_person(ev["by"])\n', 'and ev["action"] == "labeled"\n', ISSUE_TESTS),
    # Whether a pull request that closes the issue moves it (I-39): a Factory App opened it, or a person with write
    # access, or it is an outsider's the Maintainer once admitted.
    # Linked.
    ("the Factory's pull request is not linked", ISSUE_PY,
     '    if entry["class"] == "agent":\n        return True\n', "", ISSUE_TESTS),
    ("a writer's pull request is not linked", ISSUE_PY,
     '    if entry["class"] == "maintainer":\n        return True\n', "", ISSUE_TESTS),
    ("an outsider's pull request nobody admitted is linked", ISSUE_PY,
     'return entry["class"] == "outside" and admitted_once(entry)', 'return entry["class"] == "outside"', ISSUE_TESTS),
    ("a dependency update is linked", ISSUE_PY,
     'return entry["class"] == "outside" and admitted_once(entry)',
     'return entry["class"] == "dependency" or (entry["class"] == "outside" and admitted_once(entry))', ISSUE_TESTS),
    # Whether the Consumer entry serves the issue: its present life began on or after the date issues are served from,
    # and neither its type nor any of its labels is left out.
    # Row 3: not served.
    ("an issue whose life began before the date served is served", ISSUE_PY,
     'if not is_time(start) or facts["life_started_at"] < start:', "if not is_time(start):", ISSUE_TESTS),
    ("an issue of a type left out is served", ISSUE_PY,
     '    if facts["type"] in issues["left_out_types"]:\n', "    if False:\n", ISSUE_TESTS),
    ("an issue with a label left out is served", ISSUE_PY,
     'not any(label in issues["left_out_labels"] for label in facts["label_names"])', "True", ISSUE_TESTS),
    # Accepted: served, and opened by a person with write access, or factory:admit counts on it (I-42).
    # Row 5, and accepted.
    ("a person's issue is not accepted", ISSUE_PY,
     '    return is_person(facts["author"]) or ', "    return ", ISSUE_TESTS),
    ("an issue opened by any actor with write access is accepted", ISSUE_PY,
     'is_person(facts["author"]) or ', 'facts["author"]["can_write"] is True or ', ISSUE_TESTS),
    ("an admission does not accept an outsider's issue", ISSUE_PY,
     " or counts(facts, runs, config, t.LABEL_ADMIT)", "", ISSUE_TESTS),
    # Whether acceptance lapsed after work began, which the Maintainer is told: a person once admitted the issue, so
    # acceptance held, and it has a linked pull request, or carries factory:triage or factory:ready added in this life
    # by a person or the App declared for it.
    # Row 5, and accepted.
    ("acceptance lapses on an issue never admitted", ISSUE_PY,
     "    if not admitted_once(facts):\n        return False\n", "", ISSUE_TESTS),
    ("a linked pull request is no work begun", ISSUE_PY,
     "    return bool(here) or any(added_in_this_life(", "    return any(added_in_this_life(", ISSUE_TESTS),
    ("a link closed in an earlier life is work begun", ISSUE_PY,
     ' or p["closed_at"] >= facts["life_started_at"]]', " or True]", ISSUE_TESTS),
    ("a link closed at the start of a life is no work begun in it", ISSUE_PY,
     'p["closed_at"] >= facts["life_started_at"]', 'p["closed_at"] > facts["life_started_at"]', ISSUE_TESTS),
    ("factory:ready is no work begun", ISSUE_PY,
     "config, name) for name in (LABEL_TRIAGE, LABEL_READY))\n", "config, name) for name in (LABEL_TRIAGE,))\n",
     ISSUE_TESTS),
    # Whether hands-off binds as a person's: a person placed it, and no person removed it in that same second.
    # Row 3: not served.
    ("hands-off anyone placed on an issue is a person's", ISSUE_PY,
     '    if placed is None or not is_person(placed["by"]):\n', "    if placed is None:\n", ISSUE_TESTS),
    ("hands-off a person removed in the second it was placed stands", ISSUE_PY,
     '    return not any(ev["label"] == t.LABEL_HANDS_OFF', '    return True or not any(ev["label"] == t.LABEL_HANDS_OFF',
     ISSUE_TESTS),
    ("a person's removal of hands-off at another second ties", ISSUE_PY,
     ' and ev["at"] == placed["at"]\n', "\n", ISSUE_TESTS),
    ("a person's removal of another label ties with hands-off", ISSUE_PY,
     'ev["label"] == t.LABEL_HANDS_OFF and ev["action"] == "unlabeled"', 'ev["action"] == "unlabeled"', ISSUE_TESTS),
    # Whether the first close of the issue's present life can be read whole: a time no earlier than the life began
    # while the issue is closed; while it is open, null unless anyone but a writer reopened it last, which undid a
    # close of this life, no earlier than the life began and no later than that reopening.
    # Row 1: done. Issue 227, the Maintainer's ruling: a merge read while a person closed or held the issue is never
    # done, and the reason names the contradiction.
    ("a first close before its life is read", ISSUE_PY,
     "    return is_time(when) and (not is_time(began) or began <= when)\n", "    return is_time(when)\n",
     CLOSE_TIME_TESTS),
    ("an open issue nobody but a writer reopened may carry a close of this life", ISSUE_PY,
     '    if facts["state"] == "open" and facts.get("reopened_last_by") != "other":\n        return when is None\n', "",
     CLOSE_TIME_TESTS),
    ("an open issue an outsider reopened may carry no close", ISSUE_PY,
     '    if facts["state"] == "open" and facts.get("reopened_last_by") != "other":\n',
     '    if facts["state"] == "open":\n', CLOSE_TIME_TESTS),
    # Whether when the issue was last reopened can be read whole: null when it never was; the start of the present
    # life when a person with write access reopened it last, since that reopening began the life; and a time no
    # earlier than that start when anyone else did, since a writer's later reopening would have begun a life of its
    # own.
    # Row 1: done. Issue 227, the Maintainer's ruling: a merge read while a person closed or held the issue is never
    # done, and the reason names the contradiction.
    ("a close after the reopening that undid it is read", ISSUE_PY,
     "    return undone <= when\n", "    return True\n", CLOSE_TIME_TESTS),
    ("a writer's reopening at another time than its life's start is read", ISSUE_PY,
     '        return when == facts["life_started_at"]\n', '        return when >= facts["life_started_at"]\n',
     CLOSE_TIME_TESTS),
    # Whether the issue stood closed at `when`, so that a merge then could not close it: its present life was first
    # closed no later than that second, and no one but a writer had reopened it before that second, which would have
    # left it open.
    # Issue 267: a merge is read as it stood at the merge, by the close of the issue the timeline names it the closer of.
    ("an issue an outsider reopened before a merge is read as closed at it", ISSUE_PY,
     '        return facts["state"] == "closed"\n', "        return True\n", ISSUE_TESTS),
    ("an issue an outsider reopened and closed again is read as open at a merge", ISSUE_PY,
     '        return facts["state"] == "closed"\n', "        return False\n", ISSUE_TESTS),
    ("an issue an outsider reopened in a merge's second is read as open at it", ISSUE_PY,
     'facts["reopened_last_at"] < when:', 'facts["reopened_last_at"] <= when:', ISSUE_TESTS),
    ("an issue closed in a merge's second is read as open at it", ISSUE_PY,
     '    if facts["closed_first_at"] is None or not facts["closed_first_at"] <= when:\n',
     '    if facts["closed_first_at"] is None or not facts["closed_first_at"] < when:\n', ISSUE_TESTS),
    # `item`, an issue or a linked pull request, with its control label events up to `when` alone: its labels as they
    # stood then.
    # Row 1: done. Issue 227, the Maintainer's ruling: a merge read while a person closed or held the issue is never
    # done, and the reason names the contradiction.
    ("a person's hands-off placed in the merge's second did not stand at it", ISSUE_PY,
     '                                    if ev["label"] in t.CONTROL_LABELS and ev["at"] <= when])\n',
     '                                    if ev["label"] in t.CONTROL_LABELS and ev["at"] < when])\n',
     MERGE_UNDER_STOP_TESTS),
    ("a label the Kernel does not read is read for its time", ISSUE_PY,
     'if ev["label"] in t.CONTROL_LABELS and ev["at"] <= when', 'if ev["at"] <= when', MERGE_UNDER_STOP_TESTS),
    # Whether a person removed the label `name` from `item` after `when`: only a person ends what a label holds, and a
    # removal in the second of `when` is read as before it.
    # Row 1: done. Issue 227, the Maintainer's ruling: a merge read while a person closed or held the issue is never
    # done, and the reason names the contradiction.
    ("a person's removal in the merge's second released the Hold that stood", ISSUE_PY,
     'ev["at"] > when and is_person(ev["by"])\n', 'ev["at"] >= when and is_person(ev["by"])\n', MERGE_UNDER_STOP_TESTS),
    ("a Hold an App took off after the merge was released", ISSUE_PY,
     'ev["at"] > when and is_person(ev["by"])\n', 'ev["at"] > when\n', MERGE_UNDER_STOP_TESTS),
    # The labels that held the issue itself when the merge at `when` landed and that no person has released since: a
    # Hold, whoever placed it, and hands-off anyone but a person placed.
    # Row 1: done. Issue 227, the Maintainer's ruling: a merge read while a person closed or held the issue is never
    # done, and the reason names the contradiction.
    ('a Hold placed after the merge holds it', ISSUE_PY, '    past = as_of(facts, when)\n    return [name', '    past = facts\n    return [name', MERGE_UNDER_STOP_TESTS),
    ('a Hold a person released since the merge holds it', ISSUE_PY, ' and not released_since(facts, name, when)]\n', ']\n', MERGE_UNDER_STOP_TESTS),
    # Issue 522: a platform close keeps the State a person set, not served or held, where the facts place it at the
    # merge; what carries no time leaves no terminal State.
    ('a Hold on a ready linked pull request stood at the merge', ISSUE_PY, '            if name in standing_labels(past) and not released_since(facts, name, when)]\n', '            if (name in standing_labels(past) or any(name in standing_labels(as_of(q, when)) for q in facts["linked"]))\n               and not released_since(facts, name, when)]\n', PLATFORM_CLOSE_TESTS),
    # Whether a person's hands-off stands on the issue or on its linked draft: the Factory never acts on it, and
    # leaves a queued item to merge under it.
    # Row 3: not served.
    ("a person's hands-off on an issue is not read", ISSUE_PY, 'for each, item in [(labels, facts)] + [(standing_labels(p), p) for p in drafts])', 'for each, item in [(standing_labels(p), p) for p in drafts])', ISSUE_TESTS),
    ("a person's hands-off on the linked draft is not read", ISSUE_PY, 'for each, item in [(labels, facts)] + [(standing_labels(p), p) for p in drafts])', 'for each, item in [(labels, facts)])', ISSUE_TESTS),
    # Whether a person's hands-off stood on the issue itself at `when`, by its label events' times, and no person has
    # removed it since: only a person ends it, and an App's removal ends nothing.
    # Issue 542: a linked draft is read as it stood at the merge that closed its issue (decision 0141).
    ("a draft's hands-off at the merge is passed", ISSUE_PY, '    return placed_by_a_person(standing_labels(past), past) and not released_since(facts, t.LABEL_HANDS_OFF, when)\n', '    return any(placed_by_a_person(standing_labels(as_of(q, when)), as_of(q, when)) for q in [facts] + facts["linked"])\n', ('tests.test_issue.Done.test_a_linked_drafts_labels_leave_a_done_issue_done',)),
    # Issue 522: a platform close keeps the State a person set, not served or held, where the facts place it at the
    # merge; what carries no time leaves no terminal State.
    ("a person's removal of hands-off since the merge ends nothing", ISSUE_PY, ' and not released_since(facts, t.LABEL_HANDS_OFF, when)\n', '\n', PLATFORM_CLOSE_TESTS),
    ("a person's hands-off placed after the merge keeps it", ISSUE_PY, '    past = as_of(facts, when)\n    return placed_by_a_person', '    past = facts\n    return placed_by_a_person', PLATFORM_CLOSE_TESTS),
    # The labels that hold the issue: a Hold, whoever placed it, and hands-off anyone but a person placed, on the
    # issue or on its linked draft.
    # Row 4: held.
    ("a Hold on the linked draft does not hold the issue", ISSUE_PY,
     "if name in labels or any(name in d for d in on_drafts)]", "if name in labels]", ISSUE_TESTS),
    # How the issue stands for the pull request the Factory opened for it (decision 0232): `closed` while GitHub says
    # so; `held` while a Hold stands on the issue, or hands-off anyone but a person placed; `open` else, a person's
    # hands-off among them (the Factory never acts under it, and a dequeue is an act); None where it cannot be read.
    # Decision 0232: a pull request the Factory opened stands with its issue, held while a person holds or has closed it.
    ('how an issue stands is read from a state GitHub does not give', 'kernel/issue.py',
     '    if not isinstance(facts, dict) or facts.get("state") not in ISSUE_STATES:\n        return None\n    if facts["state"] == "closed":\n',
     '    if not isinstance(facts, dict):\n        return None\n    if facts.get("state") == "closed":\n', STANDS_UNREAD),
    ('an issue closed stops nothing', 'kernel/issue.py',
     '    if facts["state"] == "closed":\n        return "closed"\n',
     '', STANDS_READ),
    ('an issue closed is read only from label events read whole', 'kernel/issue.py',
     '    if facts["state"] == "closed":\n        return "closed"\n',
     '    if facts["state"] == "closed" and readable_events(facts.get("label_events"), config):\n        return "closed"\n', STANDS_READ),
    ('label events read short are read for how an issue stands', 'kernel/issue.py',
     '    if not (isinstance(flags, dict) and flags.get("timeline") is True and readable_events(',
     '    if not (isinstance(flags, dict) and readable_events(', STANDS_UNREAD),
    ('a timeline flag of any truth reads as whole for how an issue stands', 'kernel/issue.py',
     '    if not (isinstance(flags, dict) and flags.get("timeline") is True and readable_events(',
     '    if not (isinstance(flags, dict) and flags.get("timeline") and readable_events(', STANDS_UNREAD),
    ('a label event that cannot be read whole is read for how an issue stands', 'kernel/issue.py',
     ' and readable_events(facts.get("label_events"), config)):\n        return None\n    labels = standing_labels(facts)\n',
     '):\n        return None\n    labels = standing_labels(facts)\n', STANDS_UNREAD),
    ("a person's hands-off on an issue stops its pull request", 'kernel/issue.py',
     '    if placed_by_a_person(labels, facts):\n        return t.ISSUE_OPEN\n',
     '', STANDS_READ),
    ("a person's hands-off on an issue is read from label events read short", 'kernel/issue.py',
     '    if not (isinstance(flags, dict) and flags.get("timeline") is True and readable_events(facts.get("label_events"), config)):\n        return None\n    labels = standing_labels(facts)\n    if placed_by_a_person(labels, facts):\n        return t.ISSUE_OPEN\n',
     '    labels = standing_labels(facts) if isinstance(facts.get("label_events"), list) and all(isinstance(ev, dict) and "by" in ev and isinstance(ev["by"], dict) for ev in facts["label_events"]) else {}\n    if labels and placed_by_a_person(labels, facts):\n        return t.ISSUE_OPEN\n    if not (isinstance(flags, dict) and flags.get("timeline") is True and readable_events(facts.get("label_events"), config)):\n        return None\n', STANDS_UNREAD),
    ('a Hold on an issue stops nothing', 'kernel/issue.py',
     '    return t.HELD if t.LABEL_HOLD in labels or t.LABEL_HANDS_OFF in labels else t.ISSUE_OPEN\n',
     '    return t.HELD if t.LABEL_HANDS_OFF in labels else t.ISSUE_OPEN\n', STANDS_READ),
    ('hands-off on an issue stops nothing', 'kernel/issue.py',
     '    return t.HELD if t.LABEL_HOLD in labels or t.LABEL_HANDS_OFF in labels else t.ISSUE_OPEN\n',
     '    return t.HELD if t.LABEL_HOLD in labels else t.ISSUE_OPEN\n', STANDS_READ),
    ('factory:admit on an issue holds its pull request', 'kernel/issue.py',
     '    return t.HELD if t.LABEL_HOLD in labels or t.LABEL_HANDS_OFF in labels else t.ISSUE_OPEN\n',
     '    return t.HELD if labels else t.ISSUE_OPEN\n', STANDS_READ),
    ('how an issue stands reads whether it is served', 'kernel/issue.py',
     '    labels = standing_labels(facts)\n    if placed_by_a_person(labels, facts):\n',
     '    labels = standing_labels(facts)\n    if not served(facts, config):\n        return t.ISSUE_OPEN\n    if placed_by_a_person(labels, facts):\n', ('tests.test_issue.Stands.test_no_row_of_the_issues_own_reading_is_read',)),
    # One issue's State, reason and evidence: what was read short or cannot be read is read first, a closed issue's
    # too, and a State that cannot be read is None.
    # What is read short or cannot be read, before row 1.
    ("an issue's lists read short are trusted", ISSUE_PY,
     "    gaps = [name for name in ISSUE_READ_IN_FULL if name in unread_lists(facts) or (name == \"timeline\" and bounded is not False)]\n",
     "    gaps = []\n", ISSUE_TESTS),
    ("an issue's unreadable state is trusted", ISSUE_PY,
     '    if facts.get("state") not in ISSUE_STATES or not readable_close(facts):\n', "    if False:\n", ISSUE_TESTS),
    ("an issue's unreadable author is trusted", ISSUE_PY,
     '    if not whole_actor(facts.get("author"), config):\n', "    if False:\n", ISSUE_TESTS),
    ("an issue's unreadable label event is trusted", ISSUE_PY,
     '    if not readable_events(facts.get("label_events"), config):\n', "    if False:\n", ISSUE_TESTS),
    ("an issue's unreadable label names are trusted", ISSUE_PY,
     '    if not readable_names(facts.get("label_names")):\n', "    if False:\n", ISSUE_TESTS),
    ("an issue's unreadable linked pull request is trusted", ISSUE_PY,
     ' and all(readable_link(p, config) for p in facts["linked"])):\n', "):\n", ISSUE_TESTS),
    ("an issue's unreadable life is trusted", ISSUE_PY,
     '    if not (is_time(facts.get("life_started_at")) and facts.get("reopened_last_by") in REOPENED_BY\n'
     "            and readable_reopening(facts)):\n", "    if False:\n", ISSUE_TESTS),
    ("an issue's unreadable content is trusted", ISSUE_PY,
     "    if not readable_content(facts):\n", "    if False:\n", ISSUE_TESTS),
    ("an issue's unreadable type is trusted", ISSUE_PY,
     "    if not readable_type(facts):\n", "    if False:\n", ISSUE_TESTS),
    ("an issues block that cannot be read is trusted", ISSUE_PY,
     "    if not readable_issues(config):\n", "    if False:\n", ISSUE_TESTS),
    # Row 1: done. Issue 227, the Maintainer's ruling: a merge read while a person closed or held the issue is never
    # done, and the reason names the contradiction.
    ("a linked merge is not done", ISSUE_PY, "    if merged:\n", "    if False:\n", ISSUE_TESTS),
    ("a merge after a person's close is done", ISSUE_PY,
     '        if facts["closed_first_at"] is not None and facts["closed_first_at"] < first:\n', "        if False:\n",
     MERGE_UNDER_STOP_TESTS),
    ("a close in the merge's second is a person's", ISSUE_PY,
     'facts["closed_first_at"] < first:', 'facts["closed_first_at"] <= first:', MERGE_UNDER_STOP_TESTS),
    ("a merge after an outsider's reopening is done", ISSUE_PY,
     '        if facts["reopened_last_by"] == "other" and facts["reopened_last_at"] <= first:\n', "        if False:\n",
     MERGE_UNDER_STOP_TESTS),
    ("an outsider's reopening after the merge is read as before it", ISSUE_PY,
     '"other" and facts["reopened_last_at"] <= first:', '"other":', MERGE_UNDER_STOP_TESTS),
    ('a merge while a Hold stands is done', ISSUE_PY, '        if stopped_before(facts, first) and not placed_by_a_person(standing_labels(past), past):\n', '        if False:\n', MERGE_UNDER_STOP_TESTS),
    ("a merge under a person's hands-off is a Hold", ISSUE_PY, '        if stopped_before(facts, first) and not placed_by_a_person(standing_labels(past), past):\n', '        if stopped_before(facts, first):\n', MERGE_UNDER_STOP_TESTS),
    ("a person's hands-off placed after the merge excuses the Hold that stood", ISSUE_PY, 'stopped_before(facts, first) and not placed_by_a_person(standing_labels(past), past):', 'stopped_before(facts, first) and not a_persons_hands_off(labels, facts, drafts):', MERGE_UNDER_STOP_TESTS),
    ("a person's hands-off lifted since the merge excuses nothing", ISSUE_PY, '        past = as_of(facts, first)\n        if hands_off_stood', '        past = facts\n        if hands_off_stood', MERGE_UNDER_STOP_TESTS),
    ("the last merge in the life is read instead of the first", ISSUE_PY,
     '        first = min(p["merged_at"] for p in merged)\n', '        first = max(p["merged_at"] for p in merged)\n',
     MERGE_UNDER_STOP_TESTS),
    ("an issue's close time is not read", ISSUE_PY,
     '    if facts.get("state") not in ISSUE_STATES or not readable_close(facts):\n',
     '    if facts.get("state") not in ISSUE_STATES:\n', CLOSE_TIME_TESTS),
    ("an issue's reopening time is not read", ISSUE_PY,
     "            and readable_reopening(facts)):\n", "            ):\n", CLOSE_TIME_TESTS),
    # Issue 970: row 1 reads no linked pull request's draft flag at the merge, as it stood or as it stands.
    ("row 1 holds an issue under a Hold on a pull request that was a draft at the merge", ISSUE_PY,
     '        if stopped_before(facts, first) and not placed_by_a_person(standing_labels(past), past):\n',
     '        if (stopped_before(facts, first) or any(t.LABEL_HOLD in standing_labels(as_of(p, first))\n'
     '                                                and ([e["action"] == "ready_for_review" for e in p["draft_events"] if e["at"] > first]\n'
     '                                                     + [p["draft"]])[0] for p in facts["linked"])) \\\n'
     '                and not placed_by_a_person(standing_labels(past), past):\n',
     ('tests.test_issue.Done.test_a_linked_drafts_labels_leave_a_done_issue_done',)),
    ("a person's hands-off on a linked draft at the merge excuses the issue's Hold", ISSUE_PY,
     '        if stopped_before(facts, first) and not placed_by_a_person(standing_labels(past), past):\n',
     '        if stopped_before(facts, first) and not any(placed_by_a_person(standing_labels(as_of(q, first)), as_of(q, first))\n'
     '                                                   for q in [facts] + [p for p in links if p["opened_at"] <= first]):\n',
     ("tests.test_issue.Done.test_a_merge_read_while_a_person_closed_or_held_the_issue_is_never_done",)),
    # Issue 551: a link by hand and a type change, each read whole with its time, and two links by hand before the
    # first merge's second leave the issue held (decision 0132's same second aside).
    ('two links by hand at the merge are not read', ISSUE_PY,
     '        if len(stood) > 1 and not placed_by_a_person(standing_labels(past), past):\n            return out(t.HELD, "merged_while_held", stood)\n', '',
     ('tests.test_issue.Done.test_two_links_by_hand_before_the_merge_leave_the_issue_held',)),
    ('two links by hand at the merge are read as before, in the exploration', ISSUE_PY,
     '        if len(stood) > 1 and not placed_by_a_person(standing_labels(past), past):\n            return out(t.HELD, "merged_while_held", stood)\n',
     '        if False:\n            return out(t.HELD, "merged_while_held", stood)\n',
     ('tests.test_transitions.AnyLifecycle.test_the_queues_merge_from_held_or_not_served_keeps_the_state',)),
    ('one link by hand is two at the merge', ISSUE_PY,
     '        if len(stood) > 1 and', '        if len(stood) > 0 and',
     ('tests.test_issue.Done.test_two_links_by_hand_before_the_merge_leave_the_issue_held',)),
    ('a pull request closed before the merge is a link at it', ISSUE_PY,
     '                 and not closed_before(p, first)]', '                 ]',
     ('tests.test_issue.Done.test_two_links_by_hand_before_the_merge_leave_the_issue_held',)),
    # Issue 672: a linked pull request's closes and reopenings, read whole, and a rival read as it stood at the merge.
    ("a rival's close is read as it stands now", ISSUE_PY,
     '                 and not closed_before(p, first)]', '                 and (p["closed_at"] is None or p["closed_at"] >= first)]',
     ('tests.test_issue.Done.test_two_links_by_hand_before_the_merge_leave_the_issue_held',)),
    ('an admission after the merge counts toward two links', ISSUE_PY,
     'if is_linked(as_of(p, first))', 'if is_linked(p)',
     ('tests.test_issue.Done.test_two_links_by_hand_before_the_merge_leave_the_issue_held',)),
    ('a link unlinked since the merge still holds', ISSUE_PY,
     '                 and not any(ev["action"] != CONNECTED and ev["at"] >= first for ev in p["link_events"])\n', '                 and True\n',
     ('tests.test_issue.Done.test_two_links_by_hand_before_the_merge_leave_the_issue_held',)),
    ('an unlinking in the merge\'s second leaves the link', ISSUE_PY,
     'ev["action"] != CONNECTED and ev["at"] >= first for ev in p["link_events"])', 'ev["action"] != CONNECTED and ev["at"] > first for ev in p["link_events"])',
     ('tests.test_issue.Done.test_two_links_by_hand_before_the_merge_leave_the_issue_held',)),
    ('a link made again after an unlinking since the merge holds again', ISSUE_PY,
     'and not any(ev["action"] != CONNECTED and ev["at"] >= first for ev in p["link_events"])', 'and p["link_events"][-1]["action"] == CONNECTED',
     ('tests.test_issue.Done.test_two_links_by_hand_before_the_merge_leave_the_issue_held',)),
    ('a pull request listed twice is read', ISSUE_PY,
     '    if len({p["number"] for p in facts["linked"]}) != len(facts["linked"]):\n        return out(None, "linked_unreadable", [])\n', '',
     ('tests.test_issue.Unreadable.test_an_unreadable_linked_pull_request_defers',)),
    ('a person\'s hands-off beside two links does not excuse them', ISSUE_PY,
     ' and not placed_by_a_person(standing_labels(past), past):\n            return out(t.HELD, "merged_while_held", stood)', ':\n            return out(t.HELD, "merged_while_held", stood)',
     ('tests.test_issue.Done.test_two_links_by_hand_before_the_merge_leave_the_issue_held',)),
    # Issue 552: a closing keyword's link stood at the merge where a span of it, as the passes saw it, covered the
    # merge's second; rows 4 to 7 read the links as they stand.
    ('a keyword link is not read at the merge', ISSUE_PY,
     ' or keyword_stood(p, first))\n',
     ')\n',
     ('tests.test_issue.Done.test_a_keyword_link_a_pass_saw_before_the_merge_is_a_link_at_it',)),
    ('an edited-out keyword still opens a link in rows 4 to 7', ISSUE_PY,
     'if p["open"] and linked_now(p)]',
     'if p["open"]]',
     ('tests.test_issue.Done.test_a_keyword_link_a_pass_saw_before_the_merge_is_a_link_at_it',)),
    ('an unlinking since the merge releases a keyword link too', ISSUE_PY,
     '                 and (linked_by_hand_before(p, first)\n                      and not any(ev["action"] != CONNECTED and ev["at"] >= first for ev in p["link_events"])\n                      or keyword_stood(p, first))\n',
     '                 and (linked_by_hand_before(p, first) or keyword_stood(p, first))\n                 and not any(ev["action"] != CONNECTED and ev["at"] >= first for ev in p["link_events"])\n',
     ('tests.test_issue.Done.test_a_keyword_link_a_pass_saw_before_the_merge_is_a_link_at_it',)),
    # Issue 552, ruling (2) (a): a person's close of a rival, its event the lag after the merge's second, releases the
    # hold, for good.
    ("a person's close of the rival after the merge releases nothing", ISSUE_PY,
     '\n                 and not closed_by_a_person_after(p, first, config)', '',
     ('tests.test_issue.Done.test_a_persons_close_of_the_rival_after_the_merge_releases_the_hold',)),
    # Issue 522: a platform close keeps the State a person set, not served or held, where the facts place it at the
    # merge; what carries no time leaves no terminal State.
    ("a person's hands-off at the merge is passed", ISSUE_PY,
     "        if hands_off_stood(facts, first):\n", "        if False:\n", PLATFORM_CLOSE_TESTS),
    ("the Consumer entry is read at the merge as it stands now", ISSUE_PY,
     "        if hands_off_stood(facts, first):\n",
     "        if not served(facts, config):\n            return out(t.NOT_SERVED, \"left_out\", [])\n"
     "        if hands_off_stood(facts, first):\n",
     ("tests.test_issue.Done.test_a_done_issue_stays_done_whatever_changes_after_the_merge_that_carries_no_time",)),
    ("an issue left out under a person's hands-off at the merge is quiet", ISSUE_PY,
     '            return out(t.NOT_SERVED, "merged_while_hands_off", merges)\n',
     '            if not served(facts, config):\n                return out(t.NOT_SERVED, "left_out", [])\n'
     '            return out(t.NOT_SERVED, "merged_while_hands_off", merges)\n', PLATFORM_CLOSE_TESTS),
    ("an issue left out under a Hold at the merge is quiet", ISSUE_PY,
     '            return out(t.HELD, "merged_while_held", merges)\n',
     '            if not served(facts, config):\n                return out(t.NOT_SERVED, "left_out", [])\n'
     '            return out(t.HELD, "merged_while_held", merges)\n', PLATFORM_CLOSE_TESTS),
    ("issues turned off, or the entry's date moved, is read at the merge", ISSUE_PY,
     "        if hands_off_stood(facts, first):\n",
     "        start = config[\"issues\"][\"served_from\"]\n"
     "        if not is_time(start) or facts[\"life_started_at\"] < start:\n"
     "            return out(t.NOT_SERVED, \"left_out\", [])\n"
     "        if hands_off_stood(facts, first):\n",
     ("tests.test_issue.Done.test_a_done_issue_stays_done_whatever_changes_after_the_merge_that_carries_no_time",)),
    ("a left-out label or type is read at the merge as it stands now", ISSUE_PY,
     "        if hands_off_stood(facts, first):\n",
     "        if facts[\"type\"] in config[\"issues\"][\"left_out_types\"] or any(\n"
     "                n in config[\"issues\"][\"left_out_labels\"] for n in facts[\"label_names\"]):\n"
     "            return out(t.NOT_SERVED, \"left_out\", [])\n"
     "        if hands_off_stood(facts, first):\n",
     ("tests.test_issue.Done.test_a_done_issue_stays_done_whatever_changes_after_the_merge_that_carries_no_time",)),
    ("two links at the merge are read from the links as they stand now", ISSUE_PY,
     "            return out(t.HELD, \"merged_while_held\", stood)\n        # Done only where",
     "            return out(t.HELD, \"merged_while_held\", stood)\n"
     "        if any(p[\"opened_at\"] <= first and p[\"merged_at\"] != first for p in links):\n"
     "            return out(t.HELD, \"merged_while_held\", merges)\n        # Done only where",
     ("tests.test_issue.Done.test_a_done_issue_stays_done_whatever_changes_after_the_merge_that_carries_no_time",)),
    ("an empty merge is done", ISSUE_PY,
     'if p["merged_at"] is not None and not p["empty"] and', 'if p["merged_at"] is not None and', ISSUE_TESTS),
    ("a merge in an earlier life is done", ISSUE_PY,
     ' and p["merged_at"] >= facts["life_started_at"]]', "]", ISSUE_TESTS),
    ("a merge at the start of a life is not done", ISSUE_PY,
     'p["merged_at"] >= facts["life_started_at"]', 'p["merged_at"] > facts["life_started_at"]', ISSUE_TESTS),
    # Row 2: declined.
    ("a closed issue is not declined", ISSUE_PY,
     '    if facts["state"] != "open":\n', "    if False:\n", ISSUE_TESTS),
    ("a reopening by anyone begins a life", ISSUE_PY,
     '    if facts["reopened_last_by"] == "other":\n', "    if False:\n", ISSUE_TESTS),
    # Row 3: not served.
    ("an issue the Consumer entry leaves out is served", ISSUE_PY,
     "    # Row 3.\n    if not served(facts, config):\n", "    # Row 3.\n    if False:\n", ISSUE_TESTS),
    # Row 4: held.
    ("a Hold does not hold an issue", ISSUE_PY, "    if stops:\n", "    if False:\n", ISSUE_TESTS),
    ("two linked pull requests open do not hold the issue", ISSUE_PY,
     "    if len(open_links) > 1:\n", "    if False:\n", ISSUE_TESTS),
    # Row 5, and accepted.
    ("an issue that is not accepted moves on", ISSUE_PY,
     "    if not accepted(facts, runs, config):\n", "    if False:\n", ISSUE_TESTS),
    ("acceptance that lapsed after work began is not told apart", ISSUE_PY,
     '"acceptance_lapsed" if work_began(facts, links, config) else "not_accepted"', '"not_accepted"', ISSUE_TESTS),
    # Rows 6 to 10.
    ("a linked pull request ready for review is not in review", ISSUE_PY,
     '    if open_links and not open_links[0]["draft"]:\n', "    if False:\n", ISSUE_TESTS),
    ("a linked draft is not in progress", ISSUE_PY, "    if open_links:\n", "    if False:\n", ISSUE_TESTS),
    ("an opening Run does not hold the issue", ISSUE_PY,
     "    if any(r[\"intent\"] == OPENING for r in in_progress(runs_on(runs, facts))):\n", "    if False:\n",
     ISSUE_TESTS),
    ("any Run in progress holds the issue as an opening Run would", ISSUE_PY,
     'r["intent"] == OPENING for r in', "True for r in", ISSUE_TESTS),
    ("an opening Run that ended still holds the issue", ISSUE_PY,
     "for r in in_progress(runs_on(runs, facts))", "for r in runs_on(runs, facts)", ISSUE_TESTS),
    ("factory:ready does not make an issue ready", ISSUE_PY,
     "    if counts(facts, runs, config, LABEL_READY):\n", "    if False:\n", ISSUE_TESTS),
    ("factory:triage does not put an issue in triage", ISSUE_PY,
     "    if counts(facts, runs, config, LABEL_TRIAGE):\n", "    if False:\n", ISSUE_TESTS),
    ("an accepted issue with no label is not new", ISSUE_PY,
     '    return out(NEW, "acceptance_due", [])', '    return out(TRIAGE, "acceptance_due", [])', ISSUE_TESTS),
    # Issue 267: a merge is read as it stood at the merge, by the close of the issue the timeline names it the closer of.
    ("a merge is read from the references as they stand now", ISSUE_PY,
     '    merged = [p for p in in_life if p["closed_issue_at"] is not None or closed_at(facts, p["merged_at"])]\n',
     '    merged = in_life\n', ISSUE_TESTS),
    ("a merge that closed nothing while the issue stood open counts", ISSUE_PY,
     '    merged = [p for p in in_life if p["closed_issue_at"] is not None or closed_at(facts, p["merged_at"])]\n',
     '    merged = [p for p in in_life if p["closed_issue_at"] is not None or facts["closed_first_at"] is not None]\n',
     ISSUE_TESTS),
    ("a first merge that closed nothing is done", ISSUE_PY,
     '        if all(p["closed_issue_at"] is None for p in merged if p["merged_at"] == first):\n', "        if False:\n",
     ISSUE_TESTS),
    ("an open issue in the close's lag is read past", ISSUE_PY,
     "        if closing:\n", "        if False:\n", ISSUE_TESTS),
    ("an open issue read at the lag's limit still waits", ISSUE_PY,
     'seconds(facts["read_at"]) - seconds(p["merged_at"]) < lag]', 'seconds(facts["read_at"]) - seconds(p["merged_at"]) <= lag]',
     ISSUE_TESTS),
    ("a closed issue waits in the close's lag", ISSUE_PY,
     '    if in_life and facts["state"] == "open":\n', "    if in_life:\n", ISSUE_TESTS),
    ("a lag that is no whole number of seconds is read", ISSUE_PY,
     "        if not (type(lag) is int and lag >= 1):\n", "        if not isinstance(lag, (int, float)):\n", ISSUE_TESTS),
    ("a lag of no seconds is read", ISSUE_PY, "type(lag) is int and lag >= 1", "type(lag) is int and lag >= 0",
     ISSUE_TESTS),
    ("a read before the merge is read past", ISSUE_PY,
     'seconds(facts["read_at"]) - seconds(p["merged_at"]) < lag]',
     'abs(seconds(facts["read_at"]) - seconds(p["merged_at"])) < lag]', ISSUE_TESTS),
    ("a first merge beside one that closed the issue is the contradiction", ISSUE_PY,
     '        if all(p["closed_issue_at"] is None for p in merged if p["merged_at"] == first):\n',
     '        if any(p["closed_issue_at"] is None for p in merged if p["merged_at"] == first):\n', ISSUE_TESTS),
    ("a read time that cannot be read is taken", ISSUE_PY,
     '        if not is_time(facts.get("read_at")):\n            return out(None, "linked_unreadable", [])\n', "",
     ISSUE_TESTS),
    # Issue 280: an outsider's merge never makes an issue done.
    ("an admitted outsider's merge makes the issue done", ISSUE_PY,
     '        if any(p["class"] != "outside" for p in closers):\n', '        if closers:\n', ISSUE_TESTS),
    ("an outsider's merge reads as any other close", ISSUE_PY,
     '        return out(DECLINED, "closed_by_outsider_merge", [str(p["number"]) for p in merged if p["class"] == "outside"])\n', '        return out(DECLINED, "closed", [])\n', ISSUE_TESTS),
    ("an outsider's merge that closed nothing is named", ISSUE_PY,
     'closers = [p for p in merged if p["merged_at"] == first and p["closed_issue_at"] is not None]', 'closers = [p for p in merged if p["merged_at"] == first]', ISSUE_TESTS),
    # Decision 0234: an issue's timeline and its linked pull requests' are read to a bound, and past it the issue defers on
    # its own code and calls a person.
    ("a timeline past the port's bound defers as any short one", 'kernel/issue.py',
     '    if bounded is True:\n        return out(None, "timeline_bounded", ["timeline"])\n', '', F849_KERNEL),
    ("a bound flag of any truth is a bound", 'kernel/issue.py',
     '    if bounded is True:\n', '    if bounded:\n', F849_KERNEL),
    ("a bound flag that cannot be read is read as within the bound", 'kernel/issue.py',
     ' or (name == "timeline" and bounded is not False)]', ']', F849_KERNEL),
    ("only a cut of the issue's own timeline is a bound", 'kernel/issue.py',
     '    if bounded is True:\n', '    if bounded is True and "timeline" in unread_lists(facts):\n', F849_KERNEL),
    # The owed Muse reads of issues 608 and 626's changes: a Run in the approval's own second, the records always given,
    # and the plan's heads placed by heads_place.
    ("a broken chain defers as any short list", 'kernel/issue.py',
     '    if facts.get("spans_broken") is True:\n        return out(None, "spans_broken", ["linked"])\n', '', ('tests.test_issue.Unreadable.test_a_chain_of_spans_the_records_broke_defers_on_its_own_code_and_calls_a_person', 'tests.test_adapters.KeywordSpans.test_a_record_that_left_the_issue_out_by_its_budget_is_passed_over_for_it_alone', 'tests.test_adapters.Linked.test_a_chain_of_spans_the_records_broke_while_something_names_the_issue_is_said')),
    ("a break defers only beside a linked list read short", 'kernel/issue.py',
     'if facts.get("spans_broken") is True:', 'if facts.get("spans_broken") is True and facts["complete"]["linked"] is False:', F849_BROKEN),
    ("a break flag of any truth is a break", 'kernel/issue.py',
     'if facts.get("spans_broken") is True:', 'if facts.get("spans_broken"):', F849_BROKEN),
    ("a broken chain is read before a cut read", 'kernel/issue.py',
     '    if bounded is True:\n        return out(None, "timeline_bounded", ["timeline"])\n', '    if bounded is True and facts.get("spans_broken") is not True:\n        return out(None, "timeline_bounded", ["timeline"])\n', F849_BROKEN),
    # Who an issue's Decision calls: nobody for an unreadable fact that needs no person, working while a Run is in
    # flight, a person for a reason that needs one, nobody for a quiet State or reason, else ready.
    # What is admitted on an issue (decision 0031). Its outcomes, and who is called.
    ("an issue's reason that needs a person calls nobody", ISSUE_PY,
     "    if reason in NEEDS_YOU_REASONS:\n        return t.NEEDS_YOU\n", "", ISSUE_TESTS),
    ("an issue's Run in flight is not told apart", ISSUE_PY, "    if working:\n        return t.WORKING\n", "",
     ISSUE_TESTS),
    ("an issue nobody accepted calls attention", ISSUE_PY,
     "    if state in QUIET_STATES or reason in QUIET_REASONS:\n", "    if state in QUIET_STATES:\n", ISSUE_TESTS),
    ("an issue at an end calls attention", ISSUE_PY,
     "    if state in QUIET_STATES or reason in QUIET_REASONS:\n", "    if reason in QUIET_REASONS:\n", ISSUE_TESTS),
    ("an issue's unreadable configuration calls nobody", ISSUE_PY,
     "    if state is None and reason not in NEEDS_YOU_REASONS:\n", "    if state is None:\n", ISSUE_TESTS),
    # The latest comment of each Factory App that commented: its App's name, and when.
    # What steers admission, read whole.
    ("a role comment's time is not read", ISSUE_PY,
     'c["by"] != "" and is_time(c.get("at"))', 'c["by"] != ""', ISSUE_TESTS),
    ("a role comment's App is not read", ISSUE_PY,
     'isinstance(c.get("by"), str) and c["by"] != "" and ', "", ISSUE_TESTS),
    # When a person with write access last acted, and last commented: a time, or null where none has.
    # What steers admission, read whole.
    ("a writer's time left out is read as none", ISSUE_PY,
     'facts.get(name, "") is None', "facts.get(name) is None", ISSUE_TESTS),
    # Whether the issues port told the next opening's branch: `complete.branch` exactly true.
    # The next opening's branch, told as a commit, as no branch, or not told (decision 0242, issue 1059).
    ("a branch told by any word that is not false", ISSUE_PY,
     'return isinstance(flags, dict) and flags.get("branch") is True\n', 'return isinstance(flags, dict) and bool(flags.get("branch"))\n',
     ("tests.test_issue.Opening.test_the_work_branch_is_read_as_a_commit_as_no_branch_or_not_told_and_only_no_branch_carries_a_base",)),
    # The head of the branch the next opening Run would push to, told: a commit's whole sha, or null while that branch
    # does not exist.
    # In ready: the opening Run, from a statement on an outsider's issue, for its branch head.
    ("a branch head that is no whole sha is read", ISSUE_PY,
     '        or is_commit(facts["branch_head"]) and type(',
     '        or isinstance(facts["branch_head"], str) and facts["branch_head"] != "" and type(',
     ("tests.test_issue.Opening.test_an_unreadable_branch_head_defers_the_opening_run_alone",)),
    # The next opening's branch, told as a commit, as no branch, or not told (decision 0242, issue 1059).
    ("an unread branch head is read as no branch", ISSUE_PY,
     '    return branch_told(facts) and "branch_head" in facts and (\n', '    return "branch_head" in facts and (\n',
     ("tests.test_issue.Opening.test_the_work_branch_is_read_as_a_commit_as_no_branch_or_not_told_and_only_no_branch_carries_a_base",)),
    # A head no opening Run of the issue recorded pushing holds the issue for a person (the head match, 2026-11-25).
    ("a push told of no branch is read", ISSUE_PY,
     'facts["branch_head"] is None and facts.get("branch_pushed") is None\n', 'facts["branch_head"] is None\n', HEAD_HOLD),
    ("a head is told without whether it was pushed", ISSUE_PY,
     ' and type(facts.get("branch_pushed")) is bool)', ')', HEAD_HOLD),
    # Whether the Factory's draft's own head was told: its commit's whole sha, on a work branch of issue `number`,
    # read with the draft from this repo (`adapters/draft_checks.head`); anything else is not (issue 1059).
    # The implementing Run is admitted at its draft's own head, never the next opening's branch (issue 1059).
    ("a draft head that is no whole sha is read", ISSUE_PY,
     'and is_commit(head.get("sha")) and', 'and isinstance(head.get("sha"), str) and', WORK_TOLD),
    ("a draft head with no branch is read", ISSUE_PY, 'and work_branch_of(head.get("ref"), number)\n', '\n', WORK_TOLD),
    # Whether `ref` is a work branch of issue `number`, as terms.py's WORK_BRANCH spells one: the prefix, the issue, a
    # dash and the count, each a whole number from 1 with no leading zero (decision 0068).
    # The implementing Run is admitted at its draft's own head, never the next opening's branch (issue 1059).
    ("a draft's branch of another issue is read", ISSUE_PY, '    return issue == str(number) and all(', '    return all(', WORK_TOLD),
    ("a draft's count of any letters is read", ISSUE_PY, ' and all(c in t.DIGITS for c in p) for p in (issue, count))',
     ' for p in (issue, count))', WORK_TOLD),
    ("a draft's count with a leading zero is read", ISSUE_PY, 'p != "" and p[0] != "0" and all(', 'p != "" and all(', WORK_TOLD),
    ("a draft's branch with no count is read", ISSUE_PY, 'all(p != "" and p[0] != "0"', 'all(p == "" or p[0] != "0"', WORK_TOLD),
    ("a draft's branch of any prefix is read", ISSUE_PY,
     'if not (isinstance(ref, str) and ref.startswith(t.WORK_PREFIX)):', 'if not isinstance(ref, str):', WORK_TOLD),
    # A commit's whole name, as GitHub writes it: forty lowercase hex digits, and no branch's or tag's name.
    # In ready: the opening Run, from a statement on an outsider's issue, for its branch head.
    ("a branch head not as long as a commit's name is read", ISSUE_PY,
     "isinstance(value, str) and len(value) == len(COMMIT_SHAPE) and all(", "isinstance(value, str) and all(", ISSUE_TESTS),
    ("a branch head of other characters than a commit's name is read", ISSUE_PY,
     " and all(c in t.HEX_DIGITS for c in value)\n", "\n", ISSUE_TESTS),
    # The default branch's head as the pass read it, the commit an opening Run reads and lands its one commit on: a
    # commit's whole name, and no branch's or tag's, which would name another commit tomorrow.
    # Issue 838: where the branch does not exist, the opening Run is admitted for the commit it lands on.
    ("a base that is not as long as a commit's name is read", ISSUE_PY,
     "isinstance(base, str) and len(base) == len(COMMIT_SHAPE) and all(", "isinstance(base, str) and all(",
     ("tests.test_issue.Opening.test_the_opening_run_of_a_branch_that_does_not_exist_is_admitted_for_the_commit_it_lands_on",)),
    ("a base that is no text is read", ISSUE_PY,
     "isinstance(base, str) and len(base) == len(COMMIT_SHAPE)", "len(base) == len(COMMIT_SHAPE)",
     ("tests.test_issue.Opening.test_the_opening_run_of_a_branch_that_does_not_exist_is_admitted_for_the_commit_it_lands_on",)),
    ("a base of other characters than a commit's name is read", ISSUE_PY,
     " and all(c in t.HEX_DIGITS for c in base)\n", "\n",
     ("tests.test_issue.Opening.test_the_opening_run_of_a_branch_that_does_not_exist_is_admitted_for_the_commit_it_lands_on",)),
    # Whether `issues.intents` can be read whole: each Intent named, and mapped to null, which admits nothing, or to a
    # Role and its App, each a name.
    # Carbon's read of #827: the other sides of the implementing rule, and its dormancy.
    ("an Intent left out of the Intents is read", ISSUE_PY,
     "    if not (isinstance(intents, dict) and all(name in intents for name in INTENTS)):\n",
     "    if not isinstance(intents, dict):\n", ISSUE_TESTS),
    ("an Intent's Role or App may be any value", ISSUE_PY,
     'isinstance(intents[name].get(key), str) and intents[name][key] != ""', "True", ISSUE_TESTS),
    ("an Intent may be mapped to anything", ISSUE_PY,
     "(isinstance(intents[name], dict) and all(", "(all(", ISSUE_TESTS),
    # Whether two Intents name one Role: the readiness Role would judge its own investigation.
    # Carbon's read of #827: the other sides of the implementing rule, and its dormancy.
    ("an Intent that is null shares a Role", ISSUE_PY,
     'roles = [intents[name]["role"] for name in INTENTS if intents[name] is not None]',
     'roles = [intents[name]["role"] for name in INTENTS]', ISSUE_TESTS),
    # Whether two Intents name one App: one Role's comment would then be read as another's, the investigation's as the
    # verdict, or the opening Role's as the statement.
    # Carbon's read of #827: the other sides of the implementing rule, and its dormancy.
    ("an Intent that is null shares an App", ISSUE_PY,
     'apps = [intents[name]["app"] for name in INTENTS if intents[name] is not None]',
     'apps = [intents[name]["app"] for name in INTENTS]', ISSUE_TESTS),
    # The linked pull requests that closed in the issue's present life without being done, since a person last removed
    # factory:hold from it: only that removal, or a new life, resets the count (I-43).
    # Unmerged closes past their bound place a Hold (I-43).
    ("a close in an earlier life is counted", ISSUE_PY,
     '    since = max([facts["life_started_at"]] + released)\n', '    since = max([""] + released)\n', ISSUE_TESTS),
    ("a close at the start of a life or a release is not counted", ISSUE_PY,
     'p["closed_at"] >= since]', 'p["closed_at"] > since]', ISSUE_TESTS),
    ("a person's release of the Hold resets no count", ISSUE_PY,
     '[facts["life_started_at"]] + released)', '[facts["life_started_at"]])', ISSUE_TESTS),
    ("anyone's removal of the Hold resets the count", ISSUE_PY,
     'if ev["label"] == t.LABEL_HOLD and ev["action"] == "unlabeled" and is_person(ev["by"])]',
     'if ev["label"] == t.LABEL_HOLD and ev["action"] == "unlabeled"]', ISSUE_TESTS),
    ("a pull request that is not linked counts as a close", ISSUE_PY,
     '            if is_linked(p) and not p["open"]', '            if not p["open"]', ISSUE_TESTS),
    ("an open pull request counts as a close", ISSUE_PY,
     'if is_linked(p) and not p["open"] and p["closed_at"]', 'if is_linked(p) and p["closed_at"]', ISSUE_TESTS),
    # factory:ready or factory:triage, if it stands on an issue in new, triage or ready and does not count: what
    # people see is then what the Kernel reads (I-17).
    # A label that stands and does not count is removed (I-17).
    ("a label is removed once work is linked", ISSUE_PY,
     '    if state not in KEPT or reason == "acceptance_lapsed":\n', '    if reason == "acceptance_lapsed":\n',
     ISSUE_TESTS),
    ("a label is removed while acceptance has lapsed", ISSUE_PY,
     '    if state not in KEPT or reason == "acceptance_lapsed":\n', "    if state not in KEPT:\n", ISSUE_TESTS),
    ("a person's label is removed", ISSUE_PY,
     ' and not any(is_person(ev["by"]) for ev in adds)', "", ISSUE_TESTS),
    ("a person's label tied in its second with another's is removed", ISSUE_PY,
     'not any(is_person(ev["by"]) for ev in adds)', 'not all(is_person(ev["by"]) for ev in adds)', ISSUE_TESTS),
    ("a label that counts is removed", ISSUE_PY,
     " and not counts(facts, runs, config, name):", ":", ISSUE_TESTS),
    ("a label already gone is removed", ISSUE_PY,
     "        if adds and not any(", "        if not any(", ISSUE_TESTS),
    ("factory:ready is never removed", ISSUE_PY,
     "    for name in (LABEL_READY, LABEL_TRIAGE):\n        adds = latest_adds",
     "    for name in (LABEL_TRIAGE,):\n        adds = latest_adds", ISSUE_TESTS),
    ("factory:triage is never removed", ISSUE_PY,
     "    for name in (LABEL_READY, LABEL_TRIAGE):\n        adds = latest_adds",
     "    for name in (LABEL_READY,):\n        adds = latest_adds", ISSUE_TESTS),
    # Whether a person removed `name` since the content last changed: the Factory never adds it again for this content
    # (I-40).
    # Acceptance, at row 10.
    ("anyone's removal of a label overrules the Factory", ISSUE_PY,
     ' and is_person(ev["by"])\n               and ev["at"] >= facts["content_changed_at"]',
     '\n               and ev["at"] >= facts["content_changed_at"]', ISSUE_TESTS),
    ("a removal before the content changed overrules the Factory", ISSUE_PY,
     'and ev["at"] >= facts["content_changed_at"] for ev in', "for ev in", ISSUE_TESTS),
    ("a removal at the edit does not overrule the Factory", ISSUE_PY,
     'ev["at"] >= facts["content_changed_at"] for ev in', 'ev["at"] > facts["content_changed_at"] for ev in',
     ISSUE_TESTS),
    # When the investigation became current, or None if it is not.
    # In triage: an investigation unless it is current, then a verdict unless one stands.
    ("another Role's investigation is current", ISSUE_PY,
     '\n    kept = [r for r in mine if r["intent"] == INVESTIGATE and r["role"] == who["role"]]',
     '\n    kept = [r for r in mine if r["intent"] == INVESTIGATE]', ISSUE_TESTS),
    ("another Intent's Run investigates", ISSUE_PY,
     '\n    kept = [r for r in mine if r["intent"] == INVESTIGATE and r["role"] == who["role"]]',
     '\n    kept = [r for r in mine if r["role"] == who["role"]]', ISSUE_TESTS),
    ("a failed investigation is current", ISSUE_PY,
     'r["conclusion"] == "success" and r["content_id"] == facts["content_id"]]',
     'r["content_id"] == facts["content_id"]]', ISSUE_TESTS),
    ("an investigation of other content is current", ISSUE_PY,
     'r["conclusion"] == "success" and r["content_id"] == facts["content_id"]]', 'r["conclusion"] == "success"]',
     ISSUE_TESTS),
    ("an investigating App's comment from before the edit stands in", ISSUE_PY,
     'c["by"] == who["app"] and c["at"] > facts["content_changed_at"]]', 'c["by"] == who["app"]]', ISSUE_TESTS),
    ("an investigating App's comment at the edit stands in", ISSUE_PY,
     'c["at"] > facts["content_changed_at"]]', 'c["at"] >= facts["content_changed_at"]]', ISSUE_TESTS),
    ("another App's comment stands in for the investigation", ISSUE_PY,
     'if c["by"] == who["app"] and c["at"] > facts', "if c[\"at\"] > facts", ISSUE_TESTS),
    ("an investigation before a writer acted is current", ISSUE_PY,
     "    times = [when for when in times if mark is None or when > mark]\n",
     "    times = [when for when in times]\n", ISSUE_TESTS),
    ("an investigation in the second a writer acted is current", ISSUE_PY,
     "if mark is None or when > mark]", "if mark is None or when >= mark]", ISSUE_TESTS),
    ("with no writer's action nothing is current", ISSUE_PY,
     "if mark is None or when > mark]", "if mark is not None and when > mark]", ISSUE_TESTS),
    ("an investigating App's comment stands in while a record of its Runs is kept", ISSUE_PY,
     "    if not kept:\n        times = [c[\"at\"] for c", "    if True:\n        times += [c[\"at\"] for c", ISSUE_TESTS),
    ("the latest sign of the investigation is read, not the first", ISSUE_PY,
     "    return min(times) if times else None\n", "    return max(times) if times else None\n", ISSUE_TESTS),
    # Issue 836, decision 0231: no issue rule reads when a Run's jobs began, so the records port asks no issue's Run.
    ("an investigation is current from when its Run's jobs began", 'kernel/issue.py',
     '    times = [r["started_at"] for r in kept\n',
     '    times = [(r["began_at"] if r.get("began_at") else r["started_at"]) for r in kept\n', ('tests.test_issue.RunStarts.test_an_issues_decision_is_the_same_whatever_began_at_its_runs_carry',)),
    # Whether the readiness Role has given its verdict on this content since the investigation: a Run that completed
    # successfully, or once every record of its readiness Runs has expired, its App's factory:ready or its comment,
    # from then or later.
    # In triage: an investigation unless it is current, then a verdict unless one stands.
    ("another Role's verdict stands", ISSUE_PY,
     'r["intent"] == JUDGE_READINESS and r["role"] == who["role"]', 'r["intent"] == JUDGE_READINESS', ISSUE_TESTS),
    ("another Intent's Run is a verdict", ISSUE_PY,
     'r["intent"] == JUDGE_READINESS and r["role"] == who["role"]', 'r["role"] == who["role"]', ISSUE_TESTS),
    ("the readiness App's label or comment stands in while a record of its Runs is kept", ISSUE_PY,
     "    if kept:\n", "    if False:\n", ISSUE_TESTS),
    ("a failed verdict stands", ISSUE_PY,
     'r["conclusion"] == "success" and r["content_id"] == facts["content_id"] and r["started_at"] >= since',
     'r["content_id"] == facts["content_id"] and r["started_at"] >= since', ISSUE_TESTS),
    ("a verdict on other content stands", ISSUE_PY,
     'r["conclusion"] == "success" and r["content_id"] == facts["content_id"] and r["started_at"] >= since',
     'r["conclusion"] == "success" and r["started_at"] >= since', ISSUE_TESTS),
    ("a verdict from before the investigation stands", ISSUE_PY,
     ' and r["started_at"] >= since\n', "\n", ISSUE_TESTS),
    ("a verdict in the second of the investigation does not stand", ISSUE_PY,
     'r["started_at"] >= since', 'r["started_at"] > since', ISSUE_TESTS),
    ("the readiness App's label does not stand in", ISSUE_PY,
     '    if any(ev["label"] == LABEL_READY and ev["action"] == "labeled"',
     '    if False and any(ev["label"] == LABEL_READY and ev["action"] == "labeled"', ISSUE_TESTS),
    ("a removal stands in for a verdict", ISSUE_PY,
     'ev["label"] == LABEL_READY and ev["action"] == "labeled" and ev["by"]["kind"]',
     'ev["label"] == LABEL_READY and ev["by"]["kind"]', ISSUE_TESTS),
    ("a person named as the readiness App gives its verdict", ISSUE_PY,
     ' and ev["by"]["kind"] in APP_KINDS\n           and ev["by"]["name"]', '\n           and ev["by"]["name"]',
     ISSUE_TESTS),
    ("another App's label stands in for a verdict", ISSUE_PY,
     '           and ev["by"]["name"] == who["app"] and ev["at"] >= since', '           and ev["at"] >= since',
     ISSUE_TESTS),
    ("a label from before the investigation stands in", ISSUE_PY,
     'ev["by"]["name"] == who["app"] and ev["at"] >= since for ev', 'ev["by"]["name"] == who["app"] for ev',
     ISSUE_TESTS),
    ("the readiness App's comment does not stand in", ISSUE_PY,
     '    return any(c["by"] == who["app"] and c["at"] >= since for c in facts["role_comments"])\n',
     "    return False\n", ISSUE_TESTS),
    ("a comment from before the investigation stands in", ISSUE_PY,
     'c["by"] == who["app"] and c["at"] >= since for c', 'c["by"] == who["app"] for c', ISSUE_TESTS),
    ("the readiness App's comment in the second of the investigation does not stand in", ISSUE_PY,
     'c["by"] == who["app"] and c["at"] >= since for c', 'c["by"] == who["app"] and c["at"] > since for c',
     ISSUE_TESTS),
    ("another App's comment stands in for a verdict", ISSUE_PY,
     'any(c["by"] == who["app"] and c["at"] >= since for c', 'any(c["at"] >= since for c', ISSUE_TESTS),
    # Issue 1025: each stage of a pass is timed in the log alone.
    ("the queue App's factory:ready stands in for the readiness verdict", 'kernel/issue.py',
     ' and ev["by"]["kind"] in APP_KINDS\n           and ev["by"]["name"] == who["app"]',
     ' and ev["by"]["kind"] in ("app", "lens", "queue")\n           and ev["by"]["name"] == who["app"]',
     ('tests.test_issue.Investigation.test_once_its_record_has_expired_the_readiness_apps_label_or_comment_stands_in',)),
    # Issue 836, decision 0231: no issue rule reads when a Run's jobs began, so the records port asks no issue's Run.
    ("a verdict is since the investigation by when its Run's jobs began", 'kernel/issue.py',
     'and r["started_at"] >= since\n',
     'and (r["began_at"] if r.get("began_at") else r["started_at"]) >= since\n', ('tests.test_issue.RunStarts.test_an_issues_decision_is_the_same_whatever_began_at_its_runs_carry',)),
    # Whether the work has a statement the opening Run may be given in place of an outsider's text: the investigating
    # App's comment, or a comment by a person with write access, made after the content last changed.
    # In ready: the opening Run, from a statement on an outsider's issue, for its branch head.
    ("a person's own issue needs a statement", ISSUE_PY,
     '    if is_person(facts["author"]):\n        return True\n', "", ISSUE_TESTS),
    ("an investigating App's comment from before the edit is a statement", ISSUE_PY,
     'c["by"] == who["app"] and c["at"] > changed for c', 'c["by"] == who["app"] for c', ISSUE_TESTS),
    ("another App's comment is a statement", ISSUE_PY,
     'any(c["by"] == who["app"] and c["at"] > changed', 'any(c["at"] > changed', ISSUE_TESTS),
    ("an App's comment is a statement with no investigating Role declared", ISSUE_PY,
     "    if who is not None and any(", "    if any(", ISSUE_TESTS),
    ("a writer's comment is no statement", ISSUE_PY,
     "    return said is not None and said > changed\n", "    return False\n", ISSUE_TESTS),
    ("a writer's comment at the edit is a statement", ISSUE_PY,
     "said is not None and said > changed", "said is not None and said >= changed", ISSUE_TESTS),
    # No act whose label stands; and a failed investigation's comment is no statement.
    ("a failed investigation's comment is a statement", ISSUE_PY,
     '        if not kept or any(r["conclusion"] == "success" and r["content_id"] == facts["content_id"] for r in kept):\n',
     "        if True:\n", ISSUE_TESTS),
    ("an investigation of other content makes its comment a statement", ISSUE_PY,
     ' and r["content_id"] == facts["content_id"] for r in kept):', " for r in kept):", ISSUE_TESTS),
    # An act that stops work, or that takes back a label that lets none go.
    # A label that stands and does not count is removed (I-17).
    ("an act that stops work is not stopped by the Pause", ISSUE_PY,
     "    pause = brakes.paused(_decision, facts, state, evidence, context)\n    if pause:\n        return pause\n", "",
     ISSUE_TESTS),
    ("an act that stops work names no content", ISSUE_PY,
     'action=action, content_id=facts["content_id"], **extra)', "action=action, **extra)", ISSUE_TESTS),
    # Row 10: the Controller accepts the issue by adding factory:triage, once its App is declared for it, so that the
    # label it adds counts.
    # Acceptance, at row 10.
    ("an issue past row 10 is accepted", ISSUE_PY, '    if reason != "acceptance_due":\n', "    if False:\n",
     ISSUE_TESTS),
    ("an issue is accepted with no App declared for factory:triage", ISSUE_PY,
     '    if config["issues"]["label_apps"][LABEL_TRIAGE] is None:\n', "    if False:\n", ISSUE_TESTS),
    ("a person's removal of factory:triage is overruled", ISSUE_PY,
     "    if removed_by_a_person(facts, LABEL_TRIAGE):\n", "    if False:\n", ISSUE_TESTS),
    ("acceptance is not braked", ISSUE_PY,
     "    if brake:\n        return brake\n    return _decision(facts, state, reason, evidence, t.ACT, action=ACCEPT",
     "    return _decision(facts, state, reason, evidence, t.ACT, action=ACCEPT", ISSUE_TESTS),
    ("acceptance names no content", ISSUE_PY,
     'action=ACCEPT, content_id=facts["content_id"])', "action=ACCEPT)", ISSUE_TESTS),
    # No act whose label stands; and a failed investigation's comment is no statement.
    ("an issue is accepted while factory:triage stands", ISSUE_PY,
     '    if latest_adds(facts["label_events"], LABEL_TRIAGE):\n', "    if False:\n", ISSUE_TESTS),
    # The Run the State calls for, as (role, intent, what else its admission carries), or the Decision that admits
    # none.
    # In triage: an investigation unless it is current, then a verdict unless one stands.
    ("an investigation with no Role declared is admitted", ISSUE_PY,
     '        if who is None:\n            return _decision(facts, state, "intent_undeclared", [INVESTIGATE], t.NOTHING)\n',
     "", ISSUE_TESTS),
    ("a current investigation is investigated again", ISSUE_PY,
     "        if since is None:\n", "        if True:\n", ISSUE_TESTS),
    ("a person's removal of factory:ready is overruled", ISSUE_PY,
     "        if removed_by_a_person(facts, LABEL_READY):\n", "        if False:\n", ISSUE_TESTS),
    ("a verdict with no Role declared is admitted", ISSUE_PY,
     '        if who is None:\n            return _decision(facts, state, "intent_undeclared", [JUDGE_READINESS], '
     "t.NOTHING)\n", "", ISSUE_TESTS),
    ("a verdict given is judged again", ISSUE_PY,
     "        if judged(facts, mine, who, since):\n", "        if False:\n", ISSUE_TESTS),
    # In ready: the opening Run, from a statement on an outsider's issue, for its branch head.
    ("an opening with no Role declared is admitted", ISSUE_PY,
     '    if who is None:\n        return _decision(facts, state, "intent_undeclared", [OPENING], t.NOTHING)\n', "",
     ISSUE_TESTS),
    ("an outsider's issue opens with no statement", ISSUE_PY,
     "    if not stated(facts, intents, mine):\n", "    if False:\n", ISSUE_TESTS),
    ("an unreadable branch head is admitted", ISSUE_PY,
     "    if not readable_head(facts):\n", "    if False:\n", ISSUE_TESTS),
    # A head no opening Run of the issue recorded pushing holds the issue for a person (the head match, 2026-11-25).
    ("a head the Factory never pushed is opened from", ISSUE_PY,
     '        if facts["branch_pushed"] is False:\n            return _decision(facts, t.HELD, "branch_not_pushed", [facts["branch_head"]], t.HOLD)\n',
     '', HEAD_HOLD),
    ("the opening Run is admitted for no branch head", ISSUE_PY,
     '{"branch_head": facts["branch_head"]}', "{}", ISSUE_TESTS),
    # Issue 838: where the branch does not exist, the opening Run is admitted for the commit it lands on.
    ("an unreadable base is admitted", ISSUE_PY,
     "    if not readable_base(facts):\n", "    if False:\n",
     ("tests.test_issue.Opening.test_the_opening_run_of_a_branch_that_does_not_exist_is_admitted_for_the_commit_it_lands_on",)),
    ("an unread base is said before what a person must act on", ISSUE_PY,
     "    who = intents[OPENING]\n    if who is None:\n",
     '    if facts.get("branch_head") is None and not readable_base(facts):\n'
     '        return _decision(facts, state, "base_unreadable", evidence, t.DEFER)\n'
     "    who = intents[OPENING]\n    if who is None:\n",
     ("tests.test_issue.Opening.test_the_opening_run_of_a_branch_that_does_not_exist_is_admitted_for_the_commit_it_lands_on",)),
    ("the opening Run is admitted for no base", ISSUE_PY,
     '{"branch_head": None, "base_head": facts["base_head"]}', '{"branch_head": None}',
     ("tests.test_issue.Opening.test_the_opening_run_of_a_branch_that_does_not_exist_is_admitted_for_the_commit_it_lands_on",)),
    ("a base is asked for where the branch stands", ISSUE_PY,
     '    if facts["branch_head"] is not None:\n', "    if False:\n",
     ("tests.test_issue.Opening.test_the_opening_run_of_a_branch_that_does_not_exist_is_admitted_for_the_commit_it_lands_on",)),
    ("a base is carried where the branch stands", ISSUE_PY,
     '        return (who["role"], OPENING, {"branch_head": facts["branch_head"]})\n',
     '        return (who["role"], OPENING, {"branch_head": facts["branch_head"], "base_head": facts.get("base_head")})\n',
     ("tests.test_issue.Opening.test_the_opening_run_of_a_branch_that_does_not_exist_is_admitted_for_the_commit_it_lands_on",)),
    ("an unread base is said before an unread branch head", ISSUE_PY,
     '    if not readable_head(facts):\n        return _decision(facts, state, "branch_unreadable", evidence, t.DEFER)\n'
     '    if facts["branch_head"] is not None:\n',
     '    if not readable_base(facts):\n        return _decision(facts, state, "base_unreadable", evidence, t.DEFER)\n'
     '    if not readable_head(facts):\n        return _decision(facts, state, "branch_unreadable", evidence, t.DEFER)\n'
     '    if facts["branch_head"] is not None:\n',
     ("tests.test_issue.Opening.test_the_opening_run_of_a_branch_that_does_not_exist_is_admitted_for_the_commit_it_lands_on",)),
    # The run records with every opening Run still in flight left out: row 7 is then read as if none were.
    # Issue 171: while a Run is in flight, the ceilings are asked about the Run the State wants (decision 0003).
    ("every Run in flight is left out to find the Run wanted", ISSUE_PY,
     'r["status"] == "completed" or r["intent"] != OPENING]', 'r["status"] == "completed"]', ISSUE_TESTS),
    # `_wanted`'s answer, read the same with a Run in flight or none: the Run the State calls for, as (role, intent,
    # what else its admission carries), or the Decision that admits none.
    # The Intents, read whole.
    ("an issue in review reads the Intents", ISSUE_PY,
     '    if state == IN_REVIEW:\n        return _decision(facts, state, reason, evidence, t.NOTHING)\n    if reason',
     '    if False:\n        return _decision(facts, state, reason, evidence, t.NOTHING)\n    if reason',
     ("tests.test_issue.Outcomes.test_in_review_and_with_a_linked_draft_nothing_is_admitted_whatever_the_intents",)),
    ("an issue with a linked draft reads the Intents", ISSUE_PY,
     '    if reason == "linked_draft":\n        return _implementing(', '    if False:\n        return _implementing(',
     ("tests.test_issue.Outcomes.test_in_review_and_with_a_linked_draft_nothing_is_admitted_whatever_the_intents",)),
    # Carbon's read of #827: the other sides of the implementing rule, and its dormancy.
    ("Intents that cannot be read are trusted", ISSUE_PY,
     "    if not readable_intents(intents):\n", "    if False:\n", ISSUE_TESTS),
    ("two Intents may share a Role", ISSUE_PY, "    if shares_a_role(intents):\n", "    if False:\n", ISSUE_TESTS),
    ("two Intents may share an App", ISSUE_PY, "    if shares_an_app(intents):\n", "    if False:\n", ISSUE_TESTS),
    # The implementing Run a linked draft calls for (slice 2's S9, issue 825), or the Decision that admits none: while
    # the draft the Factory opened fails its required checks, another of the author Role's, for that draft.
    # The implementing Run while the draft the Factory opened fails its checks (slice 2's S9, issue 825, decision 0217).
    ("a draft is implemented with no author Role named", ISSUE_PY,
     'config["author_role"] is None or draft', 'False or draft',
     ("tests.test_issue.Outcomes.test_while_the_factorys_draft_fails_its_checks_another_implementing_run_is_admitted",)),
    ("anyone's draft is implemented", ISSUE_PY, 'or draft["class"] != "agent":', 'or False:',
     ("tests.test_issue.Outcomes.test_while_the_factorys_draft_fails_its_checks_another_implementing_run_is_admitted",)),
    ("a draft's unreadable checks are read as passing", ISSUE_PY,
     '    if draft.get("checks") not in CHECKS:\n', '    if False:\n',
     ("tests.test_issue.Outcomes.test_while_the_factorys_draft_fails_its_checks_another_implementing_run_is_admitted",)),
    ("a draft is implemented whatever its checks", ISSUE_PY,
     '    if draft["checks"] != "failing":\n', '    if False:\n',
     ("tests.test_issue.Outcomes.test_while_the_factorys_draft_fails_its_checks_another_implementing_run_is_admitted",)),
    ("a draft's pending checks admit an implementing Run", ISSUE_PY,
     '    if draft["checks"] != "failing":\n', '    if draft["checks"] == "passing":\n',
     ("tests.test_issue.Outcomes.test_while_the_factorys_draft_fails_its_checks_another_implementing_run_is_admitted",)),
    ("a writer's action does not renew the rounds", ISSUE_PY,
     'brakes.implementing_rounds(_decision, facts, since_writer(mine, facts), config["limits"], unreadable)',
     'brakes.implementing_rounds(_decision, facts, mine, config["limits"], unreadable)',
     ("tests.test_issue.Outcomes.test_while_the_factorys_draft_fails_its_checks_another_implementing_run_is_admitted",)),
    ("the implementing Run is not told its draft", ISSUE_PY, '{"pull_request": draft["number"], ', '{',
     ("tests.test_issue.Outcomes.test_while_the_factorys_draft_fails_its_checks_another_implementing_run_is_admitted",)),
    ("the first pull request linked is read as the draft", ISSUE_PY, 'if str(p["number"]) == evidence[0]]', 'if True]',
     ("tests.test_issue.Outcomes.test_while_the_factorys_draft_fails_its_checks_another_implementing_run_is_admitted",)),
    ("a draft's checks are read before whose draft it is", ISSUE_PY,
     '    if config["author_role"] is None or draft["class"] != "agent":\n        return _decision(facts, state, reason, evidence, t.NOTHING)\n    if draft.get("checks") not in CHECKS:\n        return _decision(facts, state, "draft_checks_unreadable", evidence, t.DEFER)\n',
     '    if draft.get("checks") not in CHECKS:\n        return _decision(facts, state, "draft_checks_unreadable", evidence, t.DEFER)\n    if config["author_role"] is None or draft["class"] != "agent":\n        return _decision(facts, state, reason, evidence, t.NOTHING)\n',
     ("tests.test_issue.Outcomes.test_while_the_factorys_draft_fails_its_checks_another_implementing_run_is_admitted",)),
    # Carbon's read of #827: the other sides of the implementing rule, and its dormancy.
    ("a draft's passing checks admit an implementing Run", ISSUE_PY,
     '    if draft["checks"] == "passing":\n        return _ready(facts, state, evidence, draft)\n    if draft["checks"] != "failing":\n',
     '    if draft["checks"] == "pending":\n',
     ("tests.test_issue.Outcomes.test_while_the_factorys_draft_fails_its_checks_another_implementing_run_is_admitted",)),
    ("the implementing rounds are spent whatever the draft's checks", ISSUE_PY,
     '    if draft["checks"] != "failing":\n        return _decision(facts, state, reason, evidence, t.NOTHING)\n    # The author Role\'s last Run ended on a code only a person can mend: held for a person before the rounds\' brake, as\n    # every Run wanted is before the brakes (issue 838).\n    ended = needs_person(since_writer(mine, facts), config["author_role"])\n    if ended:\n        return _decision(facts, t.HELD, "run_needs_person", ended, t.HOLD)\n    unreadable = _decision(facts, t.HELD, "limits_unreadable", [], t.HOLD)\n    held = brakes.implementing_rounds(_decision, facts, since_writer(mine, facts), config["limits"], unreadable)\n    if held:\n        return held\n',
     '    # The author Role\'s last Run ended on a code only a person can mend: held for a person before the rounds\' brake, as\n    # every Run wanted is before the brakes (issue 838).\n    ended = needs_person(since_writer(mine, facts), config["author_role"])\n    if ended:\n        return _decision(facts, t.HELD, "run_needs_person", ended, t.HOLD)\n    unreadable = _decision(facts, t.HELD, "limits_unreadable", [], t.HOLD)\n    held = brakes.implementing_rounds(_decision, facts, since_writer(mine, facts), config["limits"], unreadable)\n    if held:\n        return held\n    if draft["checks"] != "failing":\n        return _decision(facts, state, reason, evidence, t.NOTHING)\n',
     ("tests.test_issue.Outcomes.test_while_the_factorys_draft_fails_its_checks_another_implementing_run_is_admitted",)),
    ("the implementing rounds are not asked of the brakes", ISSUE_PY,
     '    if held:\n        return held\n    # The Run pushes to the draft',
     '    # The Run pushes to the draft', ("tests.test_issue.Outcomes.test_while_the_factorys_draft_fails_its_checks_another_implementing_run_is_admitted",)),
    # The implementing Run is admitted at its draft's own head, never the next opening's branch (issue 1059).
    ("an implementing Run defers on the next opening's branch", ISSUE_PY,
     '    if not draft_head(draft, facts["item"]["number"]):\n', '    if not readable_head(facts):\n', WORK_TOLD),
    ("an implementing Run is admitted with the draft's head unread", ISSUE_PY,
     '    if not draft_head(draft, facts["item"]["number"]):\n        return _decision(facts, state, "branch_unreadable", evidence, t.DEFER)\n    # Nor on a contract no person approved, or changed since (I-29).\n    unapproved = _unapproved(facts, state, evidence, draft)\n    if unapproved:\n        return unapproved\n    return (config["author_role"], IMPLEMENT, {"pull_request": draft["number"], "branch_head": draft["head"]["sha"]})',
     '    # Nor on a contract no person approved, or changed since (I-29).\n    unapproved = _unapproved(facts, state, evidence, draft)\n    if unapproved:\n        return unapproved\n    return (config["author_role"], IMPLEMENT, {"pull_request": draft["number"], "branch_head": draft["head"].get("sha") if isinstance(draft.get("head"), dict) else None})',
     WORK_TOLD),
    ("a draft's head not told holds the implementing Run", ISSUE_PY,
     '    if not draft_head(draft, facts["item"]["number"]):\n        return _decision(facts, state, "branch_unreadable", evidence, t.DEFER)\n',
     '    if not draft_head(draft, facts["item"]["number"]):\n        return _decision(facts, state, "branch_unreadable", evidence, t.HOLD)\n', WORK_TOLD),
    ("the implementing Run carries no head", ISSUE_PY, ', "branch_head": draft["head"]["sha"]})', '})',
     ("tests.test_issue.Outcomes.test_while_the_factorys_draft_fails_its_checks_another_implementing_run_is_admitted",)),
    # I-29: no implementing Run without the contract a person approved, unchanged at the draft's head.
    ('a contract no person approved admits an implementing Run', ISSUE_PY,
     '    if draft["contract"] == "not_approved":\n        return _decision(facts, t.HELD, "contract_not_approved", evidence, t.HOLD)\n',
     '', I29),
    ('a contract changed since its approval admits an implementing Run', ISSUE_PY,
     '    if draft["contract"] == "changed":\n        return _decision(facts, t.HELD, "contract_changed", evidence, t.HOLD)\n',
     '', I29),
    ("a contract's state in no known word admits an implementing Run", ISSUE_PY,
     '    if draft.get("contract") not in CONTRACTS:\n',
     '    if draft.get("contract") is None:\n', I29),
    ("a contract's unreadable state holds the issue", ISSUE_PY,
     '"draft_contract_unreadable", evidence, t.DEFER)',
     '"draft_contract_unreadable", evidence, t.HOLD)', I29),
    ('a contract no person approved defers the issue', ISSUE_PY,
     '"contract_not_approved", evidence, t.HOLD)',
     '"contract_not_approved", evidence, t.DEFER)', I29),
    ("a contract's Hold leaves the issue's State", ISSUE_PY,
     '_decision(facts, t.HELD, "contract_changed"',
     '_decision(facts, state, "contract_changed"', I29),
    ('a contract changed since its approval defers the issue', ISSUE_PY,
     '"contract_changed", evidence, t.HOLD)',
     '"contract_changed", evidence, t.DEFER)', I29),
    ("a contract not approved leaves the issue's State", ISSUE_PY,
     '_decision(facts, t.HELD, "contract_not_approved"',
     '_decision(facts, state, "contract_not_approved"', I29),
    ('an approved contract defers its rounds', ISSUE_PY,
     'CONTRACTS = ("approved", "none", ',
     'CONTRACTS = ("none", ', I29),
    ('an issue asking for no contract defers its rounds', ISSUE_PY,
     'CONTRACTS = ("approved", "none", "not_approved", "changed")',
     'CONTRACTS = ("approved", "not_approved", "changed")', I29),
    ("the contract is read before the draft's head", ISSUE_PY,
     '    if not draft_head(draft, facts["item"]["number"]):\n        return _decision(facts, state, "branch_unreadable", evidence, t.DEFER)\n    # Nor on a contract no person approved, or changed since (I-29).\n    unapproved = _unapproved(facts, state, evidence, draft)\n    if unapproved:\n        return unapproved\n',
     '    # Nor on a contract no person approved, or changed since (I-29).\n    unapproved = _unapproved(facts, state, evidence, draft)\n    if unapproved:\n        return unapproved\n    if not draft_head(draft, facts["item"]["number"]):\n        return _decision(facts, state, "branch_unreadable", evidence, t.DEFER)\n', I29),
    # Issue 838: a Run that ended on a code only a person can mend, its fault `person`, holds the item for a person.
    # Decision 2646: passing checks mark the Factory's draft ready, at its told head, on an approved contract or none,
    # braked as a Run with no Engine; not once a person took it back.
    ("passing checks mark nothing", ISSUE_PY,
     '    if draft["checks"] == "passing":\n        return _ready(facts, state, evidence, draft)\n', '', MARK),
    ("a draft a person took back is marked ready", ISSUE_PY,
     '    # A person who took the draft back has it in hand, whatever its checks once read: no one called (design §4.1).\n    if taken_back(draft):\n        return _decision(facts, state, "returned_to_draft", evidence, t.NOTHING)\n    if draft["checks"] == "passing":\n        return _ready(facts, state, evidence, draft)\n',
     '    if draft["checks"] == "passing":\n        return _ready(facts, state, evidence, draft)\n    # A person who took the draft back has it in hand, whatever its checks once read: no one called (design §4.1).\n    if taken_back(draft):\n        return _decision(facts, state, "returned_to_draft", evidence, t.NOTHING)\n', MARK),
    # Issue 2645: nor is a round admitted on it, and no one is called (design §4.1).
    ("a round is admitted on a draft a person took back", ISSUE_PY,
     '(design §4.1).\n    if taken_back(draft):\n', '(design §4.1).\n    if taken_back(draft) and draft["checks"] != "failing":\n', TAKEN_BACK),
    ("a draft a person took back is held for a person or by the rounds' brake", ISSUE_PY,
     '    # A person who took the draft back has it in hand, whatever its checks once read: no one called (design §4.1).\n    if taken_back(draft):\n        return _decision(facts, state, "returned_to_draft", evidence, t.NOTHING)\n    if draft["checks"] == "passing":\n        return _ready(facts, state, evidence, draft)\n    if draft["checks"] != "failing":\n        return _decision(facts, state, reason, evidence, t.NOTHING)\n    # The author Role\'s last Run ended on a code only a person can mend: held for a person before the rounds\' brake, as\n    # every Run wanted is before the brakes (issue 838).\n    ended = needs_person(since_writer(mine, facts), config["author_role"])\n    if ended:\n        return _decision(facts, t.HELD, "run_needs_person", ended, t.HOLD)\n    unreadable = _decision(facts, t.HELD, "limits_unreadable", [], t.HOLD)\n    held = brakes.implementing_rounds(_decision, facts, since_writer(mine, facts), config["limits"], unreadable)\n    if held:\n        return held\n',
     '    # A person who took the draft back has it in hand, whatever its checks once read: no one called (design §4.1).\n    if taken_back(draft) and draft["checks"] != "failing":\n        return _decision(facts, state, "returned_to_draft", evidence, t.NOTHING)\n    if draft["checks"] == "passing":\n        return _ready(facts, state, evidence, draft)\n    if draft["checks"] != "failing":\n        return _decision(facts, state, reason, evidence, t.NOTHING)\n    # The author Role\'s last Run ended on a code only a person can mend: held for a person before the rounds\' brake, as\n    # every Run wanted is before the brakes (issue 838).\n    ended = needs_person(since_writer(mine, facts), config["author_role"])\n    if ended:\n        return _decision(facts, t.HELD, "run_needs_person", ended, t.HOLD)\n    unreadable = _decision(facts, t.HELD, "limits_unreadable", [], t.HOLD)\n    held = brakes.implementing_rounds(_decision, facts, since_writer(mine, facts), config["limits"], unreadable)\n    if held:\n        return held\n    # A person who took the draft back has it in hand, whatever its checks once read: no one called (design §4.1).\n    if taken_back(draft):\n        return _decision(facts, state, "returned_to_draft", evidence, t.NOTHING)\n', TAKEN_BACK),
    # Issue 2683: nor while its checks are pending, so that it never goes stale and calls someone.
    ("a draft a person took back is read as linked while its checks are pending", ISSUE_PY,
     '    # A person who took the draft back has it in hand, whatever its checks once read: no one called (design §4.1).\n    if taken_back(draft):\n        return _decision(facts, state, "returned_to_draft", evidence, t.NOTHING)\n    if draft["checks"] == "passing":\n        return _ready(facts, state, evidence, draft)\n    if draft["checks"] != "failing":\n        return _decision(facts, state, reason, evidence, t.NOTHING)\n',
     '    if draft["checks"] == "passing":\n        return _ready(facts, state, evidence, draft)\n    if draft["checks"] != "failing":\n        return _decision(facts, state, reason, evidence, t.NOTHING)\n    # A person who took the draft back has it in hand, whatever its checks once read: no one called (design §4.1).\n    if taken_back(draft):\n        return _decision(facts, state, "returned_to_draft", evidence, t.NOTHING)\n', TAKEN_BACK),
    ("a draft converted back is not taken back", ISSUE_PY,
     '    return any(ev["action"] == DRAFTED and is_person(ev["by"]) for ev in draft["draft_events"])\n', '    return False\n',
     TAKEN_BACK),
    ("a draft readied, not converted back, is taken back", ISSUE_PY,
     'return any(ev["action"] == DRAFTED and', 'return any(ev["action"] == READIED and', TAKEN_BACK),
    # Issue 2688: only a person's conversion takes it back, and one whose converter cannot be read defers.
    ("an App's conversion takes the draft back", ISSUE_PY,
     'DRAFTED and is_person(ev["by"]) for ev', 'DRAFTED for ev', TAKEN_BACK + MARK),
    ("a draft event's actor is not read", ISSUE_PY,
     '    if not all(whole_actor(ev.get("by"), config) for ev in events):\n        return False\n', '',
     ("tests.test_issue.Unreadable.test_an_unreadable_linked_pull_request_defers",) + TAKEN_BACK),
    ("an issue's returned_to_draft calls someone", ISSUE_PY, '    "returned_to_draft",\n', '', MARK),
    ("a draft is marked ready with its head unread", ISSUE_PY,
     '    if draft_head(draft, facts["item"]["number"]):\n        return _unapproved', '    if True:\n        return _unapproved',
     MARK),
    ("a draft is marked ready on a contract no person approved", ISSUE_PY,
     'return _unapproved(facts, state, evidence, draft) or _decision(', 'return None or _decision(', MARK),
    ("the mark ready names no head", ISSUE_PY, 'pull_request=draft["number"], branch_head=draft["head"]["sha"])',
     'pull_request=draft["number"], branch_head=None)', MARK),
    ("the mark ready is not braked", ISSUE_PY, 'wanted.get("action") == MARK_READY else wanted', 'False else wanted', MARK),
    ("the mark ready's failed jobs are not held to the attempts", ISSUE_PY,
     '    held = brakes.run_ceilings(_decision, facts, d["evidence"], t.MARK_READY, since, limits)\n', '    held = None\n', MARK),
    ("the mark ready's spent attempts are not asked while a Run is in flight", ISSUE_PY,
     '            held = brakes.run_ceilings(_decision, facts, evidence, t.MARK_READY, completed, limits)\n', '', MARK),
    ("the mark ready's jobs are counted as implementing Runs", ISSUE_PY,
     'd["evidence"], t.MARK_READY, since, limits)', 'd["evidence"], t.IMPLEMENT, since, limits)', MARK),
    ("the mark ready's jobs that never started are unbounded", ISSUE_PY,
     'brakes.run_ceilings(_decision, facts, d["evidence"], t.MARK_READY, since, limits)',
     'brakes.approval_ceilings(_decision, facts, since, limits, t.MARK_READY)', MARK),
    ("the mark ready is not asked of the act ceiling", ISSUE_PY,
     '    held = held or brakes.on_act(', '    held = held or d or brakes.on_act(', MARK),
    # Decision 2646's harness half: a Run listed before its name defers the mark ready, and the ready step writes only
    # while the Kernel, asked again, marks the same draft ready at the same head.
    ("an unidentified Run does not defer the mark ready", ISSUE_PY,
     '    if unnamed_within(context, now, limits) != []:\n        return _decision(facts, state, "run_unidentified"',
     '    if False:\n        return _decision(facts, state, "run_unidentified"', UNNAMED_MARK),
    ("Runs unnamed past the window never defer the mark ready", ISSUE_PY,
     '    if past and len(past) > limits["max_unnamed_runs"]:\n        return _decision(facts, state, "runs_unnamed", d[',
     '    if False:\n        return _decision(facts, state, "runs_unnamed", d[', UNNAMED_MARK),
    ("the ready step writes on a draft whose head moved", ISSUE_PY,
     '"content_id", "pull_request", "branch_head"))', '"content_id", "pull_request"))', STILL_MARKED),
    ("the ready step writes on another draft of the issue", ISSUE_PY,
     '"content_id", "pull_request", "branch_head"))', '"content_id", "branch_head"))', STILL_MARKED),
    ("a mark ready named in part is still marked", ISSUE_PY,
     '    if not _a_whole_mark(decided) or not _a_whole_mark(again):\n        return False\n', '', STILL_MARKED),
    ("an answer asked again in no shape is still marked", ISSUE_PY,
     ' or not _a_whole_mark(again):', ':', STILL_MARKED),
    ("the ready step writes for another issue", ISSUE_PY,
     '("item", "outcome", "action", "content_id"', '("outcome", "action", "content_id"', STILL_MARKED),
    ("the ready step writes on new content", ISSUE_PY,
     '"action", "content_id", "pull_request", "branch_head"))', '"action", "pull_request", "branch_head"))', STILL_MARKED),
    ("a mark ready of issue 0 is still marked", ISSUE_PY,
     'and item.get("number") > 0', 'and item.get("number") >= 0', STILL_MARKED),
    ("a Decision of another act is still marked", ISSUE_PY,
     'and d.get("action") == MARK_READY', 'and True', STILL_MARKED),
    ("a Decision of another outcome is still marked", ISSUE_PY,
     'd.get("outcome") == t.ACT and', 'True and', STILL_MARKED),
    ("a mark ready in no shape is read as one", ISSUE_PY,
     '    if not isinstance(d, dict):\n        return False\n    item, number, content = d.get',
     '    item, number, content = d.get', STILL_MARKED),
    ("a mark ready of no whole head is still marked", ISSUE_PY,
     '            and is_commit(d.get("branch_head")))', '            and True)', STILL_MARKED),
    ("an implementing Run that ended person is read after the rounds' brake", 'kernel/issue.py',
     '    ended = needs_person(since_writer(mine, facts), config["author_role"])\n    if ended:\n'
     '        return _decision(facts, t.HELD, "run_needs_person", ended, t.HOLD)\n    unreadable', '    unreadable',
     ISSUE_PERSON_RUN),
    # Issue 1251: removing an uncounted label is braked as any act (decision 1255 narrows 0003), and while it waits
    # the issue reads as if the label did not stand.
    ("an implementing Run that ended person is read before a writer acted", 'kernel/issue.py',
     'ended = needs_person(since_writer(mine, facts), config["author_role"])', 'ended = needs_person(mine, config["author_role"])',
     ISSUE_PERSON_RUN),
    ("a draft whose checks do not fail is held for a person", 'kernel/issue.py',
     '    if draft["checks"] != "failing":\n        return _decision(facts, state, reason, evidence, t.NOTHING)\n    # The author Role\'s last Run ended on a code only a person can mend: held for a person before the rounds\' brake, as\n    # every Run wanted is before the brakes (issue 838).\n    ended = needs_person(since_writer(mine, facts), config["author_role"])\n    if ended:\n        return _decision(facts, t.HELD, "run_needs_person", ended, t.HOLD)\n',
     '    # The author Role\'s last Run ended on a code only a person can mend: held for a person before the rounds\' brake, as\n    # every Run wanted is before the brakes (issue 838).\n    ended = needs_person(since_writer(mine, facts), config["author_role"])\n    if ended:\n        return _decision(facts, t.HELD, "run_needs_person", ended, t.HOLD)\n    if draft["checks"] != "failing":\n        return _decision(facts, state, reason, evidence, t.NOTHING)\n',
     ISSUE_PERSON_RUN),
    # Issue 1185: a bound pull request whose closing references name another issue calls a person.
    ("the unreadable implementing rounds limit's Hold leaves the State", "kernel/issue.py",
     '_decision(facts, t.HELD, "limits_unreadable", [], t.HOLD)',
     '_decision(facts, "in_progress", "limits_unreadable", [], t.HOLD)', ROUNDS_OWN),
    ("the unreadable implementing rounds limit's Hold names the rounds", "kernel/issue.py",
     '"limits_unreadable", [], t.HOLD)', '"limits_unreadable", [r["run"] for r in since_writer(mine, facts)], t.HOLD)', ROUNDS_OWN),
    ("the attempts are asked before the implementing rounds", "kernel/issue.py",
     '    held = brakes.implementing_rounds(_decision, facts, since_writer(mine, facts), config["limits"], unreadable)\n',
     '    held = brakes.run_ceilings(_decision, facts, evidence, IMPLEMENT, since_writer(mine, facts), config["limits"]) '
     'or brakes.implementing_rounds(_decision, facts, since_writer(mine, facts), config["limits"], unreadable)\n', ROUNDS_OWN),
    ("the unreadable implementing rounds limit's Hold names a Run in flight", "kernel/issue.py",
     '"limits_unreadable", [], t.HOLD)', '"limits_unreadable", [r["run"] for r in since_writer(mine, facts) if r["status"] != "completed"], t.HOLD)',
     ROUNDS_OWN),
    # Issue 1140: the attempts brake holds with the rounds' key missing, the limit waits on the eligibility guards, and
    # every failed attempt counts.
    ("the implementing rounds limit is read before the author Role", ISSUE_PY,
     '    if config["author_role"] is None or draft["class"] != "agent":\n',
     '    if brakes.implementing_rounds(_decision, facts, [], config["limits"], True) is True:\n'
     '        return _decision(facts, t.HELD, "limits_unreadable", [], t.HOLD)\n'
     '    if config["author_role"] is None or draft["class"] != "agent":\n', ROUNDS_OWN),
    ("the implementing rounds limit is read before a draft not the Factory's", ISSUE_PY,
     '    if config["author_role"] is None or draft["class"] != "agent":\n',
     '    if config["author_role"] is None:\n        return _decision(facts, state, reason, evidence, t.NOTHING)\n'
     '    if brakes.implementing_rounds(_decision, facts, [], config["limits"], True) is True:\n'
     '        return _decision(facts, t.HELD, "limits_unreadable", [], t.HOLD)\n'
     '    if draft["class"] != "agent":\n', ROUNDS_OWN),
    # When the issue last moved, or None if no time can be read (design §4.1, decision 0034).
    # An issue's wait past its State's limit (design §4.1, decision 0034).
    ("an issue's new life does not move it", ISSUE_PY,
     '    times = [facts["life_started_at"]]\n', "    times = []\n", ISSUE_TESTS),
    ("an edit does not move an issue", ISSUE_PY, '    times += [facts["content_changed_at"]]\n', "", ISSUE_TESTS),
    ("a writer's action does not move an issue", ISSUE_PY,
     '    times += [facts.get("last_writer_action_at")]\n', "", ISSUE_TESTS),
    ("a writer's comment does not move an issue", ISSUE_PY,
     '    times += [facts.get("last_writer_comment_at")]\n', "", ISSUE_TESTS),
    ("a control label does not move an issue", ISSUE_PY,
     '    times += [ev["at"] for ev in facts["label_events"]\n', '    times += [ev["at"] for ev in []\n', ISSUE_TESTS),
    ("a Run's start does not move an issue", ISSUE_PY,
     '    times += [r["started_at"] for r in runs_on(runs, facts)]\n', "", ISSUE_TESTS),
    ("a linked pull request's opening does not move an issue", ISSUE_PY,
     '    times += [p["opened_at"] for p in linked]\n', "", ISSUE_TESTS),
    ("a linked pull request's close does not move an issue", ISSUE_PY,
     '    times += [p["closed_at"] for p in linked]\n', "", ISSUE_TESTS),
    ("any App's label moves an issue", ISSUE_PY,
     ' and (is_person(ev["by"]) or named(ev["by"], config))]', "]", ISSUE_TESTS),
    ("an App moves an issue only by the label it is named for", ISSUE_PY,
     'named(ev["by"], config))]', 'declared(ev["by"], ev["label"], config))]', ISSUE_TESTS),
    ("a label the Kernel does not read moves an issue", ISSUE_PY,
     'if ev["label"] in issue_labels() and (is_person(ev["by"])', 'if (is_person(ev["by"])', ISSUE_TESTS),
    ("a pull request of any class moves an issue", ISSUE_PY,
     '    linked = [p for p in facts["linked"] if p["class"] in MOVING_CLASSES]\n', '    linked = facts["linked"]\n',
     ISSUE_TESTS),
    ("an admitted outsider's pull request moves an issue", ISSUE_PY,
     'if p["class"] in MOVING_CLASSES]', "if is_linked(p)]", ISSUE_TESTS),
    ("a time after now moves an issue", ISSUE_PY,
     "readable = [x for x in times if is_time(x) and x <= now]", "readable = [x for x in times if is_time(x)]",
     ISSUE_TESTS),
    ("a now that is no moment raises", ISSUE_PY, "    if not is_time(now):\n        return None\n", "", ISSUE_TESTS),
    ("an issue with no time before now raises", ISSUE_PY,
     "    return max(readable) if readable else None\n", "    return max(readable)\n", ISSUE_TESTS),
    # Issue 836, decision 0231: no issue rule reads when a Run's jobs began, so the records port asks no issue's Run.
    ("an issue last moved when a Run's jobs began", 'kernel/issue.py',
     '    times += [r["started_at"] for r in runs_on(runs, facts)]\n',
     '    times += [(r["began_at"] if r.get("began_at") else r["started_at"]) for r in runs_on(runs, facts)]\n', ('tests.test_issue.RunStarts.test_an_issues_decision_is_the_same_whatever_began_at_its_runs_carry',)),
    # Whether `by` is an App `issues.label_apps` names, for any label that lets work go.
    # An issue's wait past its State's limit (design §4.1, decision 0034).
    ("the App named for factory:ready moves no issue", ISSUE_PY,
     "any(declared(by, name, config) for name in (LABEL_TRIAGE, LABEL_READY))",
     "any(declared(by, name, config) for name in (LABEL_TRIAGE,))", ISSUE_TESTS),
    # Whether a wait in `state` has run past its limit in the issue's Lifecycle.
    # An issue's wait past its State's limit (design §4.1, decision 0034).
    ("an issue's limits are read from any Lifecycle", ISSUE_PY,
     ' and lifecycle.get("work_item") == WORK_ITEM)', ")", ISSUE_TESTS),
    ("an issue's limit that cannot be read is trusted", ISSUE_PY,
     "    if not (type(cap) in (int, float) and abs(cap) < float(\"inf\")):\n", "    if False:\n", ISSUE_TESTS),
    ("a bool is read as an issue's limit", ISSUE_PY,
     "type(cap) in (int, float)", "isinstance(cap, (int, float))", ISSUE_TESTS),
    ("an issue's limit that is not finite is read", ISSUE_PY, " and abs(cap) < float(\"inf\")):", "):", ISSUE_TESTS),
    ("an issue at its end goes stale", ISSUE_PY,
     "    if isinstance(ends, list) and state in ends:\n", "    if False:\n", ISSUE_TESTS),
    # Return the Decision for one issue: what, if anything, happens next on it.
    # An issue's wait past its State's limit (design §4.1, decision 0034).
    ("an issue never goes stale", ISSUE_PY,
     '    if (d["attention"] in t.MAY_GO_STALE and d["reason"] not in t.SCOPE_DEFERRALS\n', "    if (False\n",
     ISSUE_TESTS),
    ("an issue deferred for the whole scope goes stale", ISSUE_PY,
     ' and d["reason"] not in t.SCOPE_DEFERRALS\n', "\n", ISSUE_TESTS),
    ("an issue needing a person goes stale", ISSUE_PY, 'd["attention"] in t.MAY_GO_STALE and ', "",
     ("tests.test_issue.Stale.test_a_person_a_run_nobody_or_a_deferral_of_the_whole_scope_is_never_stale",)),
    ("every issue is held to triage's limit", ISSUE_PY,
     'overdue(config.get("lifecycle"), d["state"],', 'overdue(config.get("lifecycle"), TRIAGE,', ISSUE_TESTS),
    ("every issue is held to ready's limit", ISSUE_PY,
     'overdue(config.get("lifecycle"), d["state"],', 'overdue(config.get("lifecycle"), READY,', ISSUE_TESTS),
    ("an issue's context that cannot be read raises", ISSUE_PY,
     "    known = context if isinstance(context, dict) else {}\n", "    known = context\n", ISSUE_TESTS),
    # The Decision on one issue: a deferral where its State cannot be read, nothing at an end and a Hold while held;
    # then the acts that stop work, unmerged closes past their bound and a label that does not count, before what
    # `_after_labels` decides.
    # What is admitted on an issue (decision 0031). Its outcomes, and who is called.
    ("an issue that cannot be read admits nothing but does not defer", ISSUE_PY,
     "        return _decision(facts, None, reason, evidence, t.DEFER)\n",
     "        return _decision(facts, None, reason, evidence, t.NOTHING)\n", ISSUE_TESTS),
    ("an issue at an end is acted on", ISSUE_PY,
     "    if state in ADMITS_NOTHING:\n        return _decision(facts, state, reason, evidence, t.NOTHING)\n", "",
     ISSUE_TESTS),
    ("a held issue is not held", ISSUE_PY, "    if state == t.HELD:\n", "    if False:\n", ISSUE_TESTS),
    # Unmerged closes past their bound place a Hold (I-43).
    ("unmerged closes past their bound place no Hold", ISSUE_PY,
     '    if len(closes) > config["limits"]["max_unmerged_closes"]:\n', "    if False:\n", ISSUE_TESTS),
    ("unmerged closes at their bound place a Hold", ISSUE_PY,
     'len(closes) > config["limits"]', 'len(closes) >= config["limits"]', ISSUE_TESTS),
    ("a Hold deferred by the Pause calls nobody", ISSUE_PY,
     '        return dict(_stop(facts, state, "unmerged_closes", closes, context, PLACE_HOLD), attention=t.NEEDS_YOU)\n',
     '        return _stop(facts, state, "unmerged_closes", closes, context, PLACE_HOLD)\n', ISSUE_TESTS),
    # A label that stands and does not count is removed (I-17).
    ("a label that does not count is kept", ISSUE_PY,
     "    if label is not None and not in_progress(mine):\n", "    if False:\n", ISSUE_TESTS),
    ("a label is removed under a Run in flight", ISSUE_PY,
     "    if label is not None and not in_progress(mine):\n", "    if label is not None:\n", ISSUE_TESTS),
    ("the label to remove is not named", ISSUE_PY, "REMOVE_LABEL, label=label)", "REMOVE_LABEL)", ISSUE_TESTS),
    # Issue 1216: a Hold the Run wanted places is read before an uncounted label's removal, which waits for the release.
    ("an uncounted label is removed before an issue's Hold", 'kernel/issue.py',
     '        if _run_holds(after):\n            return after\n', '', HOLD_BEFORE_LABEL),
    # Issue 1251: removing an uncounted label is braked as any act (decision 1255 narrows 0003), and while it waits
    # the issue reads as if the label did not stand.
    ("an uncounted label is removed at the act ceiling", 'kernel/issue.py',
     '        if _waits(brake):\n', '        if False:\n', CEILING_LABEL),
    ("a waiting removal stops what the issue admits once the label is gone", 'kernel/issue.py',
     '            return then\n', '            return brake\n', CEILING_LABEL),
    ("a waiting label's reading loses the run records", 'kernel/issue.py',
     '            then = _decide(_removed(facts, label), runs, context, config, now)\n',
     '            then = _decide(_removed(facts, label), [], context, config, now)\n', CEILING_LABEL),
    ("a waiting label's removal counts acts since a writer's time unread", 'kernel/issue.py',
     '        if not readable_writer(facts):\n            return after\n', '',
     ('tests.test_issue.RemoveLabel.test_a_waiting_label_with_the_writers_time_unread_defers',)),
    ("a Run that adds a waiting label is admitted", 'kernel/issue.py', '            if _adds(then, label):\n',
     '            if False:\n', ('tests.test_issue.RemoveLabel.test_no_run_that_adds_a_waiting_label_is_admitted',)),
    ("a Run that adds a waiting label defers on the act ceiling with the count unread", 'kernel/issue.py',
     '"act_ceiling" if brake["outcome"] == t.HOLD else "acts_unreadable",\n', '"act_ceiling",\n', ('tests.test_issue.RemoveLabel.test_no_run_that_adds_a_waiting_label_is_admitted',)),
    # Issue 1313: an issue's deferral on facts read short calls a person once it lasts, by its own Lifecycle's bounds.
    ("an issue's lasting deferral calls no one", 'kernel/issue.py',
     'if reason == "facts_incomplete" and lasting(', 'if False and lasting(', LASTING_ISSUE),
    ("any deferral of an issue with no State lasts", 'kernel/issue.py',
     'if reason == "facts_incomplete" and lasting(', 'if lasting(', LASTING_ISSUE),
    ("an issue's deferral is bounded by a pull request's Lifecycle", 'kernel/issue.py',
     'lasting(config.get("lifecycle"), WORK_ITEM, facts,', 'lasting(config.get("lifecycle"), "pull_request", facts,', LASTING_ISSUE),
    ("an issue's deferral lasts through an outage", 'kernel/issue.py',
     'facts, context.get("passes_since"),\n', 'facts, None,\n', LASTING_ISSUE),
    # Whether the brakes' Decision `d` on removing a label that does not count makes the removal wait: the act count
    # is spent or cannot be read (issue 1251).
    # Issue 1251: removing an uncounted label is braked as any act (decision 1255 narrows 0003), and while it waits
    # the issue reads as if the label did not stand.
    ("an uncounted label is removed with the act count unread", 'kernel/issue.py',
     '    return d is not None and (d["reason"] == "act_ceiling" or d["reason"] == "acts_unreadable")\n',
     '    return d is not None and d["reason"] == "act_ceiling"\n', CEILING_LABEL),
    ("the Pause alone makes an uncounted label's removal wait", 'kernel/issue.py',
     '    return d is not None and (d["reason"] == "act_ceiling" or d["reason"] == "acts_unreadable")\n',
     '    return d is not None\n', CEILING_LABEL),
    # `facts` as they will be once `label`, which does not count, is removed: its App's removal in the second of its
    # latest add.
    # Issue 1251: removing an uncounted label is braked as any act (decision 1255 narrows 0003), and while it waits
    # the issue reads as if the label did not stand.
    ("a waiting label is read as never added", 'kernel/issue.py',
     '    return dict(facts, label_events=facts["label_events"] + [gone])\n',
     '    return dict(facts, label_events=[ev for ev in facts["label_events"] if ev not in latest_adds(facts["label_events"], label)])\n',
     CEILING_LABEL),
    # What `_decide` decides past the acts that stop work: what steers what is admitted, the Run wanted, its Holds and
    # brakes, and its admission.
    # What steers admission, read whole.
    ("an issue's role comments that cannot be read are trusted", ISSUE_PY,
     '    if not readable_comments(facts.get("role_comments")):\n', "    if False:\n", ISSUE_TESTS),
    ("a writer's times that cannot be read are trusted", ISSUE_PY,
     "    if not readable_writer(facts):\n        return", "    if False:\n        return", ISSUE_TESTS),
    # Acceptance, at row 10.
    ("a new issue is not accepted", ISSUE_PY,
     "    if state == NEW:\n        return _accept(", "    if False:\n        return _accept(", ISSUE_TESTS),
    # The implementing Run while the draft the Factory opened fails its checks (slice 2's S9, issue 825, decision 0217).
    ("the implementing rounds' Hold is dropped while a Run is in flight", ISSUE_PY,
     '        elif isinstance(wanted, dict) and wanted["outcome"] == t.HOLD:\n            held = wanted\n', '',
     ("tests.test_issue.Outcomes.test_while_the_factorys_draft_fails_its_checks_another_implementing_run_is_admitted",)),
    # Carbon's read of #827: the other sides of the implementing rule, and its dormancy.
    ("whatever the Run wanted says stands while a Run is in flight", ISSUE_PY,
     '        elif isinstance(wanted, dict) and wanted["outcome"] == t.HOLD:\n',
     '        elif isinstance(wanted, dict):\n',
     ("tests.test_issue.Outcomes.test_while_the_factorys_draft_fails_its_checks_another_implementing_run_is_admitted",)),
    # Issue 838: where the branch does not exist, the opening Run is admitted for the commit it lands on.
    ("an unread base stops the accepting of an issue", ISSUE_PY,
     "    if state == NEW:\n        return _accept(",
     '    if state == NEW:\n        if not readable_base(facts):\n            return _decision(facts, state, "base_unreadable", evidence, t.DEFER)\n        return _accept(',
     ("tests.test_issue.Opening.test_the_opening_run_of_a_branch_that_does_not_exist_is_admitted_for_the_commit_it_lands_on",)),
    # The brakes, a Run in flight, and capacity.
    ("an issue's Run is not braked", ISSUE_PY,
     "    brake = brakes.on_run(_decision, facts, state, evidence, context, intent, since_writer(mine, facts), limits)\n"
     "    if brake:\n        return brake\n", "", ISSUE_TESTS),
    # Issue 171: while a Run is in flight, the ceilings are asked about the Run the State wants (decision 0003).
    ("an issue's ceilings are asked about the Run in flight", ISSUE_PY,
     '        if isinstance(wanted, tuple):\n            done = [r for r in since_writer(mine, facts) if r["status"] == "completed"]\n            held = brakes.run_ceilings(_decision, facts, evidence, wanted[1], done, limits)\n',
     '        if True:\n            done = [r for r in since_writer(mine, facts) if r["status"] == "completed"]\n            held = brakes.run_ceilings(_decision, facts, evidence, flight[0]["intent"], done, limits)\n',
     ('tests.test_issue', 'tests.test_transitions.AnyLifecycle.test_an_issue_explored_is_held_to_the_issue_lifecycle')),
    ("the Run ceiling holds an issue that wants no Run while a Run waits", ISSUE_PY,
     '        if isinstance(wanted, tuple):\n            done = [r for r in since_writer(mine, facts) if r["status"] == "completed"]\n            held = brakes.run_ceilings(_decision, facts, evidence, wanted[1], done, limits)\n',
     '        if True:\n            done = [r for r in since_writer(mine, facts) if r["status"] == "completed"]\n            held = brakes.run_ceilings(_decision, facts, evidence, (wanted[1] if isinstance(wanted, tuple) else ""), done, limits)\n', ISSUE_TESTS),
    ("an issue's ceilings are asked of another Intent", ISSUE_PY,
     "wanted[1], done, limits)", "INVESTIGATE, done, limits)", ISSUE_TESTS),
    ("a Run in flight is counted against itself", ISSUE_PY, ISSUE_DONE,
     "            done = since_writer(mine, facts)\n", ISSUE_TESTS),
    ("a Pause is read for a Run in flight", ISSUE_PY, ISSUE_CEILINGS,
     "            held = brakes.on_run(_decision, facts, state, evidence, context, wanted[1], done, limits)\n",
     ISSUE_TESTS),
    ("a Run in flight hides the brakes' Hold", ISSUE_PY, "        if held:\n            return held\n", "",
     ISSUE_TESTS),
    ("a Run in flight on an issue does not stop another", ISSUE_PY,
     "    if flight:\n        held = None\n", "    if False:\n        held = None\n", ISSUE_TESTS),
    ("an issue in new wants a Run while a Run waits", ISSUE_PY,
     'wanted = None if bare["state"] == NEW else _run_wanted(', "wanted = _run_wanted(", ISSUE_TESTS),
    ("an issue's ceilings are asked of the Intent in flight", ISSUE_PY,
     "wanted[1], done, limits)", 'flight[0]["intent"], done, limits)', ISSUE_TESTS),
    ("the Run wanted is found from the State an opening Run in flight shows", ISSUE_PY,
     '    bare = d if reason != "opening_run" else derive(facts, without_opening(runs), config)\n',
     "    bare = d\n", ISSUE_TESTS),
    # Decision 0036: a Run listed before its run-name defers every admission, after the brakes.
    ("an unidentified Run hides an issue's Hold", ISSUE_PY,
     '    brake = brakes.on_run(_decision, facts, state, evidence, context, intent, since_writer(mine, facts), limits)\n    if brake:\n        return brake\n\n    # Capacity and the org\'s concurrency are not brakes: they bound no cycle (§4.1), and only defer; a Run listed\n    # before its run-name defers too (decision 0036). Each is read whole, for either kind of Work item, in one place.\n    stop = run_deferral(_decision, facts, state, evidence, context, now, limits, role, config.get("pushers"))\n    if stop:\n        return stop\n', '\n    # Capacity and the org\'s concurrency are not brakes: they bound no cycle (§4.1), and only defer; a Run listed\n    # before its run-name defers too (decision 0036). Each is read whole, for either kind of Work item, in one place.\n    stop = run_deferral(_decision, facts, state, evidence, context, now, limits, role, config.get("pushers"))\n    if stop:\n        return stop\n    brake = brakes.on_run(_decision, facts, state, evidence, context, intent, since_writer(mine, facts), limits)\n    if brake:\n        return brake\n',
     ("tests.test_issue.UnidentifiedRuns.test_an_unidentified_run_defers_an_issues_run",)),
    ("an issue's admission names no content", ISSUE_PY,
     '{"role": role, "intent": intent, "content_id": facts["content_id"]}', '{"role": role, "intent": intent}',
     ISSUE_TESTS),
    # An issue's Run is read against GitHub's limit with the Roles that push, as a pull request's is (issue 838).
    ("an issue's Run is given no Role that pushes", ISSUE_PY,
     'limits, role, config.get("pushers"))', "limits, role, [])",
     ("tests.test_issue.Investigation.test_the_pause_capacity_and_concurrency_defer_a_run",)),
    # Issue 838: a Run that ended on a code only a person can mend, its fault `person`, holds the item for a person.
    ("an issue's Run that ended person is run again", 'kernel/issue.py',
     '    ended = needs_person(since_writer(mine, facts), role)\n    if ended:\n'
     '        return _decision(facts, t.HELD, "run_needs_person", ended, t.HOLD)\n', '',
     ISSUE_PERSON_RUN),
    ("an issue's Run that ended person is read before a writer acted", 'kernel/issue.py',
     'ended = needs_person(since_writer(mine, facts), role)', 'ended = needs_person(mine, role)', ISSUE_PERSON_RUN),
    ("an issue's Run that ended person is read after the brakes", 'kernel/issue.py',
     '    ended = needs_person(since_writer(mine, facts), role)\n    if ended:\n'
     '        return _decision(facts, t.HELD, "run_needs_person", ended, t.HOLD)\n\n'
     '    # The brakes on a Run (decision 0003): the Pause, the attempts and the Run ceiling.\n'
     '    brake = brakes.on_run(_decision, facts, state, evidence, context, intent, since_writer(mine, facts), limits)\n'
     '    if brake:\n        return brake\n',
     '    brake = brakes.on_run(_decision, facts, state, evidence, context, intent, since_writer(mine, facts), limits)\n'
     '    if brake:\n        return brake\n'
     '    ended = needs_person(since_writer(mine, facts), role)\n    if ended:\n'
     '        return _decision(facts, t.HELD, "run_needs_person", ended, t.HOLD)\n',
     ISSUE_PERSON_RUN),
    # Issue 1223: the Hold stands beside a Run a pass that read the list late admitted, before the ceilings.
    ("an issue's Run that ended person is run again beside a Run in flight", 'kernel/issue.py',
     '    ended = needs_person(since_writer(mine, facts), wanted[0]) if flight and isinstance(wanted, tuple) else []\n',
     '    ended = []\n', ISSUE_PERSON_IN_FLIGHT),
    ("an issue's Run that ended person beside a Run in flight is read before a writer acted", 'kernel/issue.py',
     '    ended = needs_person(since_writer(mine, facts), wanted[0]) if flight and isinstance(wanted, tuple) else []\n',
     '    ended = needs_person(mine, wanted[0]) if flight and isinstance(wanted, tuple) else []\n',
     ISSUE_PERSON_IN_FLIGHT),
    ("an issue's Run that ended person beside a Run in flight is read after the ceilings", 'kernel/issue.py',
     '    ended = needs_person(since_writer(mine, facts), wanted[0]) if flight and isinstance(wanted, tuple) else []\n',
     '    ended = needs_person(since_writer(mine, facts), wanted[0]) if flight and isinstance(wanted, tuple) and not '
     'brakes.run_ceilings(_decision, facts, evidence, wanted[1], [r for r in since_writer(mine, facts) '
     'if r["status"] == "completed"], limits) else []\n',
     ISSUE_PERSON_IN_FLIGHT),
    # Whether `apply` may write: the Kernel, asked again before any Effect, admits the same Run for the same content
    # and the same branch head; the default branch moving does not stop it (I-38, I-21, issue 1059).
    # Issue 838: where the branch does not exist, the opening Run is admitted for the commit it lands on.
    ("an unread base at the second asking is still admitted", ISSUE_PY,
     '    was, now = admitted.get("admit"), again.get("admit")\n',
     '    if again.get("reason") == "base_unreadable":\n        return True\n    was, now = admitted.get("admit"), again.get("admit")\n',
     ("tests.test_issue.Apply.test_the_default_branch_moving_does_not_stop_the_opening_run_and_a_branch_made_does",)),
    ("the default branch moving stops the opening Run", ISSUE_PY,
     "    return whole and same == _but_base(was)\n", "    return whole and now == was\n",
     ("tests.test_issue.Apply.test_the_default_branch_moving_does_not_stop_the_opening_run_and_a_branch_made_does",)),
    ("an admission named in part is still admitted", ISSUE_PY, "    return whole and same ==", "    return same ==",
     ("tests.test_issue.Apply.test_an_admission_named_in_part_is_none",)),
    ("an admission of no base is still admitted where the second asking has one", ISSUE_PY,
     '    if "base_head" in now and not (readable_base(was) and readable_base(now)):\n        return False\n', "",
     ("tests.test_issue.Apply.test_the_default_branch_moving_does_not_stop_the_opening_run_and_a_branch_made_does",)),
    ("an admission's base need name no commit", ISSUE_PY,
     'if "base_head" in now and not (readable_base(was) and readable_base(now)):', 'if "base_head" in now and not readable_base(now):',
     ("tests.test_issue.Apply.test_the_default_branch_moving_does_not_stop_the_opening_run_and_a_branch_made_does",)),
    ("the second asking's base need name no commit", ISSUE_PY,
     'if "base_head" in now and not (readable_base(was) and readable_base(now)):', 'if "base_head" in now and not readable_base(was):',
     ("tests.test_issue.Apply.test_the_default_branch_moving_does_not_stop_the_opening_run_and_a_branch_made_does",)),
    ("a base on one admission alone is left out", ISSUE_PY,
     '    if ("base_head" in now) != ("base_head" in was):\n        return False\n', "",
     ("tests.test_issue.Apply.test_the_default_branch_moving_does_not_stop_the_opening_run_and_a_branch_made_does",)),
    ("an admission that was no mapping is asked of its parts", ISSUE_PY,
     "    if not isinstance(was, dict) or not isinstance(now, dict):\n", "    if not isinstance(now, dict):\n",
     ("tests.test_issue.Apply.test_the_default_branch_moving_does_not_stop_the_opening_run_and_a_branch_made_does",)),
    ("an admission that is no mapping now is asked of its parts", ISSUE_PY,
     "    if not isinstance(was, dict) or not isinstance(now, dict):\n", "    if not isinstance(was, dict):\n",
     ("tests.test_issue.Apply.test_the_default_branch_moving_does_not_stop_the_opening_run_and_a_branch_made_does",)),
    # What apply re-asks (I-21, I-38).
    ("apply writes whatever Run the Kernel admits now", ISSUE_PY,
     '    return whole and same == _but_base(was)\n', '    return True\n', ISSUE_TESTS),
    ("apply writes when nothing is admitted", ISSUE_PY,
     '    if not isinstance(was, dict) or not isinstance(now, dict):\n        return False\n',
     '    if not isinstance(was, dict) or not isinstance(now, dict):\n        return now == was\n', ISSUE_TESTS),
    # An admission with its base left out, which the second asking compares.
    # Issue 838: where the branch does not exist, the opening Run is admitted for the commit it lands on.
    ("the branch head is left out with the base", ISSUE_PY,
     'for part in admit if part != "base_head"}', 'for part in admit if part not in ("base_head", "branch_head")}',
     ("tests.test_issue.Apply.test_the_default_branch_moving_does_not_stop_the_opening_run_and_a_branch_made_does",)),
]
