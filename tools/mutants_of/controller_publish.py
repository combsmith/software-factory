"""The mutants of `controller/publish.py`: tools/mutants.py runs them."""

TARGETS = ("controller/publish.py",)
MADE = ("tests.test_publish.Publish.test_a_dated_file_is_sent_only_as_days_made_it",)
REFUSED = ("tests.test_publish.Publish.test_a_refused_date_is_sent_nothing_and_costs_no_other_date_its_file",)
ALONE = ("tests.test_publish.Publish.test_a_path_already_there_or_refused_alone_leaves_the_next_path_sent",)
STOP = ("tests.test_publish.Publish.test_after_a_refused_token_or_no_answer_the_rest_wait_for_a_later_run",)
MUTANTS = [
    # The join of the dated files to the view's port (issue 1686; decision 1687's rows).
    ("a dated file is sent as other text than days made", "controller/publish.py",
     "view.create(transport, repo, branch, path, text)", "view.create(transport, repo, branch, path, text.strip())",
     MADE),
    ("a dated file is sent on another branch than asked", "controller/publish.py",
     "view.create(transport, repo, branch, path, text)", 'view.create(transport, repo, "view", path, text)', MADE),
    ("a refused date is not reported", "controller/publish.py", "    return sent, refused", "    return sent, []",
     REFUSED),
    ("the rest are sent after a refused token or no answer", "controller/publish.py",
     "        stopped = sent[path][1] in STOPS", "        stopped = False", STOP),
    ("no answer from GitHub leaves the rest sent", "controller/publish.py",
     'STOPS = {"token_refused", "github_unavailable"}', 'STOPS = {"token_refused"}', STOP),
    ("a path refused alone stops the run", "controller/publish.py",
     'STOPS = {"token_refused", "github_unavailable"}',
     'STOPS = {"token_refused", "github_unavailable", "conflict", "unexpected", None}', ALONE),
    ("a path held back is told as not sent", "controller/publish.py",
     "            sent[path] = (view.FAILED, HELD_BACK)", '            sent[path] = (view.FAILED, "not_sent")', STOP),
]
