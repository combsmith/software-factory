"""The mutants of `kernel/decide.py`'s module level, left_alone, _attention and _wanted_run: tools/mutants.py runs them.
Its other mutants are still in tools/mutants.py, which names the file in SPLIT until they move here (issue 1388)."""

from tools.mutants_of.common import LASTING, PERSON_RUN, PUSHER_TESTS, STOOD

TARGETS = ('kernel/decide.py',)
MUTANTS = [
    # Issue 519: a description edited after the first approval since a person looked holds the item.
    ('description_edited_after_approval calls nobody', 'kernel/decide.py',
     '    "description_edited_after_approval", "description_unreadable",\n',
     '    "description_unreadable",\n', ('tests.test_decide.Convergence.test_a_description_edited_after_the_approval_holds_until_a_person_approves',)),
    # Decision 0037: a person-only State is left by a person, or by a stranger's change left to a person.
    ('a resolve act is held at the Run ceiling', 'kernel/decide.py',
     '    if state == t.ADJUDICATING and reason != "resolve_due":',
     '    if state == t.ADJUDICATING:', ('tests.test_decide.OnlyAPersonEnds',)),
    ("an unreadable thread is not the Maintainer's to see", "kernel/decide.py",
     '"review_unreadable", "thread_unreadable",', '"review_unreadable",', ("tests.test_decide.OnlyAPersonEnds",)),
    # Issue 1313: a deferral on facts read short that has lasted past its Lifecycle's bound calls a person.
    ("a lasting deferral needs no person", "kernel/decide.py", '    "facts_incomplete_lasting",\n', "", LASTING),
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
     ',\n                                              "acceptance_failed")', ")", ("tests.test_decide.Acceptance",)),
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
    # Issue 838: a Run that ended on a code only a person can mend, its fault `person`, holds the item for a person.
    ("a Run that ended person is nobody's to see", 'kernel/decide.py', '    "run_needs_person",\n', '', PERSON_RUN),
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
     '    if state == t.ADJUDICATING and reason != "resolve_due":\n',
     '    if state == t.ADJUDICATING and reason != "resolve_due" and opened_for_an_issue(facts):\n', ("tests.test_decide.Ceilings.test_the_authors_fix_is_admitted_only_on_a_pull_request_the_factory_opened",)),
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
]
