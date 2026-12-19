"""The mutants of `.github/workflows/queue-job.yml`: tools/mutants.py runs them."""

TARGETS = (".github/workflows/queue-job.yml",)
MUTANTS = [
    # Issue 2211: each upload has a minute of its own; held for both by the outcome's, the last.
    ("the queue act's upload of the outcome runs to its job's limit", '.github/workflows/queue-job.yml',
     "        timeout-minutes: 1\n        with:\n          name: outcome\n", "        with:\n          name: outcome\n",
     ('tests.test_tools.Workflows.test_the_queue_acts_job_holds_its_key_the_jobs_reads_and_the_pause_word_for_word',)),
    # Issue 2276: a failed applied upload where the act named no fault is the environment's (decision 2251).
    ("the queue act's outcome step is handed nothing of its applied upload", '.github/workflows/queue-job.yml',
     '          APPLIED_UPLOAD: ${{ steps.applied.outcome }}\n', '',
     ('tests.test_tools.Workflows.test_the_queue_acts_job_holds_its_key_the_jobs_reads_and_the_pause_word_for_word',)),
    ("the queue act's applied upload unnamed", '.github/workflows/queue-job.yml',
     '      - id: applied\n        if: always()\n', '      - if: always()\n',
     ('tests.test_tools.Workflows.test_the_queue_acts_job_holds_its_key_the_jobs_reads_and_the_pause_word_for_word',)),
]
