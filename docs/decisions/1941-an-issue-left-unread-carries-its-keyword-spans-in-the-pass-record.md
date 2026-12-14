# 1941. An issue left unread carries its keyword spans in the pass record

Status: accepted. The Solution Architect's ruling of 2026-12-14; issues 985 and 994. Extends decisions 1239 and 0186, ending 1239's limit of two skips in a row; issue 941 stays open.

## Decision

| What | Decided |
|---|---|
| The carry | A pass that leaves an issue out as `issue_budget`, `pull_moved` or `facts_unanswered` copies its keyword spans, as the records before gave them whole, onto that `left_out` entry as `spans`. Empty is a copy: first sight. |
| The read | A record whose one such entry holds `spans` is a base for that issue and adds nothing. With none, or two entries, it is passed over for that issue alone, and no first sight. |
| What still breaks | An issue left out as `not_facts` or `listed_twice`; an entry naming no item; `issue_apps_unreadable` after the base. |
| The bounds | 25 pull requests an entry, 8 spans each, 10,000 spans a record, in `left_out`'s order. An entry past one is written without `spans`. |
| A rollback | An earlier Release refuses a record holding `spans` until the last two hold none, as 1774 accepted. |

`carried` in `adapters/keyword_spans.py` and `left_entries` in `controller/pass_.py` hold the exact form. The Kernel is unchanged.

Limits:
- Neither record a base still breaks: older records, a carry dropped at a bound, records unread.
- A keyword added and removed, or a rival added, while the issue is unread, however long, is dated late or unseen: a merge may read done, not held.
- Two short lists, or a pass that served no issue, still break (issue 941).
- An outsider can force a break through a bound.
- The issue simulator writes none (issue 1457). `deferred_since` carries on `issue_budget` alone.

## Why

Spans read two records. With more open issues than two budgets read, about forty now and 1,000 planned (1826), every issue past them broke its chain each pass and called a person. 1774 built this carry for the deferral count; with `served_from` null nothing is rolled back. Rejected: reading more records, a bound that only moves; a store beside the records, state not derived.

## Boundaries

| Boundary | Check |
|---|---|
| An issue the budget skips on every pass at hand keeps its spans: a carried copy is a base as a whole read is | `tests/test_adapters.py::test_a_carried_copy_keeps_an_unread_issues_spans`, `adapters/keyword_spans.py`, mutant: "a copy of the spans is never a base" |
| A copy that is no list gives no time | `tests/test_adapters.py::test_a_carried_copy_keeps_an_unread_issues_spans`, `adapters/keyword_spans.py`, mutant: "a carried copy that is no list is read" |
| A pull request carried twice gives no time (Astra, Muse) | `tests/test_adapters.py::test_a_carried_copy_keeps_an_unread_issues_spans`, `adapters/keyword_spans.py`, mutant: "a pull request carried twice is read" |
| A record passed over still tells what its pass broke for every issue (Astra) | `tests/test_adapters.py::test_a_record_that_left_the_issue_out_by_its_budget_is_passed_over_for_it_alone`, `adapters/keyword_spans.py`, mutant: "a record passed over tells nothing its pass broke" |
| A record passed over beside one that names no issue is a break, not first sight (security) | `tests/test_adapters.py::test_a_record_that_left_the_issue_out_by_its_budget_is_passed_over_for_it_alone`, `adapters/keyword_spans.py`, mutant: "a skip beside a record that names no issue is first sight" |
| A record that left the issue out by the budget, a move or no answer carries or is passed over | `tests/test_adapters.py::test_a_record_that_left_the_issue_out_by_its_budget_is_passed_over_for_it_alone`, `controller/reads.py`, mutant: "an issue the budget left unread breaks the chain of spans" |
| A pass writes the copy on each such entry that names an issue | `tests/test_controller.py::Record.test_an_unread_issue_carries_its_keyword_spans`, `controller/pass_.py`, mutant: "an issue left unread carries no spans" |
| A pass whose records before were unread writes none, not an empty copy | `tests/test_controller.py::Record.test_an_unread_issue_carries_its_keyword_spans`, `controller/pass_.py`, mutant: "records before that were unread carry an empty copy" |
| An entry carries 25 pull requests of 8 spans and no more | `tests/test_controller.py::Record.test_carried_keyword_spans_are_bounded`, `controller/pass_.py`, mutant: "an entry carries any number of pull requests' spans" |
| A record carries 10,000 spans and no more | `tests/test_controller.py::Record.test_carried_keyword_spans_are_bounded`, `controller/pass_.py`, mutant: "a record carries any number of spans" |
| The schema refuses a carried pull request's property not named | `tests/test_controller.py::Record.test_carried_keyword_spans_are_bounded`, `schemas/pass.schema.json`, mutant: "a carried pull request may hold more than its spans" |
