---
name: cut-a-release
description: Cut a Release of the Factory, factory/vX.Y.Z, from main and move the next Channel to it, roll next back to an earlier Release, or promote a Release to stable and roll stable back, through the release workflow and its eval gate. Use when a story or the Maintainer asks for a Release, a move of next, a promotion, or a rollback, to read why a cut was refused, or when a change must merge that the Factory cannot or may not approve.
---

# Cut a Release

A Release is a lightweight tag `factory/vMAJOR.MINOR.PATCH` on a commit of `main`, and it never moves once made: a
ruleset with no bypass holds it. A Channel, `factory/v0-next` or `factory/v0-stable`, is a tag that moves. `next`
serves this repo (`release/rings.json`); `stable` moves only by a promotion on `next`'s evidence, or a rollback of
its own (decision 2590). Read all of this before the first step. The rules are `release/cut.py`'s, and the rulings
are those of "Release: cut an immutable tag, move next, and roll back in one action".

## Who does what

- **The cut and the move are the release workflow's**, release.yml under .github/workflows/, run by its App,
  `combsmith-sf-release`, in the environment `factory-release`. The Maintainer dispatches it from his own account, whose
  id `config/controller.json` names, on a first attempt alone: a re-run is refused, so he dispatches again (record
  2113). Or the schedule does, once he sets the repo variable `FACTORY_RELEASE_AUTO` to `true` and no Pause is set. A
  dispatch reads neither. Its job mints the App's token for
  this repo alone, checks out the commit the run is of, `main`'s head, and runs `python3 -m release.move`. A dispatch
  cuts that commit. The schedule cuts the one the newest scheduled eval passed on, and then the notes have no index
  (`index_of_another_commit`) where `main` has moved on. With nothing to cut it writes nothing and its run is red:
  `eval_gate_closed` or `already_released` (record 9000). Until the App is registered and its key is in the
  environment, nothing can cut.
- **The eval is eval.yml's**, dispatched by the Maintainer before a cut, or run on its weekday schedule once he sets
  `FACTORY_RELEASE_AUTO` to `true` and no Pause is set. A scheduled run names the next patch itself and stops before
  any credential on a commit already a Release or with another eval run on it (record 2676). The switch, and so the
  spend, is his.
- **A session never** mints a credential, runs `gh auth token` or anything with `--show-token`, opens the App's key,
  writes or deletes a tag, or dispatches the release workflow. It reads, plans, and hands the Maintainer the one command.
- **A cut's notes** are the release step's to publish (decision 2728). Where the step could not, the Maintainer
  publishes them by the line under Release notes.

## Before anything runs

- **The Pause.** Read `FACTORY_PAUSED` on the org and this repo. A rollback runs under a Pause; a cut waits, but for
  the one cut "When the Factory cannot approve" has the Maintainer dispatch under it.
- **The commit.** It is on `main`, and `verify` concluded `success` on it.
- **The eval gate (ruling 4″).** `next` moves only to a commit whose eval report for the cases `evals/pr-review` names at that
  commit, scored against the review's rubric, clears the bar of decision 0150: at least 90% of the clean cases passed and
  at least 30% of those that expect a Finding, no fault of the Engine or the run, and the set not empty (decision 0120).
  It guards against regression and sits under the measured recall, so a Release can go out with cases not passed, a
  blocking one among them: read the judge's line. A closed gate refuses every cut and move,
  `eval_gate_closed`: a gate-deciding Intent does not serve without its eval set (design section 9.1).
  The gate reads the commit's latest successful eval run, a dispatch or a scheduled one, so the review Intent's set,
  `pr-review`, is dispatched last, and a re-dispatch can still make it the best of several; a later scheduled run on the
  commit replaces that dispatch as the run read. Scheduled runs count only while each on the commit succeeded on its
  first attempt; one failed, running or tried again leaves dispatches alone to count (issue 2655). Once `config/harness.json` names a gate set, `gate_set`, the
  gate pools every dispatch of it on the commit instead: have it dispatched three times on the commit, nothing between
  them. The timer then never evaluates the commit, `gate_set_named`, so a person dispatches a gate set's eval, three times. One cancelled, or stopped by the Engine or the Factory, closes the gate for that commit (decision 0169). Each
  asks the set's preflight first, and one it stopped, `preflight_failed`, closes it too: mend the pipeline before a
  dispatch on a new commit (decision 0170, the preflight).
