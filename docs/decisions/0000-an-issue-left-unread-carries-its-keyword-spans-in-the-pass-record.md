# 0000. An issue left unread carries its keyword spans in the pass record

Status: accepted. The Solution Architect's ruling of 2026-12-14; issues 985 and 994. Extends decisions 1239 and 0186, ending 1239's limit of two skips in a row; issue 941 stays open.

## Decision

| What | Decided |
|---|---|
| The carry | A pass that leaves an issue out as `issue_budget`, `pull_moved` or `facts_unanswered` copies its keyword spans, as the records before gave them whole, onto that `left_out` entry as `spans`. Empty is a copy: first sight. |
| The read | A record whose one such entry holds `spans` is a base for that issue and adds nothing. With none, or two entries, it is passed over for that issue alone. |
| What still breaks | An issue left out as `not_facts` or `listed_twice`; an entry naming no item; `issue_apps_unreadable` after the base. |
| The bounds | 25 pull requests an entry, 8 spans each, 10,000 spans a record, in `left_out`'s order. An entry past one is written without `spans`. |
| A rollback | An earlier Release refuses a record holding `spans` until the last two hold none, as 1774 accepted. |

`carried` in `adapters/keyword_spans.py` and `left_entries` in `controller/pass_.py` hold the exact form. The Kernel is unchanged.

Limits:
- Neither record at hand a base still breaks: older records, a carry dropped at a bound, records unread.
- A keyword added and removed, or a rival added, while the issue is unread is dated late or unseen.
- Two short lists, or a pass that served no issue, still break (issue 941).
- An outsider can force a break through a bound.
- The issue simulator writes none (issue 1457). `deferred_since` carries on `issue_budget` alone.

## Why

Spans read two records. With more open issues than two budgets read, about forty now and 1,000 planned (1826), every issue past them broke its chain each pass and called a person. A pass that left an issue half read broke it too. 1774 built this carry for the deferral count; with `served_from` null nothing is rolled back. Rejected: reading more records, a bound that only moves; a store beside the records, state not derived.

## Boundaries

