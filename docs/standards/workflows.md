# Workflows

Each rule shows its example first, then says what holds it. Every rule has workflows that break
it, and only it, under `examples/workflows/invalid/`. A workflow is written in a narrow form the
check can read: block style, bare keys, one key to a line, none twice, a list item only under a key with no value,
a quoted value closed on its line, no odd space or line break or bare-text step, and `on:` keyed by event, no list.
Any other spelling is refused. An org standard is cited from combsmith/.github at commit 9e2daad, by file and heading.

## The whole of a good workflow

```yaml
# The required check, `factory / verify`: it passes only when `make verify` and every shard of the mutation check pass on the commit, with the history tools/check_decisions.py compares it with. On a pull request the shards decline and pass (record 0182). On a merge group each runs those of its mutants the change reaches, as tools/reached.py selects them, and all of them when the selection fails; a shard that holds none passes (record 1618).
# `checks` runs `make verify` in ten legs, its simulators on 300 seeds: each leg runs every check and its share of the tests, dealt by the timed weight of each, told its place and the count by the matrix itself, never by a number written in, so that across the legs each test runs once. As one job, on 2026-10-21 the runs that finished took 11 to 14.5 minutes, and six runs in three pull requests were cut at its 15-minute timeout with the tests still running, so its timeout was raised to 25 minutes; by 2026-10-29 a run took up to 23, so the job was given 28 and its step 26, two kept for the checkout; and on 2026-11-09 the ten runs before took 19 to 23.4 and a merge group was cut at 26.2, so its tests were dealt into legs; on 2026-11-28 it was given 30, for a step of 2 before the checks (issue 1377); and on 2026-12-02 the slowest of three legs took 12.5 to 21.4 minutes at its tests in the merge groups of the day, against the step's 22, so the tests were dealt into six, for about 11 at the slowest by a timing of every test (issue 1314); and in the fifteen green runs of 2026-12-24 and 25 the slowest of the six took 14 to 19.9 minutes at its tests and a merge group was cut at 22, though each leg held as many tests: the slow legs ran on slow runners, whose `make checks` took up to 90 seconds against about 50, and a leg on a fast runner took 7.3 to 7.9, so the tests were dealt into ten, for about 4.5 on a fast runner and 12 on the slowest seen (issue 2514); and on 2026-12-28 one test added put the two seeded fault tests in one leg, whose tests took 1217 seconds against 659 the head before, so the tests are dealt by weight, as the mutant shards are (issue 2649); and on 2026-12-30, dealt so, a merge group's leg was cut at 22 (run 52659429598), so each slow test is weighed by its time on CI, and in the 72 runs after, to 2026-12-31, 28 of them merge groups, the slowest leg took 10.4 to 16.9 minutes at its tests against the step's 22, and none came within 3, so neither a leg nor a minute was added (issue 2652). Add a leg before one nears the step's limit.
# About 18,500 mutants, in one hundred and sixty-eight shards of about 110, each kill confirmed by two runs of one test. With six shards of 168, of about 1,000 mutants then, the legs ran 14 to 25 minutes against a 25-minute timeout, and legs were cut at 25:00 in three pull requests, once 22 ms after the last kill had printed. With eight shards of 651 the legs mostly ran 6 to 14 minutes, and on 2026-11-06 one was cut at its step's 27 minutes on a runner that ran it 2.8 times slower than a re-run of the same tree ("CI: twelve mutant shards, so a slow runner does not cut a leg at its limit", issue 583); the first run of twelve took 4.4 to 12.3 minutes a leg, 7.3 the median. By 2026-11-10, with about 6,390 mutants, the ten merge groups before took 15.8 to 17.3 minutes at the slowest leg's job, and nine kept under 40% of the step's 27 to spare, so the shards became sixteen. By 2026-11-27, with about 11,630 mutants, the twelve merge groups before took 20.7 to 27.4 minutes at the slowest leg's job and 15.2 at the median leg, and one was cut at its step's 27 minutes with every mutant it had printed killed (pull request 1291), so the shards became forty, for a median leg of about 6 minutes. On 2026-12-02, with about 12,640 mutants, the merge groups of the day took 7.8 to 8.8 minutes at the median leg's step and up to 16.4 at the slowest, so a leg of the median time would take more than 22 minutes on a runner three times slower, and the shards became fifty-six, for a median leg of about 6 to 7 minutes and room for about 15,000 mutants, if a leg's time follows its share. On 2026-12-27, with about 18,500 mutants, the daily run of every mutant took 13 minutes at the median leg's step and 23 at the slowest, and a merge group of every mutant took 18 at the median and was cut at its step's 27 in six legs (run 52169072113), so the shards became one hundred and twelve; the next merge group of every mutant took 9.3 at the median leg's step and 22.5 at the slowest (run 52185004826), so a leg of the median time would still take more than 22 minutes on a runner three times slower, and the shards became one hundred and sixty-eight, for a median leg of about 6 to 7 minutes and room for about 20,000 mutants, if a leg's time follows its share. Every mutant names the tests that kill it, which run alone ("Mutation run: every mutant names its tests, the slow suites run last, and a builder may break a few", issue 217); a mutant they miss is an ERROR, named_test_does_not_kill, since the whole suite run after them took 10 to 21 minutes of a leg (2026-11-09). Add a shard before a leg nears its timeout, or before a leg of the median time would take more than 22 minutes on a runner three times slower. A runner as slow may still cut the longest leg: run it again.
# A pull request's run is cancelled when a newer push to it starts another: on 2026-11-09, 13 of a day's 47 ran on after a newer push, about 870 runner-minutes on the Free plan's 20 runners. A merge group's run is never cancelled: its group is its own run's id, and it cancels nothing; nor does a re-run, whose attempt is past its first, which would otherwise cancel the run of a newer head. The cancelled run's failed verify is passed over beside a later run on the same head (decision 0203), and decision 0206 amends 0014's row. tools/check_workflows.py holds both lines word for word.
# `verify` checks out the base, never the head, and runs the base's tools/needs_passed.py, so a change cannot make its own verdict pass: decision 0023.
# `commits` checks out the base too and runs the base's tools/commits_are_the_maintainers.py, which reads every commit the pull request carries and refuses unless each names the one identity its opener holds it to: the Maintainer ("Identity: every commit a pull request carries is the Maintainer's, checked outside the shell", issue 204), or, on a pull request a listed App opened, its bot as author and GitHub as committer: decision 2586. It reads the event's payload too, and refuses unless an account on the configuration's list opened the pull request from this repo: decision 0102. On a merge group, whose payload names no opener, it reads the pull request the queue's ref names, with this job's read-only token.
name: factory
on:
  pull_request:
  merge_group:
permissions: {}
concurrency:
  group: ${{ format('factory-pr-{0}', github.event_name == 'pull_request' && github.run_attempt == 1 && github.event.pull_request.number || github.run_id) }}
  cancel-in-progress: ${{ github.event_name == 'pull_request' && github.run_attempt == 1 }}
jobs:
  checks:
    runs-on: ubuntu-24.04
    timeout-minutes: 30
    permissions:
      contents: read
    strategy:
      fail-fast: false
      matrix:
        shard:
          - 0
          - 1
          - 2
          - 3
          - 4
          - 5
          - 6
          - 7
          - 8
          - 9
    env:
      CHECKS_SHARD: ${{ strategy.job-index }}
      CHECKS_SHARDS: ${{ strategy.job-total }}
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          persist-credentials: false
          fetch-depth: 0
      # `make verify` in three steps (issues 1050 and 1377): the checks that run no Role code answer first, then every
      # check, then the tests. A failed first step ends the leg before any Role code runs; a failed second, before any
      # test code runs.
      - run: make checks-first
        timeout-minutes: 2
      - run: make checks
        timeout-minutes: 4
      - run: make tests
        timeout-minutes: 22
  mutants:
    runs-on: ubuntu-24.04
    timeout-minutes: 30
    permissions:
      contents: read
    strategy:
      fail-fast: false
      matrix:
        shard:
          - 0
          - 1
          - 2
          - 3
          - 4
          - 5
          - 6
          - 7
          - 8
          - 9
          - 10
          - 11
          - 12
          - 13
          - 14
          - 15
          - 16
          - 17
          - 18
          - 19
          - 20
          - 21
          - 22
          - 23
          - 24
          - 25
          - 26
          - 27
          - 28
          - 29
          - 30
          - 31
          - 32
          - 33
          - 34
          - 35
          - 36
          - 37
          - 38
          - 39
          - 40
          - 41
          - 42
          - 43
          - 44
          - 45
          - 46
          - 47
          - 48
          - 49
          - 50
          - 51
          - 52
          - 53
          - 54
          - 55
          - 56
          - 57
          - 58
          - 59
          - 60
          - 61
          - 62
          - 63
          - 64
          - 65
          - 66
          - 67
          - 68
          - 69
          - 70
          - 71
          - 72
          - 73
          - 74
          - 75
          - 76
          - 77
          - 78
          - 79
          - 80
          - 81
          - 82
          - 83
          - 84
          - 85
          - 86
          - 87
          - 88
          - 89
          - 90
          - 91
          - 92
          - 93
          - 94
          - 95
          - 96
          - 97
          - 98
          - 99
          - 100
          - 101
          - 102
          - 103
          - 104
          - 105
          - 106
          - 107
          - 108
          - 109
          - 110
          - 111
          - 112
          - 113
          - 114
          - 115
          - 116
          - 117
          - 118
          - 119
          - 120
          - 121
          - 122
          - 123
          - 124
          - 125
          - 126
          - 127
          - 128
          - 129
          - 130
          - 131
          - 132
          - 133
          - 134
          - 135
          - 136
          - 137
          - 138
          - 139
          - 140
          - 141
          - 142
          - 143
          - 144
          - 145
          - 146
          - 147
          - 148
          - 149
          - 150
          - 151
          - 152
          - 153
          - 154
          - 155
          - 156
          - 157
          - 158
          - 159
          - 160
          - 161
          - 162
          - 163
          - 164
          - 165
          - 166
          - 167
    env:
      MUTANTS_SHARD: ${{ strategy.job-index }}
      MUTANTS_SHARDS: ${{ strategy.job-total }}
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          persist-credentials: false
          fetch-depth: 0
      - run: python3 -I -S tools/mutants.py
        timeout-minutes: 27
  commits:
    runs-on: ubuntu-24.04
    timeout-minutes: 10
    permissions:
      contents: read
      pull-requests: read
    env:
      BASE_SHA: ${{ github.event.pull_request.base.sha || github.event.merge_group.base_sha }}
      HEAD_SHA: ${{ github.event.pull_request.head.sha || github.event.merge_group.head_sha }}
      EVENT: ${{ github.event_name }}
      WORKFLOW_TOKEN: ${{ github.token }}
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          persist-credentials: false
          fetch-depth: 0
          ref: ${{ github.event.pull_request.base.sha || github.event.merge_group.base_sha }}
      - run: python3 -m tools.commits_are_the_maintainers
        timeout-minutes: 7
  verify:
    name: verify
    needs:
      - checks
      - commits
      - mutants
    if: always()
    runs-on: ubuntu-24.04
    timeout-minutes: 10
    permissions:
      contents: read
    env:
      NEEDS: ${{ toJSON(needs) }}
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          persist-credentials: false
          ref: ${{ github.event.pull_request.base.sha || github.event.merge_group.base_sha }}
      - run: python3 -m tools.needs_passed
        timeout-minutes: 5
```

