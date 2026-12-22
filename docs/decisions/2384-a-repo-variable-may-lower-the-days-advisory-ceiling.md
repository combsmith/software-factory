# 2384. A repo variable may lower the day's advisory ceiling

Status: accepted. 2026-12-22, the Solution Architect; issue 2381, "controller: the advisory day ceiling can only change with a new Release". Amends the Spend rows of decisions 0243 and 0224, which stand in all else.

## Decision

The repo variable `FACTORY_ADVISORY_CEILING_USD_PER_DAY` may lower `advisory_ceiling_usd_per_day` for the day, without a Release. It never raises it.

| What | Decided |
|---|---|
| Where | The variable of the repo the Controller runs for, read by its pass as the Pause is (`adapters/pause.py`); no org's variable counts |
| Unset | GitHub holds none: the configured figure holds |
| Set | Dollars, `(0\|[1-9][0-9]{0,4})(\.[0-9]{1,2})?`, at most 10000. The lesser of it and the configured figure holds; at 0 no reader is asked |
| Malformed or unreadable | Text in no such form, a refusal, another status, no answer or a bad body: no reader is asked, `advisory_ceiling_unreadable`. The configured figure never stands in |
| Record | The pass record's `advisory_ceiling` holds the configured figure, the variable's, the one applied and any code |

Limits:
- GitHub holds the variable to repo admin alone, so an admin who is not the Maintainer can lower the ceiling, to nought among other figures, as can a token decision 2187 does not hold, such as the org's other Apps' or the machine user's. Only the Factory's Apps are held from writing it.
- At nought, or unreadable, reviews run with no advisory read, and may be approved so; nothing raises an alert (issue 2382, "controller: an unreadable advisory ceiling stops every read with no alert").
- The per-Run ceiling, `advisory_ceiling_usd_per_run`, is not changed.

## Why

The Maintainer asked that the day's ceiling be easy to adjust, and a figure in `config/harness.json` changes only with a Release. A variable is changed in a minute, and lowering spend is safe, so only lowering is allowed. A variable that cannot be read could be any figure, so it fails closed.

## Boundaries

| Boundary | Check |
|---|---|
| The variable lowers the ceiling and never raises it | `tests/test_controller.py::Advisory.test_the_ceiling_variable_only_lowers_the_configured_ceiling`, `controller/advisory.py`; mutant: "the ceiling's variable raises the ceiling past the configured figure" |
| At 0 no reader is asked | `tests/test_controller.py::Advisory.test_the_ceiling_variable_only_lowers_the_configured_ceiling`, `controller/advisory.py`; mutant: "a ceiling variable of nought asks the readers" |
| A malformed variable asks no reader | `tests/test_controller.py::Advisory.test_the_ceiling_variable_only_lowers_the_configured_ceiling`, `controller/advisory.py`; mutant: "a malformed ceiling variable is read as the configured figure" |
| An unreadable variable asks no reader | `tests/test_controller.py::Advisory.test_the_ceiling_variable_only_lowers_the_configured_ceiling`, `controller/advisory.py`; mutant: "a ceiling variable that could not be read is read as one not set" |
| A pass handed no read asks no reader, and records both figures | `tests/test_controller.py::Record.test_the_pass_tells_reviews_by_the_ceiling_the_variable_lowers_and_records_both`, `schemas/pass.schema.json`, `controller/pass_.py`; mutant: "a pass handed no read of the ceiling's variable reads it as not set" |
| GitHub holding none is unset; any other answer but a value is unreadable | `tests/test_adapters.py::AdvisoryCeiling.test_a_ceiling_variable_github_holds_none_of_is_unset_and_one_set_is_its_text`, `tests/test_adapters.py::AdvisoryCeiling.test_a_ceiling_variable_refused_or_answered_otherwise_is_unreadable`, `adapters/pause.py`; mutant: "a ceiling variable GitHub holds none of is unreadable" |
| An unreadable variable raises an alert of its own, and no pause | `tests/test_controller.py::Record.test_an_unreadable_ceiling_variable_raises_an_alert_of_its_own_and_no_pause`, `controller/health.py`; mutant: "an unreadable ceiling variable raises no alert" |
