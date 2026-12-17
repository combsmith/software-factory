# 0000. A release is dispatched by the Maintainer's account alone, on a first attempt

Status: accepted. 2026-12-17, the Solution Architect; issue 2095. Extends decision 0076, which stands as it is.

## Decision

| What | Decided |
|---|---|
| Who dispatches | The release job runs on a `workflow_dispatch` only when `github.actor_id` is the Maintainer's account's id, `accounts.maintainer.id` in `config/controller.json`. This is an allow-list of one id, never a refusal of the workflow's own token, which would pass the machine user and any App later granted `actions: write` |
| The Pause and the switch | A dispatch reads neither `FACTORY_PAUSED` nor `FACTORY_RELEASE_AUTO`, for any command, so a rollback needs no exemption. The schedule's branch names its own event and reads both, as decision 0076 has it |
| A re-run | The job runs on a first attempt alone. A re-run keeps the dispatcher's id (`docs/standards/shims.md`), so a token with `actions: write` could otherwise re-run a past dispatch. The Maintainer dispatches again in place of a re-run |
| The check | `release_problems` fills `RELEASE_IF` with the configured id. If the configuration names none, no `.github/workflows/release.yml` is right |

## Why

Decision 0076 runs the workflow "on the Maintainer's dispatch", but no check held who dispatched. Four workflows hold a token with `actions: write`, so a Factory run could start a cut or a move that skips the switch and the Pause. The Run's shim is held to its dispatcher's id and a first attempt in the same way (decisions 0055 and 0128). A cut or a rollback under a Pause stays the Maintainer's, as decision 0198 and the skill `cut-a-release` have it. Design I-7 does not list a move of `next` among what a Pause stops.

Limits: a second person who cuts needs a change to the configuration and to the file. That a cut waits under a Pause stays a practice of the skill, held by no check. Whether an App may hold `actions` at write is another issue's, for `tools/check_apps.py`.

## Boundaries

| Boundary | Check |
|---|---|
| A dispatch by any account, or by the workflow's own token, is refused | `tools/check_workflows.py`, `tests/test_release_workflow.py::test_each_counter_example_is_refused_for_its_one_fault`; mutant: "a dispatch by any account passes" |
| A re-run is refused | `tools/check_workflows.py`, `tests/test_release_workflow.py::test_each_counter_example_is_refused_for_its_one_fault`; mutant: "a re-run of a release passes" |
| A refused dispatch reaches no schedule | `tools/check_workflows.py`, `tests/test_release_workflow.py::test_each_counter_example_is_refused_for_its_one_fault`; mutant: "a refused dispatch reaches the schedule's branch" |
| The id is the configured Maintainer's | `tools/check_workflows.py`, `tests/test_release_workflow.py::test_the_live_file_is_the_shape_and_keeps_every_other_rule`, `tests/test_release_workflow.py::test_the_dispatcher_is_the_maintainer_the_configuration_names`; mutant: "the release's dispatcher is the workflow's own token" |
| The check reads the configuration of the repo it checks, and one that names no Maintainer refuses any file | `tools/check_workflows.py`, `tests/test_release_workflow.py::test_the_dispatcher_is_the_maintainer_the_configuration_names`; mutant: "the release is checked against no configuration of its own" |
