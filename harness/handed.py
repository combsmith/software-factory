"""`apply`'s step after its checkout: the Run's advisory cost, as the advise step handed it on (issue 1846).

    python3 -m harness.handed

It writes the run job's output `cost`, given as `COST`, as it is into `cost/advice-cost.json`, a new folder, which
the next step uploads as `advice-cost` with `overwrite: true` over the artifact the run job uploaded before its
Engine. The pass finds that artifact by name alone, and a step after the Engine could replace it; not the output.

It judges nothing it writes: a value that breaks `advice-cost/1`, or is past what the pass reads, is read there as
no cost, at the worst case (decision 0224). With no `COST` it writes WORST, which is no cost: a step after the Engine
can have the runner drop the output (decision 2135). With a folder already there it fails, and nothing goes up.
"""
from __future__ import annotations

import os

from harness import steps

OUT = "cost"
COST = "advice-cost.json"
WORST = b'{"schema":"advice-cost/1"}'     # never asks 0 with no cost: the pass counts that as nought


def job(environ: dict, base=None) -> str:
    said = environ.get("COST")
    data = said.encode("utf-8", "surrogateescape") if isinstance(said, str) and said else WORST
    steps.write(steps.new_folder(os.getcwd() if base is None else base, OUT), COST, data)
    return "%s %d bytes" % (COST, len(data))


if __name__ == "__main__":
    steps.exit_with(job, {key: os.environ[key] for key in ("COST",) if key in os.environ})
