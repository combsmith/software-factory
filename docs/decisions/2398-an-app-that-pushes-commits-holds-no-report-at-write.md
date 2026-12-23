# 2398. An App that pushes commits holds no report at write

Status: accepted. 2026-12-22, the Solution Architect; issue 2393. Extends decision 2187, which stands as it is.

## Decision

An App in `config/apps.json` that needs `effect:push_commits`, under any permission, holds none of `checks`, `statuses` or `deployments` at write. Each may be held at read. `REPORTS` in `tools/check_apps.py` names the three, as `guards/grant.py`'s `reported` reads them.

Limits: the rule reads what an App declares, not what its token can do. An App with `contents` at write under another need could still push at GitHub; `tools/check_writes.py` and where its key is kept hold that. The release App pushes no work branch, so it stays out. Whether a pusher may submit a review is left to its own issue.

## Why

`harness/push_loop.py` takes every App that `config/apps.json` lists for the Factory's own reporter (decision 0239). Since issue 1852 registered it, the qa-lead App, which pushes, is one of them. With a report at write it could pass its own push, and no Role judges its own work (decision 0025). The other choice, narrowing `own()` to the Apps that push nothing, would leave the grant to be read in two places.

## Boundaries

| Boundary | Check |
|---|---|
| An App that needs `effect:push_commits` holds none of `checks`, `statuses` or `deployments` at write; at read it passes | `tools/check_apps.py`, `tests/test_tools.py::Apps.test_an_app_that_pushes_commits_may_hold_no_report_at_write`; mutant: "an App that pushes may hold a report at write" |
