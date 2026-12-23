"""The mutants of `roles/qa-lead.json`: tools/mutants.py runs them."""

TARGETS = ("roles/qa-lead.json",)
MUTANTS = [
    # Issue 1904: the opening Intent pushes the contract's commit and opens the draft that holds it.
    ("qa-lead's opening Intent pushes no commit", "roles/qa-lead.json",
     '"push_commits",\n        "open_pull_request"\n', '"open_pull_request"\n',
     ("tests.test_tools.Authority.test_qa_lead_pushes_and_opens_a_pull_request_and_raises_nothing",)),
]
