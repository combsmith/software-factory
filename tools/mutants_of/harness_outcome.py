"""The mutants of `harness/outcome.py`: tools/mutants.py runs them."""

TARGETS = ("harness/outcome.py",)
UPLOAD = ('tests.test_steps.Apply.test_a_failed_upload_names_the_environment_where_apply_named_no_fault',)
DOWNLOAD = ('tests.test_steps.Apply.test_a_failed_download_names_the_environment_where_apply_named_no_fault',)
MUTANTS = [
    # Muse's read of #194's PR 3.
    ("another Run's outcome is kept", 'harness/outcome.py',
     ' or (kept["run"], kept["release"]) != (parts["run"], release)',
     '', ('tests.test_steps.Apply.test_the_last_step_leaves_the_outcome',)),
    ('a Run whose apply left nothing leaves nothing', 'harness/outcome.py',
     '    except Stop:\n        kept = None\n',
     '    except Stop:\n        raise\n', ('tests.test_steps.Apply.test_the_last_step_leaves_the_outcome',)),
    # The Claude review of #196 PR 2b-1.
    ('an outcome that names a fault concludes the Run a success', 'harness/outcome.py',
     '    if kept["outcome"] is not None:\n        raise Stop(kept["reason"] or kept["outcome"])\n',
     '', ('tests.test_steps.Apply.test_the_last_step_leaves_the_outcome',)),
    # #196 PR 2b-2: the Release a step runs as, read from its checkout's one Release tag.
    ('the outcome is of a Release it did not read', 'harness/outcome.py',
     '    release = steps.release()',
     '    release = "factory/v9.9.9"', ('tests.test_steps.Apply.test_the_last_step_leaves_the_outcome',)),
    # A Run on another Release than its pass's (#197's ruling 8).
    ("the reader's outcome of a moved Run is not kept", 'harness/outcome.py',
     '        kept = moved\n',
     '        pass\n', ('tests.test_steps.Reader.test_a_run_on_another_release_than_its_pass_builds_no_task',)),
    ("another Run's or Release's moved outcome is kept", 'harness/outcome.py',
     ' and (moved["run"], moved["release"]) == (parts["run"], release) \\\n            and',
     ' and', ('tests.test_steps.Reader.test_a_run_on_another_release_than_its_pass_builds_no_task',)),
    ('any outcome the reader left is kept', 'harness/outcome.py',
     ' \\\n            and (moved["outcome"], moved["reason"]) == MOVED:',
     ':', ('tests.test_steps.Reader.test_a_run_on_another_release_than_its_pass_builds_no_task',)),
    ("the reader's outcome is not read in the workflow's form", 'harness/outcome.py',
     '    argv = steps.given(argv, environ, ("NAME",), ("applied", "outcome", "reader-outcome"))',
     '    argv = steps.given(argv, environ, ("NAME",), ("applied", "outcome"))', ('tests.test_steps.Reader.test_a_run_on_another_release_than_its_pass_builds_no_task',)),
    # Issue 1964: a failed download, where apply named no fault, is the environment's.
    ('a failed download leaves the outcome none', 'harness/outcome.py',
     '        kept = dict(kept, outcome="environment", reason="download_failed")\n', '        pass\n', DOWNLOAD),
    ('a failed download overrides the fault apply named', 'harness/outcome.py',
     '    if kept["outcome"] is None and any(', '    if any(', DOWNLOAD),
    ('a download skipped or cancelled is read as failed', 'harness/outcome.py',
     'environ.get(word) == "failure" for word in DOWNLOADS',
     'environ.get(word, "") not in ("success", "") for word in DOWNLOADS', DOWNLOAD),
    ('a failed download drops whether the Engine started', 'harness/outcome.py',
     'kept = dict(kept, outcome="environment", reason="download_failed")',
     'kept = {"schema": "outcome/1", "run": kept["run"], "release": kept["release"], "outcome": "environment", '
     '"reason": "download_failed"}', DOWNLOAD),
    ("the advice's download is not read", 'harness/outcome.py',
     'DOWNLOADS = ("RESULT_DOWNLOAD", "READER_DOWNLOAD", "ADVICE_DOWNLOAD")',
     'DOWNLOADS = ("RESULT_DOWNLOAD", "READER_DOWNLOAD")', DOWNLOAD),
    # Issue 2242: a failed upload before the outcome step, where apply named no fault, is the environment's.
    ('a failed upload leaves the outcome none', 'harness/outcome.py',
     '        kept = dict(kept, outcome="environment", reason="upload_failed")\n', '        pass\n', UPLOAD),
    ('a failed upload overrides the fault apply named', 'harness/outcome.py',
     '    elif kept["outcome"] is None and any(', '    elif any(', UPLOAD),
    ('an upload skipped or cancelled is read as failed', 'harness/outcome.py',
     'environ.get(word) == "failure" for word in UPLOADS', 'environ.get(word, "") not in ("success", "") for word in UPLOADS',
     UPLOAD),
    ('a failed upload drops whether the Engine started', 'harness/outcome.py',
     'kept = dict(kept, outcome="environment", reason="upload_failed")',
     'kept = {"schema": "outcome/1", "run": kept["run"], "release": kept["release"], "outcome": "environment", '
     '"reason": "upload_failed"}', UPLOAD),
    ("the applied upload is not read", 'harness/outcome.py',
     'UPLOADS = ("COST_UPLOAD", "APPLIED_UPLOAD")', 'UPLOADS = ("COST_UPLOAD",)', UPLOAD),
    ("a failed upload is told before a failed download", 'harness/outcome.py',
     '    if kept["outcome"] is None and any(environ.get(word) == "failure" for word in DOWNLOADS):\n'
     '        kept = dict(kept, outcome="environment", reason="download_failed")\n'
     '    elif kept["outcome"] is None and any(environ.get(word) == "failure" for word in UPLOADS):\n'
     '        kept = dict(kept, outcome="environment", reason="upload_failed")\n',
     '    if kept["outcome"] is None and any(environ.get(word) == "failure" for word in UPLOADS):\n'
     '        kept = dict(kept, outcome="environment", reason="upload_failed")\n'
     '    elif kept["outcome"] is None and any(environ.get(word) == "failure" for word in DOWNLOADS):\n'
     '        kept = dict(kept, outcome="environment", reason="download_failed")\n', UPLOAD),
    ("the cost's upload is not read", 'harness/outcome.py',
     'UPLOADS = ("COST_UPLOAD", "APPLIED_UPLOAD")', 'UPLOADS = ("APPLIED_UPLOAD",)', UPLOAD),
]
