# 2113. A release is dispatched by the Maintainer alone, on a first attempt

Status: accepted. 2026-12-17, the Solution Architect; issue 2095. Extends decision 0076, which stands as it is.

## Decision

| What | Decided |
|---|---|
| Who dispatches | A `workflow_dispatch` runs the job only when `github.actor_id` is `accounts.maintainer.id` in `config/controller.json`: an allow-list of one id, never a refusal of the workflow's own token, which would pass the machine user and any App granted `actions: write` |
| The Pause and the switch | A dispatch reads neither, for any command, so a rollback needs no exemption. The schedule's branch names its own event and reads both (decision 0076) |
| A re-run | Refused: the job runs on a first attempt alone, as a re-run keeps the dispatcher's id (`docs/standards/shims.md`). The Maintainer dispatches again |
| The check | `release_problems` fills `RELEASE_IF` with the configured id. A configuration that cannot be read, names no positive id, or gives the Maintainer another account's id, makes no `.github/workflows/release.yml` right |

## Why

Decision 0076 runs the workflow on the Maintainer's dispatch, and no check held it. Several Factory jobs hold `actions: write`, so a run could start a cut or a move past the switch and the Pause. The Run's shim is held the same way (decisions 0058 and 0157). A cut or a rollback under a Pause stays the Maintainer's (decision 0198).

Limits: `github.actor_id` names the account, not the credential acting for it. A session or App user token acting as the Maintainer with `actions: write` passes, Pause or none; only the skill holds that, and issue 2114 asks the identity hook to refuse it. A re-run of a run from before this merged reads that run's own file until its window ends. A dispatch at another ref reaches no environment: its deployment branch is `main` alone. Whether an App may hold `actions` at write is issue 2112's.

## Boundaries

| Boundary | Check |
|---|---|
| A dispatch by any account, or by the workflow's own token, is refused | `tools/check_workflows.py`, `tests/test_release_workflow.py::test_each_counter_example_is_refused_for_its_one_fault`; mutant: "a dispatch by any account passes" |
| A session's dispatch, by gh workflow run or a gh api POST, is refused by the identity hook, whoever the account (issue 2114) | `tools/hooks/identity.py`, `tests/test_hooks.py::test_a_session_never_dispatches_the_release_workflow_whoever_it_is`; mutant: "a session's dispatch of the release passes" |
| A re-run is refused | `tools/check_workflows.py`, `tests/test_release_workflow.py::test_each_counter_example_is_refused_for_its_one_fault`; mutant: "a re-run of a release passes" |
| A refused dispatch reaches no schedule | `tools/check_workflows.py`, `tests/test_release_workflow.py::test_each_counter_example_is_refused_for_its_one_fault`; mutant: "a refused dispatch reaches the schedule's branch" |
| The id is the configured Maintainer's | `tools/check_workflows.py`, `tests/test_release_workflow.py::test_the_live_file_is_the_shape_and_keeps_every_other_rule`, `tests/test_release_workflow.py::test_the_dispatcher_is_the_maintainer_the_configuration_names`; mutant: "the release's dispatcher is the workflow's own token" |
| The check reads the configuration of the repo it checks | `tools/check_workflows.py`, `tests/test_release_workflow.py::test_the_dispatcher_is_the_maintainer_the_configuration_names`; mutant: "the release is checked against no configuration of its own" |
| A configuration that cannot be read, or names no Maintainer, refuses any file | `tools/check_workflows.py`, `tests/test_release_workflow.py::test_the_dispatcher_is_the_maintainer_the_configuration_names`; mutant: "a configuration that names no Maintainer passes the release" |
| An id of no account refuses any file | `tools/check_workflows.py`, `tests/test_release_workflow.py::test_the_dispatcher_is_the_maintainer_the_configuration_names`; mutant: "an id of no account is the release's Maintainer" |
| The Maintainer given another account's id refuses any file | `tools/check_workflows.py`, `tests/test_release_workflow.py::test_the_dispatcher_is_the_maintainer_the_configuration_names`; mutant: "the release's Maintainer may have another account's id" |
| A Lens's id, in the list of Lenses, is another account's | `tools/check_workflows.py`, `tests/test_release_workflow.py::test_the_dispatcher_is_the_maintainer_the_configuration_names`; mutant: "a list of accounts is not read for the release's Maintainer" |
| A Role's id, in the dict of Roles, is another account's | `tools/check_workflows.py`, `tests/test_release_workflow.py::test_the_dispatcher_is_the_maintainer_the_configuration_names`; mutant: "a dict of accounts is not read for the release's Maintainer" |
