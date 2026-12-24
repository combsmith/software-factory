# 0000. The Factory stops asking Google's host once its credit is spent

Status: accepted. 2026-12-24, the Maintainer, issue 2497. Extends decision 1893; amends decision 2293's Decision and decision 2322's Worst case row.

## Decision

The shipped configuration names no reader on Google's host while that host's credit is spent. The desk reads with it instead.

| What | Decided |
|---|---|
| Configuration | `config/harness.json` drops the reader from `advisory` and its block from `readers`, since `tools/check_examples.py` refuses a block not named under `advisory` |
| Worst case | Astra $4.78, `kimi` $2.04, `kimiazure` $1.139995. Sum $7.959995, under the Run's $10 |
| Kept | The host family, its key in the advise step and the workflow, and the schema's host (decision 1893) |
| Return | A configuration change on the Maintainer's word, with the worst case raised again, and then a Release |

Limits: no check knows whether a credit is spent. The change takes effect only once a Release carries it.

## Why

The Maintainer ruled on 2026-12-24 that once the Google key's credit is spent, its read falls back to the desk. A spent credit fails every ask (decision 2365), so each Run would ask, fail and count that ask at the worst case (decision 1939). Leaving the block configured was rejected: the check refuses a block outside `advisory`. The worst case is lowered so that an unknown read counts at what the readers left may cost.

## Boundaries

| Boundary | Check |
|---|---|
| A reader block not named under `advisory` is refused | `tests/test_tools.py::Repo.test_a_reader_is_an_advisory_lens_and_the_days_ceiling_has_no_default`, `tools/check_examples.py`; mutant: "a reader may be no advisory Lens" |
| The worst case is no less than the shipped readers' caps let one Run cost | `tests/test_tools.py::Repo.test_a_reader_is_an_advisory_lens_and_the_days_ceiling_has_no_default`, `tools/check_examples.py`; mutant: "the worst case may be under what a read may cost" |
