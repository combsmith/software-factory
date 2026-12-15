# 1990. The token trial scripts guard a leaked token, not a shared machine

Status: accepted. 2026-12-14, the Solution Architect ruled; issue 1984.

## Decision

The scripts in `tools/` that mint a token guard against a leaked token, and a mistake at the Maintainer's terminal against the public canary. They do not guard against another user of the machine or a hostile mount. Five points a reader raised on their shared text are declined, and no script changes.

| Point | Decided |
|---|---|
| The scratch directory's parents are unchecked | Kept. `mktemp -d` makes it private, it holds only reads of public repositories, and it is deleted at exit. |
| OUT inside the checkout is missed under another mount | Kept. OUT holds only redacted answers, and the trial check catches a credential in a fixture. |
| Nothing names which repositories are trial targets | Kept. An installation is held to its `installed_on` in `config/apps.json`, and each mint is narrowed to one repository. |
| A mint whose transfer failed re-takes its token by a pattern | Kept. The re-take cannot be observed apart from the decoded token, so a mutant of it could not be killed. |
| A revocation's status is read without curl's exit code | Kept. A 204 is GitHub's word that the token is revoked; counting the exit code too would report a live token falsely. This also settles point 5 of issue 1494. |

Limits: the scripts are unsafe on a shared machine or a shared runner, where another user can read or swap the scratch directory, OUT or a mount.

## Why

The scripts are run by the Maintainer by hand, on his own machine, against the canary. The harm they can do is a token left live or written down, and each of those is held by a test below. Rejected: changing all twelve scripts for a threat outside that model, which adds text no test can hold.

## Boundaries

| Boundary | Check |
|---|---|
| Raw answers are kept in a private directory deleted at exit | `tests/test_tools.py::SignalTraps.test_every_token_script_keeps_its_raw_answers_in_a_private_directory_it_deletes`, `tools/trial_p52_pause.sh`; mutant: "P-52 makes its raw answers' directory for others to read" |
| Nothing of a mint that cannot be read or is refused is written | `tests/test_tools.py::ReachScript.test_every_script_that_mints_writes_nothing_of_a_mint_it_cannot_read_or_that_is_refused`, `tools/trial_p8_cost.sh`; mutant: "P-8's trial leaves a token found in a mint's answer it cannot read unrevoked" |
| An output folder reached through a link into the repository is refused | `tests/test_tools.py::ReaderTrialScript.test_an_output_folder_reached_through_a_link_into_the_repo_is_refused`, `tools/trial_reader_reads.sh`; mutant: "the reader's output folder is read without its links" |
| A credential in a trial's fixture is caught | `tests/test_tools.py::Trials.test_a_credential_in_a_fixture_is_caught`, `tools/check_trials.py`; mutant: "a credential spanning words is shown" |
| Each token minted is revoked, and OUT holds no credential | `tests/test_tools.py::ReachScript.test_each_token_minted_is_revoked_and_out_holds_no_credential`, `tools/trial_p39_reach.sh`; mutant: "P-39 leaves each read's token unrevoked" |
| An installation reaches exactly the repositories of its `installed_on` | `tests/test_tools.py::Apps.test_the_repos_each_installation_reaches_are_exactly_installed_on`, `tools/check_apps.py`; mutant: "an installation may reach other repos than installed_on" |
| A mint answered whole by a transfer that failed is revoked and told | `tests/test_tools.py::ReaderTrialScript.test_a_mint_answered_whole_by_a_transfer_that_failed_is_revoked_and_told`, `tools/trial_reader_reads.sh`; mutant: "a mint whose transfer failed is trusted" |
| A revocation that fails and then succeeds is noted as revoked | `tests/test_tools.py::ReachScript.test_a_revocation_that_fails_and_then_succeeds_is_noted_as_revoked`, `tools/trial_p8_cost.sh`; mutant: "trial_p8_cost.sh leaves a revocation made after a failure out of its note" |
