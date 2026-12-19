# 2250. No App holds statuses at write, nor a need at write that is read-only

Status: accepted. 2026-12-19, the Solution Architect; issue 2221. Extends decision 2187, which stands as it is.

## Decision

No Factory App holds `statuses` at write; any may at read. `READ_ONLY` in `tools/check_apps.py` names it beside the three of decision 2187. The check also refuses a need that `config/apps.json` maps at write to any name in `READ_ONLY`.

Limits: the check covers only the Factory's Apps. It does not hold a workflow token or the machine user's token, as decision 2187 says.

## Why

An App holding `statuses` at write could post a commit status under a required check's name and stand in for a Lens's verdict.

## Boundaries

| Boundary | Check |
|---|---|
| No App holds `statuses` at write; any may at read | `tools/check_apps.py`, `tests/test_tools.py::Apps.test_no_app_may_hold_statuses_at_write_and_any_may_at_read`; mutant: "an App may hold statuses at write" |
| A need mapped at write to a name in `READ_ONLY` is refused | `tools/check_apps.py`, `tests/test_tools.py::Apps.test_a_need_mapped_at_write_to_a_permission_held_at_read_at_most_is_caught`; mutant: "a need may map at write to a permission held at read at most" |
