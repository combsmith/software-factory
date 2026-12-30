"""Rules every workflow obeys, read from its text.

There is no YAML parser here, so a workflow is written in a narrow form that needs none: block
style, even indents, bare keys, one key to a line. Anything outside that form is refused,
which is what stops a rule being dodged by spelling a key another way. The rules allow what is
named and refuse the rest: the events, the commands, the places an expression may stand.

Each rule has at least one counter-example under examples/workflows/invalid/, named for the rule,
that must be rejected for that rule and no other. A rule with no counter-example fails this check.

It also holds the configuration's required Lenses to the workflows that run them (lens_workflows): a Lens whose App is
GitHub Actions names its workflow file and no other Lens names one, and the file it names exists, runs on both
pull_request and merge_group, and has a job whose own `name:`, or whose id where it has none, is the Lens's check,
with no `strategy.matrix` and no `uses:`. Its one job-level `if:` is exactly `always()`, beside a `needs:` that names
every other job in its file, and then it judges them with `tools/needs_passed.py`, the base's: its one checkout is
of the base, never the head. Only `jobs.<id>.name` is read: a workflow's or a step's `name:` names no check run.
In the required check's workflow, the mutants and `make tests` each run in a matrix whose legs are told their place
and the count by the matrix itself (_shards, _legs), so that no mutant and no test is left in no leg; each leg runs
`make checks-first` then `make checks` in steps before the tests, so that a failed check ends it before any Role code
or test code runs (issues 1050 and 1377). Its one top-level
concurrency, if any, is PR_LANE and PR_CANCEL: a pull request's run gives way to a newer push's, and a merge group's never.

The secret scan, the exempt `ci.yml`, reads its rules from the base (scan_problems): `.gitleaks.toml` and
`.gitleaksignore` from a checkout of the base under `base/`, with the head's `.gitleaksignore` deleted first, since
gitleaks also reads the one at the top of what it scans. Its install is held word for word, its version and checksum
free only within their shapes; and every checkout in every workflow is the one CHECKOUT lists.

A workflow that runs on pull_request or merge_group beside a secret, one it names or one a workflow it calls may hold,
runs beside a head a Role may have pushed (head_problems, decision 0225): it is listed in HEAD_SETTINGS with the files
of the head it takes its settings from, each a path of `config/hooks.json`'s protected list, which no Role's push may
change, runs no command of the head's and is held word for word; or every checkout of it is of the base.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent
RULES = {
    "form": "block style, even indents, bare keys with the colon against them; no tab, flow mapping, anchor "
            "or quoted key, and no key written twice in one mapping",
    "pin": "an action is pinned to a full commit hash with its version beside it; one of the org's own "
           "reusable workflows, to its channel tag; nothing local but a reusable workflow",
    "target": "a workflow runs only on pull_request, merge_group, push, schedule, workflow_dispatch, workflow_run "
              "or workflow_call, and never on pull_request_target",
    "permissions": "permissions are declared at the top and grant nothing that can write; never read-all or write-all; "
                   "no job is granted a write but the pass job its actions: write, and none security-events: write, "
                   "with which an upload could stand for CodeQL's verdict",
    "shim": "a workflow on schedule, workflow_dispatch or workflow_run runs the default branch's file, so it is a "
            "shim: each job calls one file of the Release at its channel, with a concurrency group and permissions, "
            "an if: and with: values that pass its inputs on, and nothing else; and only a workflow on workflow_call "
            "alone names an environment",
    "wake": "a workflow on workflow_run wakes on the completion alone of the workflows it names, never its own, takes "
            "no input and reads nothing of the run that woke it",
    "expression": "an expression stands only as the whole of a value under env:, with: or secrets:, or in if:; or as "
                  "exactly a Run's name, ${{ inputs.name }}, its lane, ${{ inputs.item }}, or a step's output or its outcome; "
                  "or, in the required check's workflow alone, as its top-level concurrency's group, "
                  "${{ format('factory-pr-{0}', github.event_name == 'pull_request' && github.run_attempt == 1 && github.event.pull_request.number || github.run_id) }}, and "
                  "cancel-in-progress, ${{ github.event_name == 'pull_request' && github.run_attempt == 1 }}",
    "model": "no step sets the CLI's environment scrub, which only the Engine sets, beside --tools \"\", and a step that "
             "holds the model's credential is handed no tool list",
    "lane": "a job that calls the Run's jobs, or an act's, holds its item's lane: its own concurrency group, "
            "${{ inputs.item }}, that never cancels the Run in progress",
    "length": "a run: block is at most ten lines",
    "install": "a run: line is `make <target>`, `python3 -m <module>` or `python3 -I -S <file>.py` and nothing else, so "
               "nothing is installed, fetched or decided in a workflow",
    "token": "a secret is named one at a time; none is a personal access token, and only a shim's job inherits secrets",
    "queue": "a workflow that runs on pull_request also runs on merge_group, and filters neither",
    "cron": "no schedule fires at minute 0, alone or among other minutes",
    "timeout": "every job that has steps sets timeout-minutes, on the job, and each of its run: steps a limit of its "
               "own, the run: steps' together leaving the job two minutes for its other steps",
    "runner": "the runner and any container image are named by version, never latest",
    "credentials": "every checkout sets persist-credentials: false",
    "soft": "no step or job continues on error",
}
EVENTS = {"pull_request", "merge_group", "push", "schedule", "workflow_dispatch", "workflow_run", "workflow_call"}
# The entry shim (issue 196's ruling 3): a workflow on these events runs the default branch's own file, which no Release
# holds and no channel rolls back, so it calls the Release and holds nothing else.
SHIM_EVENTS = {"schedule", "workflow_dispatch", "workflow_run"}
SHIM_TOP = {"name", "on", "permissions", "jobs", "run-name"}
SHIM_JOB = {"uses", "permissions", "concurrency", "if", "with", "secrets"}
SHIM_NEEDS = {"uses", "permissions", "concurrency", "secrets"}
# A called job that names an environment reads its secrets only when its caller says `secrets: inherit` (trial P-55), so
# a shim says that, in these words and no others. The called file can then name any secret of the repo or the org, an
# environment's where its job names that environment: its branch policy is met by the caller's main, whatever commit the
# channel names, so the tag's ruleset is what guards every key (decision 0115).
SHIM_SECRETS = "    secrets: inherit"
# The one channel every shim calls (decision 0006), the Release's tag, never a local path, which would run main's copy.
RELEASE = re.compile(r"^combsmith/software-factory/\.github/workflows/[\w.-]+\.yml@factory/v0-next$")
# Each shim, held word for word by a hash taken with the pins left out, as EXEMPT holds ci.yml: a change to one fails
# until the same pull request records its new hash, and `.github/` is the Maintainer's to approve. All four are live:
# the poller's runs passes, which under the repo's Pause dispatch nothing (issue 196's plan).
SHIMS = {"run.yml": "e0888dab368e920697894e9064a075af9ef070aaaafccff0da748f07d780b78c",
         "approve.yml": "de636e91105e0f1a0b503680cee262c1466205889d239d2482d314bf34496430",
         "queue.yml": "f29c8cac13dcd722ccabcfb7143a821feffcc5efa4d2754dc6a1ec53207c51b1",
         "poller.yml": "7ede2120bbc9f5ad062ad7209b6a0664681540226b0804eeb5a82b665e3edb82",
         "mutants-daily.yml": "569044975a076e11f00863a51bc8123cf4abdd4f334b9a21b705adfada653d1d",
         "outcomes-daily.yml": "4c15594b8767181d8aa12f4e75ba626a7563e0dd5caf6a7474ac6eb7797036cd"}
# The daily full mutant run (issue 1583): mutants-daily.yml's shim calls it on a schedule, so that every mutant runs on
# main's head in full, and the run goes red when one survives. Its one job is held as the required check's mutants job
# is, by _shards, and it runs on workflow_call alone, so that it starts only when a workflow calls it.
FULL_RUN, FULL_RUN_SHIM = "mutants-all.yml", "mutants-daily.yml"
# A workflow held by a shape check of its own, which it is spared these rules for: the eval job judges main's own
# commit, so it runs main's file on a dispatch, and eval_problems holds every line of it (issue 309); and the Run's
# jobs, whose CLI install run_jobs_problems holds word for word with the rest of the file (issue 196); and the approving
# act's, whose wake approve_job_problems holds the same way (trial P-55), and the queue act's, which queue_job_problems
# holds so (decision 0128). The release job
# moves the Release every Run calls, so it cannot be one: it runs main's file, and release_problems holds every line of
# it (issue 197's ruling 4′).
SHAPED = {"eval.yml": ("shim", "install"), "run-jobs.yml": ("install",), "approve-job.yml": ("install",),
          "untested.yml": ("install",),
          "queue-job.yml": ("install",), "release.yml": ("shim",)}
# The one workflow that wakes on another's end, and the Run's, which it does not name (trial P-55).
WAKES, RUN_WORKFLOW = "poller.yml", "sf-run"
# The Run's lane (issue 196's ruling 6): one concurrency group for each Work item, on the one job that calls the Run's
# jobs, so that it holds from run to apply and never cancels what runs. And the three places an expression may stand
# whole beyond env:, with: and secrets:: the run's name, the lane, and a job's output of one of its steps: a step's own
# output, or its outcome, which GitHub gives as one of four words (issue 757).
RUN_JOBS = "run-jobs.yml"
APPROVE_JOB = "approve-job.yml"
QUEUE_JOB = "queue-job.yml"
LANE = "${{ inputs.item }}"
# The required check's workflow cancels a pull request's run when a newer push to it starts one, and never a merge
# group's: a merge group's group is its own run's id, unlike any other, and it cancels nothing. Nor does a re-run, whose
# attempt is past its first: it keeps its pull_request event, and would cancel a newer head's run (Astra). The prefix keeps a pull
# request's group apart from every Run's lane, which is its item's (2026-11-09).
PR_LANE = "${{ format('factory-pr-{0}', github.event_name == 'pull_request' && github.run_attempt == 1 && github.event.pull_request.number || github.run_id) }}"
PR_CANCEL = "${{ github.event_name == 'pull_request' && github.run_attempt == 1 }}"
# The required check's workflow, the one file whose top-level concurrency may hold those two expressions.
REQUIRED_WORKFLOW = "verify.yml"
RUN_NAME = "${{ inputs.name }}"
OUTPUT = re.compile(r"^\$\{\{ steps\.[a-z][\w-]*\.(?:outputs\.[a-z][\w-]*|outcome) \}\}$")
# The Run's shim, as the ruling gives it in full: its dispatcher is the pass's own token, by the account controller/1
# names for it, on the run's first attempt alone, since a re-run keeps the dispatcher's id though a person started it;
# and a Pause of the repo or the org starts no Run, any value but unset or exactly false a Pause (decision 0003; I-34).
RUN_SHIM = """name: sf-run
run-name: ${{ inputs.name }}
on:
  workflow_dispatch:
    inputs:
      name:
        required: true
        type: string
      item:
        required: true
        type: string
      pass:
        required: true
        type: string
permissions: {}
jobs:
  lane:
    if: github.actor_id == '%d' && github.run_attempt == '1' && (vars.FACTORY_PAUSED == '' || vars.FACTORY_PAUSED == 'false')
    permissions:
      actions: write
      contents: read
    concurrency:
      group: ${{ inputs.item }}
      cancel-in-progress: false
    uses: combsmith/software-factory/.github/workflows/run-jobs.yml@factory/v0-next
    secrets: inherit
    with:
      name: ${{ inputs.name }}
      item: ${{ inputs.item }}
      pass: ${{ inputs.pass }}
"""
# The approving act's shim and the queue act's (issue 196's plan, its PR A): each the Run's shim but for its name and
# the file it calls, so each act's Run is named by the run-name the pass gave it, as the records port reads a Run, holds
# its item's lane beside the Run's, and starts only on a dispatch by the account the pass's own token runs as, on a first attempt, never under a Pause
# (decisions 0055 and 0128).
APPROVE_SHIM = """name: sf-approve
run-name: ${{ inputs.name }}
on:
  workflow_dispatch:
    inputs:
      name:
        required: true
        type: string
      item:
        required: true
        type: string
      pass:
        required: true
        type: string
permissions: {}
jobs:
  lane:
    if: github.actor_id == '%d' && github.run_attempt == '1' && (vars.FACTORY_PAUSED == '' || vars.FACTORY_PAUSED == 'false')
    permissions:
      actions: write
      contents: read
    concurrency:
      group: ${{ inputs.item }}
      cancel-in-progress: false
    uses: combsmith/software-factory/.github/workflows/approve-job.yml@factory/v0-next
    secrets: inherit
    with:
      name: ${{ inputs.name }}
      item: ${{ inputs.item }}
      pass: ${{ inputs.pass }}
"""
QUEUE_SHIM = """name: sf-queue
run-name: ${{ inputs.name }}
on:
  workflow_dispatch:
    inputs:
      name:
        required: true
        type: string
      item:
        required: true
        type: string
      pass:
        required: true
        type: string
permissions: {}
jobs:
  lane:
    if: github.actor_id == '%d' && github.run_attempt == '1' && (vars.FACTORY_PAUSED == '' || vars.FACTORY_PAUSED == 'false')
    permissions:
      actions: write
      contents: read
    concurrency:
      group: ${{ inputs.item }}
      cancel-in-progress: false
    uses: combsmith/software-factory/.github/workflows/queue-job.yml@factory/v0-next
    secrets: inherit
    with:
      name: ${{ inputs.name }}
      item: ${{ inputs.item }}
      pass: ${{ inputs.pass }}
"""
# Each shim that dispatches a Run, by its file: its text, and what it is. Each names its run, and each calls its one
# file of the Release, which no other file calls.
LANE_SHIMS = {"run.yml": (RUN_SHIM, "the Run's shim"), "approve.yml": (APPROVE_SHIM, "the approving act's shim"),
              "queue.yml": (QUEUE_SHIM, "the queue act's shim")}
CALLERS = {RUN_JOBS: ("run.yml", "the Run's jobs"), APPROVE_JOB: ("approve.yml", "the approving act's job"),
           QUEUE_JOB: ("queue.yml", "the queue act's job")}
# The poller's shim, as issue 196's ruling 4 gives it, with record 0115's amendments: `sf-run` out of what it wakes on,
# since a Run's own `wake` job dispatches the poller, and `secrets: inherit` in. Six schedule lines an hour, none at
# minute 0 (decisions 0043 and 1587); a dispatch with no input; the ends of `factory` and `ci`; one pass running and one waiting.
POLLER_SHIM = """name: sf-poller
on:
  schedule:
    - cron: "3 * * * *"
    - cron: "13 * * * *"
    - cron: "23 * * * *"
    - cron: "33 * * * *"
    - cron: "43 * * * *"
    - cron: "53 * * * *"
  workflow_dispatch:
  workflow_run:
    workflows:
      - factory
      - ci
    types:
      - completed
permissions: {}
jobs:
  pass:
    permissions:
      actions: write
      contents: read
    concurrency:
      group: sf-poller
      cancel-in-progress: false
    uses: combsmith/software-factory/.github/workflows/pass.yml@factory/v0-next
    secrets: inherit
"""
# The github context named in any form an expression can write it, by a dot, an index, a bracket, an argument or whole,
# in any case, but its token, which is the pass job's own; outside comments. A path such as .github/workflows/ is no
# read of it. The poller and the pass it calls read nothing of the run that woke them.
EVENT_READ = re.compile(r"(?<![./\w-])github(?![\w-])(?!\.token(?![\w.\[]))", re.I)
GITHUB_ANY = re.compile(r"(?<![./\w-])github(?![\w-])", re.I)     # the poller names none of it, its token neither
PASS_JOB, PASS_FILES = "pass", ("poller.yml", "pass.yml")
# The other two jobs that may hold actions: write, each in the files named (trial P-55): a Run's last job, which
# dispatches the poller, and the calling job above it, since a called job can be granted no more than its caller. A
# wake holds no secret, no environment and no checkout in either file, so its write never stands beside a key.
WAKE_JOB, LANE_JOB = "wake", "lane"
WAKE_FILES, LANE_FILES = (RUN_JOBS, APPROVE_JOB, QUEUE_JOB), ("run.yml", "approve.yml", "queue.yml")
SECRETS_NAMED = re.compile(r"\bsecrets\s*[.\[]", re.I)      # by a dot or an index, as an expression may write it
ACTIONS_WRITE = {PASS_JOB, WAKE_JOB, LANE_JOB}
# The Run's jobs and the approving act's, each with its wake, each held word for word, as run.yml is (#196's ruling 7, decisions
# 0050, 0054 and 0055; the Maintainer's answers (a) and (b) of 2026-10-21). Every job checks out the Release, never the
# item's code. `run` reads with the reader's key in a step of its own, revoked before the model's step, which holds the
# model's credential alone, the Engine setting the scrub and `--tools ""`; `verify` holds no secret and no cache; `apply`
# runs whatever failed and its last step always leaves the outcome; `wake`, last, holds no key, no checkout and no input
# and dispatches the poller, since a Run the pass's token started wakes nothing when it ends (trial P-55), and if it
# cannot, says so and leaves the next pass to the backstop, so that it never fails a good Run; the act holds the machine
# user's token alone. The CLI
# is the second exempt install, its version the Engine's pin in config/harness.json, and its checksum CLI_CHECKSUM, the
# one the vendor's release manifest gives for linux-x64; a pull request that moves the pin moves the checksum.
PASS_WORKFLOW = "pass.yml"
# The pass, held word for word: the record uploaded before anything is dispatched, the Controller's key on its two steps
# alone, the pass's own token on the writes' step alone, and the record of each write uploaded whatever failed.
PASS_FILE = """name: sf-pass
on:
  workflow_call:
permissions: {}
jobs:
  pass:
    runs-on: ubuntu-24.04
    timeout-minutes: 21
    environment: factory-poller
    permissions:
      actions: write
      contents: read
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          ref: ${{ job.workflow_sha }}
          fetch-tags: true
          persist-credentials: false
      - name: Read and decide
        env:
          CONTROLLER_APP_KEY: ${{ secrets.CONTROLLER_APP_KEY }}
        timeout-minutes: 12
        run: python3 -m controller
      - name: Upload the pass record
        uses: actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9 # v7.0.2
        with:
          name: pass
          path: pass/pass.json
          if-no-files-found: error
      - name: Write what the pass decided
        env:
          CONTROLLER_APP_KEY: ${{ secrets.CONTROLLER_APP_KEY }}
          WORKFLOW_TOKEN: ${{ github.token }}
        timeout-minutes: 6
        run: python3 -m adapters.effects
      - if: always()
        uses: actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9 # v7.0.2
        with:
          name: written
          path: pass/written.json
          if-no-files-found: ignore
"""
# The CLI's sha256 for linux-x64 by version, each as the vendor's release manifest for that version gives it: a pin with
# no entry here is refused, so that a pull request that moves the pin moves the checksum.
CLI_CHECKSUMS = {"2.1.306": "520bc6c1f40af466bd03a278b5ae1af1a2938bc7de5b9e5cb15526da20d71cfe"}
# `run` also asks the advisory readers, the advise step alone holding their key, and hands on each Result's digest
# (decision 0224, issue 934); `unasked`, first, says none was asked, from the tags `run` fetches.
RUN_JOBS_FILE = """name: sf-run-jobs
on:
  workflow_call:
    inputs:
      name:
        required: true
        type: string
      item:
        required: true
        type: string
      pass:
        required: true
        type: string
permissions: {}
jobs:
  run:
    runs-on: ubuntu-24.04
    timeout-minutes: 68
    environment: factory-run
    permissions:
      contents: read
    outputs:
      commit: ${{ steps.commit.outputs.commit }}
      digest: ${{ steps.engine.outputs.digest }}
      engine: ${{ steps.engine.outcome }}
      artifact: ${{ steps.result.outputs.artifact-id }}
      reader: ${{ steps.reader.outputs.artifact-id }}
      advice: ${{ steps.advice.outputs.artifact-id }}
      advice_digests: ${{ steps.advise.outputs.digests }}
      cost: ${{ steps.advise.outputs.cost }}
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          ref: ${{ job.workflow_sha }}
          fetch-tags: true
          persist-credentials: false
      - name: Hand on the commit it checked out, which every later job checks out
        id: commit
        timeout-minutes: 1
        run: python3 -m harness.steps
      - name: Say that no advisory reader has been asked, before anything can stop the Run
        env:
          NAME: ${{ inputs.name }}
        timeout-minutes: 1
        run: python3 -m harness.unasked
      - name: Install the CLI at the Engine's pin
        env:
          CLI_VERSION: "%(version)s"
          CLI_CHECKSUM: "%(checksum)s"
        timeout-minutes: 3
        run: |
          url="https://downloads.claude.ai/claude-code-releases/${CLI_VERSION}/linux-x64/claude"
          curl -sSfL --proto '=https' --proto-redir '=https' -o /tmp/claude "${url}"
          echo "${CLI_CHECKSUM}  /tmp/claude" | sha256sum -c
          chmod 0755 /tmp/claude
          sudo mv /tmp/claude /usr/local/bin/claude
          printf '%%s\\n' 'deb [signed-by=/usr/share/keyrings/ubuntu-archive-keyring.gpg] https://azure.archive.ubuntu.com/ubuntu noble main' 'deb [signed-by=/usr/share/keyrings/ubuntu-archive-keyring.gpg] https://azure.archive.ubuntu.com/ubuntu noble-updates main' 'deb [signed-by=/usr/share/keyrings/ubuntu-archive-keyring.gpg] https://azure.archive.ubuntu.com/ubuntu noble-security main' 'deb [signed-by=/usr/share/keyrings/ubuntu-archive-keyring.gpg] https://mirrors.edge.kernel.org/ubuntu noble main' 'deb [signed-by=/usr/share/keyrings/ubuntu-archive-keyring.gpg] https://mirrors.edge.kernel.org/ubuntu noble-updates main' 'deb [signed-by=/usr/share/keyrings/ubuntu-archive-keyring.gpg] https://mirrors.edge.kernel.org/ubuntu noble-security main' > /tmp/ubuntu.list
          sudo RES_OPTIONS='timeout:5 attempts:2' apt-get update -q -o Dir::Etc::sourcelist=/tmp/ubuntu.list -o Dir::Etc::sourceparts=- -o Acquire::Retries=0 -o Acquire::https::Timeout=10 || true
          sudo RES_OPTIONS='timeout:5 attempts:2' apt-get install -y --no-install-recommends -o Dir::Etc::sourcelist=/tmp/ubuntu.list -o Dir::Etc::sourceparts=- -o Acquire::Retries=2 -o Acquire::https::Timeout=10 bubblewrap
      - name: Read what the Task is built from
        id: read
        env:
          NAME: ${{ inputs.name }}
          ITEM: ${{ inputs.item }}
          PASS: ${{ inputs.pass }}
          READER_APP_KEY: ${{ secrets.READER_APP_KEY }}
        timeout-minutes: 6
        run: python3 -m harness.read
      - name: Check that a model credential answers, before the advisory readers are paid
        env:
          CLAUDE_CLI: /usr/local/bin/claude
          ANTHROPIC_API_KEY: ${{ secrets.ANTHROPIC_API_KEY }}
          CLAUDE_CODE_OAUTH_TOKEN: ${{ secrets.CLAUDE_CODE_OAUTH_TOKEN }}
        timeout-minutes: 3
        run: python3 -m harness.credential
      - name: Ask the advisory readers, which exits 0 whatever a reader does
        id: advise
        env:
          ADVISORY_AZURE_KEY: ${{ secrets.ADVISORY_AZURE_KEY }}
          ADVISORY_BEDROCK_KEY: ${{ secrets.ADVISORY_BEDROCK_KEY }}
          ADVISORY_GOOGLE_KEY: ${{ secrets.ADVISORY_GOOGLE_KEY }}
        timeout-minutes: 28
        run: python3 -m harness.advise
      - name: Upload what the readers cost, which the Controller's pass reads
        if: always()
        uses: actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9 # v7.0.2
        timeout-minutes: 1
        with:
          name: advice-cost
          path: advice/advice-cost.json
          if-no-files-found: ignore
      - name: Upload each reader's Result, before the Engine can rewrite it
        id: advice
        uses: actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9 # v7.0.2
        timeout-minutes: 1
        with:
          name: advice
          path: advice/advice.*
          if-no-files-found: ignore
      - name: Run the Engine
        id: engine
        env:
          CLAUDE_CLI: /usr/local/bin/claude
          ANTHROPIC_API_KEY: ${{ secrets.ANTHROPIC_API_KEY }}
          CLAUDE_CODE_OAUTH_TOKEN: ${{ secrets.CLAUDE_CODE_OAUTH_TOKEN }}
        timeout-minutes: 20
        run: python3 -m harness.run
      - name: Upload the Result
        id: result
        uses: actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9 # v7.0.2
        timeout-minutes: 1
        with:
          name: result
          path: result/
          if-no-files-found: error
      - name: Upload the reader's outcome, which it leaves when the Run's Release is not its pass's
        id: reader
        if: failure() && steps.read.outcome == 'failure'
        uses: actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9 # v7.0.2
        timeout-minutes: 1
        with:
          name: reader-outcome
          path: task/outcome.json
          if-no-files-found: ignore
  verify:
    needs: run
    runs-on: ubuntu-24.04
    timeout-minutes: 10
    permissions:
      contents: read
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          ref: ${{ needs.run.outputs.commit }}
          fetch-tags: true
          persist-credentials: false
      - uses: actions/download-artifact@9000827ccba6bdab643e8b6fd33ac0654aef8333 # v8.0.2
        timeout-minutes: 1
        with:
          artifact-ids: ${{ needs.run.outputs.artifact }}
          path: result
      - name: Verify the Result
        env:
          RUN_DIGEST: ${{ needs.run.outputs.digest }}
        timeout-minutes: 5
        run: python3 -m harness.verify
      - uses: actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9 # v7.0.2
        timeout-minutes: 1
        with:
          name: verdict
          path: verdict/
          if-no-files-found: error
  apply:
    needs:
      - run
      - verify
    if: always() && needs.run.outputs.commit != ''
    runs-on: ubuntu-24.04
    timeout-minutes: 15
    environment: factory-apply
    permissions:
      contents: read
    env:
      NEEDS: ${{ toJSON(needs) }}
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          ref: ${{ needs.run.outputs.commit }}
          fetch-tags: true
          persist-credentials: false
      - name: Write the readers' cost as the run job handed it on, which no step after its Engine could change
        id: handed
        if: always() && (needs.run.outputs.cost != '' || needs.run.outputs.engine != 'skipped')
        env:
          COST: ${{ needs.run.outputs.cost }}
        timeout-minutes: 1
        run: python3 -m harness.handed
      - name: Upload it over the cost the run job uploaded, which the pass finds by its name alone
        id: cost
        if: always() && steps.handed.outcome == 'success'
        uses: actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9 # v7.0.2
        timeout-minutes: 1
        with:
          name: advice-cost
          path: cost/advice-cost.json
          overwrite: true
          if-no-files-found: error
      - id: result
        if: always() && needs.run.outputs.artifact != '' && needs.verify.result == 'success'
        uses: actions/download-artifact@9000827ccba6bdab643e8b6fd33ac0654aef8333 # v8.0.2
        timeout-minutes: 1
        with:
          artifact-ids: ${{ needs.run.outputs.artifact }}
          path: result
      - id: reader
        if: always() && needs.run.outputs.reader != ''
        uses: actions/download-artifact@9000827ccba6bdab643e8b6fd33ac0654aef8333 # v8.0.2
        timeout-minutes: 1
        with:
          artifact-ids: ${{ needs.run.outputs.reader }}
          path: reader-outcome
      - id: advice
        if: always() && needs.run.outputs.advice != ''
        uses: actions/download-artifact@9000827ccba6bdab643e8b6fd33ac0654aef8333 # v8.0.2
        timeout-minutes: 1
        with:
          artifact-ids: ${{ needs.run.outputs.advice }}
          path: advice
      - name: Apply the Result
        if: always()
        env:
          NAME: ${{ inputs.name }}
          ITEM: ${{ inputs.item }}
          PASS: ${{ inputs.pass }}
          RUN_DIGEST: ${{ needs.run.outputs.digest }}
          ADVICE_DIGESTS: ${{ needs.run.outputs.advice_digests }}
          PR_REVIEW_APP_KEY: ${{ secrets.PR_REVIEW_APP_KEY }}
        timeout-minutes: 4
        run: python3 -m harness.apply_step
      - id: applied
        if: always()
        uses: actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9 # v7.0.2
        timeout-minutes: 1
        with:
          name: applied
          path: applied/applied.json
          if-no-files-found: ignore
      - name: Leave the Run's outcome
        if: always()
        env:
          NAME: ${{ inputs.name }}
          RESULT_DOWNLOAD: ${{ steps.result.outcome }}
          READER_DOWNLOAD: ${{ steps.reader.outcome }}
          ADVICE_DOWNLOAD: ${{ steps.advice.outcome }}
          COST_UPLOAD: ${{ steps.cost.outcome }}
          APPLIED_UPLOAD: ${{ steps.applied.outcome }}
        timeout-minutes: 2
        run: python3 -m harness.outcome
      - if: always()
        uses: actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9 # v7.0.2
        timeout-minutes: 1
        with:
          name: outcome
          path: outcome/outcome.json
          if-no-files-found: error
  wake:
    needs:
      - run
      - verify
      - apply
    if: always() && (vars.FACTORY_PAUSED == '' || vars.FACTORY_PAUSED == 'false')
    runs-on: ubuntu-24.04
    timeout-minutes: 5
    permissions:
      actions: write
    steps:
      - name: Wake the next pass, since a Run the pass's token started wakes nothing when it ends
        env:
          GH_TOKEN: ${{ github.token }}
          REPO: ${{ github.repository }}
        timeout-minutes: 2
        run: timeout 60 gh api -X POST "repos/$REPO/actions/workflows/poller.yml/dispatches" -f ref=main || echo "the next pass waits for the backstop"
"""
APPROVE_JOB_FILE = """name: sf-approve-job
on:
  workflow_call:
    inputs:
      name:
        required: true
        type: string
      item:
        required: true
        type: string
      pass:
        required: true
        type: string
permissions: {}
jobs:
  approve:
    runs-on: ubuntu-24.04
    timeout-minutes: 10
    environment: factory-approve
    permissions:
      contents: read
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          ref: ${{ job.workflow_sha }}
          fetch-tags: true
          persist-credentials: false
      - name: Approve the commit it read, if the Kernel still wants it
        env:
          NAME: ${{ inputs.name }}
          ITEM: ${{ inputs.item }}
          PASS: ${{ inputs.pass }}
          APPROVER_TOKEN: ${{ secrets.APPROVER_TOKEN }}
        timeout-minutes: 4
        run: python3 -m harness.approve_step
      - id: applied
        if: always()
        uses: actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9 # v7.0.2
        timeout-minutes: 1
        with:
          name: applied
          path: applied/applied.json
          if-no-files-found: ignore
      - name: Leave the Run's outcome
        if: always()
        env:
          NAME: ${{ inputs.name }}
          APPLIED_UPLOAD: ${{ steps.applied.outcome }}
        timeout-minutes: 2
        run: python3 -m harness.outcome
      - if: always()
        uses: actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9 # v7.0.2
        timeout-minutes: 1
        with:
          name: outcome
          path: outcome/outcome.json
          if-no-files-found: error
  wake:
    needs:
      - approve
    if: always() && (vars.FACTORY_PAUSED == '' || vars.FACTORY_PAUSED == 'false')
    runs-on: ubuntu-24.04
    timeout-minutes: 5
    permissions:
      actions: write
    steps:
      - name: Wake the next pass, since a Run the pass's token started wakes nothing when it ends
        env:
          GH_TOKEN: ${{ github.token }}
          REPO: ${{ github.repository }}
        timeout-minutes: 2
        run: timeout 60 gh api -X POST "repos/$REPO/actions/workflows/poller.yml/dispatches" -f ref=main || echo "the next pass waits for the backstop"
"""
# The queue act's job and its wake, held word for word as the approving act's is (issue 381, decision 0128): `queue` holds
# the queue App's key, the job's own token with reads of the Actions runs and of the code alone, to find the pass record,
# and the Pause as the vars context gives it, which the step reads before it mints the App's token.
QUEUE_JOB_FILE = """name: sf-queue-job
on:
  workflow_call:
    inputs:
      name:
        required: true
        type: string
      item:
        required: true
        type: string
      pass:
        required: true
        type: string
permissions: {}
jobs:
  queue:
    runs-on: ubuntu-24.04
    timeout-minutes: 10
    environment: factory-queue
    permissions:
      actions: read
      contents: read
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          ref: ${{ job.workflow_sha }}
          fetch-tags: true
          persist-credentials: false
      - name: Make the queue act, if its Decision stands and no Pause is set
        env:
          NAME: ${{ inputs.name }}
          ITEM: ${{ inputs.item }}
          PASS: ${{ inputs.pass }}
          GITHUB_TOKEN: ${{ github.token }}
          QUEUE_APP_KEY: ${{ secrets.QUEUE_APP_KEY }}
          FACTORY_PAUSED: ${{ vars.FACTORY_PAUSED }}
        timeout-minutes: 4
        run: python3 -m harness.queue_step
      - id: applied
        if: always()
        uses: actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9 # v7.0.2
        timeout-minutes: 1
        with:
          name: applied
          path: applied/applied.json
          if-no-files-found: ignore
      - name: Leave the Run's outcome
        if: always()
        env:
          NAME: ${{ inputs.name }}
          APPLIED_UPLOAD: ${{ steps.applied.outcome }}
        timeout-minutes: 2
        run: python3 -m harness.outcome
      - if: always()
        uses: actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9 # v7.0.2
        timeout-minutes: 1
        with:
          name: outcome
          path: outcome/outcome.json
          if-no-files-found: error
  wake:
    needs:
      - queue
    if: always() && (vars.FACTORY_PAUSED == '' || vars.FACTORY_PAUSED == 'false')
    runs-on: ubuntu-24.04
    timeout-minutes: 5
    permissions:
      actions: write
    steps:
      - name: Wake the next pass, since a Run the pass's token started wakes nothing when it ends
        env:
          GH_TOKEN: ${{ github.token }}
          REPO: ${{ github.repository }}
        timeout-minutes: 2
        run: timeout 60 gh api -X POST "repos/$REPO/actions/workflows/poller.yml/dispatches" -f ref=main || echo "the next pass waits for the backstop"
"""
# The daily outcome read (decision 2578), held word for word; only outcomes-daily.yml's shim calls it.
OUTCOMES, OUTCOMES_SHIM = "outcomes.yml", "outcomes-daily.yml"
OUTCOMES_FILE = """name: sf-outcomes
on:
  workflow_call:
    inputs:
      first:
        required: false
        type: string
      last:
        required: false
        type: string
permissions: {}
jobs:
  read:
    runs-on: ubuntu-24.04
    timeout-minutes: 30
    permissions:
      actions: read
      checks: read
      contents: read
      pull-requests: read
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          ref: ${{ job.workflow_sha }}
          persist-credentials: false
      - name: Read the close-stage outcomes of the dates due
        env:
          GITHUB_TOKEN: ${{ github.token }}
          FIRST: ${{ inputs.first }}
          LAST: ${{ inputs.last }}
        timeout-minutes: 25
        run: python3 -m adapters.outcome_step
      - if: always()
        uses: actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9 # v7.0.2
        timeout-minutes: 1
        with:
          name: outcome-handoff
          path: outcome-handoff.json
          if-no-files-found: ignore
          retention-days: 90