| Boundary | Check |
|---|---|
| An issue the budget skips on every pass at hand keeps its spans: a carried copy is a base as a whole read is | `tests/test_adapters.py::test_an_issue_left_unread_keeps_its_spans_through_the_copy_its_record_carries`, `adapters/keyword_spans.py`, mutant: "a copy of the spans is never a base" |
| A copy holding no span is a base still: the issue's first sight | `tests/test_adapters.py::test_an_issue_left_unread_keeps_its_spans_through_the_copy_its_record_carries`, `adapters/keyword_spans.py`, mutant: "a copy with no span is no base" |
| The newest base wins: a whole read older than a copy is not read in its place | `tests/test_adapters.py::test_an_issue_left_unread_keeps_its_spans_through_the_copy_its_record_carries`, `adapters/keyword_spans.py`, mutant: "a whole record older than a copy is the base" |
| The record that carries a copy adds nothing of its own to it | `tests/test_adapters.py::test_an_issue_left_unread_keeps_its_spans_through_the_copy_its_record_carries`, `adapters/keyword_spans.py`, mutant: "the record that carries a copy counts itself" |
| Two entries for the issue in one record are never a base | `tests/test_adapters.py::test_an_issue_left_unread_keeps_its_spans_through_the_copy_its_record_carries`, `adapters/keyword_spans.py`, mutant: "two entries for the issue are a base" |
| A copy that is no list breaks the chain | `tests/test_adapters.py::test_an_issue_left_unread_keeps_its_spans_through_the_copy_its_record_carries`, `adapters/keyword_spans.py`, mutant: "a carried copy that is no list is read" |
| A record that left the issue out by the budget carries or is passed over, and never breaks | `tests/test_adapters.py::test_a_record_that_left_the_issue_out_by_its_budget_is_passed_over_for_it_alone`, `controller/reads.py`, mutant: "an issue the budget left unread breaks the chain of spans" |
| So does one whose issue moved while it was read | `tests/test_adapters.py::test_a_record_that_left_the_issue_out_by_its_budget_is_passed_over_for_it_alone`, `controller/reads.py`, mutant: "an issue that moved while it was read breaks the chain of spans" |
| So does one GitHub did not answer for | `tests/test_adapters.py::test_a_record_that_left_the_issue_out_by_its_budget_is_passed_over_for_it_alone`, `controller/reads.py`, mutant: "an issue GitHub did not answer for breaks the chain of spans" |
| A pass writes the copy on each such entry that names an issue | `tests/test_controller.py::Record.test_an_issue_left_unread_carries_the_keyword_spans_the_records_before_gave`, `controller/pass_.py`, mutant: "an issue left unread carries no spans" |
| A pull request left out carries none | `tests/test_controller.py::Record.test_an_issue_left_unread_carries_the_keyword_spans_the_records_before_gave`, `controller/pass_.py`, mutant: "a pull request left out carries spans" |
| An issue left out as `not_facts` or `listed_twice` carries none | `tests/test_controller.py::Record.test_an_issue_left_unread_carries_the_keyword_spans_the_records_before_gave`, `controller/pass_.py`, mutant: "an issue left out for a fault of its facts carries spans" |
| A pass whose records before were unread writes none, not an empty copy | `tests/test_controller.py::Record.test_an_issue_left_unread_carries_the_keyword_spans_the_records_before_gave`, `controller/pass_.py`, mutant: "records before that were unread carry an empty copy" |
| A chain already broken writes none | `tests/test_controller.py::Record.test_an_issue_left_unread_carries_the_keyword_spans_the_records_before_gave`, `controller/pass_.py`, mutant: "a broken chain carries its spans" |
| An entry carries 25 pull requests and not 26 | `tests/test_controller.py::Record.test_the_keyword_spans_a_pass_record_carries_are_bounded`, `controller/pass_.py`, mutant: "an entry carries any number of pull requests' spans" |
| An entry of exactly 25 is carried | `tests/test_controller.py::Record.test_the_keyword_spans_a_pass_record_carries_are_bounded`, `controller/pass_.py`, mutant: "an entry of 25 pull requests carries none" |
| A pull request's copy holds 8 spans and not 9 | `tests/test_controller.py::Record.test_the_keyword_spans_a_pass_record_carries_are_bounded`, `controller/pass_.py`, mutant: "a pull request's copy carries any number of spans" |
| A copy of exactly 8 spans is carried | `tests/test_controller.py::Record.test_the_keyword_spans_a_pass_record_carries_are_bounded`, `controller/pass_.py`, mutant: "a pull request's copy of 8 spans is not carried" |
| A record carries 10,000 spans and no more | `tests/test_controller.py::Record.test_the_keyword_spans_a_pass_record_carries_are_bounded`, `controller/pass_.py`, mutant: "a record carries any number of spans" |
| The entry that fills the record's room exactly is carried | `tests/test_controller.py::Record.test_the_keyword_spans_a_pass_record_carries_are_bounded`, `controller/pass_.py`, mutant: "a record's last span of room is not given" |
| The room is the record's, counted down in `left_out`'s order | `tests/test_controller.py::Record.test_the_keyword_spans_a_pass_record_carries_are_bounded`, `controller/pass_.py`, mutant: "each entry is given the whole record's room" |
| The schema refuses an entry of 26 pull requests | `tests/test_controller.py::Record.test_the_keyword_spans_a_pass_record_carries_are_bounded`, `examples/invalid/pass.a-skipped-issue-carrying-26-pull-requests-spans.json`, `schemas/pass.schema.json`, mutant: "a left-out entry may carry any number of pull requests' spans" |
| The schema refuses 9 spans to a pull request | `tests/test_controller.py::Record.test_the_keyword_spans_a_pass_record_carries_are_bounded`, `schemas/pass.schema.json`, mutant: "a carried pull request may hold any number of spans" |
| The schema refuses a carried pull request with no span | `tests/test_controller.py::Record.test_the_keyword_spans_a_pass_record_carries_are_bounded`, `schemas/pass.schema.json`, mutant: "a carried pull request may hold no span" |
| The schema refuses a span without its end, or a property not named | `tests/test_controller.py::Record.test_the_keyword_spans_a_pass_record_carries_are_bounded`, `examples/invalid/pass.a-skipped-issues-span-without-its-end.json`, `schemas/pass.schema.json`, mutant: "a carried pull request may hold more than its spans" |
| The schema refuses a carried pull request without its spans | `tests/test_controller.py::Record.test_the_keyword_spans_a_pass_record_carries_are_bounded`, `schemas/pass.schema.json`, mutant: "a carried pull request may come without its spans" |