This is `examples/workflows/verify.yml`, word for word. The check name people see is the workflow's
name and the job's name: `factory / verify`. Renaming either silently stops it being required.
`verify` needs every other job and has `if: always()`, the one job-level `if:` a Lens's job may have:
GitHub passes a required check that is skipped, so `tools/needs_passed.py` fails it unless each passed.
Its one checkout is of the base, never the head: the verdict is the base's `tools/needs_passed.py`, so a change
cannot make its own pass (decision 0023). It runs on no event without a base. The checks and tests in `checks` and `mutants` are the head's,
run in legs their matrix alone tells their place and count, so each test and mutant runs once and every check in each leg. `commits` is the base's too: it fetches the head and reads who authored and committed each
commit the pull request carries, which must be the Maintainer, read from `config/hooks.json` (decision 0041).

The eval job is a reserved name, `factory / eval`, in eval.yml: the one job that holds the held-out home's credential
(design §4.9). No other workflow takes the name, by id or by `name:`, or names `factory-eval`, the home or its steps.
Its shape, each credential named by one step alone and its upload the one `UPLOAD`, is `EVAL_GIVEN` in
`tools/check_workflows.py`, by issue 309, "Workflows: eval.yml runs the review Intent's held-out cases and writes eval-report/1".

Org standard: ci-standards.md, "Permissions Policy", "Action Pinning Policy" and "CI Job Naming Convention". Its name, triggers and stages depart from "1. CI Pipeline (ci.yml)": `docs/decisions/0014-where-this-repo-departs-from-the-orgs-standards.md`.
Held by: `tests/test_tools.py::test_a_rule_is_not_dodged_by_writing_the_workflow_another_way`, `tests/test_tools.py::test_an_example_in_the_standard_that_has_drifted_is_caught`, `tests/test_tools.py::test_a_lens_job_that_would_never_report_under_its_name_is_caught`, `tests/test_tools.py::test_the_required_check_fails_unless_every_job_it_needs_passed`, `tests/test_tools.py::test_a_lens_job_that_judges_its_needs_runs_from_the_base`, `tests/test_tools.py::test_the_judging_step_and_its_checkout_are_held_to_their_exact_shape`, `tests/test_tools.py::test_the_mutant_shards_are_told_their_index_and_count_by_the_matrix`, `tests/test_tools.py::test_the_legs_of_make_verify_are_told_their_place_and_count_by_the_matrix`, `tests/test_tools.py::test_the_legs_of_make_verify_run_every_test_once`, `tests/test_tools.py::test_only_a_superseded_pull_request_run_is_cancelled`, `tests/test_evals.py::test_the_eval_jobs_name_is_reserved`, `tests/test_evals.py::test_the_eval_workflow_names_each_credential_in_one_step_alone`

