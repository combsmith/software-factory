# 9999. The seen port reads a left pull request's check runs to ten pages

Status: accepted. 2026-12-02, the Factory Builder; issue 1440. Extends record 1151.

## Decision

The seen port reads the check runs on the head of a pull request that left a hundred to a page, to ten pages, as record 1151 bounds its other lists. The read is whole only when every run GitHub counted was read, each page gave the same count, every page but the last was full, and each run came once, by a readable id. A list past ten pages, a page not answered, or a count that cannot be read leaves what was seen short; the runs read are still seen.

`_check_runs` in `adapters/seen.py` holds the exact form.

Limits:
- A head with more than a thousand check runs always reads short.
- A run that changes between two pages but keeps its id and the count is not seen as changed.
- It reads GitHub's default list, the latest run of each name, as before: a run a later one of its name replaced is not seen (issue 1443).
- A list that changes between pages is caught only while GitHub lists runs newest first, as it did on pull request 1436's head.
- GitHub lists the runs of a head's latest 1,000 check suites only, so an older suite's runs are not seen.

## Why

The port read one page and counted the read whole only below a hundred. Pull request 1436 merged with 107 check runs on its head, from two verify runs on one head, so its reconciliation was short with nothing wrong. Issue 1314's added shards bring one run near 76, so a re-run crosses a hundred more often. Paging without a bound was rejected: any workflow or App with checks write can add runs to a head.

## Boundaries

| Boundary | Check |
|---|---|
| A left pull request's check runs: 99, 100, 101 and a thousand are whole; a thousand and one is short, and no eleventh page is asked | `tests/test_reconcile.py::SeenPort.test_a_left_items_check_runs_are_read_to_ten_pages`, `adapters/seen.py`, mutant: "a left item's check runs are read past ten pages" |
| A moved count, a run given twice, a short page or one not answered is short | `tests/test_reconcile.py::SeenPort.test_a_left_items_check_runs_are_read_to_ten_pages`, `adapters/seen.py`, mutant: "a left item's check runs given twice are whole" |
