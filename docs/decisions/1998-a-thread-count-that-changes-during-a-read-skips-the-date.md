# 1998. A thread count that changes during a read skips the date

Status: accepted. 2026-12-15, the Solution Architect; issue 1676. Extends decision 1994, which stands as it is.

## Decision

| What | Decided |
|---|---|
| A count that changes | Threads counted apart between pages skip the date, even where a person adds a thread during each read. |
| Not found | A GraphQL error that says not found stays transient. A moved repo fails the item's other reads anyway, and a token without access is the Maintainer's to fix. |
| A short last page | A last page short of its count stays transient until a trial shows such a gap. |

`adapters/closed.py` `places` holds the exact form. Limits: a person who adds a thread on every run to a closed item of over 100 threads holds its date until the records expire. So does a repo moved or deleted, or a short page that lasts.

## Why

The security read of pull request 1998 found three ways a lasting fault could skip a date. Settling any of them would write `unreadable` for good after a passing race or a credential fault. Each hold needs a repo's owner, a person acting on every run, or a gap no read has shown. Settling them was rejected until one is seen.

## Boundaries

| Boundary | Check |
|---|---|
| Threads counted apart between pages skip the date | `tests/test_adapters.py::Closed.test_threads_places_that_may_yet_be_read_whole_skip_the_date`, `adapters/closed.py`; mutant: "a page's count that changes is read" |
