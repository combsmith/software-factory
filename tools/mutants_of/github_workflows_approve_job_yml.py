"""The mutants of `.github/workflows/approve-job.yml`: tools/mutants.py runs them."""

TARGETS = (".github/workflows/approve-job.yml",)
MUTANTS = [
    # Issue 757: the run record says whether a Run's Engine step started, from the outcome apply writes.
    ("the act checks out the tag again", '.github/workflows/approve-job.yml',
     '          ref: ${{ job.workflow_sha }}\n', '          ref: factory/v0-next\n',
     ('tests.test_tools.Workflows.test_the_approving_act_holds_the_approvers_token_alone',)),
    # Issue 2211: each upload has a minute of its own; held for both by the outcome's, the last.
    ("the approving act's upload of the outcome runs to its job's limit", '.github/workflows/approve-job.yml',
     "        timeout-minutes: 1\n        with:\n          name: outcome\n", "        with:\n          name: outcome\n",
     ('tests.test_tools.Workflows.test_the_approving_act_holds_the_approvers_token_alone',)),
    # Issue 2276: a failed applied upload where the act named no fault is the environment's (decision 2251).
    ("the approving act's outcome step is handed nothing of its applied upload", '.github/workflows/approve-job.yml',
     '          APPLIED_UPLOAD: ${{ steps.applied.outcome }}\n', '',
     ('tests.test_tools.Workflows.test_the_approving_act_holds_the_approvers_token_alone',)),
    ("the approving act's applied upload unnamed", '.github/workflows/approve-job.yml',
     '      - id: applied\n        if: always()\n', '      - if: always()\n',
     ('tests.test_tools.Workflows.test_the_approving_act_holds_the_approvers_token_alone',)),
]
