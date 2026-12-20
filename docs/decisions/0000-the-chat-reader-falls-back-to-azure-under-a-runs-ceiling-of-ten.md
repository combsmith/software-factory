# 0000. The chat reader falls back to Azure under a Run's ceiling of ten

Status: accepted. 2026-12-19, the Maintainer, issue 2287, part 3 of 3. Extends decisions 2294 and 2304, and amends decision 2288's Worst case row.

## Decision

The reader `kimiazure` stands in for `kimi` on Azure, and a Run's readers may cost $10 together, up from $9.

| What | Decided |
|---|---|
| Reader | `kimiazure`, `fallback_of` `kimi`, last in `advisory`: the Azure host, deployment and model `kimi` had before decision 2288, at its effort, prompt, time and share |
| Price | $2.30 input, $11.50 output a million tokens, as `kimi` was priced on Azure (decision 2293) |
| Ceiling | `advisory_ceiling_usd_per_run` 10, the Maintainer's word of 2026-12-19: "You can the ceiling to $10" |
| Trim | `kimiazure`'s output cap is 61,130 tokens, not 64,000, so that the sum fits $10. Every other reader is unchanged |
| Worst case | Astra $4.78, `kimi` $2.04, `carbon` $2.04, `kimiazure` 190,000 × 2.3 + 61,130 × 11.5 = $1.139995, each over a million. Sum $9.999995 |

The day's ceiling stays $50. Limits: an uncalled fallback still reserves its worst case against the Run's ceiling, so each Run in flight counts about $10 against the day.

## Why

A Bedrock outage left `kimi` silent for the Run (decision 2288); the fallback asks the same model on the Azure credit. At 64,000 tokens the sum is $10.033, past $10. The Maintainer allowed the ceiling to $10 and no further, so only the fallback's cap is lowered, by the least whole number of tokens.

## Boundaries

| Boundary | Check |
|---|---|
| A reader past the Run's ceiling is refused, budget; the shipped readers fit it | `tests/test_advise.py::Advise.test_a_runs_readers_are_asked_in_order_while_their_worst_cases_fit_its_ceiling`, `tests/test_advise.py::Advise.test_the_shipped_readers_fit_the_runs_ceiling_and_each_on_googles_host_is_asked_as_configured`, `harness/advise.py`; mutant: "a reader past the Run's ceiling is asked" |
| The worst case covers every reader's caps and prices | `tests/test_tools.py::Repo.test_a_reader_is_an_advisory_lens_and_the_days_ceiling_has_no_default`, `tools/check_examples.py`; mutant: "the worst case may be under what a read may cost" |
| The fallback stands after `kimi`, in another family, last of its lane | `tests/test_tools.py::Repo.test_a_fallback_stands_in_for_one_reader_before_it_of_another_family`, `tools/check_examples.py`; mutant: "a fallback may stand before a reader of its own lane" |
