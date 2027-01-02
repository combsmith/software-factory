"""The mutants of `kernel/decide.py`: tools/mutants.py runs them."""

from tools.mutants_of.common import LASTING, PERSON_RUN, PUSHER_TESTS, STOOD

DEQUEUE_IF = '    if d.get("dequeue"):\n'
DEQUEUE = ('        return _decision(facts, state, reason, evidence, t.ACT, action="dequeue",'
           ' content_id=facts["content_id"])\n')
PERSON_IN_FLIGHT = ('tests.test_decide.Ceilings.test_a_run_that_ended_person_holds_the_item_while_another_run_is_in_flight',)
LAPS = ("tests.test_decide.Ceilings.test_the_laps_of_a_lenss_rejecting_reviews_are_held_at_max_rounds",)
TARGETS = ('kernel/decide.py',)
MUTANTS = [
    # Issue 519: a description edited after the first approval since a person looked holds the item.
    ('description_edited_after_approval calls nobody', 'kernel/decide.py',
     '    "description_edited_after_approval", "description_unreadable",\n',
     '    "description_unreadable",\n', ('tests.test_decide.Convergence.test_a_description_edited_after_the_approval_holds_until_a_person_approves',)),
    # Issue 389, decision 0086: a thread its Lens accepted is resolved by the Kernel's act.
    ('a resolve act is held at the Run ceiling', 'kernel/decide.py',
     '        return (config["author_role"], "fix-findings")\n    return None\n',
     '        return (config["author_role"], "fix-findings")\n    if reason == "resolve_due":\n'
     '        return (config["owner_role"], "adjudicate-findings")\n    return None\n', ('tests.test_decide.OnlyAPersonEnds',)),
    # A thread that cannot be read calls the Maintainer.
    ("an unreadable thread is not the Maintainer's to see", "kernel/decide.py",
     '"review_unreadable", "thread_unreadable",', '"review_unreadable",', ("tests.test_decide.OnlyAPersonEnds",)),
    # Issue 1313: a deferral on facts read short that has lasted past its Lifecycle's bound calls a person.
    ("a lasting deferral needs no person", "kernel/decide.py", '    "facts_incomplete_lasting",\n', "", LASTING),
    ("a lasting deferral on facts read short calls no one", "kernel/decide.py",
     'if reason == "facts_incomplete" and lasting(', 'if False and lasting(', LASTING),
    ("any deferral with no State lasts", "kernel/decide.py",
     'if reason == "facts_incomplete" and lasting(', "if lasting(", LASTING),
    # An unreadable label event is the Maintainer's to see.
    ("an unreadable label event is not the Maintainer's to see", "kernel/decide.py",
     '"thread_unreadable", "label_unreadable",', '"thread_unreadable",', ("tests.test_decide.OnlyAPersonEnds",)),
    # Decision 0232: a pull request the Factory opened stands with its issue, held while a person holds or has closed it.
    ('a pull request held for its issue calls nobody', 'kernel/decide.py',
     '"human_hold", "issue_stopped", "issue_stands_unreadable",',
     '"human_hold", "issue_stands_unreadable",', STOOD),
    ('an issue that was not read calls nobody', 'kernel/decide.py',
     '"human_hold", "issue_stopped", "issue_stands_unreadable",',
     '"human_hold", "issue_stopped",', STOOD),
    # Who the status on the item calls (_attention, NEEDS_YOU_REASONS).
    ("a pull request that is not served is someone's to see", "kernel/decide.py",
     '    if state in t.ADMITS_NOTHING or state == t.DRAFT or reason == "hands_off":\n',
     '    if state in (t.MERGED, t.CLOSED) or state == t.DRAFT or reason == "hands_off":\n',
     ("tests.test_decide.Classes",)),
    ("an unreadable review is not the Maintainer's to see", "kernel/decide.py",
     '"check_unreadable", "review_unreadable",', '"check_unreadable",', ("tests.test_decide.HumanControl",)),
    ("an item with no State is never the Maintainer's to see", "kernel/decide.py",
     "    if state is None and reason not in NEEDS_YOU_REASONS:\n", "    if state is None:\n",
     ("tests.test_decide.HumanControl",)),
    # Issue 163: the last pusher is read from the head branch's activity, and one nobody can name lets nothing through.
    ("an unreadable last pusher calls nobody", "kernel/decide.py",
     '    "last_pusher_unreadable",\n', "", PUSHER_TESTS),
    # Convergence's fourth condition: the acceptance contract (I-31).
    ("a failed criterion admits no fix Run", "kernel/decide.py",
     '"findings_open", "acceptance_failed"):\n', '"findings_open"):\n', ("tests.test_decide.Acceptance",)),
    ("unreadable acceptance is not the Maintainer's to see", "kernel/decide.py",
     '    "acceptance_unreadable", "acceptance_bounded",', '    "acceptance_bounded",', ("tests.test_decide.Acceptance",)),
    # The contract a person approved, and the reporter its kind names (issue 108, decision 0025).
    ("a contract no person approved is not the Maintainer's to see", "kernel/decide.py",
     '    "contract_not_approved", "contract_changed",', '    "contract_changed",', ("tests.test_decide.Acceptance",)),
    ("a contract changed since is not the Maintainer's to see", "kernel/decide.py",
     '    "contract_not_approved", "contract_changed", "acceptance_reporters_unreadable",\n',
     '    "contract_not_approved", "acceptance_reporters_unreadable",\n', ("tests.test_decide.Acceptance",)),
    # The fix round on issue 108: the configuration's reporters are read.
    ("reporters that cannot be read are not the Maintainer's to see", "kernel/decide.py",
     ' "acceptance_reporters_unreadable",\n', "\n", ("tests.test_decide.Acceptance",)),
    # A required model Lens has reported only through a review of this content that succeeded, and a Result that
    # leaves a criterion of its rubric uncovered is refused (decision 0029, I-37).
    ("a success with a fault is not the Maintainer's to see", "kernel/decide.py",
     '    "run_unreadable", "model_lens_input_needs_person",\n', '    "model_lens_input_needs_person",\n',
     ('tests.test_decide.AReviewThatReported.test_a_review_that_succeeded_with_a_fault_is_unreadable',)),
    # A change to the Factory's own rules or a Lens's input is reviewed by every model Lens (decision 0020, I-45).
    ("an unreadable list of protected paths is not the Maintainer's to see", "kernel/decide.py",
     ' "protected_paths_unreadable",\n', "\n", ("tests.test_decide.TheFactorysOwnRules",)),
    ("unreadable paths are not the Maintainer's to see", "kernel/decide.py",
     ' "paths_unreadable", "protected_paths_unreadable",', ' "protected_paths_unreadable",',
     ("tests.test_decide.TheFactorysOwnRules",)),
    # Issue 757: a Role's Run that ended environment or never started is counted apart from the Run ceiling.
    ("the bound apart calls nobody", "kernel/decide.py",
     '"run_ceiling", "environment_ceiling", "max_rounds"', '"run_ceiling", "max_rounds"', ("tests.test_decide.Ceilings.test_a_run_that_spent_no_model_is_counted_apart_from_the_run_ceiling",)),
    # The act ceiling and an unreadable check call the Maintainer.
    ("the act ceiling is not the Maintainer's to see", "kernel/decide.py",
     '"awaiting_human", "act_ceiling",', '"awaiting_human",', ("tests.test_decide.Ceilings",)),
    ("an unreadable check is not the Maintainer's to see", "kernel/decide.py",
     '"act_ceiling", "check_unreadable",', '"act_ceiling",', ("tests.test_decide.Content",)),
    # Issue 855: with two model Lenses, the one the evidence names is the one admitted.
    ("the first model Lens is admitted whatever the evidence names", "kernel/decide.py",
     '        return (evidence[0], "review-change")\n', '        return (config["required_lenses"]["model"][0], "review-change")\n',
     ("tests.test_decide.OnlyAPersonEnds.test_with_two_model_lenses_the_one_awaited_is_the_one_admitted",)),
    # Decision 0248: every reason is in one of two sets, a pull request's and an issue's own.
    ("a Kernel module binds the name reason by an import", "kernel/decide.py",
     "from kernel import brakes\n", "from kernel import brakes\nfrom kernel import gate as reason\n",
     ("tests.test_reasons.Written.test_every_reason_the_kernel_writes_is_in_its_set",)),
    # Issue 140: a change to a model Lens's own inputs needs a person.
    ("a change to a model Lens's input is nobody's to see", 'kernel/decide.py',
     '    "run_unreadable", "model_lens_input_needs_person",\n',
     '    "run_unreadable",\n', ('tests.test_decide.TheFactorysOwnRules.test_a_change_to_a_model_lenss_own_input_waits_for_a_person',)),
    # A change to a path only a person decides waits under its own code (issue 746, decision 0207).
    ("a change to a person-only path is nobody's to see", 'kernel/decide.py',
     '    "path_needs_person",\n',
     '',
     ('tests.test_decide.TheFactorysOwnRules.test_a_change_to_a_path_only_a_person_decides_waits_for_a_person',)),
    ("a criterion waiting for a person is nobody's to see", 'kernel/decide.py', '    "acceptance_needs_person",\n', '',
     ("tests.test_decide.Acceptance.test_only_human_criteria_lacking_wait_for_a_person_and_a_reported_one_for_its_reporter",)),
    ("a criterion no Lens may report is nobody's to see", 'kernel/decide.py', '    "acceptance_no_reporter",\n', '',
     ("tests.test_decide.Acceptance.test_a_criterion_no_lens_may_report_is_a_hold",)),
    # Issue 838: a Run that ended on a code only a person can mend, its fault `person`, holds the item for a person.
    ("a Run that ended person is nobody's to see", 'kernel/decide.py', '    "run_needs_person",\n', '', PERSON_RUN),
    ("a Run that ended person is run again", 'kernel/decide.py',
     '    if ended:\n        return _decision(facts, t.HELD, "run_needs_person", ended, t.HOLD)\n', '',
     PERSON_RUN),
    ("a Run that ended person is read before a writer acted", 'kernel/decide.py',
     'ended = needs_person(since_writer(mine, facts), role)', 'ended = needs_person(mine, role)', PERSON_RUN),
    ("a Run that ended person is read after the brakes", 'kernel/decide.py',
     '    ended = needs_person(since_writer(mine, facts), role)\n    if ended:\n'
     '        return _decision(facts, t.HELD, "run_needs_person", ended, t.HOLD)\n\n'
     '    # The brakes on a Run, in kernel/brakes.py: the Pause, the loop counts and the Run ceiling. The Pause stops an act\n'
     '    # above, too.\n    limits = config["limits"]\n'
     '    brake = brakes.fix_rounds(_decision, facts, reason, evidence, since_writer(mine, facts), limits,\n'
     '                              config["owner_role"])\n    if brake:\n        return brake\n'
     '    brake = brakes.on_run(_decision, facts, state, evidence, context, intent, since_writer(mine, facts), limits)\n'
     '    if brake:\n        return brake\n',
     '    limits = config["limits"]\n'
     '    brake = brakes.fix_rounds(_decision, facts, reason, evidence, since_writer(mine, facts), limits,\n'
     '                              config["owner_role"])\n    if brake:\n        return brake\n'
     '    brake = brakes.on_run(_decision, facts, state, evidence, context, intent, since_writer(mine, facts), limits)\n'
     '    if brake:\n        return brake\n'
     '    ended = needs_person(since_writer(mine, facts), role)\n    if ended:\n'
     '        return _decision(facts, t.HELD, "run_needs_person", ended, t.HOLD)\n',
     PERSON_RUN),
    # Decision 0216: the author Role's fix is admitted only on a pull request the Factory opened (issue 823).
    ("the author's fix is admitted on anyone's pull request", "kernel/decide.py",
     '        if config["author_role"] is None or not opened_for_an_issue(facts):\n',
     '        if config["author_role"] is None:\n', ("tests.test_decide.Ceilings.test_the_authors_fix_is_admitted_only_on_a_pull_request_the_factory_opened",)),
    ("a fix is admitted on the Factory's pull request with no author Role named", "kernel/decide.py",
     '        if config["author_role"] is None or not opened_for_an_issue(facts):\n',
     '        if not opened_for_an_issue(facts):\n',
     ("tests.test_decide.Ceilings.test_no_author_role_means_nobody_is_admitted_to_fix",)),
    ("a review is admitted only on a pull request the Factory opened", "kernel/decide.py",
     '    if state == t.VERIFYING and reason == "awaiting_review":\n',
     '    if state == t.VERIFYING and reason == "awaiting_review" and opened_for_an_issue(facts):\n', ("tests.test_decide.Ceilings.test_the_authors_fix_is_admitted_only_on_a_pull_request_the_factory_opened",)),
    ("an adjudication is admitted only on a pull request the Factory opened", "kernel/decide.py",
     '        return (config["author_role"], "fix-findings")\n    return None\n',
     '        return (config["author_role"], "fix-findings")\n    if state == t.ADJUDICATING and reason != "resolve_due" and opened_for_an_issue(facts):\n'
     '        return (config["owner_role"], "adjudicate-findings")\n    return None\n', ("tests.test_decide.Ceilings.test_the_authors_fix_is_admitted_only_on_a_pull_request_the_factory_opened",)),
    # Issue 2771: no Role declares the ruling Run, so the owner's turn admits none and calls a person.
    ("the owner's turn admits a ruling Run", "kernel/decide.py",
     '        return (config["author_role"], "fix-findings")\n    return None\n',
     '        return (config["author_role"], "fix-findings")\n    if state == t.ADJUDICATING and reason != "resolve_due":\n'
     '        return (config["owner_role"], "adjudicate-findings")\n    return None\n',
     ("tests.test_decide.Convergence.test_the_owners_turn_calls_a_person_and_admits_no_run",)),
    ("the owner's turn calls nobody", "kernel/decide.py",
     '    "adjudication_needs_person",\n', '',
     ("tests.test_decide.Convergence.test_the_owners_turn_calls_a_person_and_admits_no_run",)),
    # Issue 2735: no fix is admitted for what the Harness builds none for.
    ("a conflict admits the author's fix", "kernel/decide.py",
     '    if state == t.ADDRESSING and reason in ("check_failed", "findings_open", "acceptance_failed"):\n',
     '    if state == t.ADDRESSING and reason in ("check_failed", "findings_open", "acceptance_failed", "conflict"):\n',
     ("tests.test_decide.Content.test_a_conflict_admits_no_fix_until_one_is_built",)),
    ("a person's Finding admits the author's fix", "kernel/decide.py",
     '    if state == t.ADDRESSING and reason in ("check_failed", "findings_open", "acceptance_failed"):\n',
     '    if state == t.ADDRESSING and reason in ("check_failed", "findings_open", "acceptance_failed",'
     ' "human_finding"):\n',
     ("tests.test_decide.HumanControl.test_a_writers_request_for_changes_does_not_converge",)),
    # Issue 2766: a conflict calls a person on a pull request the Factory opened, and on no other.
    ("a conflict on the Factory's own pull request calls nobody", "kernel/decide.py",
     '    if reason in NEEDS_YOU_REASONS or (reason == "conflict" and opened_for_an_issue(facts)):\n',
     '    if reason in NEEDS_YOU_REASONS:\n',
     ("tests.test_decide.Content.test_a_conflict_calls_a_person_only_on_a_pull_request_the_factory_opened",)),
    ("a conflict on anyone's pull request calls a person", "kernel/decide.py",
     '    if reason in NEEDS_YOU_REASONS or (reason == "conflict" and opened_for_an_issue(facts)):\n',
     '    if reason in NEEDS_YOU_REASONS or reason == "conflict":\n',
     ("tests.test_decide.Content.test_a_conflict_calls_a_person_only_on_a_pull_request_the_factory_opened",)),
    ("a conflict beside an open thread calls nobody", "kernel/decide.py",
     '    if reason in NEEDS_YOU_REASONS or (reason == "conflict" and opened_for_an_issue(facts)):\n',
     '    if reason in NEEDS_YOU_REASONS or (reason == "conflict" and opened_for_an_issue(facts) and not facts["threads"]):\n',
     ("tests.test_decide.Content.test_a_conflict_calls_a_person_only_on_a_pull_request_the_factory_opened",)),
    ("a conflict that ends a Hold on the approval or the acts calls nobody", "kernel/decide.py",
     '    if reason in NEEDS_YOU_REASONS or (reason == "conflict" and opened_for_an_issue(facts)):\n',
     '    if reason in NEEDS_YOU_REASONS or (reason == "conflict" and opened_for_an_issue(facts)\n                                       and not facts["reviews"] and not facts["acts_since_writer"]):\n',
     ("tests.test_decide.Content.test_a_conflict_calls_a_person_only_on_a_pull_request_the_factory_opened",)),
    # #193's ruling 6: the status on the item, and what a pass carries for it.
    ('left alone with the timeline not read is not', 'kernel/decide.py',
     'return timeline_short(facts) or unreadable_labels',
     'return facts.get("timeline_bounded", False) is not False or unreadable_labels', ('tests.test_decide.HumanControl.test_an_item_is_left_alone_for_a_persons_hands_off_or_labels_that_cannot_be_read',)),
    ('left alone with a label event not read is not', 'kernel/decide.py',
     ' or unreadable_labels(facts, config) or hands_off(facts, config)',
     ' or hands_off(facts, config)', ('tests.test_decide.HumanControl.test_an_item_is_left_alone_for_a_persons_hands_off_or_labels_that_cannot_be_read',)),
    ("an item whose timeline was cut at its bound is written on", 'kernel/decide.py',
     'return timeline_short(facts) or unreadable_labels',
     'return facts["complete"]["timeline"] is not True or unreadable_labels', ('tests.test_decide.HumanControl.test_an_item_is_left_alone_for_a_persons_hands_off_or_labels_that_cannot_be_read',)),
    ("a person's hands-off leaves nothing alone", 'kernel/decide.py',
     ' or hands_off(facts, config)\n',
     '\n', ('tests.test_decide.HumanControl.test_an_item_is_left_alone_for_a_persons_hands_off_or_labels_that_cannot_be_read',)),
    # Issue 849: a read cut at its bound defers on its own code and calls a person.
    ('a cut acceptance read calls no one', 'kernel/decide.py',
     '"acceptance_unreadable", "acceptance_bounded", "timeline_bounded",', '"acceptance_unreadable", "timeline_bounded",', ('tests.test_decide.Acceptance.test_an_acceptance_read_cut_at_its_bound_defers_on_its_own_code_and_calls_a_person',)),
    ('a cut timeline calls no one', 'kernel/decide.py',
     '"acceptance_bounded", "timeline_bounded", "paths_unreadable"', '"acceptance_bounded", "paths_unreadable"', ('tests.test_decide.Readability.test_a_timeline_cut_at_its_bound_defers_on_its_own_code_and_calls_a_person',)),
    # Issue 1185: a bound pull request whose closing references name another issue calls a person.
    ('another issue named calls no one', 'kernel/decide.py',
     '    "closes_another_issue",\n', '', ('tests.test_decide.Acceptance.test_a_bound_pull_request_whose_closing_references_name_another_issue_calls_a_person',)),
    # Issue 195, ruling 4: an act or a Run asks the Kernel again before it writes (I-38).
    ("an act or a Run is still wanted for another item", "kernel/decide.py",
     ' or again.get("item") != decided.get("item"):\n',
     ':\n', ("tests.test_decide.StillWanted", "tests.test_decide.TheFactorysOwnRules")),
    ("an act or a Run is still wanted for an item that cannot be read", "kernel/decide.py",
     ' or not _a_pull_request(decided.get("item")) \\\n', ' \\\n', ("tests.test_decide.StillWanted", "tests.test_decide.TheFactorysOwnRules")),
    ("the item asked again is not read", "kernel/decide.py",
     '            or not _a_pull_request(again.get("item")) or', '            or', ("tests.test_decide.StillWanted", "tests.test_decide.TheFactorysOwnRules")),
    ("a repo is any truthy value", "kernel/decide.py",
     'isinstance(repo, str) and bool(repo)', 'bool(repo)', ("tests.test_decide.StillWanted", "tests.test_decide.TheFactorysOwnRules")),
    ("an issue is read as a pull request", "kernel/decide.py",
     '    if not isinstance(item, dict) or item.get("type") != "pull_request":\n', '    if not isinstance(item, dict):\n', ("tests.test_decide.StillWanted", "tests.test_decide.TheFactorysOwnRules")),
    ("a pull request with no repo is whole", "kernel/decide.py",
     '    return isinstance(repo, str) and bool(repo) and isinstance(number, int)', '    return isinstance(number, int)', ("tests.test_decide.StillWanted", "tests.test_decide.TheFactorysOwnRules")),
    ("a pull request of any number is whole", "kernel/decide.py",
     ' and isinstance(number, int) and not isinstance(number, bool) and number > 0\n', '\n', ("tests.test_decide.StillWanted", "tests.test_decide.TheFactorysOwnRules")),
    ("a Run named in part is still wanted", "kernel/decide.py",
     '        return (whole and decided.get("outcome")', '        return (decided.get("outcome")', ("tests.test_decide.StillWanted", "tests.test_decide.TheFactorysOwnRules")),
    ("a Run of an empty part is still wanted", "kernel/decide.py",
     'isinstance(admit.get(part), str) and admit.get(part)\n', 'admit.get(part) is not None\n', ("tests.test_decide.StillWanted", "tests.test_decide.TheFactorysOwnRules")),
    ("a Run is still wanted whatever the Kernel decides again", "kernel/decide.py",
     ' and again.get("outcome") == t.ADMIT\n', '\n', ("tests.test_decide.StillWanted", "tests.test_decide.TheFactorysOwnRules")),
    ("a Decision that admits nothing is still wanted as a Run", "kernel/decide.py",
     '        return (whole and decided.get("outcome") == t.ADMIT and', '        return (whole and', ("tests.test_decide.StillWanted", "tests.test_decide.TheFactorysOwnRules")),
    ("a Run is still wanted whatever is admitted again", "kernel/decide.py",
     '                and again.get("admit") == admit)\n',
     '                )\n', ("tests.test_decide.StillWanted", "tests.test_decide.TheFactorysOwnRules")),
    ("anything decided is still wanted", "kernel/decide.py",
     '            or not content:\n        return False\n',
     '            or not content:\n        return True\n', ("tests.test_decide.StillWanted", "tests.test_decide.TheFactorysOwnRules")),
    ("a Decision that is no act is still wanted as an approval", "kernel/decide.py",
     '    if decided.get("outcome") != t.ACT or decided.get("action")',
     '    if decided.get("action")', ("tests.test_decide.StillWanted", "tests.test_decide.TheFactorysOwnRules")),
    ("an enqueue is still wanted as an approval", "kernel/decide.py",
     ' or decided.get("action") != "issue_approval" or not isinstance',
     ' or not isinstance', ("tests.test_decide.StillWanted", "tests.test_decide.TheFactorysOwnRules")),
    ("an approval of no content is still wanted", "kernel/decide.py",
     ' or not isinstance(content, str) \\\n            or not content:\n',
     ':\n', ("tests.test_decide.StillWanted", "tests.test_decide.TheFactorysOwnRules")),
    ("an approval is still wanted whatever the Kernel decides again", "kernel/decide.py",
     '    return (again.get("outcome") == t.ACT and again.get("action") == "issue_approval"\n            and again.get("content_id") == decided.get("content_id"))\n',
     '    return True\n', ("tests.test_decide.StillWanted", "tests.test_decide.TheFactorysOwnRules")),
    ("an approval is still wanted for other content", "kernel/decide.py",
     ' == "issue_approval"\n            and again.get("content_id") == decided.get("content_id"))\n',
     ' == "issue_approval")\n', ("tests.test_decide.StillWanted", "tests.test_decide.TheFactorysOwnRules")),
    ("an approval is still wanted as another act", "kernel/decide.py",
     '    return (again.get("outcome") == t.ACT and again.get("action") == "issue_approval"\n',
     '    return (again.get("outcome") == t.ACT\n', ("tests.test_decide.StillWanted", "tests.test_decide.TheFactorysOwnRules")),
    ("an approval is still wanted whatever the outcome", "kernel/decide.py",
     '    return (again.get("outcome") == t.ACT and again.get("action") == "issue_approval"\n',
     '    return (again.get("action") == "issue_approval"\n', ("tests.test_decide.StillWanted", "tests.test_decide.TheFactorysOwnRules")),
    # Issue 389, decision 0086: a thread its Lens accepted is resolved by the Kernel's act.
    ('the resolve act is another act', 'kernel/decide.py',
     '    if reason == "resolve_due":\n        return "resolve_thread"\n',
     '', ('tests.test_decide.OnlyAPersonEnds',)),
    ('a resolve act is never made', 'kernel/decide.py',
     '    if state == t.CONVERGED or reason == "resolve_due":',
     '    if state == t.CONVERGED:', ('tests.test_decide.OnlyAPersonEnds',)),
    # A pull request's wait goes stale by its own Lifecycle, and a context that cannot be read raises nothing.
    ("a pull request's Lifecycle is read from the configuration by force", "kernel/decide.py",
     'overdue(config.get("lifecycle"), WORK_ITEM', 'overdue(config["lifecycle"], WORK_ITEM',
     ('tests.test_decide.Staleness.test_a_lifecycle_whose_limit_cannot_be_read_shows_the_wait_as_stale',)),
    ("a context that cannot be read raises on a pull request", "kernel/decide.py",
     "    known = context if isinstance(context, dict) else {}\n", "    known = context\n",
     ('tests.test_decide.Staleness.test_a_context_that_cannot_be_read_says_nothing_of_the_passes',)),
    # The brakes are asked about every act, and an approval's allowance is counted from the last writer's action.
    ("the brakes are not asked about an act", "kernel/decide.py",
     "    brake = brakes.on_act(", "    brake = None and brakes.on_act(", ("tests.test_decide.Readability",)),
    ("a writer's action does not renew an approval's allowance", "kernel/decide.py",
     "    since = since_writer(mine, facts)\n", "    since = mine\n", ("tests.test_decide.Ceilings",)),
    # Decision 0036: a Run listed before its run-name defers every admission, an approval among them, after the brakes.
    ("an unidentified Run lets an approval through", "kernel/decide.py",
     '    if action == "issue_approval" and unnamed_within(context, now, config["limits"]) != []:\n', "    if False:\n",
     ('tests.test_decide.UnidentifiedRuns.test_an_unidentified_run_defers_an_approval',)),
    ("an unreadable list of unidentified Runs lets an approval through", "kernel/decide.py",
     '    if action == "issue_approval" and unnamed_within(context, now, config["limits"]) != []:\n',
     '    if action == "issue_approval" and unnamed_within(context, now, config["limits"]):\n',
     ('tests.test_decide.UnidentifiedRuns.test_a_list_of_unidentified_runs_that_cannot_be_read_defers_an_approval',)),
    # Written out from moved_after: the brakes' call in _act moved down to just after the deferral of an unidentified
    # Run. An edit between the two makes it STALE; rebuild it from those two texts in kernel/decide.py.
    ("an unidentified Run hides an approval's Hold", "kernel/decide.py",
     '    brake = brakes.on_act(_decision, facts, state, evidence, context, action, since, config["limits"],\n                          acted_since_writer(mine, facts))\n    if brake:\n        return brake\n    # An approval is a Run, so a Run that cannot be told whose it is defers it. An enqueue admits none (decision 0036);\n    # once it is a Run of the queue App\'s, the queue step reads the item again and sends nothing it finds done (issue 381).\n    if action == "issue_approval" and unnamed_within(context, now, config["limits"]) != []:\n        return _decision(facts, state, "run_unidentified", evidence, t.DEFER)\n', '    # An approval is a Run, so a Run that cannot be told whose it is defers it. An enqueue admits none (decision 0036);\n    # once it is a Run of the queue App\'s, the queue step reads the item again and sends nothing it finds done (issue 381).\n    if action == "issue_approval" and unnamed_within(context, now, config["limits"]) != []:\n        return _decision(facts, state, "run_unidentified", evidence, t.DEFER)\n    brake = brakes.on_act(_decision, facts, state, evidence, context, action, since, config["limits"],\n                          acted_since_writer(mine, facts))\n    if brake:\n        return brake\n',
     ('tests.test_decide.UnidentifiedRuns.test_an_unidentified_run_defers_an_approval',)),
    ("an unidentified Run defers an enqueue", "kernel/decide.py",
     '    if action == "issue_approval" and unnamed_within(context, now, config["limits"]) != []:\n',
     '    if unnamed_within(context, now, config["limits"]) != []:\n',
     ('tests.test_decide.UnidentifiedRuns.test_an_unidentified_run_stops_no_enqueue_and_no_dequeue',)),
    # Issue 270: an unidentified Run past max_unnamed_run_seconds defers nothing and is one alert, by its run id.
    ("an alert of a configuration that is no object raises", "kernel/decide.py",
     '    limits = config.get("limits") if isinstance(config, dict) else None\n', '    limits = config["limits"]\n',
     ('tests.test_decide.UnidentifiedRuns.test_an_unidentified_run_that_cannot_be_read_defers_and_raises_no_alert',)),
    ("the bound of Runs unnamed comes before an approval's brakes", "kernel/decide.py",
     '    brake = brakes.on_act(_decision, facts, state, evidence, context, action, since, config["limits"],\n                          acted_since_writer(mine, facts))\n    if brake:\n        return brake\n',
     '    past = unnamed_past(context, now, config["limits"]) if action == "issue_approval" else []\n    if past and len(past) > config["limits"]["max_unnamed_runs"]:\n        return _decision(facts, state, "runs_unnamed", evidence, t.DEFER)\n    brake = brakes.on_act(_decision, facts, state, evidence, context, action, since, config["limits"],\n                          acted_since_writer(mine, facts))\n    if brake:\n        return brake\n',
     ('tests.test_decide.UnidentifiedRuns.test_past_max_unnamed_runs_every_run_defers',)),
    ("the scope's reading never defers", "kernel/decide.py",
     '    defers = unnamed_within(context, now, limits) != []\n', '    defers = False\n',
     ('tests.test_decide.UnidentifiedRuns.test_the_scope_reads_the_unnamed_runs_as_each_decision_does',)),
    ("the scope's reading is never bounded", "kernel/decide.py",
     '"bounded": not defers and bool(alerts) and len(alerts) > most}', '"bounded": False}',
     ('tests.test_decide.UnidentifiedRuns.test_the_scope_reads_the_unnamed_runs_as_each_decision_does',)),
    ("the scope's bound is reached at the bound", "kernel/decide.py",
     '"bounded": not defers and bool(alerts) and len(alerts) > most}',
     '"bounded": not defers and bool(alerts) and len(alerts) >= most}',
     ('tests.test_decide.UnidentifiedRuns.test_the_scope_reads_the_unnamed_runs_as_each_decision_does',)),
    ("an approval past the bound of Runs unnamed goes ahead", "kernel/decide.py",
     '    if past and len(past) > config["limits"]["max_unnamed_runs"]:\n', "    if False:\n", ('tests.test_decide.UnidentifiedRuns.test_past_max_unnamed_runs_every_run_defers',)),
    ("the approval reads the bound with none past the window", "kernel/decide.py",
     '    if past and len(past) > config["limits"]["max_unnamed_runs"]:\n',
     '    if len(past) > config["limits"]["max_unnamed_runs"]:\n', ('tests.test_decide.UnidentifiedRuns.test_past_max_unnamed_runs_every_run_defers',)),
    ("as many Runs unnamed past the window as the bound defer an approval", "kernel/decide.py",
     'if past and len(past) > config["limits"]["max_unnamed_runs"]:',
     'if past and len(past) >= config["limits"]["max_unnamed_runs"]:', ('tests.test_decide.UnidentifiedRuns.test_past_max_unnamed_runs_every_run_defers',)),
    ("the bound of Runs unnamed defers an enqueue", "kernel/decide.py",
     '    past = unnamed_past(context, now, config["limits"]) if action == "issue_approval" else []\n',
     '    past = unnamed_past(context, now, config["limits"])\n', ('tests.test_decide.UnidentifiedRuns.test_past_max_unnamed_runs_every_run_defers',)),
    # A deferral of the whole scope never goes stale, and a stale wait changes only who the status calls.
    ("a deferral of the whole scope goes stale", "kernel/decide.py",
     ' and d["reason"] not in t.SCOPE_DEFERRALS', "", ("tests.test_decide.Staleness",)),
    ("a stale wait changes what happens", "kernel/decide.py",
     "        return dict(d, attention=t.STALE)\n", "        return dict(d, attention=t.STALE, outcome=t.NOTHING)\n",
     ("tests.test_decide.Staleness",)),
    # _decide reads a dequeue first (FR-23, I-13): a Pause alone stops it, for the Maintainer to see; never a Run in
    # progress, a draft, a failed read or the act ceiling.
    ("a pause lets a dequeue through", "kernel/decide.py",
     "        if pause:\n", "        if False:\n", ("tests.test_decide.Queue",)),
    ("a deferred dequeue is not the Maintainer's to see", "kernel/decide.py",
     ", attention=t.NEEDS_YOU)", ")", ("tests.test_decide.Queue",)),
    ("a dequeue is held to the act ceiling", "kernel/decide.py",
     DEQUEUE,  # the replacement ends with DEQUEUE, spelled out, as data joins no strings: keep the two equal
     '        if facts.get("acts_since_writer") is None or facts["acts_since_writer"] >= config["limits"]["max_acts_per_item"]:\n            return _decision(facts, t.HELD, "act_ceiling", [], t.HOLD)\n        return _decision(facts, state, reason, evidence, t.ACT, action="dequeue", content_id=facts["content_id"])\n',
     ("tests.test_decide.Queue",)),
    ("a Run in progress keeps a pull request in the queue", "kernel/decide.py",
     DEQUEUE_IF,
     '    if in_progress(runs_on(runs, facts)):\n        return _decision(facts, state, reason, evidence, t.NOTHING, working=True)\n    if d.get("dequeue"):\n',
     ("tests.test_decide.Classes",)),
    ("a draft or a queued item is left alone before the dequeue is read", "kernel/decide.py",
     DEQUEUE_IF,
     '    if state in t.ADMITS_NOTHING or state in (t.DRAFT, t.QUEUED):\n        return _decision(facts, state, reason, evidence, t.NOTHING)\n    if d.get("dequeue"):\n',
     ("tests.test_decide.Queue",)),
    ("a read that fails defers before the dequeue is read", "kernel/decide.py",
     DEQUEUE_IF,
     '    if state is None:\n        return _decision(facts, None, reason, evidence, t.DEFER)\n    if d.get("dequeue"):\n',
     ("tests.test_decide.OnlyAPersonEnds",)),
    # Issue 381, the queue step's first part: each queue act a dispatched Run of the queue workflow once it is named.
    ('a dequeue is sent again beside its own in flight', 'kernel/decide.py',
     '        if any(r["intent"] == t.DEQUEUE_MERGE for r in in_progress(mine)):\n            return _decision(facts, state, reason, evidence, t.NOTHING)\n',
     '', ('tests.test_decide.Ceilings.test_a_queue_job_spends_no_run_when_it_lands_and_is_held_by_its_own_when_it_does_not',)),
    ('another Run in flight holds a dequeue', 'kernel/decide.py',
     '        if any(r["intent"] == t.DEQUEUE_MERGE for r in in_progress(mine)):',
     '        if in_progress(mine):', ('tests.test_decide.Ceilings.test_a_queue_job_spends_no_run_when_it_lands_and_is_held_by_its_own_when_it_does_not',)),
    ('a dequeue that keeps failing is sent for ever', 'kernel/decide.py',
     '        held = brakes.dequeue_ceiling(_decision, facts, since_writer(mine, facts), config["limits"])\n        if held:\n            return held\n',
     '', ('tests.test_decide.Ceilings.test_a_queue_job_spends_no_run_when_it_lands_and_is_held_by_its_own_when_it_does_not',)),
    # A State that admits nothing, a draft or a queued item is left alone, and a Hold is given with derive's reason,
    # never one no facts give, before a Pause or a Run in progress is read.
    ("a Run in progress on a pull request that is not served is shown as working", "kernel/decide.py",
     "    if state in t.ADMITS_NOTHING or state in (t.DRAFT, t.QUEUED):\n",
     "    if state in (t.MERGED, t.CLOSED) or state in (t.DRAFT, t.QUEUED):\n", ("tests.test_decide.Classes",)),
    ("a reason beside derive's State that no facts give", "kernel/decide.py",
     "    if state == t.HELD:\n        return _decision(facts, state, reason, evidence, t.HOLD)\n",
     '    if facts.get("frozen"):\n        return _decision(facts, state, "untested_reason", evidence, t.HOLD)\n'
     "    if state == t.HELD:\n        return _decision(facts, state, reason, evidence, t.HOLD)\n",
     ("tests.test_transitions.Transitions.test_every_state_and_reason_the_kernel_gives_has_facts",)),
    ("a pause hides the approver Hold", "kernel/decide.py",
     "    if state == t.HELD:\n        return _decision(facts, state, reason, evidence, t.HOLD)\n",
     '    if state == t.HELD and reason == "approver_is_author_or_last_pusher" and brakes.paused(_decision, facts,'
     ' state, evidence, context):\n'
     "        return brakes.paused(_decision, facts, state, evidence, context)\n"
     "    if state == t.HELD:\n        return _decision(facts, state, reason, evidence, t.HOLD)\n",
     ("tests.test_decide.HumanControl",)),
    # Decision 0003: no second Run beside one in flight; while one is, a count the completed Runs spent holds the item
    # for the approval or the Run it wants, the ceilings asked alone, before anything that defers.
    ("two Runs on one item", "kernel/decide.py",
     "    if in_progress(mine):\n", "    if False:\n", ("tests.test_decide.Classes",)),
    ("a spent count waits behind a Run in flight", "kernel/decide.py",
     '        if held:\n            return held\n        return _decision(facts, state, reason, evidence, t.NOTHING, working=True)', '        return _decision(facts, state, reason, evidence, t.NOTHING, working=True)', ("tests.test_decide.Ceilings",)),
    ("a Run in flight counts toward the ceiling", "kernel/decide.py",
     'done = [r for r in since_writer(mine, facts) if r["status"] == "completed"]', "done = since_writer(mine, facts)",
     ("tests.test_decide.Ceilings",)),
    ("a converged item's spent approvals wait behind a Run in flight", "kernel/decide.py",
     '        if state == t.CONVERGED and _action(reason) == "issue_approval":\n', "        if False:\n",
     ("tests.test_decide.Ceilings",)),
    ("a spent count of the wanted Run waits behind a Run in flight", "kernel/decide.py",
     "        elif wanted is not None:\n", "        elif False:\n", ("tests.test_decide.Ceilings",)),
    ("failed approvals hold an approved item while a Run waits", "kernel/decide.py",
     ' and _action(reason) == "issue_approval":\n', ":\n", ("tests.test_decide.Ceilings",)),
    ("a deferral hides a spent approval count while a Run waits", "kernel/decide.py",
     "held = brakes.approval_ceilings(_decision, facts, done, config[\"limits\"], t.ISSUE_APPROVAL)",
     "held = brakes.on_act(_decision, facts, state, evidence, context, _action(reason), done, config[\"limits\"],"
     " acted_since_writer(mine, facts))",
     ("tests.test_decide.Ceilings",)),
    ("spent rounds wait behind a Run in flight", "kernel/decide.py",
     'wanted[1], done, config["limits"])', 'wanted[1], done, dict(config["limits"], max_rounds=len(done) + 1))',
     ("tests.test_decide.Ceilings",)),
    ("a deferral hides a spent count of Runs while a Run waits", "kernel/decide.py",
     "held = brakes.run_ceilings(_decision, facts, evidence, wanted[1], done, config[\"limits\"])",
     "held = brakes.on_run(_decision, facts, state, evidence, context, wanted[1], done, config[\"limits\"])",
     ("tests.test_decide.Ceilings",)),
    ("the Run ceiling holds an item that wants no Run while a Run waits", "kernel/decide.py",
     "        elif wanted is not None:\n"
     '            held = brakes.run_ceilings(_decision, facts, evidence, wanted[1], done, config["limits"])\n',
     "        else:\n"
     '            held = brakes.run_ceilings(_decision, facts, evidence, wanted[1] if wanted else "", done,'
     ' config["limits"])\n', ("tests.test_decide.Ceilings",)),
    # Issue 1223: the Hold stands beside a Run a pass that read the list late admitted, before the ceilings.
    ("a Run that ended person is run again beside a Run in flight", 'kernel/decide.py',
     '        ended = needs_person(since_writer(mine, facts), wanted[0]) if wanted is not None else []\n',
     '        ended = []\n', PERSON_IN_FLIGHT),
    ("a Run that ended person beside a Run in flight is read before a writer acted", 'kernel/decide.py',
     '        ended = needs_person(since_writer(mine, facts), wanted[0]) if wanted is not None else []\n',
     '        ended = needs_person(mine, wanted[0]) if wanted is not None else []\n', PERSON_IN_FLIGHT),
    ("a Run that ended person beside a Run in flight is read after the ceilings", 'kernel/decide.py',
     '        ended = needs_person(since_writer(mine, facts), wanted[0]) if wanted is not None else []\n',
     '        ended = needs_person(since_writer(mine, facts), wanted[0]) if wanted is not None and not '
     'brakes.run_ceilings(_decision, facts, evidence, wanted[1], done, config["limits"]) else []\n',
     PERSON_IN_FLIGHT),
    # I-13: a required check with no verdict defers, and wants no Run, so the Run ceiling never holds it.
    ("a check with no verdict does not defer", "kernel/decide.py",
     '    if reason == "check_unreadable":\n', "    if False:\n", ("tests.test_decide.Content",)),
    ("the Run ceiling holds an item that wants no Run", "kernel/decide.py",
     '    if reason == "check_unreadable":\n',
     '    if reason == "check_unreadable":\n'
     '        return brakes.run_ceilings(_decision, facts, evidence, "", since_writer(mine, facts), config["limits"]) or'
     " _decision(facts, state, reason, evidence, t.DEFER)\n"
     "    if False:\n", ("tests.test_decide.Ceilings",)),
    # The brakes on a Run are asked of every Run, and before an unidentified Run defers it (decision 0036); the act
    # ceiling stops acts alone, never a Run.
    ("the brakes are not asked about a Run", "kernel/decide.py",
     "    brake = brakes.on_run(", "    brake = None and brakes.on_run(", ("tests.test_decide.Readability",)),
    ("an unidentified Run hides a Hold", "kernel/decide.py",
     '    brake = brakes.on_run(_decision, facts, state, evidence, context, intent, since_writer(mine, facts), limits)\n    if brake:\n        return brake\n\n    # Capacity and the org\'s concurrency are not brakes: they bound no cycle (§4.1), and only defer; a Run listed\n    # before its run-name defers too (decision 0036). Each is read whole, for either kind of Work item, in one place.\n    stop = run_deferral(_decision, facts, state, evidence, context, now, limits, role, config.get("pushers"))\n    if stop:\n        return stop\n', '\n    # Capacity and the org\'s concurrency are not brakes: they bound no cycle (§4.1), and only defer; a Run listed\n    # before its run-name defers too (decision 0036). Each is read whole, for either kind of Work item, in one place.\n    stop = run_deferral(_decision, facts, state, evidence, context, now, limits, role, config.get("pushers"))\n    if stop:\n        return stop\n    brake = brakes.on_run(_decision, facts, state, evidence, context, intent, since_writer(mine, facts), limits)\n    if brake:\n        return brake\n',
     ('tests.test_decide.UnidentifiedRuns.test_an_unidentified_run_is_asked_after_the_brakes',)),
    ("the act ceiling stops a Run", "kernel/decide.py",
     "    wanted = _wanted_run(facts, state, reason, config, evidence)\n",
     '    if facts.get("acts_since_writer") is None or facts["acts_since_writer"] >= config["limits"]["max_acts_per_item"]:\n'
     '        return _decision(facts, t.HELD, "act_ceiling", [], t.HOLD)\n'
     "    wanted = _wanted_run(facts, state, reason, config, evidence)\n", ("tests.test_decide.Classes",)),
    # A Role that pushes waits, in its App's installation alone, until GitHub's limit resets (issue 838).
    ("a pull request's Run is given no Role that pushes", "kernel/decide.py",
     'limits, role, config.get("pushers"))', "limits, role, [])",
     ('tests.test_decide.GitHubsLimit.test_a_pushing_roles_run_waits_in_its_installation_until_the_reset',)),
    # Issue 2078: a security thread the queue App resolved waits on a person.
    ("a security thread the queue App resolved is not the Maintainer's to see", "kernel/decide.py",
     '    "security_thread_needs_person",\n', '',
     ("tests.test_decide.OnlyAPersonEnds.test_a_security_thread_the_queue_app_resolved_waits_on_a_person_who_resolves_it_again",)),
    # Issue 2724: a fix of a Lens's Findings meets the laps of its rejecting reviews.
    ("a fix of a Lens's Findings meets no laps", "kernel/decide.py",
     '    brake = brakes.fix_rounds(_decision, facts, reason, evidence, since_writer(mine, facts), limits,\n'
     '                              config["owner_role"])\n',
     '    brake = None\n', LAPS),
    ("the laps are counted for the author's reviews", "kernel/decide.py",
     'limits,\n                              config["owner_role"])',
     'limits,\n                              config["author_role"])',
     LAPS),
    ("spent laps defer under a Pause", "kernel/decide.py",
     '    brake = brakes.fix_rounds(_decision, facts, reason, evidence, since_writer(mine, facts), limits,\n'
     '                              config["owner_role"])\n    if brake:\n        return brake\n'
     '    brake = brakes.on_run(_decision, facts, state, evidence, context, intent, since_writer(mine, facts), limits)\n'
     '    if brake:\n        return brake\n',
     '    brake = brakes.on_run(_decision, facts, state, evidence, context, intent, since_writer(mine, facts), limits)\n'
     '    if brake:\n        return brake\n'
     '    brake = brakes.fix_rounds(_decision, facts, reason, evidence, since_writer(mine, facts), limits,\n'
     '                              config["owner_role"])\n    if brake:\n        return brake\n', LAPS),
]
