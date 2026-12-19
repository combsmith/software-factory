"""The `apply` job's last step, run whatever failed before it: the Run's `outcome/1`, which the pass reads for a Run
that did not succeed (design section 3.10; #196's ruling 7).

    python3 -m harness.outcome NAME APPLIED OUT [TASK]

NAME is the Run's run-name, APPLIED the folder `harness.apply_step` wrote into, OUT a new folder, TASK the folder the
`run` job's reader wrote; with no argument, NAME is the environment's and the folders are `applied`, `outcome` and
`reader-outcome`. A Run the reader found on another Release than its pass's left in TASK `superseded`,
`release_moved` (#197's ruling 8); its `run` job failed by that code, so `apply` said `run_failed`, and the reader's
outcome, when this Run's and Release's, is kept. The outcome `apply` recorded is kept when this Run's and Release's
(`steps.release`); else, as when the step before failed or never ran, the Run ends `environment`, `apply_failed`. Where
`apply` named no fault, a failed download gives `environment`, `download_failed` (decision 2213), else a failed upload
`upload_failed` (decision 2251). OUT holds `outcome.json` alone. A fault named fails the step once written, so the run
concludes as it ended (`adapters/records.py` reads a failed Run's outcome alone); the upload after it runs whatever
failed."""
from __future__ import annotations

import os
import sys

from adapters import records
from controller import configuration
from harness import shared, steps
from harness.steps import Stop


MOVED = ("superseded", "release_moved")
DOWNLOADS = ("RESULT_DOWNLOAD", "READER_DOWNLOAD", "ADVICE_DOWNLOAD")
UPLOADS = ("COST_UPLOAD", "APPLIED_UPLOAD")


def _read(base, folder: str):
    try:
        return steps.read_json(base, os.path.join(folder, "outcome.json"))
    except Stop:
        return None


def step(argv: list, environ: dict, base) -> str:
    argv = steps.given(argv, environ, ("NAME",), ("applied", "outcome", "reader-outcome"))
    if len(argv) not in (3, 4):
        raise Stop("usage: python3 -m harness.outcome NAME APPLIED OUT [TASK]")
    name, applied, out = argv[:3]
    parts = records.named(name)
    if parts is None:
        raise Stop("run_unreadable")
    release = steps.release()
    try:
        kept = steps.read_json(base, os.path.join(applied, "outcome.json"))
    except Stop:
        kept = None
    moved = _read(base, argv[3]) if len(argv) == 4 else None
    if not shared.errors(moved, "outcome") and (moved["run"], moved["release"]) == (parts["run"], release) \
            and (moved["outcome"], moved["reason"]) == MOVED:
        kept = moved
    if shared.errors(kept, "outcome") or (kept["run"], kept["release"]) != (parts["run"], release):
        kept = {"schema": "outcome/1", "run": parts["run"], "release": release, "outcome": "environment",
                "reason": "apply_failed"}
    if kept["outcome"] is None and any(environ.get(word) == "failure" for word in DOWNLOADS):
        kept = dict(kept, outcome="environment", reason="download_failed")
    elif kept["outcome"] is None and any(environ.get(word) == "failure" for word in UPLOADS):
        kept = dict(kept, outcome="environment", reason="upload_failed")
    steps.write(steps.new_folder(base, out), "outcome.json", kept)
    # A Run that did not succeed must conclude so, or the pass never reads its outcome (section 3.10).
    if kept["outcome"] is not None:
        raise Stop(kept["reason"] or kept["outcome"])
    return "outcome none"


if __name__ == "__main__":
    steps.exit_with(step, sys.argv[1:], dict(os.environ), os.getcwd())
