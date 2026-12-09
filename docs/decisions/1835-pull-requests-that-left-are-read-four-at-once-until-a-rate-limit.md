# 1835. Pull requests that left are read four at once until a rate limit

Status: accepted. Replaces `docs/decisions/1775-pull-requests-that-left-are-read-four-at-once-their-reads-never-thinned.md`. 2026-12-08, the Solution Architect on issue 1025, part 1, and the Factory Builder on issue 1747. Amends decision 1138.

## Decision

| What | Decided |
|---|---|
| What is read at once | The writes of pull requests newly left and gone, in `controller/__main__.py::writes_seen`, through 1138's pool of four. The open pull requests' writes and the issues' stay one at a time. |
| Its rules | 1138's: kept in the listed order, each thread timing its own reads. |
| A rate limit | Leaves that pull request short and owed to the next pass, as a read not answered is, even where its read went on. |
| After one | Once any read after the pass's wait has met a rate limit, the snapshots', the issue list's, an open pull request's or these, no later read of the pass begins in a thread. |
| What is still read | Every pull request that left, on every pass, until the window passes its leaving (decisions 0061 and 0241, issue 787). |
| Held | Stopping or thinning these reads, until a whole pass's 90th percentile passes 360 seconds. `seen_gone`'s logged seconds add up each thread's time (1138), so they measure no wall time. |
| 1138's rows | This holds its rows "What is read at once" and "A rate limit" for these reads, and the deferred half of "Rejected and deferred"; its rejection stands. |

Limits: a rate limit makes the later reads serial, never fewer; one met before the pass's wait is not carried; the next pass begins at four again.

## Why

`seen_gone` reached a 90th percentile of about 66 seconds, about 3.4 seconds for each pull request that left. Reading four at once should bring it to about 20 seconds, with the same requests an hour. Carrying the findings of unread ones was rejected for now: it weakens the one detective control over a stolen credential. Under 1775 a limit met earlier in the pass did not reach these reads, so a pass that had met one still began four at a time and spent what was left of its token's budget faster. One list of the limits the pass met now reaches every pool.

## Boundaries

| Boundary | Check |
|---|---|
| Pull requests that left are read up to four at once, the result that of a one-at-a-time read | `tests/test_controller.py::test_the_pull_requests_that_left_are_read_four_at_once_and_kept_in_the_listed_order`, `controller/__main__.py`, mutant: "the pull requests that left are read one at a time" |
| Their parts are kept in the listed order | `tests/test_controller.py::test_the_pull_requests_that_left_are_read_four_at_once_and_kept_in_the_listed_order`, `controller/__main__.py`, mutant: "a part that left is kept in the order its read ends" |
| A rate limit leaves that one short and owed, and reconciliation short | `tests/test_controller.py::test_the_pull_requests_that_left_are_read_four_at_once_and_kept_in_the_listed_order`, `controller/__main__.py`, mutant: "a rate limit on a pull request that left is an answer" |
| No read begins in a thread after a rate limit | `tests/test_controller.py::test_the_pull_requests_that_left_are_read_four_at_once_and_kept_in_the_listed_order`, `controller/__main__.py`, mutant: "a read begins in a thread after a rate limit" |
| A rate limit any read of the pass met before begins no later read in a thread, a snapshot's too | `tests/test_controller.py::test_a_rate_limit_any_read_of_the_pass_meets_keeps_its_later_reads_out_of_threads`, `controller/__main__.py`, mutant: "a read of the pass tells no rate limit" |
