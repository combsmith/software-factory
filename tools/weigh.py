"""Re-time `tools/mutants_of/weights.json` from the times CI's legs print (issue 2651): at a desk,
`python3 -m tools.weigh LOG...`, where each LOG holds one run's logs, as `gh run view RUN --log` writes them. It reads
no network and writes no file: it prints the weights, which a pull request of their own commits."""

from __future__ import annotations

import json
import pathlib
import sys

from tools import verify

# A test under two seconds weighs the floor (decision 1451), so it has no row.
FLOOR_MS = 2000


def times(text: str) -> tuple:
    """({test: ms} of the legs' first runs, {test: ms} of the simulators' second runs), as one run's log prints them.
    Raises ValueError for a line it cannot read."""
    first, second = {}, {}
    for line in text.splitlines():
        for said, into in ((verify.SEEDED_TOOK, second), (verify.TOOK, first)):
            at = line.find(said)
            if at < 0:
                continue
            read = json.loads(line[at + len(said):])
            if not isinstance(read, dict) or not all(type(ms) is int and ms >= 0 for ms in read.values()):
                raise ValueError("a line of times holds no milliseconds by test: %r" % line[:200])
            if read.keys() & into.keys():     # a test runs once a run: a second time is a line its output forged
                raise ValueError("a test's time is printed twice: %r" % sorted(read.keys() & into.keys())[:5])
            into.update(read)
            break
    return first, second


def median(values: list) -> float:
    ordered = sorted(values)
    middle = len(ordered) // 2
    return ordered[middle] if len(ordered) % 2 else (ordered[middle - 1] + ordered[middle]) / 2


def rows(runs: list, found: set, kept: dict) -> dict:
    """The weights from `runs`, pairs of `times`: a test of `found` weighs its median in tenths, a run without it
    counting 0, from FLOOR_MS; a simulator's by its second run. Of `kept`, only class and module rows stay."""
    slow = {"tests." + name for name in verify.SLOW}
    weighed = {row: tenths for row, tenths in kept.items()
               if row not in found and any(test.startswith(row + ".") for test in found)}
    for test in found:
        second = test.rsplit(".", 2)[0] in slow
        ms = median([run[1 if second else 0].get(test, 0) for run in runs])
        if ms >= FLOOR_MS:
            weighed[test] = round(ms / 100)
    return dict(sorted(weighed.items()))


def main(argv: list) -> int:
    if not argv:
        print("usage: python3 -m tools.weigh LOG...: each LOG one run's logs, as gh run view RUN --log writes them")
        return 2
    runs = []
    for path in argv:
        try:
            # NOSONAR on the next line: the desk's own command reads the file its user names, as `cat` would.
            text = pathlib.Path(path).read_text(encoding="utf-8")  # NOSONAR
            run = times(text)
        except ValueError as err:
            print("%s holds a line of times it cannot read: %s" % (path, err))
            return 1
        if verify.TOOK not in text:      # a leg whose tests all ran under TIMED_MS prints {}, and still printed
            print("%s prints no times: its legs ran before they printed them, or it is no run's log" % path)
            return 1
        runs.append(run)
    found = {test.id() for test in verify._tests(verify.suite(False))}
    print(json.dumps(rows(runs, found, verify.weights()), indent=0))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
