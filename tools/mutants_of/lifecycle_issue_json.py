"""The mutants of `lifecycle/issue.json`: tools/mutants.py runs them."""

TARGETS = ("lifecycle/issue.json",)
MUTANTS = [
    # Issue 2692: another App, or the machine user, converts the Factory's ready pull request to a draft (decision 2646).
    ("an App's conversion of the Factory's pull request to a draft is undeclared", "lifecycle/issue.json",
     '    {\n      "from": "in_review",\n      "to": "in_progress",\n      "by": "platform",\n      "bound": "max_acts_per_item"\n    },\n',
     "", ("tests.test_issue_simulator.IssueSimulation.test_an_app_converting_the_factorys_draft_takes_nothing_back",)),
]