"""
# untested.yml, held word for word (issue 2278): its verdict's job checks out the base, downloads the tests'
# outcomes alone and runs none of the head's code. Held so, its modes' words are spared the install rule.
UNTESTED_WORKFLOW = "untested.yml"
UNTESTED_FILE = """name: untested
on:
  merge_group:
permissions: {}
jobs:
  head-tests:
    runs-on: ubuntu-24.04
    timeout-minutes: 36
    permissions:
      contents: read
    outputs:
      outcomes: ${{ steps.outcomes.outputs.artifact-id }}
    env:
      BASE_SHA: ${{ github.event.pull_request.base.sha || github.event.merge_group.base_sha }}
      HEAD_SHA: ${{ github.event.pull_request.head.sha || github.event.merge_group.head_sha }}
      EVENT: ${{ github.event_name }}
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          persist-credentials: false
          fetch-depth: 0
          ref: ${{ github.event.pull_request.base.sha || github.event.merge_group.base_sha }}
      - run: python3 -m tools.untested tests
        timeout-minutes: 33
      - id: outcomes
        uses: actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9 # v7.0.2
        timeout-minutes: 1
        with:
          name: untested-outcomes-tests
          path: untested-outcomes/outcomes.json
          if-no-files-found: ignore
          overwrite: true
          retention-days: 7
  untested:
    needs: head-tests
    if: always()
    runs-on: ubuntu-24.04
    timeout-minutes: 8
    permissions:
      contents: read
    env:
      BASE_SHA: ${{ github.event.pull_request.base.sha || github.event.merge_group.base_sha }}
      HEAD_SHA: ${{ github.event.pull_request.head.sha || github.event.merge_group.head_sha }}
      EVENT: ${{ github.event_name }}
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          persist-credentials: false
          fetch-depth: 0
          ref: ${{ github.event.pull_request.base.sha || github.event.merge_group.base_sha }}
      - uses: actions/download-artifact@9000827ccba6bdab643e8b6fd33ac0654aef8333 # v8.0.2
        if: needs.head-tests.outputs.outcomes != ''
        timeout-minutes: 1
        with:
          name: untested-outcomes-tests
          path: untested-outcomes/untested-outcomes-tests
      - run: python3 -m tools.untested verdict
        if: always()
        timeout-minutes: 5
"""
# Each key and the environment it lives in, by the one file that may name them (decision 0035): no other workflow names
# either, so no other job, and no job a fork's code could reach, holds the key.
KEYED = {PASS_WORKFLOW: re.compile(r"factory-poller|CONTROLLER_APP_KEY", re.I),      # GitHub's names of these
         RUN_JOBS: re.compile(r"factory-run|factory-apply|READER_APP_KEY|PR_REVIEW_APP_KEY|ADVISORY_AZURE_KEY"
                              r"|ADVISORY_BEDROCK_KEY|ADVISORY_GOOGLE_KEY", re.I),  # ignore case
         APPROVE_JOB: re.compile(r"factory-approve|APPROVER_TOKEN", re.I),
         QUEUE_JOB: re.compile(r"factory-queue|QUEUE_APP_KEY", re.I)}
# The id GitHub gives the App GitHub Actions: it reports every job in every workflow of the repo.
ACTIONS_APP = 15368
# A workflow that cannot be written within a rule. It is exempt from the rules named and from no other,
# and it is held to its text by a hash taken with the pins left out: to change it, change this.
EXEMPT = {
    "ci.yml": (("install",), "f6eac470f6f955e02f86fb889d311e428298a4ef239ead0fad86509af86a5ded"),    # the org's secret scan downloads gitleaks
}
MAX_RUN_LINES = 10
# The minutes a job keeps beyond its run: steps' limits, for its other steps, which have none: its set-up, each uses: step
# and each post step. In 116 jobs of the required checks' runs to 2026-10-29 they took at most 8 s together (issue 388).
MARGIN = 2
# A limit, of a job or a step: a whole number of minutes above none, in ASCII digits. The runner sets no limit for 0, and
# int() reads digits a YAML reader does not (issue 388).
MINUTES = re.compile(r"^[1-9][0-9]*$")
ENTRY = re.compile(r"^( *)(- )?([A-Za-z_][\w-]*):(?: (.*))?$")
ITEM = re.compile(r"^( *)- (\S.*)$")
# A file of the repo run isolated (-I -S) is one run with no directory ahead of the standard library (issue 1612).
COMMAND = re.compile(r"^(make [\w.-]+|python3 -m [\w.]+|python3 -I -S \w+(/\w+)*\.py)$")
PINNED = re.compile(r"^[\w.-]+/[\w./-]+@[0-9a-f]{40}$")
# The org's rule for its own reusable workflows: a channel tag, never a branch and never a hash.
CHANNEL = re.compile(r"^combsmith/[\w.-]+/\.github/workflows/[\w.-]+\.ya?ml@[\w.-]+/(v\d+-)?(stable|next)$")
LOCAL = re.compile(r"^\./\.github/workflows/[\w.-]+\.ya?ml$")
VERSION = re.compile(r"^#\s*v\d")
RUNNER = re.compile(r"^[a-z]+-\d+(\.\d+)?(-[a-z0-9]+)*$")
IMAGE = re.compile(r"^[\w./-]+(:[\w.-]+|@sha256:[0-9a-f]{64})$")
WHOLE = re.compile(r"^\$\{\{ [^{}]+ \}\}$")
SECRET = re.compile(r"\bsecrets\b(\.(\w+)|\[\s*['\"](\w+)['\"]\s*\])?")
PERSONAL = re.compile(r"(?:^|_)PAT(?:_|$)", re.I)
PIN = re.compile(r"@[0-9a-f]{40} # v[\w.]+")
# The one actions/checkout every workflow uses, and its version. PIN makes any two pins equal where a text is compared
# word for word, so this is what holds the checkout to a version that has `ref:` and `path:` (decision 0023). A bump of
# actions/checkout changes it here too, so a bot's bump cannot merge on its own.
CHECKOUT = ("actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1", "# v7.0.1")
CHECKOUT_USE = re.compile(r"^actions/checkout[@/]", re.I)
# What a Lens's job that needs others has: the one job-level if: that cannot skip it, the step that judges what it
# needs, and the results that step reads.
ALWAYS = "always()"
JUDGE = "python3 -m tools.needs_passed"
NEEDS = "${{ toJSON(needs) }}"
# The job that reads every commit a pull request carries (decision 0041): the base's tool, from a checkout of the base
# with the whole history, told the base, the head and the event by the expressions below and nothing else. It reads the
# opener from the payload the runner leaves, so no expression gives it one, and on a merge group with the job's own
# token, read-only, which it is given by name (decision 0102).
COMMITS = "python3 -m tools.commits_are_the_maintainers"
# The mutant shards (issue 180): each leg is told its index and the count by the matrix itself, never by a number
# written in, so every leg runs its own shard and the count is the matrix's size.
SHARDED = "python3 -I -S tools/mutants.py"
INDEX = "${{ strategy.job-index }}"
TOTAL = "${{ strategy.job-total }}"
# The legs of `make tests`, dealt the tests as the mutant shards are dealt mutants, and told the same way; each leg runs
# `make checks` in a step of its own first, so that a failed check ends the leg before any test runs (issue 1050), and
# before it `make checks-first`, the checks that run no Role code, so that none runs before they pass (issue 1377).
LEGGED = "make tests"
CHECKED = "make checks"
FIRST = "make checks-first"
JUDGING_KEYS = {"name", "needs", "if", "runs-on", "timeout-minutes", "permissions", "env", "steps"}
SHARD_KEYS = {"runs-on", "timeout-minutes", "permissions", "strategy", "env", "steps"}
HEAD = "${{ github.event.pull_request.head.sha || github.event.merge_group.head_sha }}"
JOB_TOKEN = "${{ github.token }}"
EVENT = "${{ github.event_name }}"
# The commit a pull request, or a merge-queue entry, is judged against (decision 0023). A judging job checks out this and
# nothing else; the secret scan, which also runs on a push to main, falls back to the commit pushed.
BASE = "${{ github.event.pull_request.base.sha || github.event.merge_group.base_sha }}"
SCAN = "ci.yml"
# The eval job and its workflow: reserved names, the Harness story's (docs/standards/workflows.md). Its shape, issue
# 309's ruling 10: dispatched alone, one job on its own environment, its steps in order, and each of its two credentials
# named by one step alone, the held-out home's by `fetch`, the model's by `run`.
EVAL_JOB, EVAL_WORKFLOW = "eval", "eval.yml"
EVAL_ENVIRONMENT = "factory-eval"
EVAL_STEP = "python3 -m harness.eval.%s"
# The one upload action the eval job may run, by its commit, as CHECKOUT is the one checkout, for the ledger and for the
# report: an action in the one job that holds both credentials can read them both (decision 0053), so a bump of it edits
# this too.
UPLOAD = ("actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9", "# v7.0.2")
# A gate set's ledger is sealed after the run and its ciphertext uploaded before the report (issue 612).
EVAL_ORDER = ("checkout", "plan", "install", "fetch", "run", "seal", "ledger", "upload", "judge")
# The CLI's install, the one the Run's jobs hold word for word in RUN_JOBS_FILE: the eval job installs the CLI a live
# Run does, at the Engine's pin and by the vendor's checksum (issue 309, amendment 1). Its version and checksum are given
# under env:, as RUN_JOBS_FILE gives them. Bubblewrap is the one package: the CLI refuses to run with the scrub on and
# none on the runner (decision 0106). It is fetched as root by Ubuntu's signature, so it comes before anything is in the
# job: in the eval job, before the fetch, as in the Run's jobs before the reader. Its index is read by a list of the
# block's own, never through the image's mirror list, which stalled the step on 2026-11-11 (issue 743), from two
# mirrors of different operators, the image's own Azure one and kernel.org's: either unreachable, apt warns and takes
# the package from the other; the update tries each once, since the other is its retry, and its exit is not the
# step's, since one mirror's error would stop it though the other's index is good (issue 774, record 0197). A name that
# stalls is bounded by no apt option, so glibc's RES_OPTIONS bounds each lookup at two tries of 5 s, on both lines; apt
# itself is never killed, since a killed update keeps none of the index it read (issue 776, record 0205).
CLI_INSTALL_RUN = ['url="https://downloads.claude.ai/claude-code-releases/${CLI_VERSION}/linux-x64/claude"',
                   "curl -sSfL --proto '=https' --proto-redir '=https' -o /tmp/claude \"${url}\"",
                   'echo "${CLI_CHECKSUM}  /tmp/claude" | sha256sum -c',
                   "chmod 0755 /tmp/claude",
                   "sudo mv /tmp/claude /usr/local/bin/claude",
                   "printf '%s\\n' 'deb [signed-by=/usr/share/keyrings/ubuntu-archive-keyring.gpg] https://azure.archive.ubuntu.com/ubuntu noble main' 'deb [signed-by=/usr/share/keyrings/ubuntu-archive-keyring.gpg] https://azure.archive.ubuntu.com/ubuntu noble-updates main' 'deb [signed-by=/usr/share/keyrings/ubuntu-archive-keyring.gpg] https://azure.archive.ubuntu.com/ubuntu noble-security main' 'deb [signed-by=/usr/share/keyrings/ubuntu-archive-keyring.gpg] https://mirrors.edge.kernel.org/ubuntu noble main' 'deb [signed-by=/usr/share/keyrings/ubuntu-archive-keyring.gpg] https://mirrors.edge.kernel.org/ubuntu noble-updates main' 'deb [signed-by=/usr/share/keyrings/ubuntu-archive-keyring.gpg] https://mirrors.edge.kernel.org/ubuntu noble-security main' > /tmp/ubuntu.list",
                   "sudo RES_OPTIONS='timeout:5 attempts:2' apt-get update -q -o Dir::Etc::sourcelist=/tmp/ubuntu.list -o Dir::Etc::sourceparts=- -o Acquire::Retries=0 -o Acquire::https::Timeout=10 || true",
                   "sudo RES_OPTIONS='timeout:5 attempts:2' apt-get install -y --no-install-recommends -o Dir::Etc::sourcelist=/tmp/ubuntu.list -o Dir::Etc::sourceparts=- -o Acquire::Retries=2 -o Acquire::https::Timeout=10 bubblewrap"]
EVAL_JOB_KEYS = {"if", "runs-on", "timeout-minutes", "permissions", "environment", "outputs", "steps"}
# Its schedule, word for word, and when its job runs on it (decision 2676).
EVAL_SCHEDULE = '  schedule:\n    - cron: "37 19 * * 1-5"\n'
EVAL_IF = ("github.event_name == 'workflow_dispatch' || (github.event_name == 'schedule' && github.run_attempt == '1' && "
           "vars.FACTORY_RELEASE_AUTO == 'true' && (vars.FACTORY_PAUSED == '' || vars.FACTORY_PAUSED == 'false'))")
EVAL_GRANTED = [("actions", "read"), ("contents", "read")]
# The job's one output, the sealed ledger's sha256, which the seal step alone sets, under the one id a step may take: the
# Maintainer's ruling on issue 612 keeps it for whatever stores the ciphertext, once that is decided.
EVAL_OUTPUTS = {"ledger_sha256": "${{ steps.seal.outputs.ledger_sha256 }}"}
EVAL_IDS = {"seal": "seal"}
# Its runner, the one the CLI's linux-x64 install is for, and its timeout, which the run step's budget is held inside
# (harness/eval/run.py, BUDGET): a shorter one would end the job before the report is uploaded (issue 309, ruling 9).
EVAL_RUNNER = {"runs-on": "ubuntu-24.04", "timeout-minutes": "120"}
# What each step may be given, under with: or env:, exactly: a step's own keys beside these are refused.
EVAL_GIVEN = {
    "checkout": {"with": {"persist-credentials": "false"}},
    "plan": {"env": {"RELEASE": "${{ inputs.release }}", "EVAL_SET": "${{ inputs.set }}", "EVAL_TOKEN": JOB_TOKEN}},
    # The one personal token a workflow here may name, the Maintainer's, read-only on the home alone (decision 0053),
    # and the home's coordinates, secrets and never variables: a step's log shows what it is given, and GitHub masks a
    # secret's value there, and nowhere a variable's.
    "fetch": {"env": {"HELDOUT_TOKEN": "${{ secrets.HELDOUT_TOKEN }}", "HELDOUT_OWNER": "${{ secrets.HELDOUT_OWNER }}",
                      "HELDOUT_REPO": "${{ secrets.HELDOUT_REPO }}"}},
    # The CLI's version and checksum are the Engine's pin's, given at the check (eval_problems).
    "install": {"env": {"CLI_VERSION": None, "CLI_CHECKSUM": None}},
    "run": {"env": {"ANTHROPIC_API_KEY": "${{ secrets.ANTHROPIC_API_KEY }}",
                    "CLAUDE_CODE_OAUTH_TOKEN": "${{ secrets.CLAUDE_CODE_OAUTH_TOKEN }}",
                    "CLAUDE_CLI": "/usr/local/bin/claude"}},
    # The seal holds no credential: what it seals to is in the checkout.
    "seal": {},
    # The ciphertext alone, and nothing where a development set has no ledger to seal.
    "ledger": {"with": {"name": "eval-ledger", "path": "eval-ledger.cms", "if-no-files-found": "ignore",
                        "retention-days": "90"}},
    "upload": {"with": {"name": "eval-report", "path": "eval-report.json", "if-no-files-found": "error",
                        "retention-days": "90"}},
    "judge": {},
}
EVAL_STEP_KEYS = {"uses", "run", "with", "env", "timeout-minutes"}
# The release job and its workflow (issue 197's ruling 4′): dispatched by the Maintainer, with the command and its
# version or target, or on a schedule that cuts only when the repo's FACTORY_RELEASE_AUTO is true and no Pause is set;
# one job, `release`, on its own environment, whose deployment branches are main's alone, so no other ref's copy of
# this file reaches its key. Its token is minted by the one pinned action below, for this repo alone and the grants the
# step needs; the checkout is the commit the run is of, never a ref an output names; and its one step is
# `python3 -m release.move`, given its inputs and the token under env: and nothing else. Its last step uploads the
# step's own exchanges, kept as release/exchanges.py keeps them, as the one artifact `release-exchanges`, whatever
# stopped the step, for 90 days as the eval job's are, and nothing prints them (issue 531).
RELEASE_WORKFLOW, RELEASE_JOB, RELEASE_ENVIRONMENT = "release.yml", "release", "factory-release"
RELEASE_TOP = {"name": "sf-release", "on": "", "permissions": "{}", "jobs": ""}
# Its triggers, word for word: a list the reader keeps no entry of, an option or a schedule, is held this way alone.
RELEASE_ON = """on:
  workflow_dispatch:
    inputs:
      command:
        required: true
        type: choice
        options:
          - cut
          - move
          - rollback
          - promote
          - rollback-stable
      version:
        required: false
        type: string
      to:
        required: false
        type: string
  schedule:
    - cron: "41 6 * * 1-5"
