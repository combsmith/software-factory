---
name: run-a-platform-trial
description: Run one platform trial from section 6 of the design in the canary repo, combsmith/software-factory-canary, and bring what GitHub answered into trials/ as a redacted fixture, by pull request. Use when a story asks for a trial such as P-3, or to add a fixture or ground a rule of the simulator's fake GitHub.
---

# Run a platform trial

A trial puts one question from section 6 of `docs/architecture/software-factory-design.md` to the
real GitHub, once, and keeps what it answered. That fixture is what the simulator's fake GitHub is
held to (section 4.5). Read all of this before the first step. The canary is public, and so is
everything a trial leaves in it: its runs, logs and artifacts.

## Before anything runs

- **Order.** Section 6.1 runs the trials in batches. `python3 -m tools.check_trials --table` prints
  each batch's trials, from each trial's page in docs/architecture/trials.
  P-32, P-33 and P-34 run before the Factory's author is built. List `trials/` and check that
  every trial of an earlier batch has a fixture; if one has none, stop and ask the Maintainer.
- **Only the canary.** A trial runs in combsmith/software-factory-canary, and each command names
  it there: `gh api` by its path, `repos/combsmith/software-factory-canary/...`, as P-115 did, or
  `orgs/combsmith/...`, `apps/...` or `installation/...`, by REST alone, for a trial of the org and
  its Apps alone (decision 0035); any other `gh` command by `--repo combsmith/software-factory-canary`,
  or by its argument where it takes the repo as one (`gh repo clone`); GraphQL by `owner:` and
  `name:`, and a mutation by an id read from the canary; and git by the canary's URL, run in a
  checkout of the canary. Name no other repo, and act only on a pull request the trial opened.
  Never set `GH_REPO`: `tools/hooks/identity.py` refuses any write in a command that sets it,
  since it reads only what is configured.
  P-8 needs twelve repos, P-11 the control room and the hub, P-19 a separate public repo,
  P-30, P-63 and P-103 the Factory's own repo, and P-31 every repo an App is installed on: for these, stop and
  raise it with the Maintainer before anything runs. The fixture's schema accepts the canary,
  or the org `combsmith` for a trial about the org and its Apps alone, such as P-39 (decision
  0035), or the Factory's own repo for a trial `tools/check_trials.py` names in
  `TRIALS_OF_THE_FACTORY`, which is P-30, P-63 and P-103 alone, or, for a vendor's CLI or API, no repo
  (decision 0033), so any other trial outside the canary needs that decided first.
- **Nothing here reads the canary.** Only a document, a fixture, the fixture's example and its
  schema name it here, and so does `config/apps.json`, which declares where the Apps are
  installed and which nothing runs. `tools/check_trials.py` refuses any other file that names
  it. What a trial saw arrives here as a file, in a pull request.
- **Who acts.** This session acts only as the Maintainer, through their own `gh` login. The
  Maintainer is advised to give a trial session a fine-grained token scoped to the canary alone,
  installed outside the session. A step that must run as another identity (the machine user, an
  App, a workflow's token) runs in a workflow in the canary or at the Maintainer's own terminal.
  What the trial-author App writes, the Maintainer runs as `tools/trial_as_app.sh`, with the App's
  key: it revokes its token, and leaves only redacted exchanges in a scratch directory, with `finish.log`
  where it says a token it left live. Read that first.
  Each other `tools/trial_*.sh` that mints deletes its raw answers on exit. Given `--keep-raw` first,
  it keeps them in its own private scratch directory and prints that path; the Maintainer deletes it
  once read (issue 1215). That directory is made where TMPDIR says, so ask him to leave TMPDIR at the
  Mac's own per-user default, which nothing syncs. Where it tells of a token that may be live, it
  writes the same words to `finish.log` in OUT (issue 1245): read that first, as a note. It holds
  no credential, and no fixture is built from it.
  A new script the Maintainer runs with a key copies `tools/trial_p54_issue_lookup.sh`: OUT made new
  under a parent only he can write to, the raw answers in a private scratch directory of its own,
  nothing of his environment taken but PATH and TMPDIR, and a clean-up deaf to a second signal that
  tells him of any token it may have left live (issue 1215). `tests/test_tools.py` holds every such
  script to the same words: add the new one to the lists and counts there. A run killed outright
  leaves its `trial-*` directory where TMPDIR says, to delete, and tells of no token: one it minted
  may be live for up to an hour, which suspending the App's installation ends sooner.
  P-13 asks the vendor's CLI, not GitHub: `tools/trial_p13_cli.sh` runs it at the pinned version,
  on a configuration directory of its own logged in to the Maintainer's own subscription (decision
  0033), and leaves
  only redacted answers, without the model's text, in a new directory outside the repo. Its
  fixture records `repo` as null and asks as `subscription` (decision 0033).
