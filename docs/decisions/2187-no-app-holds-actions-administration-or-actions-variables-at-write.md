# 2187. No App holds actions, administration or actions variables at write

Status: accepted. 2026-12-18, the Solution Architect; issue 2112. Extends decision 2113, which stands as it is.

## Decision

No Factory App holds `actions`, `administration` or `actions_variables` at write, the release App included. Each may be held at read. `READ_ONLY` in `tools/check_apps.py` names the three and says what each does at write.

Limits: the check reads the Apps `config/apps.json` names, and what trial P-39 recorded GitHub granted them. It does not hold:
- any other installation, such as the org's other Apps, several of which hold `actions: write` on every repo;
- a workflow token: every job named `pass`, `wake` or `lane` holds `actions: write` (`tools/check_workflows.py`);
- the machine user's token, or a person with write;
- the release App's `contents` and `workflows` at write, which can push a workflow whose own token holds `actions: write`. Only its key, kept in the job the Maintainer alone dispatches (decision 2113), holds that;
- `pull_requests` at write, whose close and reopen re-runs a pull request's workflows and cancels one in flight; nor `checks` at write, whose re-request may re-run a suite, untried.

## Why

An App with `actions` at write could re-run or cancel the Factory's runs, change their artifacts, and dispatch a workflow that has no dispatcher gate. With `administration` at write it could change the repo's settings and rulesets. With `actions_variables` at write it could clear the Pause or set the release switch. No App needs any of these: each reads runs, settings or the Pause, and no more. Issue 1955 and issue 2074 refused the last two with no record of their own; this one records all three.

## Boundaries

| Boundary | Check |
|---|---|
| No App holds `actions` at write; any may at read | `tools/check_apps.py`, `tests/test_tools.py::Apps.test_no_app_may_hold_actions_at_write_and_any_may_at_read`; mutant: "an App may hold actions at write" |
| No App holds `administration` at write; any may at read | `tools/check_apps.py`, `tests/test_tools.py::Apps.test_no_app_may_hold_administration_at_write_and_any_may_at_read`; mutant: "an App may hold administration at write" |
| No App holds `actions_variables` at write; any may at read | `tools/check_apps.py`, `tests/test_tools.py::Apps.test_no_app_may_hold_actions_variables_at_write_and_any_may_at_read`; mutant: "an App may hold actions_variables at write" |