"""
RELEASE_RUNNER = {"runs-on": "ubuntu-24.04", "timeout-minutes": "15"}
# Its job runs on a first attempt, on the Maintainer's dispatch by his id, which reads neither the Pause nor the
# switch, or on the schedule only as they allow (record 2113): a refused dispatch reaches no schedule.
RELEASE_IF = ("github.run_attempt == '1' && ((github.event_name == 'workflow_dispatch' && github.actor_id == '%d') || "
              "(github.event_name == 'schedule' && vars.FACTORY_RELEASE_AUTO == 'true' && "
              "(vars.FACTORY_PAUSED == '' || vars.FACTORY_PAUSED == 'false')))")
RELEASE_JOB_KEYS = {"if", "runs-on", "timeout-minutes", "environment", "concurrency", "permissions", "steps"}
RELEASE_CONCURRENCY = {"group": "sf-release", "cancel-in-progress": "false"}
RELEASE_GRANTED = [("contents", "read")]       # the job's own token: its writes are the App's
# The one action that mints the release App's token, as CHECKOUT is the one checkout: a bump edits this too.
APP_TOKEN = ("actions/create-github-app-token@64ab729a6294000f5aa4a4bc0b73d1f32bc45510", "# v3.3.0")
RELEASE_ORDER = ("mint", "checkout", "step", "upload")
RELEASE_EXCHANGES = "${{ github.workspace }}"      # where the step writes release-exchanges.json, uploaded from there
RELEASE_STEP = "python3 -m release.move"
RELEASE_GIVEN = {
    "mint": {"with": {"client-id": "${{ vars.RELEASE_APP_CLIENT_ID }}", "private-key": "${{ secrets.RELEASE_APP_KEY }}",
                      "repositories": "software-factory", "permission-contents": "write",
                      "permission-workflows": "write", "permission-deployments": "write",
                      "permission-actions": "read", "permission-checks": "read"}},
    "checkout": {"with": {"persist-credentials": "false"}},
    "step": {"env": {"RELEASE_COMMAND": "${{ inputs.command || 'cut' }}", "RELEASE_VERSION": "${{ inputs.version }}",
                     "RELEASE_TO": "${{ inputs.to }}", "RELEASE_CUT_COMMIT": "${{ github.sha }}",
                     "RELEASE_TOKEN": "${{ steps.mint.outputs.token }}", "RELEASE_EXCHANGES": RELEASE_EXCHANGES}},
    "upload": {"with": {"name": "release-exchanges", "path": "release-exchanges.json", "if-no-files-found": "ignore",
                        "retention-days": "90"}},
}
RELEASE_STEP_KEYS = {"mint": {"id", "uses", "with"}, "checkout": {"uses", "with"}, "step": {"run", "env", "timeout-minutes"},
                     "upload": {"if", "uses", "with"}}
# What names the release job's environment, its key or its token, in a workflow that is not release.yml.
RELEASE_ONLY = re.compile(r"factory-release|RELEASE_APP_|RELEASE_TOKEN|release\.move", re.I)
EVAL_TOP = {"name": "factory", "on": "", "permissions": "{}", "jobs": ""}
EVAL_ACTIONS = {"checkout", "upload", "ledger"}
# The dispatch's inputs, each by what it is given: the Release it judges, and the set, the review Intent's by default.
EVAL_INPUTS = {"release": [("required", "true"), ("type", "string")],
               "set": [("default", "pr-review"), ("required", "false"), ("type", "string")]}
# The model's credentials, organisation secrets no branch policy narrows (decision 0053): named in eval.yml's run step
# and in the Run's jobs' workflow, run-jobs.yml, and in no other workflow; run.yml, a shim, names no secret. Within
# run-jobs.yml, that its run and credential steps alone name it is that workflow's own check, "Harness: run and apply for the review Intent, and the model holds no credential that can
# write" (issue 194).
MODEL_SECRET = re.compile(r"CLAUDE_CODE_OAUTH_TOKEN|ANTHROPIC_API_KEY", re.I)
MODEL_WORKFLOWS = {EVAL_WORKFLOW, "run-jobs.yml"}
# The CLI's environment scrub, which the Engine alone sets beside --tools "" (decision 0050): a workflow can pass the CLI
# no argument, so a step that set the scrub would set it with no word of the tools. And a tool list, by name or flag.
SCRUB = "CLAUDE_CODE_SUBPROCESS_ENV_SCRUB"
TOOLS = re.compile(r"tool", re.I)
# What names the held-out home or the eval job's environment, in a workflow that is not eval.yml.
EVAL_ONLY = re.compile(r"factory-eval|HELDOUT_|harness\.eval", re.I)    # GitHub's names of these ignore case
SCAN_BASE = "${{ github.event.pull_request.base.sha || github.event.merge_group.base_sha || github.sha }}"
# gitleaks 8.30.1 reads the ignore file named by --gitleaks-ignore-path and also the one at the top of --source, so the
# head's is deleted on the line before. Its own log options are kept, and --text added, so a head's .gitattributes cannot
# mark a file binary and hide it; and an inline gitleaks:allow, which the head writes, passes over nothing.
SCAN_RUN = ["rm -f .gitleaksignore",
            "gitleaks detect --source . --config base/.gitleaks.toml --gitleaks-ignore-path base/.gitleaksignore "
            "--ignore-gitleaks-allow --log-opts=\"--full-history --all --diff-filter=tuxdb --text\" "
            "--redact --verbose --exit-code 1"]
SCAN_CHECKOUTS = [{"fetch-depth": "0", "persist-credentials": "false"},
                  {"path": "base", "ref": SCAN_BASE, "persist-credentials": "false"}]
# What the secret scan's workflow and its one job may hold, and what its install may be given.
SCAN_TOP = {"name", "on", "permissions", "jobs"}
SCAN_JOB = {"name", "runs-on", "timeout-minutes", "permissions", "steps"}
# The install's whole block. It reads the version and the checksum from its env, so they alone are free, each held to its
# shape and quoted: the version goes into the URL's path, where curl folds `/../`, and the checksum can only accept what
# a gitleaks release serves. A gitleaks without a flag of SCAN_RUN exits non-zero, so the scan fails closed.
INSTALL_RUN = ['tarball="gitleaks_${GITLEAKS_VERSION}_linux_x64.tar.gz"',
               'url="https://github.com/gitleaks/gitleaks/releases/download/v${GITLEAKS_VERSION}/${tarball}"',
               "curl -sSfL --proto '=https' --proto-redir '=https' -o /tmp/gitleaks.tar.gz \"${url}\"",
               'echo "${GITLEAKS_CHECKSUM}  /tmp/gitleaks.tar.gz" | sha256sum -c',
               "tar -xzf /tmp/gitleaks.tar.gz -C /tmp gitleaks",
               "sudo mv /tmp/gitleaks /usr/local/bin"]
SCAN_ENV = {"GITLEAKS_VERSION": re.compile(r'"[0-9]+\.[0-9]+\.[0-9]+"'),
            "GITLEAKS_CHECKSUM": re.compile(r'"[0-9a-f]{64}"')}
# The only events a workflow with a judging job runs on: on any other there is no base, and its checkout would be the head.
JUDGED = {"pull_request", "merge_group"}
# What a workflow that runs on pull_request or merge_group beside a secret takes its settings from in the head it checks
# out, by its file: each a path, word for word, of config/hooks.json's protected list, so apply refuses a Role's push
# that changes it (decision 0188). What it reads of the head as data alone, the sources a scan analyses, is not listed.
# The workflow is held word for word by a hash, its pins kept, unlike EXEMPT's: a step, a `with:`, an `env:` or a pin
# changed may change what it reads, and its actions' code runs beside the token, so a person reads its actions again,
# a Dependabot bump among them, then records the new hash (the Factory Builder's ruling on #1012). A workflow with
# no row here checks out the base alone (decision 0225, issue 845).
HEAD_SETTINGS = {"sonarcloud.yml": (("sonar-project.properties",), "5c75fa2c84e43a4d817088953ae00cce4f85dd43b692c911eeacbd06d0b28363")}
BASES = (BASE, SCAN_BASE)      # a checkout's `ref:` that is the base's commit, on pull_request and merge_group
# The events on which that ref is the base's, or the default branch's own commit: on push or a dispatch it is empty, and
# the checkout takes the commit pushed or dispatched, a Role's branch among them (the Claude read of #1012).
BASED = JUDGED | {"schedule"}
ANY_SECRET = re.compile(r"\bsecrets\b", re.I)      # named one by one, inherited or indexed: GitHub reads any case
JOB = re.compile(r"^[A-Za-z_][\w-]*$")


# A space or a line break of any kind but the plain space and the newline: YAML reads none of them as Python's strip()
# does, so a line led by one is no comment, and one may end a line where no line ends here (the security pass on #392).
ODD_SPACE = re.compile(r"[^\S \n]")      # Python's \s holds NEL, U+2028 and U+2029, YAML 1.1's line breaks


def _closed(rest: str):
    """Where the quoted value `rest` opens with ends, past its closing quote, or None where it does not close on its
    line: YAML would read the lines after it as more of the value, which these entries do not hold."""
    quote, at = rest[0], 1
    while at < len(rest):
        if quote == '"' and rest[at] == "\\":
            at += 2
            continue
        if rest[at] == quote:
            if quote == "'" and rest[at + 1:at + 2] == "'":
                at += 2
                continue
            return at + 1
        at += 1
    return None


def _unquote(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
        return value[1:-1]
    return value


def read(text: str) -> tuple:
    """(entries, numbers of the lines not in the narrow form). An entry is one `key: value` line.

    Its `path` is the keys above it, `step` numbers the list item it belongs to, and `body` holds
    the lines of a block of text under it. A key written twice in one mapping is not in the narrow form: a
    YAML reader would refuse it or keep one of the two, and the entries would merge what no reader yields. Nor is a
    bare list item anywhere but under a key with no value, beside the items before it: under a key that has one, a
    YAML reader reads it as more of that value, and a `run:` would run a command these entries do not hold (issue 371).
    """
    entries, bad, stack, step, block, seen = [], [], [], 0, None, [set()]
    items = None        # where a bare list item may stand: (the least indent, the indent of the items before it)
    for number, raw in enumerate(text.split("\n"), 1):
        if "\t" in raw or "\r" in raw or ODD_SPACE.search(raw):
            bad.append(number)
            continue
        if block is not None:
            if not raw.strip() or len(raw) - len(raw.lstrip(" ")) > block["indent"]:
                if raw.strip():
                    block["body"].append(raw.strip())
                continue
            block = None
        line = raw.rstrip()
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        found, item = ENTRY.match(line), ITEM.match(line)
        if found is None:
            if item is None or len(item.group(1)) % 2 or item.group(2)[0] in "{[&*!|>'\"" or \
                    re.search(r":(\s|$)", item.group(2)) or items is None or len(item.group(1)) < items[0] or \
                    items[1] not in (None, len(item.group(1))):
                bad.append(number)
            else:
                items = (items[0], len(item.group(1)))
            continue
        indent = len(found.group(1)) + (2 if found.group(2) else 0)
        key, rest = found.group(3), (found.group(4) or "").strip()
        if rest.startswith("#"):
            rest = ""       # a comment alone is no value, as YAML reads it: the key's list may follow (Muse's read of #392)
        quoted = rest.startswith(("'", '"'))
        end = _closed(rest) if quoted else None
        # A quote not closed on its line, or text after the one that closes it: YAML reads it otherwise.
        if quoted and end is None:
            bad.append(number)
            end = len(rest)
        elif quoted and rest[end:].strip()[:1] not in ("", "#"):
            bad.append(number)
        if end is not None:
            value, comment = rest[:end], rest[end:].strip()[1:] if key != "run" else ""
        else:
            value, _, comment = (rest, "", "") if key == "run" else rest.partition(" #")
        value = value.strip()
        while stack and stack[-1][0] >= indent:
            stack.pop()
        del seen[len(stack) + 1:]
        if found.group(2):
            step += 1
            seen[len(stack)] = set()     # a list item is a mapping of its own
        if key in seen[len(stack)]:
            bad.append(number)
        seen[len(stack)].add(key)
        entry = {"key": key, "value": _unquote(value), "comment": "#" + comment if comment else "",
                 "indent": indent, "line": number, "path": [k for _, k in stack], "step": step, "body": []}
        if value in ("|", "|-", "|+", ">", ">-", ">+"):
            block = entry
        elif indent % 2 or (value and value[0] in "{[&*!|>" and not (key == "permissions" and value == "{}")):
            bad.append(number)
        entries.append(entry)
        stack.append((indent, key))
        seen.append(set())
        items = None if value else (indent, None)
    return entries, bad


def lint(text: str, required: bool = False) -> list:
    """(rule, message) for each rule this workflow breaks; `required` for the required check's workflow, the one whose
    top-level concurrency may hold PR_LANE and PR_CANCEL (issue 681)."""
    entries, bad = read(text)
    found = []

    def under(*path):
        return [e for e in entries if e["path"] == list(path)]

    top = {e["key"]: e for e in under()}
    jobs = under("jobs")
    if bad:
        found.append(("form", "line %d is not in the narrow form" % bad[0]))
    elif "on" not in top or not jobs or not (top["on"]["value"] or under("on")):
        # An on: written as a list of events is never read as events here, so it is no on: section (the security
        # pass on #392).
        found.append(("form", "no on: section, or no job that can be read"))
    elif _on_items(text, top["on"]):
        # Any list item under on:, a bare event or a keyed one, is an on: these entries do not read whole: a bare
        # pull_request_target beside keyed items would be no event here (Argon's read of #392).
        found.append(("form", "line %d writes on: as a list; write each event as a key" % _on_items(text, top["on"])[0]))
    elif any(_scalar_items(text, entries, job["key"], steps_only=True) for job in jobs):
        # A step that is a bare text is one the reading by keys never sees (Argon's read of #392).
        found.append(("form", "line %d is a step of bare text; write it as a uses: or a run: step"
                      % next(n for job in jobs for n in _scalar_items(text, entries, job["key"], steps_only=True))))

    events = {e["key"] for e in under("on")}
    if top.get("on", {}).get("value"):
        events.add(top["on"]["value"])
    if events - EVENTS:
        found.append(("target", "runs on %s" % ", ".join(sorted(events - EVENTS))))
    filtered = [e for e in entries if e["path"][:2] in (["on", "pull_request"], ["on", "merge_group"])]
    if "pull_request" in events and ("merge_group" not in events or filtered):
        found.append(("queue", "runs on pull_request without merge_group, or behind a filter"))

    grant, granted = top.get("permissions"), under("permissions")
    if grant is None or (grant["value"] != "{}" and not granted) or \
            any(e["value"] not in ("read", "none") for e in granted) or \
            any(e["key"] == "permissions" and e["value"] not in ("", "{}") for e in entries):
        found.append(("permissions", "no top-level permissions, one that can write, or read-all or write-all"))
    # A job's grant may write in one place: the pass job's actions: write, which starts the Runs and the successor.
    for e in entries:
        if len(e["path"]) == 3 and e["path"][0] == "jobs" and e["path"][2] == "permissions" and \
                e["value"] not in ("read", "none") and not (e["path"][1] in ACTIONS_WRITE and (e["key"], e["value"]) == ("actions", "write")):
            found.append(("permissions", "job %s is granted %s: %s" % (e["path"][1], e["key"], e["value"])))

    for e in entries:
        key, value = e["key"], e["value"]
        if key == "cron" and any(part in ("0", "00") or part[:1] == "*" or part[:2] in ("0-", "0/")
                                 for part in (value.split() or [""])[0].split(",")):
            found.append(("cron", "a schedule that fires at minute 0"))
        if key == "uses" and not LOCAL.match(value) and not CHANNEL.match(value):
            if not PINNED.match(value):
                found.append(("pin", "%s is not pinned to a commit" % value))
            elif not VERSION.match(e["comment"]):
                found.append(("pin", "%s has no version beside its hash" % value.split("@")[0]))
            elif CHECKOUT_USE.match(value) and (value, e["comment"]) != CHECKOUT:
                found.append(("pin", "%s %s is not the listed checkout, %s %s" % ((value, e["comment"]) + CHECKOUT)))
        if key == "runs-on" and not RUNNER.match(value):
            found.append(("runner", "runs on '%s'" % value))
        if key in ("image", "container") and (value or key == "image") and \
                (not IMAGE.match(value) or value.endswith(":latest")):
            found.append(("runner", "uses the image '%s'" % value))
        if key == "continue-on-error" and value != "false":
            found.append(("soft", "continues on error"))
        if key == "secrets" and value and not (events and events <= SHIM_EVENTS and len(e["path"]) == 2 and e["path"][0] == "jobs"
                                               and text.split("\n")[e["line"] - 1] == SHIM_SECRETS):
            found.append(("token", "inherits secrets"))
        if key == "shell":
            found.append(("install", "sets its own shell"))
        if key == "run" and e["path"][-1:] == ["steps"]:     # a step's command; a job may be named run too
            commands = e["body"] if e["body"] else [value]
            if len(commands) > MAX_RUN_LINES:
                found.append(("length", "a run: block of %d lines" % len(commands)))
            if not all(COMMAND.match(c) for c in commands):
                found.append(("install", "runs something other than make, a module or an isolated file of this repo"))
        if key == "uses" and value.lower().startswith("actions/checkout@"):
            if not [x for x in entries if x["step"] == e["step"] and x["key"] == "persist-credentials"
                    and x["value"] == "false" and x["path"][-1:] == ["with"]]:
                found.append(("credentials", "a checkout keeps its credentials"))

    for job in jobs:
        inside = {e["key"]: e for e in under("jobs", job["key"])}
        if "steps" in inside and not MINUTES.match(inside.get("timeout-minutes", {}).get("value", "")):
            found.append(("timeout", "job %s has no timeout-minutes" % job["key"]))
        # A job GitHub stops at its own timeout concludes cancelled, as its check run does, which no required check or
        # Run reads as a failure; a step stopped at its own fails, and its job with it (trials/P-42.step-timeout.json).
        # So each run: step has a limit of its own, and the steps' limits together leave their job MARGIN minutes for
        # its other steps (issue 388).
        steps = under("jobs", job["key"], "steps")
        given = [next((e["value"] for e in steps if e["step"] == s["step"] and e["key"] == "timeout-minutes"), "")
                 for s in steps if s["key"] == "run"]
        # A uses: step's limit, where given, is spent from its job's too (issue 1938).
        given += [e["value"] for s in steps if s["key"] == "uses" for e in steps
                  if e["step"] == s["step"] and e["key"] == "timeout-minutes"]
        if not all(MINUTES.match(minutes) for minutes in given):
            found.append(("timeout", "a step of job %s has no timeout-minutes of its own in whole minutes" % job["key"]))
        elif given and MINUTES.match(inside.get("timeout-minutes", {}).get("value", "")) and \
                sum(map(int, given)) + MARGIN > int(inside["timeout-minutes"]["value"]):
            found.append(("timeout", "the limited steps of job %s are given %d minutes together, more than its %s less the %d "
                          "its other steps keep" % (job["key"], sum(map(int, given)), inside["timeout-minutes"]["value"],
                                                    MARGIN)))
        if "environment" in inside and events != {"workflow_call"}:
            found.append(("shim", "job %s names an environment in a workflow that is not called alone" % job["key"]))
    if events & SHIM_EVENTS:
        found += [("shim", why) for why in _shim(text, entries, top, jobs)]
    for e in entries:
        if e["path"][-1:] == ["env"] and e["key"].upper() == SCRUB:
            found.append(("model", "a step sets %s, which only the Engine sets, with --tools \"\"" % SCRUB))
    # A step's environment is its own, its job's and its workflow's, merged: in a workflow that names the model's
    # credential, no env: at any level is handed a tool list.
    if any(MODEL_SECRET.search(e["value"]) for e in entries):
        if any(e["path"][-1:] == ["env"] and (TOOLS.search(e["key"]) or TOOLS.search(e["value"])) for e in entries):
            found.append(("model", "the workflow that holds the model's credential hands an env: a tool list"))
    for job in jobs:
        inside = {e["key"]: e for e in under("jobs", job["key"])}
        calls = inside.get("uses", {}).get("value", "")
        if _calls_a_lane(calls):
            lane = {e["key"]: e["value"] for e in under("jobs", job["key"], "concurrency")}
            if lane != {"group": LANE, "cancel-in-progress": "false"}:
                found.append(("lane", "job %s calls a Run's jobs or an act's outside its item's lane, or cancels a Run"
                              % job["key"]))
    if "workflow_run" in events:
        found += [("wake", why) for why in _wake(text, entries, top)]

    by_line = {e["line"]: e for e in entries}
    for number, raw in enumerate(text.split("\n"), 1):
        e = by_line.get(number)
        if "${{" in raw:
            passed = e is not None and e["key"] != "script" and (
                e["key"] == "if" or (WHOLE.match(e["value"]) and set(e["path"]) & {"env", "with", "secrets"})
                or (e["path"] == [] and e["key"] == "run-name" and e["value"] == RUN_NAME)
                or (e["path"][-1:] == ["concurrency"] and len(e["path"]) == 3 and e["key"] == "group"
                    and e["value"] == LANE)
                or (required and e["path"] == ["concurrency"] and (e["key"], e["value"]) in (("group", PR_LANE),
                                                                              ("cancel-in-progress", PR_CANCEL)))
                or (e["path"][-1:] == ["outputs"] and len(e["path"]) == 3 and bool(OUTPUT.match(e["value"]))))
            if not passed:
                found.append(("expression", "line %d writes an expression where it could become a command" % number))
        for use in SECRET.finditer("" if raw.lstrip().startswith("#") else raw.split(" #")[0]):
            name = use.group(2) or use.group(3)
            keyed = e is not None and e["key"] == "secrets" and use.start() == raw.find("secrets")
            if (name is None and not keyed) or (name and PERSONAL.search(name)):
                found.append(("token", "line %d names a personal token, or every secret at once" % number))
    return sorted(set(found))


def _uncommented(text: str) -> str:
    """The text with its whole-line comments left out. A ` #` within a line may sit inside a quoted value, so the rest
    of such a line is read as written, and a trailing comment that names the context is refused with it."""
    return "\n".join("" if line.lstrip().startswith("#") else line for line in text.split("\n"))


def _calls_a_lane(uses: str) -> bool:
    """Whether a job's `uses:` calls a file that runs in its item's lane: the Run's jobs, or an act's job."""
    return any(uses.split("@")[0].endswith("/" + called) for called in CALLERS)


def _shim(text: str, entries: list, top: dict, jobs: list) -> list:
    """Why a workflow on a shim's events is not a shim: something above its jobs but the name, the events, the grant
    and a run's name; or a job that holds anything but its call, its grant, its concurrency group, `secrets: inherit`, an
    if: and the inputs it passes on, each `${{ inputs.<the same name> }}`; or one that calls anything but a file of the
    Release."""
    whys = ["it holds %s above its jobs" % key for key in sorted(set(top) - SHIM_TOP)]
    for job in jobs:
        inside = {e["key"]: e for e in entries if e["path"] == ["jobs", job["key"]]}
        if set(inside) - SHIM_JOB or not SHIM_NEEDS <= set(inside):
            whys.append("job %s holds %s, not a call, its grant, its concurrency and secrets: inherit alone"
                        % (job["key"], ", ".join(sorted(inside))))
        if "secrets" in inside and inside["secrets"]["value"] != "inherit":
            whys.append("job %s hands on secrets by name, not with secrets: inherit" % job["key"])
        held = {e["key"]: e["value"] for e in entries if e["path"] == ["jobs", job["key"], "concurrency"]}
        calls_run = _calls_a_lane(inside.get("uses", {}).get("value", ""))
        if "concurrency" in inside and not calls_run and (set(held) != {"group", "cancel-in-progress"} or not held["group"]
                                        or held["cancel-in-progress"] != "false"):
            whys.append("job %s holds no group of its own that waits, never cancelling the run in progress" % job["key"])
        given = [e for e in entries if e["path"] == ["jobs", job["key"], "with"]]
        if "with" in inside and (inside["with"]["value"] or not given):
            whys.append("job %s passes its inputs on in one line, not one input to a line" % job["key"])
        if "uses" in inside and not RELEASE.match(inside["uses"]["value"]):
            whys.append("job %s calls %s, not a file of the Release at its channel" % (job["key"], inside["uses"]["value"]))
        for e in entries:
            if e["path"] == ["jobs", job["key"], "with"] and e["value"] != "${{ inputs.%s }}" % e["key"]:
                whys.append("job %s passes %s something but the input of that name" % (job["key"], e["key"]))
    return whys


def _wake(text: str, entries: list, top: dict) -> list:
    """Why a workflow on workflow_run would wake on more than a completion of the workflows it names: its own end,
    every stage of a run, an input, or anything it reads of the run that woke it."""
    whys = []
    keys = {e["key"]: e for e in entries if e["path"] == ["on", "workflow_run"]}
    names = _listed(text, keys["workflows"]) if "workflows" in keys else None
    types = _listed(text, keys["types"]) if "types" in keys else None
    if set(keys) != {"workflows", "types"} or not names or types != ["completed"]:
        whys.append("it wakes on more than the completion of the workflows it names")
    if names and top.get("name", {}).get("value") in names:
        whys.append("it wakes on its own end")
    if names and RUN_WORKFLOW in names:
        whys.append("it names %s, whose runs the pass's token starts, and whose ends wake nothing: a Run's wake job does" % RUN_WORKFLOW)
    if any(e["path"][:2] == ["on", "workflow_dispatch"] for e in entries):
        whys.append("it takes an input")
    if GITHUB_ANY.search(_uncommented(text)):
        whys.append("it reads the run that woke it")
    return whys


def _listed(text: str, entry: dict):
    """The values of `entry`: its own, or the items of the block list under it; None where one is not a job's id."""
    if entry["value"]:
        values = [entry["value"]]
    else:
        values = []
        for raw in text.split("\n")[entry["line"]:]:
            if not raw.strip() or raw.lstrip().startswith("#"):
                continue
            item = ITEM.match(raw.rstrip())
            if item is None or len(item.group(1)) < entry["indent"]:
                break
            values.append(_unquote(item.group(2).partition(" #")[0].strip()))
    return values if values and all(JOB.match(v) for v in values) else None


