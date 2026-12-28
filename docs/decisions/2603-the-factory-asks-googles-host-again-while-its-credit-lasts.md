# 2603. The Factory asks Google's host again while its credit lasts

Status: accepted. Replaces `docs/decisions/2500-the-factory-stops-asking-googles-host-to-save-its-credit.md`. 2026-12-28, the Maintainer; issue 2602. Decision 2293's configuration, at the effort pull request 2364 tuned, and decision 2322's Worst case row stand again. Extends decision 2512.

## Decision

The shipped configuration names the reader on Google's host again, and asks it until that host's credit is spent.

| What | Decided |
|---|---|
| Configuration | `config/harness.json` names the reader under `advisory` and its block under `readers`, as before the pause, at medium effort in both slots |
| Worst case | The four readers' caps, $4.78, $2.04, $2.04 for the reader on Google's host, and $1.139995. Sum $9.999995, under the Run's $10 (decision 2322) |
| The credit's end | Nothing is paid past the credit, the Maintainer's word of 2026-12-24. A spent credit is `no_credit`, asked once, with no fallback (decision 2365) |
| Off between cuts | The repo variable `FACTORY_ADVISORY_OFF`, naming the reader by its configured name, switches it off with no configuration change and no Release (decisions 2512, 2520, 2527) |
| A pause again | The variable first, set only while the served Release configures the reader, since a name no reader has switches every reader off. A configuration change, which clears the variable too, only on the Maintainer's word |
| Takes effect | Once a Release carries it |

Limits: no check holds how much credit is left, nor that the host bills nothing past it; a watch of the balance, and the variable the Maintainer sets, are the stop. The host's spent-credit shape is still unseen, so its 429 stays `rate_limited` (decision 2365). A repo admin who is not the Maintainer can set the variable, and a malformed one switches every reader off (decision 2512). Each Run in flight counts about $10 against the day again (decision 2322).

## Why

The Maintainer ruled on 2026-12-28: "We still have [credit] on the API key. Let's re-enable it in the Factory." About $99 of the credit is left, and the desk's reads on that host end with their subscription that day. Without this change, no review reads on that host at all. Keeping the reader configured but held off by the variable as its standing state was rejected: a malformed or cleared variable would then decide the spend.

## Boundaries

| Boundary | Check |
|---|---|
| The shipped readers fit the Run's ceiling, and one on Google's host is asked as configured | `tests/test_advise.py::Advise.test_a_runs_readers_are_asked_in_order_while_their_worst_cases_fit_its_ceiling`, `tests/test_advise.py::Advise.test_the_shipped_readers_fit_the_runs_ceiling_and_each_on_googles_host_is_asked_as_configured`, `harness/advise.py`; mutant: "a reader past the Run's ceiling is asked" |
| The worst case is no less than the shipped readers' caps let one Run cost | `tests/test_tools.py::Repo.test_a_reader_is_an_advisory_lens_and_the_days_ceiling_has_no_default`, `tools/check_examples.py`; mutant: "the worst case may be under what a read may cost" |
| A spent credit is asked once and never waited for | `tests/test_advise.py::Advise.test_a_spent_credit_is_failed_after_one_ask_and_never_waited_for`, `harness/advise.py`; mutant: "a spent credit is waited for and asked again" |
| A reader the variable switches off is refused before anything is sent | `tests/test_advise.py::Advise.test_a_reader_switched_off_is_refused_before_anything_is_sent`, `harness/advise.py`; mutant: "a reader switched off is asked" |
| The variable names only configured readers, once each | `tests/test_controller.py::Advisory.test_the_off_variable_names_only_configured_readers_once_each`, `controller/advisory.py`; mutant: "an off variable may name a reader twice" |
| A change to `config/harness.json` waits for a person | `tests/test_decide.py::TheFactorysOwnRules.test_a_change_to_a_model_lenss_own_input_waits_for_a_person`, `kernel/derive.py`; mutant: "a change to a model Lens's input waits for nobody" |
