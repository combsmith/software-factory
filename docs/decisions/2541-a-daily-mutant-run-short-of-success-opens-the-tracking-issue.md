# 2541. A daily mutant run short of success opens the tracking issue

Status: accepted. 2026-12-26, the Solution Architect's ruling on issue 2531. Amends decision 1618; lifts Limit 1 of decision 2532.

## Decision

Each pass reads the latest completed scheduled run of `.github/workflows/mutants-daily.yml` on main, by `adapters/daily.py`. Short of a success, it raises an alert, which decision 0056's tracking issue reports with the Maintainer assigned.

| What | Decided |
|---|---|
| Red | Every conclusion but `success` raises one alert, `mutants_daily_failed`: a cancelled, skipped or timed-out run shows nothing about survivors |
| Unread | A list not answered, or naming no run, raises `mutants_daily_unread` on every pass, even before the schedule's first run on main |
| No pause | Both are alerts alone: a red mutant day stops no dispatch, as with issues 2382 and 2504 |
| Clearing | The alert is derived at each pass, so the next green run clears it and decision 0056 closes the issue |

`controller/health.py` holds the causes, `controller/pass_.py` the form of the read.

Limits:
- A schedule that stopped after a green run is not yet held: the pass reads that run as current (issue 2538).
- Decision 0056's two costs apply: a cause added to an open issue edits its body, which notifies no one; a red day then a green one before he looks leaves only the closed issue and the red run.

## Why

GitHub sends a scheduled run's failure notice only to whoever last edited the schedule (decision 0106), and that is `github-merge-queue[bot]`, so a survivor reached no one. The tracking issue is the one route the Factory already holds to a person. Only `success` shows that every mutant ran on main's head and none survived, so every other word fails closed. One cause, not one per word, since the Maintainer opens the run either way.

## Boundaries

| Boundary | Check |
|---|---|
| A daily run short of success raises its alert and no pause | `tests/test_controller.py::Record.test_a_daily_run_short_of_success_raises_an_alert_and_no_pause`, `controller/health.py`; mutant: "only a failed daily run is red" |
| An unread daily run raises its own alert on every pass | `tests/test_controller.py::Record.test_a_daily_run_short_of_success_raises_an_alert_and_no_pause`, `controller/health.py`; mutant: "an unread daily run raises no alert" |
| A read the entry never handed, or in another form, is unread | `tests/test_controller.py::Record.test_a_daily_run_short_of_success_raises_an_alert_and_no_pause`, `controller/pass_.py`; mutant: "a daily read in another form counts as a success" |
| The entry hands the pass the daily run as read | `tests/test_controller.py::Entry.test_the_entry_hands_the_pass_the_daily_run_as_read`, `controller/__main__.py`; mutant: "the entry hands the pass no read of the daily run" |