def _checkout(entry: dict) -> bool:
    return entry["key"] == "uses" and entry["value"].lower().startswith("actions/checkout@")


def _with(entries: list, step: dict) -> dict:
    """{key: value} under the `with:` of the step that `step`, one of its entries, belongs to."""
    return {e["key"]: e["value"] for e in entries
            if e["step"] == step["step"] and e["path"] == step["path"] + ["with"]}


def _steps(entries: list, job: str) -> list:
    """The steps of `job`, in order: for each, {key: entry} of its own keys."""
    steps = {}
    for e in entries:
        if e["path"] == ["jobs", job, "steps"]:
            steps.setdefault(e["step"], {})[e["key"]] = e
    return [steps[number] for number in sorted(steps)]


def _lines(entry) -> list:
    """The command lines of a `run:` entry: its block, or its one line; none for anything else."""
    return (entry["body"] or [entry["value"]]) if entry and entry["key"] == "run" else []


def _block(entry, bad: list):
    """The command lines of a `run:` entry as bash is given them: None where a line of its file cannot be read, which
    read() leaves out of every block, or where its block is not literal, `|`, since `>` folds its lines into one."""
    if bad or (entry and entry["body"] and entry["value"] != "|"):
        return None
    return _lines(entry)


def raw(path: pathlib.Path) -> str:
    """A workflow's text as its bytes say, with no newline translation: `read_text` would turn a carriage return into a
    line end, and a line the shell would run with one in it must reach `read()` to be refused."""
    return path.read_bytes().decode(errors="replace")


def scan_problems(text: str) -> list:
    """Why the secret scan in `text` could be passed by the head it scans: its rules not read from the base.

    Its one job runs four steps, in this order and nothing else: the head's checkout, with its history; the base's,
    under `base/`, at the base's commit; the install, whose whole block is INSTALL_RUN, given a version and a checksum
    of their shapes; and the scan, whose whole block is SCAN_RUN, telling gitleaks the base's `.gitleaks.toml` and
    `.gitleaksignore` on the line after the head's `.gitleaksignore` is deleted. Nothing sets an environment, a
    directory or a container that the scan could run in instead. Both blocks are literal, and a file with a line
    read() cannot read, which it leaves out of a block, holds neither.
    """
    entries, bad = read(text)
    problems = []
    jobs = [e["key"] for e in entries if e["path"] == ["jobs"]]
    steps = _steps(entries, jobs[0]) if len(jobs) == 1 else []
    if [_with(entries, e) for e in entries if _checkout(e)] != SCAN_CHECKOUTS:
        problems.append("%s does not check out the head and then the base, under base/ at `ref: %s`, and nothing "
                        "else, so the scan's rules may not be the base's" % (SCAN, SCAN_BASE))
    install = steps[2] if len(steps) == 4 else {}
    given = {e["key"] for e in entries if install.get("env") and e["step"] == install["env"]["step"]
             and e["path"] == install["env"]["path"] + ["env"]}
    shaped = (len(jobs) == 1 and len(steps) == 4
              and {e["key"] for e in entries if e["path"] == []} <= SCAN_TOP
              and {e["key"] for e in entries if e["path"] == ["jobs", jobs[0]]} <= SCAN_JOB
              and all(set(step) <= {"name", "uses", "with"} and _checkout(step.get("uses", {"key": ""}))
                      for step in steps[:2])
              and set(install) <= {"name", "env", "run", "timeout-minutes"} and given == ({*SCAN_ENV} if "env" in install else set())
              and set(steps[3]) <= {"name", "run", "timeout-minutes"})
    if not shaped:
        problems.append("%s does not run, in this order and nothing else, the head's checkout, the base's, the "
                        "install and the scan, with no environment, directory or container of its own: a step could "
                        "change base/ or what the scan reads" % SCAN)
    if _block(install.get("run"), bad) != INSTALL_RUN:
        problems.append("%s does not install gitleaks by INSTALL_RUN, word for word, as its third step's whole literal "
                        "block in a file read whole: another install could put another program where the scan runs "
                        "gitleaks" % SCAN)
    lines = text.split("\n")
    for key, shape in SCAN_ENV.items():
        values = [lines[e["line"] - 1].strip()[len(key) + 2:] for e in entries if e["key"] == key and install.get("env")
                  and e["step"] == install["env"]["step"] and e["path"] == install["env"]["path"] + ["env"]]
        if len(values) != 1 or not shape.fullmatch(values[0]):
            problems.append("%s does not give the install %s once, as %s: a value of another shape could change what "
                            "the install fetches" % (SCAN, key, shape.pattern))
    if _block(steps[-1].get("run") if steps else None, bad) != SCAN_RUN:
        problems.append("%s does not run, as its last step's whole literal block in a file read whole, `%s` on the line "
                        "after `%s`: it could read the head's .gitleaks.toml or .gitleaksignore, and a change could "
                        "widen the allowlist it needs"
                        % (SCAN, SCAN_RUN[1], SCAN_RUN[0]))
    return problems


def _judging(text: str, entries: list, job: str, jobs: list) -> list:
    """Why the job `job`, which has `needs:` or shares its file with other jobs, would pass, or never report, when one
    of them did not pass.

    A job it does not need is a check nobody requires. With a plain `needs:` it is skipped when one fails, and GitHub
    passes a required check that is skipped. Under `if: always()` it runs whatever they did, so it must judge them: run
    tools.needs_passed on `needs` given whole, as its one step but a checkout, and need every other job.
    """
    mine = [e for e in entries if e["path"][:2] == ["jobs", job]]
    inside = {e["key"]: e for e in mine if e["path"] == ["jobs", job]}
    whys = []
    if inside.get("if", {}).get("value") != ALWAYS:
        whys.append("it has no job-level if: always(), so it is skipped when one of them fails, and a skipped "
                    "required check passes")
    needs = _listed(text, inside["needs"]) if "needs" in inside else []
    others = [j for j in jobs if j != job]
    if "needs" not in inside:
        whys.append("it has no needs:, so the other jobs in its file, %s, are checks nobody requires"
                    % ", ".join(others))
    elif needs is None:
        whys.append("its needs: cannot be read as a list of jobs")
    elif sorted(set(needs)) != sorted(others):
        whys.append("it needs %s, not every other job in its file, %s: a job it does not need is a check nobody "
                    "requires" % (", ".join(needs), ", ".join(others) or "none"))
    steps = [e for e in mine if e["path"] == ["jobs", job, "steps"]]
    runs = [e for e in steps if e["key"] == "run"]
    # One line, no block: in a block an earlier line can exit first, and `>` folds the lines into one command.
    judged = [e for e in runs if e["value"] == JUDGE and not e["body"]]
    if not judged:
        whys.append("it runs no step `%s`, on a line of its own, to fail it when one of them did not pass" % JUDGE)
    elif any(e["key"] == "if" and e["step"] == j["step"] for e in steps for j in judged):
        whys.append("an if: can skip its step `%s`" % JUDGE)
    if len(runs) > 1 or any(e["key"] == "uses" and not e["value"].startswith("actions/checkout@") for e in steps):
        whys.append("its steps are more than a checkout and `%s`, and another could act for it" % JUDGE)
    events = {e["key"] for e in entries if e["path"] == ["on"]}
    events |= {e["value"] for e in entries if e["path"] == [] and e["key"] == "on" and e["value"]}
    if events - JUDGED:
        whys.append("its workflow runs on %s, where there is no base to check out, so `ref: %s` would come out empty "
                    "and the checkout would be the head's: run it on pull_request and merge_group alone"
                    % (", ".join(sorted(events - JUDGED)), BASE))
    if [_with(entries, c) for c in steps if _checkout(c)] != [{"persist-credentials": "false", "ref": BASE}]:
        whys.append("its one checkout is not of the base alone, `ref: %s` and persist-credentials: false and nothing "
                    "else, so the head's own tools/needs_passed.py could give its verdict" % BASE)
    if [(e["path"], e["value"]) for e in mine if e["key"] == "NEEDS"] != [(["jobs", job, "env"], NEEDS)]:
        whys.append("it does not give NEEDS: %s once, in its own env:, so what it needs cannot be read" % NEEDS)
    if [e["key"] for e in mine if e["path"] == ["jobs", job, "env"]] != ["NEEDS"]:
        whys.append("its env: holds other than NEEDS, with which the interpreter that runs `%s` could be changed" % JUDGE)
    # Its exact shape (issue 180): no key the rule does not name, on the job or on a step, so that nothing can change
    # where or how `JUDGE` runs: a working-directory:, a shell:, a container:, a default, an env: on the step.
    if set(inside) - JUDGING_KEYS:
        whys.append("it has keys other than %s: %s, with which a container, a default or a strategy could change what "
                    "runs" % (", ".join(sorted(JUDGING_KEYS)), ", ".join(sorted(set(inside) - JUDGING_KEYS))))
    if {e["key"]: e["value"] for e in mine if e["path"] == ["jobs", job, "permissions"]} != {"contents": "read"}:
        whys.append("it is granted other than contents: read")
    if [set(step) for step in _steps(entries, job)] != [{"uses", "with"}, {"run", "timeout-minutes"}]:
        whys.append("its steps are not a checkout with its with: and then one run: with its own timeout-minutes, "
                    "each holding no other key: a "
                    "working-directory:, a shell:, an env: or an if: on the step would change where or how `%s` runs"
                    % JUDGE)
    return whys