- **The release key's environment.** Only `factory-release`'s deployment branches keep the App's key from another ref's copy
  of a workflow, and nothing in the repo can hold them. Have the Maintainer run `sh tools/environments_drift.sh` at a terminal, and stop if it says anything but `no drift`.
- **Which step.** A cut, a move forward to an existing Release, a rollback, a promotion, or a rollback of `stable`.

## The plan, in this session

Read every factory/ tag through the Maintainer's gh login into a scratch directory outside the repo, as
`adapters/tags.py` reads them: `gh api repos/combsmith/software-factory/git/matching-refs/tags/factory`. Write one
JSON object of the reads: `step`, `refs` as `{name: commit}`, and `facts`, the commit's (`commit`, `on_main`,
`verified`, `gate`, and the `release` the gate judged). Plan from it on standard input. It is pure and writes nothing:

```bash
python3 -m release.move plan < reads.json
```

It prints the writes, or `{"refused": code}`. Each code is a constant of `release/cut.py`: say which rule refused,
and stop. A refused cut burns no version.

## The step, at the Maintainer's dispatch

A cut of `main`'s head as the next version, which creates the tag and then moves `next`; with no version, it is the
next patch:

```bash
gh workflow run release.yml -R combsmith/software-factory -f command=cut -f version=factory/v0.X.Y
```

A move of `next` forward to an existing Release, through the same gate, judged for that Release:

```bash
gh workflow run release.yml -R combsmith/software-factory -f command=move -f to=factory/v0.X.Y
```

A rollback, with no eval gate, so that it works while the Factory is broken. It moves `next` back to the greatest
Release below the one it is on unless `to` names another earlier one, and never forward. With no earlier Release it is
refused `no_earlier_release` and writes nothing (`release/fixtures/rollback.refused.json`):

```bash
gh workflow run release.yml -R combsmith/software-factory -f command=rollback
gh workflow run release.yml -R combsmith/software-factory -f command=rollback -f to=factory/v0.X.Y
```

A promotion moves `stable` to a Release `next` already serves, on the evidence of decision 2590: the eval gate
for that Release, at least the ring file's count of its Runs, and every family's eval. Short of any, it is refused
with that rule's code and writes nothing. It records its Deployment on `factory-stable`. That environment and the
`v0-stable` tag ruleset are the Maintainer's to set up before the first one:

```bash
gh workflow run release.yml -R combsmith/software-factory -f command=promote -f to=factory/v0.X.Y
```

A rollback of `stable` is the rollback above, of `stable` alone: no gate, back only, by default one Release. A bare
`rollback` always stays on `next`:

```bash
gh workflow run release.yml -R combsmith/software-factory -f command=rollback-stable
gh workflow run release.yml -R combsmith/software-factory -f command=rollback-stable -f to=factory/v0.X.Y
```

Runs already made, those still waiting too, finish on the Release GitHub resolved for them (decision 0123). If that
Release is writing harm, set the Pause first.
Release runs go one at a time, and GitHub replaces a run still waiting with a newer one: read that the rollback's run
concluded, and dispatch it again if the schedule's took its place.

## Read back

Read the run's conclusion, the Deployment it recorded on `factory-next`, or on `factory-stable` for a step of
`stable`, and the tags again. The step is done when the tag and the Channel name the commit the plan named. A
rollback is timed from the dispatch to its read-back, against FR-49's 15 minutes.

Right after a cut's read-back, the session opens the cut's fixture by pull request, in the form of
`release/fixtures/cut.v0-1-19.json`: the reads made once the run has ended, `next`'s Deployments read as a page of 4,
and the page's `Link` header taken out and named in `removed`. Make the reads before anything moves `next` again,
since a read made after that cannot show the cut as it stood. Save each `gh api --include` read in one folder outside
the repo, each the call at its place in the fixture before it, as `release/fixture.py`'s `READS` names them: `run.txt`,
`jobs.txt`, `log.txt`, `eval.txt`, `release.txt`, `next.txt`, `previous.txt`, `deployments.txt`, a `statuses.ID.txt`
for each of the two Deployments and `eval-runs.txt`. Download the run's `release-exchanges` artifact, unzip it, and
build the fixture from the JSON file inside (the `NAME` of `release/exchanges.py`) with
`python3 -m release.fixture RUN ARTIFACT READS release/fixtures/cut.vX-Y-Z.json`. It holds the page to the Deployment
the artifact names and the commit `next` moved off, redacts as a trial's fixture is redacted, and writes nothing where
it prints a code (decision 0176). The artifact is kept 90 days (issue 2659), but it is no fixture's reads: those are
made once the run has ended. A rollback never waits for the reads or the pull request. A cut left with no fixture makes
the next cut's fixture fail `tests/test_release.py::test_the_next_cut_moved_next_on`, until the cut is named in that
file's `UNRECORDED`, as factory/v0.1.14 to v0.1.18 are (issue 1496,
"release: five cuts have no fixture, so later cuts fail their test").

