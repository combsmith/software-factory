"""The `run` job's credential step, between `read` and `advise`: the Engine's credential is asked once before any
advisory reader is paid (issue 2574).

    python3 -m harness.credential [TASK]

TASK is what `harness.read` wrote. Where the advise step would ask a reader, by its own predicate
(`harness.advise.would_ask`), the CLI at CLAUDE_CLI is asked a fixed question by `harness.engine.answers`. The step
exits 1 when no model credential answers, so GitHub skips `advise` and the Engine; otherwise, and wherever no reader
would be asked, it exits 0 and asks nothing. It holds the model's credentials and no other secret.
"""
from __future__ import annotations

import json
import os
import pathlib
import sys

from harness import advise, engine, run

ROOT = pathlib.Path(__file__).resolve().parent.parent


def main(argv: list, env: dict, call=run.cli_call, base=None, root: pathlib.Path = ROOT) -> int:
    if not advise.would_ask((argv or ["task"])[0], env, base, root):
        print("harness.credential: not_asked")
        return 0
    config = json.loads((root / "config" / "harness.json").read_text())
    if engine.answers(env.get(run.CLI, ""), env, config, call):
        print("harness.credential: answered")
        return 0
    print("harness.credential: no_credential_answered", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:], dict(os.environ)))
