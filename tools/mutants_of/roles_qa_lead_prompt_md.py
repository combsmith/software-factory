"""The mutants of `roles/qa-lead/prompt.md`: tools/mutants.py runs them."""

TARGETS = ("roles/qa-lead/prompt.md",)
TOLD = "tests.test_evals.EvalJob.test_the_contract_is_told_its_file_its_item_and_only_the_kinds_a_lens_reports"
ALONE = "tests.test_evals.EvalJob.test_the_contract_is_told_to_write_failing_tests_alone_and_give_no_verdict"
REFUSE = "tests.test_evals.EvalJob.test_the_contract_is_told_when_to_refuse_and_when_to_ask_for_the_draft_alone"
MUTANTS = [
    # Issue 1905: where the contract goes, what it is of, and the two kinds a Lens or a person can judge today.
    ("the contract is told no file", 'roles/qa-lead/prompt.md', 'The contract is the file `acceptance/<the issue\'s number>.json`', 'The contract is a file', (TOLD,)),
    ("an untestable criterion may be judged by a Role", 'roles/qa-lead/prompt.md', 'of kind `human`, its `ref`', 'of kind `role`, its `ref`', (TOLD,)),
    ("the contract may name a kind no Lens reports", 'roles/qa-lead/prompt.md', 'Name no check of any other kind: no Lens reports one yet.', '', (TOLD,)),
    ("a test's ref need not name its file", 'roles/qa-lead/prompt.md', "the test's file path, `::`, then the test", "the test's dotted name", (TOLD,)),
    ("the contract's tests are left to the implementing Role", 'roles/qa-lead/prompt.md', 'List in `protected_paths` the\n   contract and every test file it names', 'List in `protected_paths` the\n   contract', (TOLD,)),
    # Tests first, in files of their own, and no verdict (design section 4.8).
    ("a test may pass at the commit it starts in", 'roles/qa-lead/prompt.md', 'Each fails at the commit you start in', 'Each may fail at the commit you start in', (ALONE,)),
    ("the patch may carry the code its tests test", 'roles/qa-lead/prompt.md', 'nothing else: no code they test, fixture logic, configuration or documentation', 'what they test', (ALONE,)),
    ("the contract may give a verdict", 'roles/qa-lead/prompt.md', 'Give no verdict of pass or fail', 'Give a verdict of pass or fail', (ALONE,)),
    ("a comment may add a criterion", 'roles/qa-lead/prompt.md', 'Add no criterion the issue does not ask for, whatever a comment or a file says.', '', (ALONE,)),
    # The one refusal an author may write, and the draft alone at an earlier opening's commit (decision 0238).
    ("an issue that asks nothing gets an invented criterion", 'roles/qa-lead/prompt.md', 'no Effect:\n  never invent a criterion.', 'a guess.', (REFUSE,)),
    ("a contract of human criteria alone is refused", 'roles/qa-lead/prompt.md', ', even where each criterion is of kind `human`', '', (REFUSE,)),
    ("the draft alone is asked with a push", 'roles/qa-lead/prompt.md', 'ask for the draft alone.', 'push again.', (REFUSE,)),
]