## Release notes

The release step publishes a cut's notes itself, once the cut is read back (decision 2728). It makes the tag's
GitHub Release with the release App's token, and puts the index of the decision records under the notes, in the body
rather than as an attached file. Read `published` in the step's last line, even where the step stopped at
`deployment_unrecorded`: once the tags are read back, the step tries the notes. `unpublished` and its code say the notes
are not out, and the cut still stands; `publish_unanswered` says the publish was refused or is unconfirmed. `index_left_out`
says the notes went out without the index, and nothing more is handed on. `notes_too_large` says the notes alone pass
GitHub's cap on a Release's body, and `no_previous` that no Release comes before: the line below would fail for
either, so the session tells the Maintainer instead.

Where the step printed `unpublished` with any other code, the session first runs
`gh release view factory/vNEW --repo combsmith/software-factory`. A Release already there, a draft or one whose
publish is unconfirmed, is the Maintainer's to edit or delete, not to create again.

Where no Release is there, the session hands the Maintainer one more line, for the repo's main checkout
after `git fetch --tags origin`. It publishes the cut's notes as the tag's GitHub Release, with the index of the
decision records as they stood at the cut attached as the file decision-records.md, as issue 1173 asks
("release: a Release carries no index of the decision records"):

```
SCRATCH="$(mktemp -d)" && test "$(git rev-parse --is-shallow-repository)" = false && git log --reverse --format=%s factory/vPREVIOUS..factory/vNEW > "$SCRATCH/subjects" && python3 -m release.notes factory/vNEW factory/vPREVIOUS < "$SCRATCH/subjects" > "$SCRATCH/notes.md" && mkdir "$SCRATCH/tree" && git archive -o "$SCRATCH/tree.tar" factory/vNEW && tar -x -f "$SCRATCH/tree.tar" -C "$SCRATCH/tree" && (cd "$SCRATCH/tree" && python3 -m tools.records) > "$SCRATCH/decision-records.md" && gh release create factory/vNEW --repo combsmith/software-factory --verify-tag --title factory/vNEW --notes-file "$SCRATCH/notes.md" "$SCRATCH/decision-records.md"
```

Each step runs only if the one before succeeded: a shallow clone, a range git cannot read, or no subjects at all
publishes nothing (`release/notes.py` refuses an empty history and says why on stderr). `--verify-tag` refuses
unless the tag is already there, and it is what keeps the line from minting a tag: the Maintainer's login may bypass
the tag ruleset. The notes list each squash subject under its area, any subject not in the plain form as it is, and
show every subject literally. The index is what the tag's own `tools/records.py` prints from a copy of the tag's
tree, never from the checkout, which may be ahead of the tag. With a file to attach, gh makes a draft Release, uploads
the file, then publishes: if the upload fails, a draft is left, and the Maintainer deletes it before he runs the line
again. A rollback publishes nothing.

## When the workflow cannot run

The fallback is the Maintainer's own admin login, at his terminal, which records itself as his act: one update of
the `next` ref with `force`, then the same read-back. No dispatch input skips the eval gate; this is the only way
past it, and it is his.

## When the Factory cannot approve

`main` merges only on a code owner's approval of the last push (decision 0191). The Maintainer authors every pull
request, so the approval that counts is the machine user's, which the Factory's approving act gives. Two cases leave
that act out, and the change still has to merge (decision 0198).

**A change the Factory may not approve.** A change to a model Lens's input, `harness/` among them, waits in
`model_lens_input_needs_person` whatever Release serves (decision 0052). Keep it small and alone in its pull request.
No rollback helps it: it goes to the hand approval once `verify` is green and its threads are resolved. In the merge
queue the Kernel's Decision on it is still to take it out, and only a Pause stops that. While `accounts.queue` in
`config/controller.json` is null, nothing carries that Decision out and no Pause is needed. Once it names an account,
the Maintainer sets the Pause before the enqueue and lifts it after the merge.

**A Release that cannot approve.** Take these in order. The third is only for when the second cannot serve.