def _shards(entries: list, jobs: list) -> list:
    """Why the workflow would not run every mutant once (issue 180): a job that runs the mutants exists, and its env: is exactly
    MUTANTS_SHARD: INDEX and MUTANTS_SHARDS: TOTAL, the matrix's own index and size, so a number written in cannot make
    every leg run one shard; its matrix is one key, shard; and its shape is closed: the keys SHARD_KEYS and no other,
    contents: read, a checkout of the head with the whole history and `SHARDED` on a line of its own, each step holding
    no other key."""
    whys, found = [], False
    for job in jobs:
        mine = [e for e in entries if e["path"][:2] == ["jobs", job]]
        inside = {e["key"]: e for e in mine if e["path"] == ["jobs", job]}
        runs = [e for e in mine if e["path"] == ["jobs", job, "steps"] and e["key"] == "run"]
        if not any("mutants" in "\n".join([e["value"]] + (e["body"] or [])) for e in runs):
            continue
        found = True
        if set(inside) != SHARD_KEYS:
            whys.append("has the job %s, which runs the mutants, with keys other than %s, or lacking one"
                        % (job, ", ".join(sorted(SHARD_KEYS))))
        if {e["key"]: e["value"] for e in mine if e["path"] == ["jobs", job, "env"]} != {"MUTANTS_SHARD": INDEX,
                                                                                             "MUTANTS_SHARDS": TOTAL}:
            whys.append("has the job %s, which runs the mutants, not told MUTANTS_SHARD: %s and MUTANTS_SHARDS: %s and "
                        "nothing else, so a leg could run another's shard, or every leg one shard" % (job, INDEX, TOTAL))
        if [e["key"] for e in mine if e["path"] == ["jobs", job, "strategy", "matrix"]] != ["shard"]:
            whys.append("has the job %s, which runs the mutants, whose strategy.matrix is not the one key shard" % job)
        if {e["key"]: e["value"] for e in mine if e["path"] == ["jobs", job, "permissions"]} != {"contents": "read"}:
            whys.append("has the job %s, which runs the mutants, granted other than contents: read" % job)
        checkouts = [e for e in mine if e["path"] == ["jobs", job, "steps"] and _checkout(e)]
        held = ([set(step) for step in _steps(entries, job)] == [{"uses", "with"}, {"run", "timeout-minutes"}]
                  and [(e["value"], e["body"] or []) for e in runs] == [(SHARDED, [])]
                  and [_with(entries, c) for c in checkouts] == [{"persist-credentials": "false", "fetch-depth": "0"}])
        if not held:
            whys.append("has the job %s, which runs the mutants, whose steps are not a checkout of the head with the "
                        "whole history and `%s` on a line of its own with its own timeout-minutes, each holding no other key"
                        % (job, SHARDED))
    if not found:
        whys.append("has no job that runs the mutants, so no mutant runs before a merge")
    return whys


def _legs(entries: list, jobs: list) -> list:
    """Why the workflow would not run every test once: a job that runs `LEGGED` exists, and its env: is exactly
    CHECKS_SHARD: INDEX and CHECKS_SHARDS: TOTAL, the matrix's own index and size, so a number written in cannot leave a
    share of the tests in no leg; its matrix is one key, shard; and its shape is closed, as the mutant shards' is: the
    keys SHARD_KEYS and no other, contents: read, a checkout of the head with the whole history, then `FIRST`,
    `CHECKED` and `LEGGED`, in that order, each on a line of its own, each step holding no other key."""
    whys, any_leg = [], False
    for job in jobs:
        own = [e for e in entries if e["path"][:2] == ["jobs", job]]
        steps = [e for e in own if e["path"] == ["jobs", job, "steps"] and e["key"] == "run"]
        if all(LEGGED not in "\n".join([e["value"]] + (e["body"] or [])) for e in steps):
            continue
        any_leg = True
        said = "has the job %s, which runs `%s`, " % (job, LEGGED)
        keys = {e["key"] for e in own if e["path"] == ["jobs", job]}
        told = {e["key"]: e["value"] for e in own if e["path"] == ["jobs", job, "env"]}
        matrix = [e["key"] for e in own if e["path"] == ["jobs", job, "strategy", "matrix"]]
        granted = {e["key"]: e["value"] for e in own if e["path"] == ["jobs", job, "permissions"]}
        checkouts = [_with(entries, e) for e in own if e["path"] == ["jobs", job, "steps"] and _checkout(e)]
        if keys != SHARD_KEYS:
            whys.append(said + "with keys other than %s, or lacking one" % ", ".join(sorted(SHARD_KEYS)))
        if told != {"CHECKS_SHARD": INDEX, "CHECKS_SHARDS": TOTAL}:
            whys.append(said + "not told CHECKS_SHARD: %s and CHECKS_SHARDS: %s and nothing else, so a leg could run "
                        "another's tests, or every leg one share" % (INDEX, TOTAL))
        if matrix != ["shard"]:
            whys.append(said + "whose strategy.matrix is not the one key shard")
        if granted != {"contents": "read"}:
            whys.append(said + "granted other than contents: read")
        if not ([set(step) for step in _steps(entries, job)] == [{"uses", "with"}] + [{"run", "timeout-minutes"}] * 3
                and [(e["value"], e["body"] or []) for e in steps] == [(FIRST, []), (CHECKED, []), (LEGGED, [])]
                and checkouts == [{"persist-credentials": "false", "fetch-depth": "0"}]):
            whys.append(said + "whose steps are not a checkout of the head with the whole history, then `%s`, `%s` "
                        "and `%s`, each on a line of its own with its own timeout-minutes, each holding no other key"
                        % (FIRST, CHECKED, LEGGED))
    if not any_leg:
        whys.append("has no job that runs `%s`, so no check and no test runs before a merge" % LEGGED)
    return whys


def _commits(text: str, entries: list, jobs: list) -> list:
    """Why the workflow's job `commits` would not read every commit the pull request carries from the base (decision
    0041). Its shape is closed: the keys runs-on, timeout-minutes, permissions (contents: read, pull-requests: read, and
    nothing else), env and steps and no other, so no container, strategy, if: or default can change what runs; env:
    exactly BASE_SHA, HEAD_SHA, EVENT and the job's own token as the expressions name them; two steps, a checkout of the base with the whole history and persist-credentials: false,
    and `COMMITS` on a line of its own, each step holding no other key, since a step's env: or if: would override the
    job's or skip it."""
    if "commits" not in jobs:
        return ["has no job commits, which reads every commit the pull request carries from the base"]
    mine = [e for e in entries if e["path"][:2] == ["jobs", "commits"]]
    inside = {e["key"]: e for e in mine if e["path"] == ["jobs", "commits"]}
    whys = []
    if set(inside) != {"runs-on", "timeout-minutes", "permissions", "env", "steps"}:
        whys.append("its job commits has keys other than runs-on, timeout-minutes, permissions, env and steps, or lacks "
                    "one: a container, a strategy, an if: or a default could change what runs")
    if {e["key"]: e["value"] for e in mine if e["path"] == ["jobs", "commits", "permissions"]} \
            != {"contents": "read", "pull-requests": "read"}:
        whys.append("its job commits is granted other than contents: read and pull-requests: read")
    given = {e["key"]: e["value"] for e in mine if e["path"] == ["jobs", "commits", "env"]}
    if given != {"BASE_SHA": BASE, "HEAD_SHA": HEAD, "EVENT": EVENT, "WORKFLOW_TOKEN": JOB_TOKEN}:
        whys.append("its job commits is not told BASE_SHA: %s, HEAD_SHA: %s, EVENT: %s and WORKFLOW_TOKEN: %s in its own "
                    "env:, and nothing else" % (BASE, HEAD, EVENT, JOB_TOKEN))
    steps = _steps(entries, "commits")
    keys = [set(step) for step in steps]
    wanted = {"persist-credentials": "false", "fetch-depth": "0", "ref": BASE}
    if keys != [{"uses", "with"}, {"run", "timeout-minutes"}]:
        whys.append("its job commits's steps are not a checkout with its with: and then one run: with its own "
                    "timeout-minutes, each holding no "
                    "other key: a step's env: or if: would override the job's or skip it, and another step could act "
                    "for it")
    checkouts = [e for e in mine if e["path"] == ["jobs", "commits", "steps"] and _checkout(e)]
    if [_with(entries, c) for c in checkouts] != [wanted]:
        whys.append("its job commits does not check out the base alone, with the whole history: `ref: %s`, "
                    "fetch-depth: 0 and persist-credentials: false and nothing else" % BASE)
    runs = [e for e in mine if e["path"] == ["jobs", "commits", "steps"] and e["key"] == "run"]
    if [(e["value"], e["body"]) for e in runs] != [(COMMITS, [])] and [(e["value"], e["body"]) for e in runs] != [(COMMITS, None)]:
        whys.append("its job commits runs no step `%s`, on a line of its own, as its one run:" % COMMITS)
    return whys


def _kind(step: dict, entries: list = ()) -> str:
    """What one step of the eval job is: the listed checkout, the upload of the ledger or of the report, by the name it
    gives the artifact, one of harness.eval's steps, or None."""
    uses = step.get("uses", {}).get("value", "") if "uses" in step else None
    if uses is not None and "run" not in step:
        if (uses, step["uses"]["comment"]) == CHECKOUT:
            return "checkout"
        named = [e["value"] for e in entries if e["step"] == step["uses"]["step"] and e["path"][-1:] == ["with"]
                 and e["key"] == "name"]
        return None if (uses, step["uses"]["comment"]) != UPLOAD else "ledger" if named == ["eval-ledger"] else "upload"
    command = _lines(step.get("run"))
    if "uses" not in step and step.get("run", {}).get("value") == "|" and command == CLI_INSTALL_RUN:
        return "install"
    # The install is its block alone: a module of that name is no install, and is refused as a step of no kind.
    for name in EVAL_ORDER:
        if name not in EVAL_ACTIONS | {"install"} and command == [EVAL_STEP % name] and "uses" not in step:
            return name
    return None


def eval_problems(text: str, root: pathlib.Path = ROOT) -> list:
    """What is wrong with eval.yml's shape (issue 309, ruling 10), each a sentence. It runs on `workflow_dispatch`, with
    two inputs, its Release and set, and on EVAL_SCHEDULE, and one job, `eval`, on the environment `factory-eval`,
    granted EVAL_GRANTED alone and given no env: of its own. Its steps are EVAL_ORDER, each given exactly what EVAL_GIVEN
    says and nothing else: the Maintainer's token for the held-out home by `fetch` alone, the model's
    credential by `run` alone, so no step holds both, the seal given nothing, and each upload takes its one file. Every other spelling is
    refused: a check reads what it names, never what it can guess. The CLI's install is CLI_INSTALL_RUN, word for word,
    given the Engine's pin in config/harness.json and its checksum in CLI_CHECKSUMS, as the Run's jobs' is."""
    entries, bad = read(text)
    if bad:
        return ["line %d is not in the narrow form" % bad[0]]
    try:
        version = json.loads((root / "config" / "harness.json").read_text())["engine"]["version"]
    except (OSError, ValueError, KeyError, TypeError):
        version = None
    if not isinstance(version, str) or version not in CLI_CHECKSUMS:
        return ["config/harness.json pins no CLI whose checksum CLI_CHECKSUMS holds, so no install of it can be held"]
    given_of = dict(EVAL_GIVEN, install={"env": {"CLI_VERSION": version, "CLI_CHECKSUM": CLI_CHECKSUMS[version]}})
    problems = []
    # Nothing above the job: an env: or a default there would reach every step, the model's among them.
    if {e["key"]: e["value"] for e in entries if e["path"] == []} != EVAL_TOP:
        problems.append("it holds name: factory, on:, permissions: {} and jobs:, and nothing else above its job")
    events = {e["key"] for e in entries if e["path"] == ["on"]}
    inputs = [e for e in entries if e["path"][:3] == ["on", "workflow_dispatch", "inputs"]]
    if events != {"workflow_dispatch", "schedule"} or [e["key"] for e in inputs if len(e["path"]) == 3] != list(EVAL_INPUTS) or \
            any(sorted((e["key"], e["value"]) for e in inputs if e["path"][3:] == [name]) != given
                for name, given in EVAL_INPUTS.items()):
        problems.append("runs on workflow_dispatch, with the inputs release, a required string, and set, an optional "
                        "string whose default is pr-review, and on a schedule, and on nothing else")
    # The reader keeps no entry of a list, so the schedule is held as text.
    if text[text.find("\n  schedule:\n") + 1:text.find("\npermissions:") + 1] != EVAL_SCHEDULE:
        problems.append("its schedule is the last of its events, word for word: %s" % EVAL_SCHEDULE.strip())
    if [e["key"] for e in entries if e["path"] == ["jobs"]] != [EVAL_JOB]:
        problems.append("it holds the job %s and no other" % EVAL_JOB)
    inside = {e["key"]: e for e in entries if e["path"] == ["jobs", EVAL_JOB]}
    if set(inside) != EVAL_JOB_KEYS or inside["environment"]["value"] != EVAL_ENVIRONMENT:
        problems.append("its job has exactly %s, and runs on the environment %s"
                        % (", ".join(sorted(EVAL_JOB_KEYS)), EVAL_ENVIRONMENT))
    if {k: inside[k]["value"] for k in EVAL_RUNNER if k in inside} != EVAL_RUNNER:
        problems.append("its job runs on %(runs-on)s, with a timeout of %(timeout-minutes)s minutes" % EVAL_RUNNER)
    if "if" in inside and inside["if"]["value"] != EVAL_IF:
        problems.append("its job runs on a dispatch, or on the schedule's first attempt only when FACTORY_RELEASE_AUTO "
                        "is true and no Pause is set: if: %s" % EVAL_IF)
    if {e["key"]: e["value"] for e in entries if e["path"] == ["jobs", EVAL_JOB, "outputs"]} != EVAL_OUTPUTS:
        problems.append("its job has one output, ledger_sha256, the seal step's")
    granted = sorted((e["key"], e["value"]) for e in entries if e["path"] == ["jobs", EVAL_JOB, "permissions"])
    if granted != EVAL_GRANTED:
        problems.append("its job is granted actions: read and contents: read and nothing else")
    steps = _steps(entries, EVAL_JOB)
    kinds = [_kind(step, entries) for step in steps]
    if tuple(kinds) != EVAL_ORDER:
        problems.append("its steps are %s, in that order, and no other" % ", ".join(EVAL_ORDER))
    for step, kind in zip(steps, kinds):
        if kind is None:
            continue
        number = next(iter(step.values()))["step"]
        own = set(step) - EVAL_STEP_KEYS - ({"id"} if kind in EVAL_IDS else set())
        if own:
            problems.append("its %s step has a key it may not: %s" % (kind, ", ".join(sorted(own))))
        if kind in EVAL_IDS and step.get("id", {}).get("value") != EVAL_IDS[kind]:
            problems.append("its %s step has the id %s" % (kind, EVAL_IDS[kind]))
        for under in ("with", "env"):
            given = {e["key"]: e["value"] for e in entries if e["step"] == number
                     and e["path"] == ["jobs", EVAL_JOB, "steps", under]}
            if given != given_of[kind].get(under, {}):
                problems.append("its %s step is given under %s: %s, exactly" % (kind, under, given_of[kind].get(under, {})))
            if under in step and (step[under]["value"] or under not in given_of[kind]):
                problems.append("its %s step has a %s: it is not given" % (kind, under))
    return problems


def _release_kind(step: dict):
    """What one step of the release job is: the token's mint, the listed checkout, the release step, the upload of its
    exchanges, or None."""
    uses = step.get("uses", {}).get("value", "") if "uses" in step else None
    if uses is not None and "run" not in step:
        if (uses, step["uses"]["comment"]) == CHECKOUT:
            return "checkout"
        if (uses, step["uses"]["comment"]) == UPLOAD:
            return "upload"
        return "mint" if (uses, step["uses"]["comment"]) == APP_TOKEN else None
    return "step" if _lines(step.get("run")) == [RELEASE_STEP] and "uses" not in step else None