## Pinned to what was looked up

```yaml
- uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1    # yes
- uses: actions/checkout@v7                                                   # no
runs-on: ubuntu-24.04      # yes
runs-on: ubuntu-latest     # no
```

A tag can be moved; a commit hash cannot. Look the hash up from the release, and never guess one:
a made-up hash passes until the job first runs. Every `actions/checkout` is the one `CHECKOUT` in
`tools/check_workflows.py` lists, hash and version: a text compared word for word takes any pin as
equal, so nothing else says which checkout reads `ref:` and `path:`. A bump of it edits that entry too:
Dependabot's bump of `actions/checkout` fails the check until a person edits `CHECKOUT` in the same pull request.

Org standard: ci-standards.md, "Action Pinning Policy", "Looking Up the Correct SHA" and "Exception: Internal Reusable Workflow References". Stricter here: a tag never stands in for a hash, the runner is named by version, and the checkout is one listed version.
Held by: `examples/workflows/invalid/pin.a-tag-can-move.yml`, `examples/workflows/invalid/pin.a-checkout-not-the-listed-one.yml`, `examples/workflows/invalid/runner.an-image-that-changes.yml`, `tests/test_tools.py::test_every_checkout_is_the_listed_one`

## Nothing is granted that is not named

```yaml
permissions: {}            # at the top: nothing, for every job
jobs:
  verify:
    permissions:
      contents: read       # then only what this job needs
```