1. **Pause.** The Maintainer sets the repo variable `FACTORY_PAUSED` to `true`. Read the next pass: its record holds
   the Pause, and an item on which a Run or an act was due gives the code `paused`. Under a Pause the Factory admits
   no Run, approves nothing, and puts nothing into the merge queue or takes it out. A job that began before the
   Pause was set may still land its write, so that pass is read before the next step is taken. What else is in the
   queue is then his to stop: read the queue before the Pause is set, and each pass while it stands.
2. **Roll `next` back.** If an earlier Release served, the rollback above moves `next` to it, with no eval gate and
   under the Pause. He lifts the Pause, and that Release reviews and approves the fix.
3. **The hand approval.** Only when no Release can serve. The Pause stays while the fix merges and a Release is cut
   from it: a cut he dispatches himself runs under a Pause, and here it does not wait for one to lift. He lifts the
   Pause once `next` is on that Release.

**The hand approval** is the Maintainer's: he approves the head by hand as the machine user, in a browser
signed in to that account, and his login enqueues it. His own needs no Release, no Run and no stored token; `verify` on
the merge group is still required. The next pass reports it as the entry `hand_approval`, information that names
the review, where the last pass before it read the pull request as waiting for a person at the head he approved, for
the first approval of that head alone, by a pass whose reads are whole. Any other approval no Effect records
raises the alert `write_unmatched` (decisions 0061 and 0241), and its merge may read `merged_by_override`. He
matches each entry of either kind to the approval he gave: that match is what tells his own act from another's use
of the login, since the login used on such a pull request reads as information too. A delegate's approval, below,
opens its body with words his own never carries, and the Builder's log holds it, so he matches it as his own. The alert is one however many
writes it holds, and each entry stands, so every entry is read for as long as it stands. An entry that is not his
approval is another's use of the login, and asks for the token's rotation. The match clears nothing else: the design
asks for that rotation on any reconciliation alert, his own entry's among them, and the rule stands until he says
otherwise. No session rotates or revokes the token.

**A session as his delegate** gives the hand approval for him in one case (decision 1951): a change the Factory may
not approve, which the last pass read as `model_lens_input_needs_person` at the head it approves. The session did
not write the change. It approves once `verify` is green on that head, no thread is open, and another model family's
read of that head is done and triaged, and it approves a head once. The approval is the machine user's review of
that one commit, here, the whole of its command, its body opening with the words
`tools/hooks/identity.py` holds: the identity hook says the form. The hook is a helper. As the machine user it
refuses every other write it knows as one, not every write, and the session alone holds the conditions above. The session switches to the machine user's login, which gh's keyring holds by his own sign-in, and back at
once, in commands of their own, shows no token, and puts none in the environment. It writes each approval
in the Builder's log, outside this repo: the pull request, the head, the review, the time, the pass it read and the
reads made. An approval the next pass reads as `write_unmatched` stops it, and it tells him.

Everything else is his alone: a Release that cannot approve, with its Pause and its rollback; a path only a person
decides, `path_needs_person`; and a change to the delegation itself, which is `tools/hooks/identity.py`, decision
1951, this section, `config/controller.json`, `config/defaults.json` or `config/hooks.json`. There a session stops
before the hand approval and hands him the steps: the pull request, its head, and the reads to make before and
after. It approves nothing there, and anywhere it signs in to no account, sets no variable and rotates no token.

## Verify, then hand over

Run `make checks`, and let CI's checks step, then its tests step, pass. A fixture of a cut or a rollback is kept under release/, redacted as a trial's is.
A cut's fixture reads `next`'s Deployments as a page, `GET /repos/{repo}/deployments?environment=factory-next&per_page=4`: ask 4; the test accepts a page of 1 to 9, so the fixture, and the cut's pull request, stay the same size however many Deployments `next` has; the page must hold what stands above the cut's own Deployment, that Deployment and the one `next` moved off (`tests/test_release.py::test_a_cut_that_reads_a_page_of_next_s_deployments_is_held_to_its_order`). Every cut after factory/v0.1.11, the last to read the whole list, must read a page (`tests/test_release.py::test_a_cut_after_the_last_that_read_the_whole_list_reads_a_page`). The page's answer keeps no `Link` header: take it out, and say in `removed` that "the link header of the read of next's Deployments" was (`tests/test_release.py::test_a_cut_s_fixture_is_held_to_each_field_its_readers_passed_over`, which also holds the run ended and ran once, the job's name, each status's environment and the statuses' times).