def release_problems(text: str, root: pathlib.Path = ROOT) -> list:
    """What is wrong with release.yml's shape (issue 197, ruling 4′), each a sentence: RELEASE_TOP above one job,
    `release`, dispatched and scheduled as RELEASE_ON writes, run only as RELEASE_IF says, on the environment
    `factory-release`, granted `contents: read` alone, one at a time; its steps RELEASE_ORDER, each given exactly what
    RELEASE_GIVEN says. Every other spelling is refused: a check reads what it names, never what it can guess."""
    try:
        accounts = json.loads((root / "config" / "controller.json").read_text())["accounts"]
        maintainer = accounts["maintainer"]["id"]
        others = [one.get("id") for name, held in accounts.items() if name != "maintainer"
                  for one in (held if isinstance(held, list) else list(held.values())
                              if isinstance(held, dict) and "id" not in held else [held]) if isinstance(one, dict)]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        maintainer, others = None, []
    if type(maintainer) is not int or maintainer < 1:
        return ["config/controller.json names no Maintainer's account, so no dispatcher of a release can be held"]
    if maintainer in others:
        return ["config/controller.json gives the Maintainer another account's id, so no dispatcher of a release can be held"]
    # The id is the opener's the hooks name by his login, which GitHub proves on each pull request (issue 2174); a login
    # that is no text, or is empty, names no opener (issue 2297).
    try:
        login = accounts["maintainer"]["login"]
        openers = [one.get("id") for one in json.loads((root / "config" / "hooks.json").read_text())["openers"]
                   if one.get("login") == login]
        if type(login) is not str or not login:
            openers = []
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        openers = None
    if openers != [maintainer]:
        return ["config/hooks.json names no opener by the Maintainer's login and id, so no dispatcher of a release can be held"]
    entries, bad = read(text)
    if bad:
        return ["line %d is not in the narrow form" % bad[0]]
    problems = []
    if {e["key"]: e["value"] for e in entries if e["path"] == []} != RELEASE_TOP:
        problems.append("it holds name: sf-release, on:, permissions: {} and jobs:, and nothing else above its job")
    # Its triggers are held word for word, as RELEASE_ON writes them: the options and the schedule are lists the reader
    # keeps no entry of, and a blank line or a comment between their items would hide one more from a reading by keys.
    held_on = text[text.find("\non:\n") + 1:text.find("\npermissions:")] if "\non:\n" in text else ""
    if held_on + "\n" != RELEASE_ON:
        problems.append("runs on workflow_dispatch, with the inputs command (cut, move, rollback, promote or "
                        "rollback-stable), version and to, and on a schedule, and on nothing else")
    if [e["key"] for e in entries if e["path"] == ["jobs"]] != [RELEASE_JOB]:
        problems.append("it holds the job %s and no other" % RELEASE_JOB)
    inside = {e["key"]: e for e in entries if e["path"] == ["jobs", RELEASE_JOB]}
    if set(inside) != RELEASE_JOB_KEYS or inside["environment"]["value"] != RELEASE_ENVIRONMENT:
        problems.append("its job has exactly %s, and runs on the environment %s"
                        % (", ".join(sorted(RELEASE_JOB_KEYS)), RELEASE_ENVIRONMENT))
    if {k: inside[k]["value"] for k in RELEASE_RUNNER if k in inside} != RELEASE_RUNNER:
        problems.append("its job runs on GitHub's own runner, %s, for at most %s minutes"
                        % (RELEASE_RUNNER["runs-on"], RELEASE_RUNNER["timeout-minutes"]))
    if "if" in inside and inside["if"]["value"] != RELEASE_IF % maintainer:
        problems.append("its job runs on a first attempt, on the Maintainer's dispatch, or on the schedule only when "
                        "FACTORY_RELEASE_AUTO is true and no Pause is set: if: %s" % (RELEASE_IF % maintainer))
    held = {e["key"]: e["value"] for e in entries if e["path"] == ["jobs", RELEASE_JOB, "concurrency"]}
    if held != RELEASE_CONCURRENCY:
        problems.append("its job runs one at a time and never cancels one in progress: concurrency %s" % RELEASE_CONCURRENCY)
    granted = sorted((e["key"], e["value"]) for e in entries if e["path"] == ["jobs", RELEASE_JOB, "permissions"])
    if granted != RELEASE_GRANTED:
        problems.append("its job is granted contents: read and nothing else; its writes are the App's token's")
    steps = _steps(entries, RELEASE_JOB)
    kinds = [_release_kind(step) for step in steps]
    if tuple(kinds) != RELEASE_ORDER or _scalar_items(text, entries, RELEASE_JOB):
        problems.append("its steps are %s, in that order, and no other" % ", ".join(RELEASE_ORDER))
    for step, kind in zip(steps, kinds):
        if kind is None:
            continue
        number = next(iter(step.values()))["step"]
        own = set(step) - RELEASE_STEP_KEYS[kind]
        if own or (kind == "mint" and step.get("id", {}).get("value") != "mint") or \
                (kind == "upload" and step.get("if", {}).get("value") != "always()"):
            problems.append("its %s step has exactly %s" % (kind, ", ".join(sorted(RELEASE_STEP_KEYS[kind]))))
        for under in ("with", "env"):
            have = {e["key"]: e["value"] for e in entries if e["step"] == number
                    and e["path"] == ["jobs", RELEASE_JOB, "steps", under]}
            if have != RELEASE_GIVEN[kind].get(under, {}):
                problems.append("its %s step is given under %s: %s, exactly"
                                % (kind, under, RELEASE_GIVEN[kind].get(under, {})))
            # A value written beside `with:` or `env:` is no mapping: the step is given that text, not its keys. A step
            # that takes neither has it as a key of its own, refused above.
            if under in step and step[under]["value"]:
                problems.append("its %s step has a %s: it is not given" % (kind, under))
    return problems


COMPACT_EVENT = "schedule"       # the one event whose value is a list, which may stand at its own key's indent,
COMPACT_ITEM = re.compile(r"- cron:( |$)")   # each item of it a cron, its key read as the reader reads one (Codex on #428)


def _on_items(text: str, on: dict) -> list:
    """The lines of the top-level on: section that are list items where its events stand, keyed or bare: an on:
    written as a list, which `read` keeps only the keyed items of, as entries (Argon's read of #392). A list deeper in,
    an event's `branches:`, is its own. The items may stand at the key's own indent, YAML's compact form. An item at
    the events' level that follows `schedule:`, the one event whose value is a list, is the compact form of that list,
    `- cron:`, and is the event's (Muse's read of #416). Any other item there stays an on: written as a list, after
    another key or under schedule: as anything but a cron: the check allows what it names and refuses what it does not
    read (the Claude review of #428)."""
    section = []
    for number, raw in enumerate(text.split("\n")[on["line"]:], on["line"] + 1):
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        item = raw.lstrip(" ").startswith("- ")
        lead = len(raw) - len(raw.lstrip(" "))
        if lead < on["indent"] or (lead == on["indent"] and not item):
            break       # the next key beside on:, at its own indent however far the root stands in (Muse's read)
        section.append((lead, number, item, raw.strip()))
    events = min((lead for lead, _, _, _ in section), default=0)
    found, key, compact = [], None, False
    for lead, number, item, line in section:
        if lead > events:
            # A list begun deeper under schedule: is its list, and a compact item after it no part of it; a deeper line
            # after its compact crons is no part of theirs (Codex on #428).
            if key == COMPACT_EVENT and compact:
                found.append(number)
            key = None if key == COMPACT_EVENT else key
        elif not item:
            name, _, rest = line.partition(":")
            # A key with a value of its own on its line is never one whose list follows (Codex on #428).
            bare = not rest.strip() or (rest[:1].isspace() and rest.strip().startswith("#"))
            key = name.strip() if bare else line
        elif key != COMPACT_EVENT or not COMPACT_ITEM.match(line):
            found.append(number)
        else:
            compact = True
    return found


def _scalar_items(text: str, entries: list, job: str, steps_only: bool = False) -> list:
    """The lines of `job`'s steps that are no mapping, a bare `- text` item, which `read` keeps no entry of (issue 197,
    Muse's read of #358): such a step is one more step the reading by keys would not see. With `steps_only`, only a
    line where the steps stand: a `- ` deeper in, a block's text, is no step (#416's review)."""
    above = [e for e in entries if e["key"] == "steps" and e["path"] == ["jobs", job]]
    if len(above) != 1:
        return []
    found, indent, items = [], above[0]["indent"], None
    for number, raw in enumerate(text.split("\n")[above[0]["line"]:], above[0]["line"] + 1):
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        lead = len(raw) - len(raw.lstrip(" "))
        # The items may sit at the key's own indent, YAML's compact form, which `read` takes too.
        if lead < indent or (lead == indent and not raw.lstrip(" ").startswith("- ")):
            break
        if items is None and raw.lstrip(" ").startswith("- "):
            items = lead        # where the steps stand
        if (lead == items or not steps_only) and ENTRY.match(raw.rstrip()) is None and ITEM.match(raw.rstrip()) is not None:
            found.append(number)
    return found


def lane_shim_problems(name: str, text: str, root: pathlib.Path = ROOT) -> list:
    """What is wrong with run.yml, approve.yml or queue.yml: anything but its shim in LANE_SHIMS, word for word but for
    its comments, its dispatcher the account that config/controller.json names for the pass's own token. While it names
    none, no such file is right."""
    shim, what = LANE_SHIMS[name]
    try:
        account = json.loads((root / "config" / "controller.json").read_text())["accounts"]["workflow_token"]
    except (OSError, ValueError, KeyError, TypeError):
        account = None
    if not isinstance(account, dict) or type(account.get("id")) is not int:
        return ["config/controller.json names no account for the pass's own token, so no Run's dispatcher can be held"]
    lines = [line for line in text.split("\n") if line.strip() and not line.lstrip().startswith("#")]
    if lines != (shim % account["id"]).strip("\n").split("\n"):
        return ["it is not %s, word for word, its dispatcher %d and a Pause starting nothing" % (what, account["id"])]
    return []


def _held(text: str) -> list:
    return [line for line in text.split("\n") if line.strip() and not line.lstrip().startswith("#")]


def run_jobs_problems(text: str, root: pathlib.Path = ROOT) -> list:
    """What is wrong with run-jobs.yml: anything but RUN_JOBS_FILE, word for word but for its comments, its CLI the
    Engine's pin in config/harness.json and the checksum CLI_CHECKSUM."""
    try:
        version = json.loads((root / "config" / "harness.json").read_text())["engine"]["version"]
    except (OSError, ValueError, KeyError, TypeError):
        version = None
    if not isinstance(version, str) or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
        return ["config/harness.json names no Engine pin, so no install of the CLI can be held"]
    if version not in CLI_CHECKSUMS:
        return ["config/harness.json pins the CLI at %s, and CLI_CHECKSUMS holds no checksum for it" % version]
    if _held(text) != _held(RUN_JOBS_FILE % {"version": version, "checksum": CLI_CHECKSUMS[version]}):
        return ["it is not the Run's jobs, word for word, its CLI %s by its checksum" % version]
    return []


def pass_problems(text: str) -> list:
    """What is wrong with pass.yml: anything but PASS_FILE, word for word but for its comments."""
    if _held(text) != _held(PASS_FILE):
        return ["it is not the pass, word for word: its record uploaded before it dispatches, its keys on their steps"]
    return []


def approve_job_problems(text: str) -> list:
    """What is wrong with approve-job.yml: anything but APPROVE_JOB_FILE, word for word but for its comments."""
    if _held(text) != _held(APPROVE_JOB_FILE):
        return ["it is not the approving act's one job, word for word"]
    return []


def poller_problems(text: str) -> list:
    """What is wrong with poller.yml: anything but POLLER_SHIM, word for word but for its comments."""
    if _held(text) != _held(POLLER_SHIM):
        return ["it is not the poller's shim, word for word: its schedule, its dispatch, the ends it wakes on, its pass"]
    return []


def queue_job_problems(text: str) -> list:
    """What is wrong with queue-job.yml: anything but QUEUE_JOB_FILE, word for word but for its comments."""
    if _held(text) != _held(QUEUE_JOB_FILE):
        return ["it is not the queue act's one job, word for word"]
    return []


def untested_problems(text: str) -> list:
    """What is wrong with untested.yml: anything but UNTESTED_FILE, word for word but for its comments."""
    if _held(text) != _held(UNTESTED_FILE):
        return ["it is not the advisory check, word for word: its verdict's job checks out the base, downloads the "
                "outcomes alone and runs the verdict"]
    return []


def outcomes_problems(text: str) -> list:
    """What is wrong with outcomes.yml: anything but OUTCOMES_FILE, but for its comments."""
    if _held(text) != _held(OUTCOMES_FILE):
        return ["it is not the outcome read, word for word: one job granted four reads and no secret, its step run bare, "
                "its handoff uploaded under if: always() and kept 90 days"]
    return []


def shim_problems(name: str, text: str, root: pathlib.Path = ROOT) -> list:
    """What is wrong with one live workflow by its file's name: a shim not held word for word by its hash in SHIMS, a
    workflow that wakes on another's end that is not the poller, or the pass job anywhere but the poller and the pass."""
    entries, bad = read(text)
    if bad:
        return []
    events = {e["key"] for e in entries if e["path"] == ["on"]}
    events |= {e["value"] for e in entries if not e["path"] and e["key"] == "on" and e["value"]}
    problems = []
    # A file that may hold the lane, granted a write, is a shim on a dispatch alone, so that the hash below holds it: on
    # any other event it would run a branch's code with that write before anyone reviewed it.
    if name in LANE_FILES and events != {"workflow_dispatch"}:
        problems.append("%s is a shim on workflow_dispatch alone, held by its hash" % name)
    if events & SHIM_EVENTS and name not in SHAPED:
        held = SHIMS.get(name)
        if held is None or hashlib.sha256(PIN.sub("@PIN", text).encode()).hexdigest() != held:
            problems.append("a shim is held word for word, and this one is not in SHIMS or has changed; if the change "
                            "is meant, record its new hash in SHIMS")
    if "workflow_run" in events and name != WAKES:
        problems.append("only %s wakes on another workflow's end" % WAKES)
    if name in LANE_SHIMS:
        problems += lane_shim_problems(name, text, root)
    if name == WAKES:
        problems += poller_problems(text)
    for called, (caller, what) in CALLERS.items():
        if name != caller and any(e["key"] == "uses" and e["value"].split("@")[0].endswith("/" + called) for e in entries):
            problems.append("only %s calls %s, from the pass's own token and never under a Pause" % (caller, what))
    if name == RUN_JOBS:
        problems += run_jobs_problems(text, root)
    if name == APPROVE_JOB:
        problems += approve_job_problems(text)
    if name == QUEUE_JOB:
        problems += queue_job_problems(text)
    if name == PASS_WORKFLOW:
        problems += pass_problems(text)
    if name == UNTESTED_WORKFLOW:
        problems += untested_problems(text)
    if name == FULL_RUN:
        problems += full_run_problems(text)
    if name != FULL_RUN_SHIM and any(e["key"] == "uses" and e["value"].split("@")[0].endswith("/" + FULL_RUN) for e in entries):
        problems.append("only %s calls the full mutant run, %s, once a day" % (FULL_RUN_SHIM, FULL_RUN))
    if name == OUTCOMES:
        problems += outcomes_problems(text)
    if name != OUTCOMES_SHIM and any(e["key"] == "uses" and e["value"].split("@")[0].endswith("/" + OUTCOMES) for e in entries):
        problems.append("only %s calls the outcome read, %s, once a day or by a person's dispatch" % (OUTCOMES_SHIM, OUTCOMES))
    for owner, named in KEYED.items():
        if name != owner and named.search(_uncommented(text)):
            problems.append("it names a key or the environment that holds it, which only %s names" % owner)
    if any(e["path"] == [] and e["key"] == "run-name" for e in entries) and name not in LANE_SHIMS:
        problems.append("only a shim that dispatches a Run, %s, names its run, by the run-name the pass gave it"
                        % ", ".join(LANE_SHIMS))
    if name in PASS_FILES and EVENT_READ.search(_uncommented(text)):
        problems.append("it reads the run that woke the poller, which says nothing a fork could not write")
    if any(e["path"] == ["jobs"] and e["key"] == PASS_JOB for e in entries) and name not in PASS_FILES:
        problems.append("the job %s is reserved for %s, a job granted a write" % (PASS_JOB, " and ".join(PASS_FILES)))
    for job, homes in ((WAKE_JOB, WAKE_FILES), (LANE_JOB, LANE_FILES)):
        if any(e["path"] == ["jobs"] and e["key"] == job for e in entries) and name not in homes:
            problems.append("the job %s is reserved for %s, a job granted a write" % (job, " and ".join(homes)))
    problems += wake_problems(entries)
    return problems


def full_run_problems(text: str) -> list:
    """Why mutants-all.yml would not run every mutant once a day: it runs on anything but workflow_call, it holds a job
    beside the one that runs the mutants, or that job is not held as the required check's mutants job is (_shards)."""
    entries, _ = read(text)
    events = {e["key"] for e in entries if e["path"] == ["on"]} | {e["value"] for e in entries if e["path"] == [] and e["key"] == "on" and e["value"]}
    jobs = [e["key"] for e in entries if e["path"] == ["jobs"]]
    whys = []
    if events != {"workflow_call"}:
        whys.append("the full mutant run runs on %s, not on workflow_call alone, so that no push, pull request or "
                    "schedule of its own starts it" % (", ".join(sorted(events)) or "nothing"))
    if any(e["path"][:2] == ["on", "workflow_call"] for e in entries):
        whys.append("the full mutant run takes an input, or names a secret or output, which its shim does not give")
    if len(jobs) != 1:
        whys.append("the full mutant run holds the jobs %s, not one job that runs the mutants alone" % ", ".join(jobs))
    # As the required check's workflow: no top-level env: or defaults: reaches the job, and no concurrency cancels it.
    for key in sorted({"env", "defaults", "concurrency"} & {e["key"] for e in entries if e["path"] == []}):
        whys.append("the full mutant run has a top-level %s:, which could reach or cancel its job" % key)
    return whys + ["the full mutant run " + why for why in _shards(entries, jobs)]


def wake_problems(entries: list) -> list:
    """A wake that holds a secret, an environment or a checkout: its write would stand beside a key, or the item's code."""
    held = [e for e in entries if e["path"][:2] == ["jobs", WAKE_JOB]]
    if any(SECRETS_NAMED.search(e["value"]) or e["key"] == "environment" or _checkout(e) for e in held):
        return ["the job %s holds a secret, an environment or a checkout, and holds a write" % WAKE_JOB]
    return []


def lens_job_problems(text: str, check: str) -> list:
    """Why a workflow holding `text` would never report the check run `check` on every head and in the merge queue.

    GitHub names a job's check run by the job's own `name:`, or by its id where it has none; a workflow's or a step's
    `name:` names none. A job with a `strategy.matrix` reports under its name and its values, one with a job-level
    `if:` can be skipped, and one that calls a reusable workflow with `uses:` reports under the caller's and the
    callee's names. A workflow that does not run on both pull_request and merge_group reports on no head, or not in
    the queue. Each would leave the Lens waiting for ever. The one `if:` allowed is `always()`, beside `needs:`, which
    cannot skip the job; a job that needs others is held by _judging.
    """
    entries, _ = read(text)
    top = {e["key"]: e for e in entries if e["path"] == []}
    events = {e["key"] for e in entries if e["path"] == ["on"]}
    if top.get("on", {}).get("value"):
        events.add(top["on"]["value"])
    problems = []
    if not {"pull_request", "merge_group"} <= events:
        problems.append("runs on %s, not on both pull_request and merge_group, so its check would not report on every "
                        "head and in the queue" % (", ".join(sorted(events)) or "nothing"))
    jobs = [e["key"] for e in entries if e["path"] == ["jobs"]]
    named = []
    for job in jobs:
        inside = {e["key"]: e for e in entries if e["path"] == ["jobs", job]}
        if inside.get("name", {}).get("value", job) == check:
            named.append((job, inside))
    if not named:
        return problems + ["runs no job named %r: only a job's own name, or its id where it has none, names its check"
                           % check]
    for job, inside in named:
        matrix = [e for e in entries if e["path"] == ["jobs", job, "strategy"] and e["key"] == "matrix"]
        for there, said in ((matrix, "has a strategy.matrix"),
                            ("if" in inside and (inside["if"]["value"] != ALWAYS or "needs" not in inside),
                             "has a job-level if: other than always() beside needs:"),
                            ("uses" in inside, "calls a reusable workflow with uses:")):
            if there:
                problems.append("has the job %s, and it %s, so its check would never report under that name alone"
                                % (job, said))
        if "needs" in inside or len(jobs) > 1:
            problems += ["has the job %s beside other jobs, and %s" % (job, why)
                         for why in _judging(text, entries, job, jobs)]
    if any("needs" in inside for _, inside in named):     # the required check's workflow, whose job judges the rest
        problems += _commits(text, entries, jobs) + _shards(entries, jobs) + _legs(entries, jobs)
        superseded = {e["key"]: e["value"] for e in entries if e["path"] == ["concurrency"]}
        if "concurrency" in top and superseded != {"group": PR_LANE, "cancel-in-progress": PR_CANCEL}:
            problems.append("has a top-level concurrency: other than group: %s and cancel-in-progress: %s, so a merge "
                            "group's run could be cancelled or cancel another's" % (PR_LANE, PR_CANCEL))
        for key in ("env", "defaults"):
            if key in top:
                problems.append("has a top-level %s:, which every job inherits, where each is told what it is and "
                                "nothing else" % key)
    return problems


