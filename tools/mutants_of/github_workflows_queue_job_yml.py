"""The mutants of `.github/workflows/queue-job.yml`: tools/mutants.py runs them."""

TARGETS = (".github/workflows/queue-job.yml",)
MUTANTS = [
    # Issue 2211: each upload has a minute of its own; held for both by the outcome's, the last.
    ("the queue act's upload of the outcome runs to its job's limit", '.github/workflows/queue-job.yml',
     "        timeout-minutes: 1\n        with:\n          name: outcome\n", "        with:\n          name: outcome\n",
     ('tests.test_tools.Workflows.test_the_queue_acts_job_holds_its_key_the_jobs_reads_and_the_pause_word_for_word',)),
]
