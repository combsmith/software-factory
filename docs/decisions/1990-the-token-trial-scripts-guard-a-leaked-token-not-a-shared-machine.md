# 1990. The token trial scripts guard a leaked token, not a shared machine

Status: accepted. 2026-12-14, the Solution Architect ruled; issue 1984.

## Decision

The thirteen `/bin/sh` scripts in `tools/` that mint a token, and `trial_as_app.sh`, guard against a leaked token; nine also refuse the Factory's own repository. None guards against another user of the machine. Five reader points are declined; no script changes.

| Point | Decided |
|---|---|
| The scratch directory's parents are unchecked | Kept. `mktemp -d` makes it for this user alone, deleted at exit. It may hold answers to writes, Actions variables, private repositories' names, and in P-4 and `trial_as_app.sh` a mint's answer with its token taken out; never a token. |
| OUT inside the checkout is missed under another mount | Kept. No token is written to OUT: it is held in a variable and revoked before exit, or the Maintainer is told it may be live. |
| Nothing names which repositories are trial targets | Kept. Nine refuse the Factory's own before any mint. P-39 and P-52 take none; P-4 reads, and tries one write, on any given; P-8 reads the org's. |
| A mint whose transfer failed re-takes its token by a pattern | Kept. GitHub's mint answer carries one `token` field, of letters, digits and underscores, so the pattern and the decoder give the same token. |
| A revocation's status is read without curl's exit code | Kept. A 204 is GitHub's word; counting the exit code would report a revoked token as live. This settles point 5 of issue 1494 too. |

Limits: unsafe on a shared machine or runner. `--keep-raw` keeps raw answers, and `trial_as_app.sh` its directory. The mints of P-8, P-39, P-52 and `trial_as_app.sh` reach every repository installed; `trial_as_app.sh`, P-4 and P-8 refuse none.

## Why

The Maintainer runs the scripts by hand, on his own machine. Their harm is a token left live or written down, and tests below hold each. Rejected: changing fourteen scripts for a threat outside that model.

## Boundaries

| Boundary | Check |
|---|---|
| Raw answers are kept in a private directory deleted at exit | `tests/test_tools.py::SignalTraps.test_every_token_script_keeps_its_raw_answers_in_a_private_directory_it_deletes`, `tools/trial_p52_pause.sh`; mutant: "P-52 makes its raw answers' directory for others to read" |
| Nothing of a mint that cannot be read or is refused is written | `tests/test_tools.py::ReachScript.test_every_script_that_mints_writes_nothing_of_a_mint_it_cannot_read_or_that_is_refused`, `tools/trial_p8_cost.sh`; mutant: "P-8's trial leaves a token found in a mint's answer it cannot read unrevoked" |
| An output folder reached through a link into the repository is refused | `tests/test_tools.py::ReaderTrialScript.test_an_output_folder_reached_through_a_link_into_the_repo_is_refused`, `tools/trial_reader_reads.sh`; mutant: "the reader's output folder is read without its links" |
| A credential in a trial's fixture is caught | `tests/test_tools.py::Trials.test_a_credential_in_a_fixture_is_caught`, `tools/check_trials.py`; mutant: "a credential spanning words is shown" |
| Each token minted is revoked, and OUT holds no credential | `tests/test_tools.py::ReachScript.test_each_token_minted_is_revoked_and_out_holds_no_credential`, `tools/trial_p39_reach.sh`; mutant: "P-39 leaves each read's token unrevoked" |
| The Factory's own repository is refused before anything is minted | `tests/test_tools.py::ReaderTrialScript.test_each_refusal_comes_before_anything_is_minted`, `tools/trial_reader_reads.sh`; mutant: "the reader's trial may ask the Factory's own repo" |
| A mint answered whole by a transfer that failed is revoked and told | `tests/test_tools.py::ReaderTrialScript.test_a_mint_answered_whole_by_a_transfer_that_failed_is_revoked_and_told`, `tools/trial_reader_reads.sh`; mutant: "a mint whose transfer failed is trusted" |
| A revocation that fails and then succeeds is noted as revoked | `tests/test_tools.py::ReachScript.test_a_revocation_that_fails_and_then_succeeds_is_noted_as_revoked`, `tools/trial_p8_cost.sh`; mutant: "trial_p8_cost.sh leaves a revocation made after a failure out of its note" |
| P-39 holds a 204 whose transfer then failed as a revocation, and one never confirmed as live | `tests/test_tools.py::ReachScript.test_a_204_whose_transfer_then_failed_is_revoked`, `tools/trial_p39_reach.sh`; mutant: "P-39 takes a 204 whose transfer then failed as a failed revocation" |
