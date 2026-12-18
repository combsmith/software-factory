"""The mutants of `harness/handed.py`: tools/mutants.py runs them."""

TARGETS = ("harness/handed.py",)
HANDED = ("tests.test_advise.Handed.test_apply_writes_the_cost_the_run_job_handed_on_as_it_is",)
MUTANTS = [
    # Issue 1846: apply writes the cost the run job handed on as it is, and the worst case where none was (decision 2135).
    ("apply says no reader was asked where none was handed on", 'harness/handed.py',
     """WORST = b'{"schema":"advice-cost/1"}'""", """WORST = b'{"schema":"advice-cost/1","asks":0,"cost_usd":null}'""", HANDED),
    ("apply writes an empty cost where none was handed on", 'harness/handed.py',
     ' if isinstance(said, str) and said else WORST\n', ' if isinstance(said, str) else WORST\n', HANDED),
    ("apply cuts a cost past what the pass reads to fit", 'harness/handed.py',
     '    data = said.encode("utf-8", "surrogateescape") if', '    data = said[:4096].encode("utf-8", "surrogateescape") if',
     HANDED),
    ("apply writes the cost into a folder already there", 'harness/handed.py',
     '    steps.write(steps.new_folder(os.getcwd() if base is None else base, OUT), COST, data)\n',
     '    os.makedirs(os.path.join(os.getcwd() if base is None else base, OUT), exist_ok=True)\n'
     '    steps.write(steps.held(os.path.join(os.getcwd() if base is None else base, OUT)), COST, data)\n', HANDED),
    ("apply writes the cost somewhere but the folder it starts in", 'harness/handed.py',
     'os.getcwd() if base is None else base, OUT), COST, data)\n', 'os.path.dirname(os.getcwd()) if base is None else base, OUT), COST, data)\n', HANDED),
    ("apply refuses a cost the runner gave it in bytes not UTF-8", 'harness/handed.py',
     '    data = said.encode("utf-8", "surrogateescape") if', '    data = said.encode("utf-8") if', HANDED),
    ("apply reads its cost under another name than the workflow gives it", 'harness/handed.py',
     'for key in ("COST",) if key in os.environ', 'for key in ("cost",) if key in os.environ', HANDED),
    ("apply exits 0 where its write was refused", 'harness/handed.py',
     '    steps.exit_with(job, ', '    steps.run(job, ', HANDED),
]
