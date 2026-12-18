# 2079. Every code a push or an opening is refused on names its owner

Status: accepted. 2026-12-17, the Solution Architect; issue 2056. Extends decision 1225 and the push port's `WHOSE` of decision 1222.

## Decision

A push or an opening that is refused ends as its code's owner's fault, never as `effect_failed`. `WHOSE` in `adapters/push.py` names every owner.

| Codes | Whose |
|---|---|
| `grant_*`, `settings_*`, `push_base_off_default`, `opening_base_elsewhere`, `opening_branch_not_one`, `opening_told_wrongly`, `push_not_sent`, `contract_unreadable` | A person's: the repo's settings or reports, the approved contract, or the Factory's telling refuse it again |
| `push_base_moved`, `opening_base_moved`, `opening_branch_elsewhere` | `superseded`: the next pass reads the default head or the work branch afresh |
| The settings port's `*_unreadable`, `workflows_unreadable`, `push_list_unreadable`, `consumer_manifest_unread`, `*_base_unread`, `opening_branch_unread`, `opening_pushes_unread`, `token_refused` | The port's, an environment fault |
| `push_protected`, `opening_title_bytes`, `opening_body_bytes`, `opening_unreadable`, `opening_not_pushed` | The Role's, counted as its attempt |
| Which Effect | The first push or opening that did not land. A refused one gives its owner's fault; a failed one stays `environment`, `effect_failed`, as decision 0054 has it |
| An opening that pushes nothing | Its recovery's code is read through `WHOSE` too, before any token. Where no work branch exists, it ends as `opening_not_pushed`, the Role's, before the recovery is asked |
| A code `WHOSE` lacks | Ends as `environment`, `refusal_unowned`, the code kept in `applied/1`; a refusal with no code is not read back. No lookup raises |
| Where the codes live | `adapters/base.py` holds the push's and the opening's own, `adapters/rules.py` `push_protected`, `adapters/effects.py` `token_refused` |

Limits: a module that gives a new code is added to the test's table by hand; until it is, the code counts toward the automatic pause. A settings read in no shape stays the port's, as a read with no answer: one code holds both. A later refusal that follows from the first is in `applied/1` alone.

## Why

A Release's own deployment on the default head refused every push as `grant_deployment_outside`. It ended as `effect_failed`, counted toward the pause. A person must change the settings; a Hold says so. `opening_not_pushed` stays the Role's: a later round may push again, and a Hold would block it.

## Boundaries

