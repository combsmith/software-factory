"""The mutants of `config/machine-user.json`: tools/mutants.py runs them."""

TARGETS = ("config/machine-user.json",)
MUTANTS = [
    # Issue 1018: the approving act's requests are held to its token's grants, as read.
    ("the approving token holds only a read of pull requests", "config/machine-user.json",
     '"pull_requests": "write"', '"pull_requests": "read"',
     ("tests.test_token_needs.TokenNeeds.test_the_approving_act_is_held_to_its_tokens_grants",)),
]
