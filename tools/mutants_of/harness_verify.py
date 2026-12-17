"""The mutants of `harness/verify.py`: tools/mutants.py runs them."""

TARGETS = ("harness/verify.py",)
MUTANTS = [
    # Muse's read of #194's PR 3.
    ('a Result of other bytes is verified', 'harness/verify.py',
     'if "sha256:" + hashlib.sha256(data).hexdigest() != reported:',
     'if False:', ('tests.test_steps.Verify.test_verify_takes_the_results_digest',)),
    ('verify takes a digest of any form', 'harness/verify.py',
     '    if not isinstance(reported, str) or not DIGEST.fullmatch(reported):\n        raise Stop("digest_unreadable")\n',
     '', ('tests.test_steps.Verify.test_verify_takes_the_results_digest',)),
    ('verify takes what is no Result', 'harness/verify.py',
     '    if shared.errors(result, "result"):\n        raise Stop("result_unreadable")\n',
     '', ('tests.test_steps.Verify.test_verify_takes_the_results_digest',)),
    # Muse's read of #330.
    ('verify names no Release of its own', 'harness/verify.py',
     '    release = steps.release()\n    reported = environ.get("RUN_DIGEST")',
     '    release = "factory/v9.9.9"\n    reported = environ.get("RUN_DIGEST")', ('tests.test_steps.Verify.test_verify_takes_the_results_digest',)),
    ('verify takes a Result of another Release', 'harness/verify.py',
     '    if result["release"] != release:\n        raise Stop("release_differs")\n',
     '', ('tests.test_steps.Verify.test_verify_takes_the_results_digest',)),
    # Decision 1953: verify reads no more of the Result's file than a Result may be (issue 1938).
    ('verify takes a Result of any size', 'harness/verify.py',
     '    if data is None or len(data) > shared.RESULT_LARGEST:', '    if data is None:', ('tests.test_steps.Verify.test_verify_takes_the_results_digest',)),
    ('verify refuses a Result of the most bytes', 'harness/verify.py',
     '    if data is None or len(data) > shared.RESULT_LARGEST:', '    if data is None or len(data) >= shared.RESULT_LARGEST:', ('tests.test_steps.Verify.test_verify_takes_the_results_digest',)),
    ('a Result a byte too large is cut to the bound and read', 'harness/verify.py',
     '"result.json", shared.RESULT_LARGEST + 1)', '"result.json", shared.RESULT_LARGEST)', ('tests.test_steps.Verify.test_verify_takes_the_results_digest',)),
    ('verify follows a link at the Result\'s name', 'harness/verify.py',
     '    data = steps.bounded(base, found, "result.json", shared.RESULT_LARGEST + 1)\n',
     '    with open(steps.inside(base, os.path.join(found, "result.json")), "rb") as f:\n        data = f.read(shared.RESULT_LARGEST + 1)\n', ('tests.test_steps.Verify.test_verify_takes_the_results_digest',)),
    # Issue 2042: only the linked-folder case of the test kills it.
    ('verify reads the Result through a linked folder', 'harness/verify.py',
     '    data = steps.bounded(base, found, "result.json"',
     '    data = steps.bounded(base, os.path.relpath(steps.inside(base, found), os.path.realpath(str(base))), "result.json"',
     ('tests.test_steps.Verify.test_verify_takes_the_results_digest',)),
]