- **Real credentials wait.** Nothing stores a real credential until P-3's fixture has the verdict
  `pass`, which means a secret restricted to the default branch was unreadable from a work
  branch. Until then a secret's value is a dummy. No long-lived credential is put in the canary.
- **What the Maintainer names.** The epic, "Epic: slice 0, foundations. The repo holds the line,
  its context is tested, and the platform facts are recorded", in its section "First: what only
  the Maintainer can do", says which identities and settings exist. If the trial needs one that
  is open there, stop and say which.

## Never, in this session

- A call that mints a credential: a registration token, an installation token, a runner's JIT
  config, a personal or fine-grained token. Such a step runs in a canary workflow or at the
  Maintainer's own terminal, and only its redacted result comes here.
- `gh auth token`, or any `--show-token`.
- `--verbose`, `GH_DEBUG`, `set -x`, or anything else that prints the request as it is sent.
- Reading a raw capture, or writing one inside the repo.

## A workflow in the canary

A trial run by a workflow logs in public. Before anything is printed, every field that can carry a
token is masked with `::add-mask::`. Better still, the workflow writes what it captures to a file,
runs the redaction on it (step 4) inside the job, and only then prints it or uploads it as an
artifact. No `set -x`, and no verbose curl.

## Steps

1. **Write the pass condition first.** Copy the question and the pass condition from the trial's
   page in docs/architecture/trials. A new trial gets a page, never a row in section 6: `# P-N`,
   `Batch:`, `## Question` and `## Pass`, each text on one line (decision 0249).
   Where neither gives a threshold, the story states one: copy that. Draft
   the fixture with `trial`, `question` and `pass` before anything runs. A condition written after
   the answer is not a pass condition.
2. **Capture outside the repo.** Make a scratch directory with `mktemp -d` and write every capture
   there, never under the repo. `gh api --include` writes the response's status and headers with
   its body, to a file: `gh api --include ... > "$dir/raw-1"`. It does not show the request, so
   record the request yourself: who made it (`as`: kind and name, never the credential), how
   (`via`), the call, every `-H` header you passed, and the body sent.
3. **Do not read it yet.** A raw capture is never printed, opened or read in this session.
4. **Redact it, then read only what comes out.** From the repo, `python3 -I -S tools/redact_trial.py
   < "$dir/raw-1" > "$dir/clean-1"`: it reads the capture on standard input and writes it clean on
   standard output, opening no path. It deletes every field named for a credential, every header a
   fixture may not keep, and every string or line shaped like a credential, and says where on
   standard error, never what. Read only the clean file. Build the fixture from clean files: several
   requests are several entries of `exchanges`, in order; `ran_at` is when the trial started, in
   UTC to the second. In `removed`, write where each credential was, from what the redaction
   reported, as `exchanges[0].request.headers.authorization` for the header `gh` sent. Then run
   the redaction over the drafted fixture too: it deletes anything left and adds where to
   `removed`. Keep everything else as GitHub said it, even a model's
   name or the proof of concept's private repo, which a fixture alone may hold.
5. **Give the verdict** against the condition of step 1: `pass` or `fail`. A fail is told to the
   Maintainer, who opens an issue against the design before any code depends on the answer.
6. **Save it** in `trials/`, named for the trial, as P-12.json, or P-3.push.json when a trial
   leaves more than one. Its form is `schemas/trial.schema.json`; `examples/trial.json` is one.
   Run `python3 -m tools.check_trials` before any `git add`. If it finds a credential, delete the
   file, redact again, and tell the Maintainer: a credential that reached a file is rotated.
7. **Ground the fake.** In `sim/grounding.py`, find each rule whose trials include this one, and
   set its fixture to the new file if the fixture shows the rule holds. If it shows the fake is
   wrong, leave the rule unverified and say so to the Maintainer: changing the fake is a story of
   its own. A rule no trial asks cannot be grounded until a trial for it has a page in docs/architecture/trials, and
   a rule names only a trial whose page asks it: `ASKS` quotes the words of that page's question.
8. **Leave the canary as it was.** Undo everything the trial made, and list what was undone:
   - tokens and personal or fine-grained tokens: revoked, not left to expire;
   - deploy keys, self-hosted runners, webhooks and App installations: deleted;
   - environments and their secrets, repository secrets and variables: deleted;
   - branches, pull requests, issues, check runs and workflow runs that hold anything not redacted.

   Keep only what the story says stays.
9. **Verify, then hand over.** `make checks` and `python3 -m tools.mutants PATH...` pass at the desk, and CI's `make checks`, then `make tests`. The pull request
   holds the fixture and its grounding only, and is the Maintainer's to open. Its body names the
   trial, the verdict, what was removed, and what step 8 undid.