| Boundary | Check |
|---|---|
| A refusal by the repo's settings or reports is a person's | `tests/test_adapters.py::Push.test_every_code_of_the_patch_guard_and_the_port_names_whose_it_is`, `tests/test_apply.py::Job.test_a_push_not_applied_leaves_the_opening_refused_and_never_sent`, `adapters/push.py`; mutant: "a status the repo reports is the environment's" |
| A default head moved under the checks is `superseded` | `tests/test_adapters.py::Push.test_every_code_of_the_patch_guard_and_the_port_names_whose_it_is`, `tests/test_apply.py::Job.test_a_push_not_applied_leaves_the_opening_refused_and_never_sent`, `adapters/push.py`; mutant: "a default head moved under the checks is the environment's" |
| A settings read with no answer is the port's | `tests/test_adapters.py::Push.test_every_code_of_the_patch_guard_and_the_port_names_whose_it_is`, `adapters/push.py`; mutant: "a settings read with no answer is a person's" |
| A push to a path on the list is the Role's | `tests/test_adapters.py::Push.test_every_code_of_the_patch_guard_and_the_port_names_whose_it_is`, `tests/test_apply.py::Job.test_a_push_not_applied_leaves_the_opening_refused_and_never_sent`, `adapters/push.py`; mutant: "a push to a path on the list is a person's" |
| A work branch at another commit is `superseded` | `tests/test_adapters.py::Push.test_every_code_of_the_patch_guard_and_the_port_names_whose_it_is`, `tests/test_apply.py::Job.test_an_opening_that_pushes_nothing_is_recovered_before_any_mint_with_this_run_left_out`, `adapters/push.py`; mutant: "a work branch at another commit is a person's" |
| An opening refused ends as its owner's, and one that failed as `effect_failed` | `tests/test_apply.py::Job.test_an_opening_refused_ends_as_its_codes_owners_and_one_that_failed_as_an_effect_failed`, `harness/apply.py`; mutant: "an opening's refusal ends as an Effect that failed" |
| An opening with nothing pushed and no work branch is the Role's attempt | `tests/test_apply.py::Job.test_an_opening_that_pushes_nothing_is_recovered_before_any_mint_with_this_run_left_out`, `harness/apply.py`; mutant: "an opening with no work branch is told wrongly" |
| A contract of no shape is a person's | `tests/test_adapters.py::Push.test_every_code_of_the_patch_guard_and_the_port_names_whose_it_is`, `adapters/push.py`; mutant: "a contract of no shape is the Role's attempt" |
| A refused code with no owner is the environment's, the record kept | `tests/test_apply.py::Job.test_an_opening_refused_ends_as_its_codes_owners_and_one_that_failed_as_an_effect_failed`, `tests/test_apply.py::Job.test_an_opening_that_pushes_nothing_is_recovered_before_any_mint_with_this_run_left_out`, `harness/apply.py`; mutant: "a refused code with no owner ends as an Effect that failed" |
| No lookup of an owner raises | `tests/test_apply.py::Job.test_an_opening_refused_ends_as_its_codes_owners_and_one_that_failed_as_an_effect_failed`, `tests/test_apply.py::Job.test_an_opening_that_pushes_nothing_is_recovered_before_any_mint_with_this_run_left_out`, `harness/apply.py`; mutant: "a refused code with no owner raises and loses the record" |
| A push refused on a reason that is no code is not read back, an Effect that failed | `tests/test_apply.py::Job.test_a_push_not_applied_leaves_the_opening_refused_and_never_sent`, `harness/apply.py`; mutant: "a push refused on a reason that is no code keeps it" |
| A push refused on text that is no code is not read back either | `tests/test_apply.py::Job.test_a_push_not_applied_leaves_the_opening_refused_and_never_sent`, `harness/apply.py`; mutant: "a push refused on any text keeps it" |
| A recovery refused on a reason that is no code records `not_read_back` | `tests/test_apply.py::Job.test_an_opening_that_pushes_nothing_is_recovered_before_any_mint_with_this_run_left_out`, `harness/apply.py`; mutant: "a recovery refused on a reason that is no code keeps it" |
| A push refused on text with no space that is no code is not read back | `tests/test_apply.py::Job.test_a_push_not_applied_leaves_the_opening_refused_and_never_sent`, `harness/apply.py`; mutant: "a push refused on any text with no space keeps it" |
| A recovery refused on text with no space that is no code records `not_read_back` | `tests/test_apply.py::Job.test_an_opening_that_pushes_nothing_is_recovered_before_any_mint_with_this_run_left_out`, `harness/apply.py`; mutant: "a recovery refused on any text with no space keeps it" |
| A push refused on an empty reason beside a commit that landed is not read back | `tests/test_apply.py::Job.test_a_push_not_applied_leaves_the_opening_refused_and_never_sent`, `harness/apply.py`; mutant: "a push with an empty reason beside a landed commit is applied" |
| A push refused on a reason that is no string is not read back, and nothing raises | `tests/test_apply.py::Job.test_a_push_not_applied_leaves_the_opening_refused_and_never_sent`, `harness/apply.py`; mutant: "a push's reason that is no string is matched as a code" |
| A recovery refused on a reason that is no string records `not_read_back`, and nothing raises | `tests/test_apply.py::Job.test_an_opening_that_pushes_nothing_is_recovered_before_any_mint_with_this_run_left_out`, `harness/apply.py`; mutant: "a recovery's reason that is no string is matched as a code" |
