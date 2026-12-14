"""The mutants of `config/machine-user.json`: tools/mutants.py runs them."""

TARGETS = ("config/machine-user.json",)
MUTANTS = [
    # Issue 1018: the approving act's requests are held to its token's grants, as read.
    ("the approving token holds only a read of pull requests", "config/machine-user.json",
     '"pull_requests": "write"', '"pull_requests": "read"',
     ("tests.test_token_needs.TokenNeeds.test_the_approving_act_is_held_to_its_tokens_grants",)),
    ("the approving token loses its issues read", "config/machine-user.json",
     '"issues": "read",\n', '',
     ("tests.test_token_needs.TokenNeeds.test_the_approving_act_is_held_to_its_tokens_grants",)),
    ("the approving token reaches a subset of the org's repos", "config/machine-user.json",
     '"repository_selection": "all"', '"repository_selection": "subset"',
     ("tests.test_token_needs.TokenNeeds.test_the_approving_act_is_held_to_its_tokens_grants",)),
    ("the approving token's grants were read before its last rotation", "config/machine-user.json",
     '"read_on": "2026-12-14",\n    "read_from"', '"read_on": "2026-10-01",\n    "read_from"',
     ("tests.test_token_needs.TokenNeeds.test_the_tokens_grants_were_read_after_its_last_rotation",)),
]