No personal access token, no `secrets: inherit` but a shim's (`docs/standards/shims.md`); every checkout sets `persist-credentials: false`. One personal token is
named as the exception: the Maintainer's, `HELDOUT_TOKEN`, read-only on the held-out home alone, in eval.yml's `fetch`
step and nowhere else (decision 0053). No job is granted `security-events: write`: with it, an upload to code scanning could stand for CodeQL's verdict. A workflow on `pull_request` or `merge_group` that names a secret checks out the base alone, and runs on no push or dispatch, where that ref is empty, or is listed in `tools/check_workflows.py` with the head's files it takes its settings from, each on `config/hooks.json`'s protected list, runs no command and is held word for word, its pins kept; in neither shape does it call a workflow, and one that calls a workflow is refused even with no secret named (decision 0225).

Org standard: ci-standards.md, "Permissions Policy". Refusing a personal token and inherited secrets departs from github-settings.md, "Required secrets (all repos)": decision 0014.
Held by: `examples/workflows/invalid/permissions.none-declared.yml`, `examples/workflows/invalid/token.a-persons-token.yml`, `examples/workflows/invalid/credentials.a-token-left-on-disk.yml`, `examples/workflows/invalid/permissions.security-events-on-a-job.yml`, `tests/test_tools.py::test_a_workflow_on_pull_request_beside_a_secret_reads_listed_protected_files_or_the_base_alone`

## Text from outside is never a command

