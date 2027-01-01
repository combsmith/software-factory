"""The mutants of `tools/weigh.py`: tools/mutants.py runs them."""

ROWS = ("tests.test_tools.Weigh.test_a_row_is_the_median_of_its_tests_times_over_the_runs",)
PRINTED = ("tests.test_tools.Weigh.test_the_weights_are_printed_and_no_file_is_written",)

TARGETS = ("tools/weigh.py",)
MUTANTS = [
    # Issue 2651: the weights are the medians of the times CI's legs print.
    ("a run that printed none of a test is left out of its median", "tools/weigh.py",
     "        ms = median([run[1 if second else 0].get(test, 0) for run in runs])\n",
     "        ms = median([run[1 if second else 0][test] for run in runs if test in run[1 if second else 0]])\n", ROWS),
    ("a test of the simulators is timed by its first run", "tools/weigh.py",
     "run[1 if second else 0].get(test, 0)", "run[0].get(test, 0)", ROWS),
    ("a row under two seconds is kept", "tools/weigh.py",
     "        if ms >= FLOOR_MS:\n", "        if ms:\n", ROWS),
    ("a class's row is dropped", "tools/weigh.py",
     "if row not in found and any(test.startswith(row + \".\") for test in found)}",
     "if False}", ROWS),
    ("a stale row is kept", "tools/weigh.py",
     "if row not in found and any(test.startswith(row + \".\") for test in found)}",
     "if row not in found}", ROWS),
    ("the median of an even count is its upper middle", "tools/weigh.py",
     "(ordered[middle - 1] + ordered[middle]) / 2", "ordered[middle]", ROWS),
    ("a line of no milliseconds by test is read", "tools/weigh.py",
     "            if not isinstance(read, dict) or not all(type(ms) is int and ms >= 0 for ms in read.values()):\n",
     "            if not isinstance(read, dict):\n", ROWS),
    ("the weights are written to the file the legs deal by", "tools/weigh.py",
     "    print(json.dumps(rows(runs, found, verify.weights()), indent=0))\n",
     "    verify.WEIGHTS_FILE.write_text(json.dumps(rows(runs, found, verify.weights()), indent=0) + \"\\n\")\n", PRINTED),
    ("a log that prints no times is weighed", "tools/weigh.py",
     "        if verify.TOOK not in text:", "        if False:", PRINTED),
    ("a log whose legs printed only empty times is refused", "tools/weigh.py",
     "        if verify.TOOK not in text:", "        if not run[0]:", PRINTED),
    ("a log of the simulators' second run alone is weighed", "tools/weigh.py",
     "        if verify.TOOK not in text:", "        if verify.SEEDED_TOOK not in text:", PRINTED),
    ("a module's row is dropped", "tools/weigh.py",
     "any(test.startswith(row + \".\") for test in found)}",
     "any(test.rsplit(\".\", 1)[0] == row for test in found)}", ROWS),
    ("a run's log is weighed by its last leg's line alone", "tools/weigh.py",
     "            into.update(read)\n", "            into.clear()\n            into.update(read)\n", ROWS),
    ("a test's time printed twice in a run is read", "tools/weigh.py",
     "            if read.keys() & into.keys():", "            if False:", ROWS),
    ("a row of two seconds exactly is dropped", "tools/weigh.py",
     "        if ms >= FLOOR_MS:\n", "        if ms > FLOOR_MS:\n", ROWS),
    ("a row's tenths are cut, not rounded", "tools/weigh.py",
     "            weighed[test] = round(ms / 100)\n", "            weighed[test] = int(ms / 100)\n", ROWS),
    ("a log of a line it cannot read stops the tool with a traceback", "tools/weigh.py",
     "        except ValueError as err:\n", "        except KeyError as err:\n", PRINTED),
]
