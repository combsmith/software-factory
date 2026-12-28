# 2590. Stable moves forward only on Runs next served and every family's eval

Status: accepted. 2026-12-27, the Solution Architect; issue 2573. Extends decisions 0006 and 0076; decision 0150's gate stands.

## Decision

| What | Decided |
|---|---|
| The rules | `release/promote.py`, pure; `release/cut.py` delegates its `promote` step there. `stable` moves only by a promotion or a rollback. |
| Forward only | The Release is newer than the one `stable` is on, or no `stable` tag exists. A `stable` on no Release alone is refused. |
| Served | `next` has a success Deployment of the Release's commit. |
| The gate | `verify` passed on its commit, and the eval gate is open for that Release. |
| A Run counts | Its `applied/1` record names the Release, an Effect was read back, and none failed. A refused Effect neither counts nor closes. |
| The evals | Every family the ring file serves has an eval pass for the Release. |
| The bar | The count of Runs is the ring file's, never a constant in code. |
| Rollback | `stable` rolls back as `next` does: no gate, back only. |

Limits: no step reads the evidence yet, nor counts each Run once; a later part owes both. `release/move.py` still moves `next` alone, so no workflow reaches a promotion or `stable`'s rollback until a later part. A Release with some failed Runs still promotes on enough good ones. Every family is evaluated whether or not the Release changed it, since no rule says which Intent's inputs changed.

## Why

`stable` serves nothing because promotion was never built, so no Consumer can be served from a Channel moved on evidence. Run conclusions counted green Runs in an empty ring (L-47); the `applied/1` record says what each Effect did. A change detector for Intents was rejected: no record defines an Intent's inputs.

## Boundaries

| Boundary | Check |
|---|---|
| Each rule of a promotion refuses with its own code | `tests/test_release.py::Promote.test_each_rule_of_a_promotion_refuses_with_its_own_code`, `release/promote.py`; mutant: "a Release next never served is promoted" |
| Evidence not read whole, or of another Release, refuses | `tests/test_release.py::Promote.test_evidence_not_read_whole_or_of_another_release_refuses_the_promotion`, `release/promote.py`; mutant: "evidence not read whole promotes" |
| The bar is the ring file's count and every family it serves | `tests/test_release.py::Promote.test_the_bar_is_the_ring_files_runs_and_every_family_it_serves`, `release/promote.py`; mutant: "the bar ignores a family the ring file serves" |
| A Run counts only with an Effect read back and none failed | `tests/test_release.py::Promote.test_a_run_counts_only_with_an_effect_read_back_and_none_failed`, `release/promote.py`; mutant: "a Run with a failed Effect counts" |
| `stable` is cut or moved only by a promotion or a rollback | `tests/test_release.py::Cut.test_stable_moves_only_by_a_promotion_or_a_rollback`, `release/cut.py`; mutant: "stable is cut or moved" |
| Each Run counts once, by its run id | `tests/test_release.py::Promote.test_each_run_counts_once_by_its_run_id`, `release/promote.py`; mutant: "a Run counts once for each of its records" |
| The evidence reads the Runs of the workflows it is given, newest first, to the bar; what is not read whole says so | `tests/test_release_step.py::Evidence.test_each_completed_run_of_the_release_counts_once_newest_first_up_to_the_bar`, `tests/test_release_step.py::Evidence.test_evidence_not_read_whole_says_so`, `adapters/evidence.py`; mutant: "Runs are read oldest first" |
| Served is a success the release App marked on a Deployment of the commit; a Release rolled back off `next` still reads served | `tests/test_release_step.py::Evidence.test_served_is_a_success_the_release_app_marked_on_a_deployment_of_the_commit`, `adapters/deployments.py`; mutant: "a success another account marked serves" |
| A family has an eval word only where the set the gate judged at the commit is of its Intent | `tests/test_release_step.py::Evidence.test_each_completed_run_of_the_release_counts_once_newest_first_up_to_the_bar`, `adapters/evidence.py`; mutant: "every family takes the gate's word" |
| Served is told by the release App's account id and type, on the Deployment and its status; a login tells no one | `tests/test_release_step.py::Evidence.test_served_is_a_success_the_release_app_marked_on_a_deployment_of_the_commit`, `adapters/deployments.py`; mutant: "an id of another type serves" |
| A list of Runs not answered is evidence not whole, not a stopped step | `tests/test_release_step.py::Evidence.test_evidence_not_read_whole_says_so`, `adapters/evidence.py`; mutant: "a list of Runs not answered stops the step" |
| The step's promotion reads the evidence once and moves `stable`, recording its Deployment to `factory-stable`; with no release account, it reads none and moves nothing | `tests/test_release_step.py::Step.test_a_promotion_moves_stable_on_nexts_evidence_and_records_its_deployment_there`, `tests/test_release_step.py::Step.test_a_promotion_with_no_stable_or_no_release_account_moves_nothing`, `release/move.py`; mutant: "a promotion reads no evidence" |
| The Limits' "no step reads the evidence yet, nor counts each Run once" is out of date: the step reads it, and each Run counts once | `tests/test_release_step.py::Step.test_a_promotion_moves_stable_on_nexts_evidence_and_records_its_deployment_there`, `tests/test_release.py::Promote.test_each_run_counts_once_by_its_run_id`, `release/move.py`; mutant: "a promotion moves next" |
| The dispatch gains promote and rollback-stable; a bare rollback stays on `next`. The Limits' "`release/move.py` still moves `next` alone" is out of date | `tests/test_release_step.py::Step.test_a_rollback_of_stable_reads_no_fact_and_moves_stable_back_alone`, `tests/test_release_workflow.py::Shape.test_the_dispatch_offers_each_command_the_step_runs_and_no_other`, `release/move.py`; mutant: "a rollback of stable moves next" |