```yaml
- run: echo ${{ github.head_ref }}        # no: whoever named the branch wrote this command
- run: python3 -m tools.verify            # yes: nothing from the event is in the command
```

An expression stands only as the whole of a value under env, with or secrets, or in an if. A
workflow runs on pull requests, the merge queue, a schedule or a dispatch, and on nothing else.

Org standard: none for expressions; the org's workflows pass event fields through env by hand. Refusing pull_request_target departs from dependabot-policy.md, "Auto-Merge Workflow": decision 0014.
Held by: `examples/workflows/invalid/expression.text-run-as-a-command.yml`, `examples/workflows/invalid/target.secrets-beside-a-strangers-code.yml`

## A workflow holds no logic and fetches nothing

```yaml
- run: make verify                        # yes
- run: |                                  # no: eleven lines that no test can call
    if [ "$STATE" = "held" ]; then
      ...
- run: pip install pytest                 # no: not in the commit being judged
```

A `run:` line is `make` and a target, or `python3 -m` and a module of this repo, and nothing else: no install, download, condition or swallowed
failure. One workflow is exempt, by name and held by its hash: the org's secret scan, which downloads gitleaks. It differs from the org's text in two
things: the download is held to HTTPS, and it reads its rules, `.gitleaks.toml` and `.gitleaksignore`, from a checkout of the base, never from the
head it scans, which can neither hide a file with `.gitattributes` nor pass over one with `gitleaks:allow` (decision 0023). Trial P-8's tick probe,
whose one step was `exit 0` since GitHub refuses a step that runs nothing, was a second while it ran, and went with its exemption when the trial was
recorded (`trials/P-8.ticks.json`). A second is the CLI's install in `.github/workflows/run-jobs.yml`, which the check holds word for word: the
Engine's pin, over HTTPS, checked against the sha256 the vendor's release manifest gives. The eval job's install in `.github/workflows/eval.yml` is
the same block, given the same pin and checksum, before its fetch, so that what is measured is the CLI a Run calls. Its one package, bubblewrap, is the scrub's, unversioned and held by Ubuntu's signature (decision 0106).

Org standard: the org's AGENTS.md, "Decision Logic Lives in a Pure, Tested Script". Stricter here: a limit of ten lines, and nothing fetched but by push-protection.md, "Required CI job", which runs as the org wrote it.
Held by: `examples/workflows/invalid/length.logic-in-a-workflow.yml`, `examples/workflows/invalid/install.fetched-at-run-time.yml`, `examples/workflows/invalid/install.a-decision-in-shell.yml`, `examples/workflows/invalid/install.a-step-that-only-exits.yml`, `tests/test_tools.py::test_an_exempt_workflow_is_held_word_for_word`, `tests/test_tools.py::test_the_secret_scan_reads_the_bases_configuration`

## A required check always reports

```yaml
on:
  pull_request:            # no paths: filter. A check that does not run never reports
  merge_group:             # and the merge queue waits for it too
```

A schedule never fires at minute 0, which is when the platform drops them.

Org standard: ci-standards.md, "Centralization tiers", which says a required check's workflow must run on merge_group, and "Scheduled Workflow Timing". Stricter here: every workflow on pull requests, and no path filter.
Held by: `examples/workflows/invalid/queue.a-required-check-that-never-reports.yml`, `examples/workflows/invalid/queue.a-type-left-out.yml`, `examples/workflows/invalid/cron.the-top-of-the-hour.yml`, `examples/workflows/invalid/form.no-trigger.yml`

## A failure is seen, and a hang ends

```yaml
timeout-minutes: 15        # on every job with steps, and on each run: step: 2 fewer together (uses: steps took 8 s; P-42)
continue-on-error: true    # never
```

Org standard: none for the time limit. Refusing continue-on-error departs from ci-standards.md, "3. SonarCloud Analysis (sonarcloud.yml)": decision 0014.
Held by: `examples/workflows/invalid/timeout.a-hung-step-runs-six-hours.yml`, `examples/workflows/invalid/timeout.a-run-step-with-no-limit-of-its-own.yml`, `examples/workflows/invalid/timeout.a-step-limit-that-leaves-no-margin.yml`, `examples/workflows/invalid/timeout.a-step-limit-of-none.yml`, `examples/workflows/invalid/soft.a-failure-nobody-sees.yml`