def lens_workflows(root: pathlib.Path) -> list:
    """Each required Lens names the workflow file it is read from exactly where GitHub Actions runs it, and that file
    reports its check on every head and in the merge queue (lens_job_problems).

    The Kernel reads a Lens whose App is GitHub Actions only from the file `config/defaults.json` names for it, and
    reads a Lens no workflow runs only from a check that names none. A Lens of GitHub Actions with no file could be
    passed by any job in the repo; another App's with one would never be read. A file gone, moved, or whose job would
    never report under the Lens's check name, would leave the Lens unreadable or waiting on every pull request.
    """
    config = root / "config" / "defaults.json"
    if not config.is_file():
        return []
    try:
        lenses = json.loads(config.read_text())["required_lenses"]["deterministic"]
    except (OSError, ValueError, KeyError, TypeError) as err:
        return ["config/defaults.json: required_lenses.deterministic cannot be read, so no Lens's workflow file can be "
                "checked: %r" % err]
    if not isinstance(lenses, list) or not all(isinstance(lens, dict) for lens in lenses):
        return ["config/defaults.json: required_lenses.deterministic is not a list of Lenses, so no Lens's workflow "
                "file can be checked"]
    problems = []
    for lens in lenses:
        rel, where = lens.get("workflow"), "config/defaults.json: the Lens %s" % lens.get("lens")
        actions = lens.get("app_id") == ACTIONS_APP and type(lens.get("app_id")) is int
        if actions and not isinstance(rel, str):
            problems.append("%s is run by GitHub Actions and names no workflow file; name the file whose job runs it"
                            % where)
        if not actions and rel is not None:
            problems.append("%s names the workflow file %s, and only GitHub Actions runs one; make it null" % (where, rel))
        if not isinstance(rel, str):
            continue
        path = root / rel
        if not path.is_file():
            problems.append("%s is read from %s, which does not exist" % (where, rel))
            continue
        if not isinstance(lens.get("check"), str):
            problems.append("%s names no check, so its workflow file cannot be read for it" % where)
            continue
        problems += ["%s is read from %s, which %s" % (where, rel, why)
                     for why in lens_job_problems(raw(path), lens["check"])]
    return problems


# The one token GitHub mints for each run: never stored, so it has no row in config/credential-ages.json.
MINTED = {"GITHUB_TOKEN"}
MODEL_KIND = "model"


def credential_problems(root: pathlib.Path, live: list) -> list:
    """Every secret a workflow names has a row in `config/credential-ages.json`, and each row's secret is named by exactly
    the workflow files its row lists: one, but the model's credential, which two name (decision 0053), and none for a
    key whose workflow is not built yet (L-37, issue 305), and the model's only by the workflows that may name it. An
    App's key is kept where `config/apps.json` says alone (decision 0009), and is `write` if its App writes anything,
    `read` if not. GitHub reads a secret's name in any case; a comment names none. What cannot be read checks nothing,
    and says so."""
    try:
        rows = json.loads((root / "config" / "credential-ages.json").read_text())["credentials"]
        apps = json.loads((root / "config" / "apps.json").read_text())["apps"]
        keys = {app["key"]["secret"].upper(): app for app in apps.values()}
        if not all(isinstance(app.get("permissions", {}), dict) for app in keys.values()):
            raise TypeError("an App's permissions are not a mapping")
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as err:
        return ["config/credential-ages.json or config/apps.json cannot be read, so no workflow's secrets can be checked "
                "against them: %r" % err]
    if not isinstance(rows, list) or not all(isinstance(r, dict) and isinstance(r.get("name"), str)
                                             and isinstance(r.get("workflows"), list)
                                             and all(isinstance(w, str) for w in r["workflows"]) for r in rows):
        return ["config/credential-ages.json: its credentials are not rows each naming a secret and its workflows"]
    named = {}
    for path in live:
        for line in _uncommented(raw(path)).split("\n"):
            for found in SECRET.finditer(line.partition(" #")[0]):     # a trailing comment names nothing either
                name = (found.group(2) or found.group(3) or "").upper()
                if name and name not in MINTED:
                    named.setdefault(name, set()).add(path.name)
    problems, held = [], {}
    for row in rows:
        held.setdefault(row["name"].upper(), []).append(row)
    for name in sorted(set(named) - set(held)):
        problems.append("%s names the secret %s, which config/credential-ages.json has no row for"
                        % (", ".join(sorted(named[name])), name))
    for name, found in sorted(held.items()):
        where = "config/credential-ages.json: %s" % name
        if len(found) > 1:
            problems.append("%s has %d rows; give it one" % (where, len(found)))
        row = found[0]
        if set(row["workflows"]) != named.get(name, set()):
            problems.append("%s lists the workflows %s, and is named by %s" % (where, sorted(row["workflows"]) or "none",
                                                                             sorted(named.get(name, ())) or "none"))
        if len(row["workflows"]) > 1 and row.get("kind") != MODEL_KIND:
            problems.append("%s is named by %d workflows; a secret is named by one, but the model's credential "
                            "(decision 0053)" % (where, len(row["workflows"])))
        if row.get("kind") == MODEL_KIND and not set(row["workflows"]) <= MODEL_WORKFLOWS:
            problems.append("%s is a model credential, which only %s may name" % (where, " and ".join(sorted(MODEL_WORKFLOWS))))
        app = keys.get(name)
        if app is not None:
            writes = any(isinstance(g, dict) and g.get("level") == "write" for g in app.get("permissions", {}).values())
            if row.get("stored") != "environment" or row.get("environment") is not None:
                problems.append("%s is an App's key: it is stored in an environment that config/apps.json alone names, "
                                "so its environment here is null" % where)
            if row.get("kind") != ("write" if writes else "read"):
                problems.append("%s is the key of %s, which %s, so its kind is %s"
                                % (where, app.get("name"), "writes" if writes else "writes nothing",
                                   "write" if writes else "read"))
        elif (row.get("stored") == "environment") != isinstance(row.get("environment"), str):
            problems.append("%s names its environment if and only if it is stored in one" % where)
    for name in sorted(set(keys) - set(held)):
        problems.append("config/apps.json keeps the key %s, which config/credential-ages.json has no row for" % name)
    return problems


def _pushed_to_main(text: str, entries: list) -> bool:
    """Whether a workflow that runs on push runs on a push to main alone: its `push:` holds `branches:` and nothing
    else, a block list of the one item `main`, at the key's own indent or deeper, comments and blank lines between.
    Any other form, a value, a pattern, `branches-ignore`, tags, paths or more branches, is not read as that, nor is a
    name that any space but a plain one trims to main (issue 907)."""
    under = [e for e in entries if e["path"][:2] == ["on", "push"]]
    if [(e["key"], e["value"], e["path"]) for e in under] != [("branches", "", ["on", "push"])]:
        return False
    items = []
    for raw in text.split("\n")[under[0]["line"]:]:
        line = raw.strip(" ")
        if not line or line.startswith("#"):
            continue
        lead = len(raw) - len(raw.lstrip(" "))
        if lead < under[0]["indent"] or (lead == under[0]["indent"] and not line.startswith("- ")):
            break
        items.append(line[2:].split(" #")[0].strip(" ") if line.startswith("- ") else None)
    return items == ["main"]


def head_problems(root: pathlib.Path, live: list) -> list:
    """Why a workflow in `live` could run a secret beside settings a Role's push wrote (decision 0225, issue 845).

    A workflow is exposed when it runs on pull_request or merge_group, or its events cannot be read as events that
    leave both out, and its text names `secrets` outside a whole-line comment, a job of it calls another workflow,
    which may hold an environment's secrets with none named, or a line of it cannot be read, which may hide either. One listed in HEAD_SETTINGS reads those files of the
    head, each a path of `config/hooks.json`'s protected list, word for word; it has no `run:`, which would run the
    head's own code beside the secret, and its text is the one its row's hash holds. One not listed gives every
    checkout a `ref:` in BASES, and runs on no event but those BASED names, on any other of which that ref is empty and
    the checkout takes the pushed or dispatched commit. Neither has a line read() could not read, nor calls another workflow, whose steps are
    not read here. A workflow on `push` beside a secret runs on a push to main alone, and one whose events cannot be
    read is held as if it ran on any push (issue 907).
    A row for a workflow that is not exposed, or not there, is stale. What cannot be read checks nothing, and says so."""
    try:
        protected = [entry["path"] for entry in json.loads((root / "config" / "hooks.json").read_text())["protected"]]
    except (OSError, ValueError, KeyError, TypeError) as err:
        return ["config/hooks.json's protected list cannot be read, so no workflow that reads a head beside a secret can "
                "be checked against it: %r" % err]
    problems, exposed = [], set()
    for path in live:
        text = raw(path)
        entries, bad = read(text)
        events = {e["key"] for e in entries if e["path"] == ["on"]} | {
            e["value"] for e in entries if e["key"] == "on" and not e["path"] and e["value"]}
        spared = not bad and bool(events) and events <= EVENTS and not events & JUDGED
        called = [e for e in entries if e["key"] == "uses" and len(e["path"]) == 2 and e["path"][0] == "jobs"]
        secret = bool(bad or called or ANY_SECRET.search(_uncommented(text)))
        if secret and (not events or "push" in events and not _pushed_to_main(text, entries)):
            problems.append("%s runs on a push beside a secret, and is not read as filtered to main alone: a Role's "
                            "push to a branch of this repo would run it on the Role's commit beside the secret; give "
                            "`push:` `branches:` with `- main` alone, or run on no push (issue 907)" % path.relative_to(root))
        if spared or not secret:
            continue
        exposed.add(path.name)
        where = path.relative_to(root)
        listed, kept = HEAD_SETTINGS.get(path.name, ((), None))
        # A row with no hash, or another, holds no text: the change is caught.
        if path.name in HEAD_SETTINGS and hashlib.sha256(text.encode()).hexdigest() != kept:
            problems.append("%s reads a head beside a secret, so it is held word for word, and it has changed: read "
                            "again what of the head its actions take their settings from, list each in HEAD_SETTINGS, "
                            "then record its new hash there" % where)
        for name in listed:
            if name not in protected:
                problems.append("%s runs on a pull request or a merge group beside a secret, and takes its settings from the head's %s, "
                                "which config/hooks.json's protected list does not hold: a Role's push could change it; "
                                "add the path there, word for word" % (where, name))
        if path.name in HEAD_SETTINGS:
            if bad or called or any(e["key"] == "run" for e in entries):
                problems.append("%s runs on a pull request or a merge group beside a secret and the head it checks out, and is not "
                                "read as running no command and calling no workflow: a `run:` there is the head's own "
                                "code, which a Role's push may have written; run it in a workflow that checks out the "
                                "base" % where)
            continue
        refs = [_with(entries, e).get("ref") for e in entries if e["key"] == "uses" and CHECKOUT_USE.match(e["value"])]
        if bad or called or any(ref not in BASES for ref in refs) or events - BASED:
            problems.append("%s runs on a pull request or a merge group beside a secret, and is not read as checking out the base alone, "
                            "`ref: %s`, in every checkout, with no workflow called, on no event but a pull request, a merge group or a "
                            "schedule: it may read a head a Role pushed "
                            "beside the secret; check out the base, or list it in HEAD_SETTINGS with the files of the "
                            "head it takes its settings from" % (where, BASE))
    for name in sorted(set(HEAD_SETTINGS) - exposed):
        problems.append(".github/workflows/%s has a row in HEAD_SETTINGS, and is no workflow that runs on a pull request "
                        "or a merge group beside a secret: take the row out" % name)
    return problems


def run(root: pathlib.Path = ROOT) -> list:
    problems = lens_workflows(root)
    live = sorted((root / ".github" / "workflows").glob("*.y*ml"))
    example = root / "examples" / "workflows" / "verify.yml"
    for path in live + sorted((root / "examples" / "workflows").glob("*.y*ml")):
        text = raw(path)
        spared, held = EXEMPT.get(path.name, ((), None)) if path in live else ((), None)
        spared = tuple(spared) + (SHAPED.get(path.name, ()) if path in live else ())
        if path in live and path.name == SCAN:
            problems += ["%s: %s" % (path.relative_to(root), p) for p in scan_problems(text)]
        if held and hashlib.sha256(PIN.sub("@PIN", text).encode()).hexdigest() != held:
            problems.append("%s is exempt from a rule, so it is held word for word, and it has changed; "
                            "if the change is meant, record its new hash in EXEMPT" % path.relative_to(root))
        for rule, message in lint(text, required=path.name == REQUIRED_WORKFLOW):
            if rule not in spared:
                problems.append("%s: [%s] %s. The rule: %s" % (path.relative_to(root), rule, message, RULES[rule]))
    for path in live:
        problems += ["%s: %s" % (path.relative_to(root), p) for p in shim_problems(path.name, raw(path), root)]
    # The eval job's name is reserved (docs/standards/workflows.md): the job `eval` lives in eval.yml and nowhere else,
    # since it alone will hold the held-out home's read token (design §4.9).
    for path in live:
        entries, _ = read(raw(path))
        named = [(e["key"], {i["key"]: i for i in entries if i["path"] == ["jobs", e["key"]]})
                 for e in entries if e["path"] == ["jobs"]]
        # GitHub names a check run by the job's own name, or by its id where it has none: both are read.
        jobs = [inside.get("name", {}).get("value", job) for job, inside in named]
        if EVAL_JOB in jobs and path.name != EVAL_WORKFLOW:
            problems.append("%s: the job %s is reserved for %s, the one job that reads the held-out home"
                            % (path.relative_to(root), EVAL_JOB, EVAL_WORKFLOW))
        if path.name == EVAL_WORKFLOW and jobs != [EVAL_JOB]:
            problems.append("%s: holds the job %s and no other, or it is not the eval job's workflow"
                            % (path.relative_to(root), EVAL_JOB))
        if path.name == EVAL_WORKFLOW:
            problems += ["%s: %s" % (path.relative_to(root), p) for p in eval_problems(raw(path), root)]
        else:
            for number, line in enumerate(raw(path).split("\n"), 1):
                if MODEL_SECRET.search(line) and path.name not in MODEL_WORKFLOWS:
                    problems.append("%s: line %d names the model's credential, which only eval.yml's run step and the "
                                    "run job name" % (path.relative_to(root), number))
                if EVAL_ONLY.search(line):
                    problems.append("%s: line %d names the eval job's environment, the held-out home or its steps, "
                                    "which are eval.yml's alone" % (path.relative_to(root), number))
        if path.name == RELEASE_WORKFLOW:
            problems += ["%s: %s" % (path.relative_to(root), p) for p in release_problems(raw(path), root)]
        else:
            for number, line in enumerate(raw(path).split("\n"), 1):
                if RELEASE_ONLY.search(line):
                    problems.append("%s: line %d names the release job's environment, its key, its token or its step, "
                                    "which are release.yml's alone" % (path.relative_to(root), number))
    if live:
        problems += credential_problems(root, live)
        problems += head_problems(root, live)
    for folder in sorted((root / ".github").glob("actions*")):
        problems.append("%s: a local action is not read by this check; write a reusable workflow"
                        % folder.relative_to(root))
    if not example.exists():
        return problems + ["examples/workflows/verify.yml, the required check's workflow, is missing"]
    wanted = PIN.sub("@PIN", example.read_text())
    real = root / ".github" / "workflows" / "verify.yml"
    if live and not real.exists():
        problems.append(".github/workflows/ holds workflows and not verify.yml, the required check")
    if real.exists() and PIN.sub("@PIN", real.read_text()) != wanted:
        problems.append("%s is not %s, word for word but for the pins; change both together"
                        % (real.relative_to(root), example.relative_to(root)))
    page = root / "docs" / "standards" / "workflows.md"
    shown = re.search(r"```yaml\n(.*?)```", page.read_text(), re.S) if page.exists() else None
    if shown and PIN.sub("@PIN", shown.group(1)) != wanted:
        problems.append("docs/standards/workflows.md: its example is not %s, word for word but for the pins"
                        % example.relative_to(root))
    tripped = set()
    for path in sorted((root / "examples" / "workflows" / "invalid").glob("*.y*ml")):
        want = path.name.split(".")[0]
        got = sorted({rule for rule, _ in lint(raw(path))})
        tripped.add(want)
        if got != [want]:
            problems.append("invalid/%s: must break the rule '%s' and no other, and breaks %s"
                            % (path.name, want, got or "none"))
    for rule in sorted(set(RULES) - tripped):
        problems.append("the rule '%s' has no counter-example under examples/workflows/invalid/" % rule)
    return problems
