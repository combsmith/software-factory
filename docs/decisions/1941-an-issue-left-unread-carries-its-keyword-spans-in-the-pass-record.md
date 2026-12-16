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
| A rival keyword seen before three skips still holds the issue at a merge | `tests/test_adapters.py::test_a_merge_beside_a_rival_keyword_link_is_read_by_the_spans_the_pass_records_give`, `adapters/keyword_spans.py`, mutant: "a copy holds its pull requests without their spans" |
| A record passed over still tells what its pass broke for every issue (Astra) | `tests/test_adapters.py::test_a_record_that_left_the_issue_out_by_its_budget_is_passed_over_for_it_alone`, `adapters/keyword_spans.py`, mutant: "a record passed over tells nothing its pass broke" |
| A record passed over beside one that names no issue is a break, not first sight (security) | `tests/test_adapters.py::test_a_record_that_left_the_issue_out_by_its_budget_is_passed_over_for_it_alone`, `adapters/keyword_spans.py`, mutant: "a skip beside a record that names no issue is first sight" |
| A record that left the issue out by the budget, a move or no answer carries or is passed over | `tests/test_adapters.py::test_a_record_that_left_the_issue_out_by_its_budget_is_passed_over_for_it_alone`, `controller/reads.py`, mutant: "an issue the budget left unread breaks the chain of spans" |
| A pass writes the copy on each such entry that names an issue | `tests/test_controller.py::Record.test_an_unread_issue_carries_its_keyword_spans`, `controller/pass_.py`, mutant: "an issue left unread carries no spans" |
| A pass whose records before were unread writes none, not an empty copy | `tests/test_controller.py::Record.test_an_unread_issue_carries_its_keyword_spans`, `controller/pass_.py`, mutant: "records before that were unread carry an empty copy" |
| An entry carries 25 pull requests of 8 spans and no more | `tests/test_controller.py::Record.test_carried_keyword_spans_are_bounded`, `controller/pass_.py`, mutant: "an entry carries any number of pull requests' spans" |
| A record carries 10,000 spans and no more | `tests/test_controller.py::Record.test_carried_keyword_spans_are_bounded`, `controller/pass_.py`, mutant: "a record carries any number of spans" |
| The schema refuses a carried pull request's property not named | `tests/test_controller.py::Record.test_carried_keyword_spans_are_bounded`, `schemas/pass.schema.json`, mutant: "a carried pull request may hold more than its spans" |
| A copy that is no list gives no time | `tests/test_adapters.py::test_a_carried_copy_keeps_an_unread_issues_spans`, `adapters/keyword_spans.py`, mutant: "a carried copy that is no list is read" |
| A pull request carried twice gives no time | `tests/test_adapters.py::test_a_carried_copy_keeps_an_unread_issues_spans`, `adapters/keyword_spans.py`, mutant: "a pull request carried twice is read" |
| Two entries for the issue in one record are no base: the record is passed over | `tests/test_adapters.py::test_a_carried_copy_keeps_an_unread_issues_spans`, `adapters/keyword_spans.py`, mutant: "two entries for the issue are a base" |
| The record that carries a copy adds no span of its own | `tests/test_adapters.py::test_a_carried_copy_keeps_an_unread_issues_spans`, `adapters/keyword_spans.py`, mutant: "the record that carries a copy counts itself" |
| A copy with no span is a base: first sight | `tests/test_adapters.py::test_a_carried_copy_keeps_an_unread_issues_spans`, `adapters/keyword_spans.py`, mutant: "a copy with no span is no base" |
| A copy newer than a whole read is the base | `tests/test_adapters.py::test_a_carried_copy_keeps_an_unread_issues_spans`, `adapters/keyword_spans.py`, mutant: "a whole record older than a copy is the base" |
| An issue that moved while it was read carries or is passed over | `tests/test_adapters.py::test_a_record_that_left_the_issue_out_by_its_budget_is_passed_over_for_it_alone`, `controller/reads.py`, mutant: "an issue that moved while it was read breaks the chain of spans" |
| An issue GitHub did not answer for carries or is passed over | `tests/test_adapters.py::test_a_record_that_left_the_issue_out_by_its_budget_is_passed_over_for_it_alone`, `controller/reads.py`, mutant: "an issue GitHub did not answer for breaks the chain of spans" |
| A pull request left out carries no spans | `tests/test_controller.py::Record.test_an_unread_issue_carries_its_keyword_spans`, `controller/pass_.py`, mutant: "a pull request left out carries spans" |
| An issue left out for a fault of its facts carries no spans | `tests/test_controller.py::Record.test_an_unread_issue_carries_its_keyword_spans`, `controller/pass_.py`, mutant: "an issue left out for a fault of its facts carries spans" |
| A chain the records before broke carries no copy | `tests/test_controller.py::Record.test_an_unread_issue_carries_its_keyword_spans`, `controller/pass_.py`, mutant: "a broken chain carries its spans" |
| An entry of 25 pull requests still carries | `tests/test_controller.py::Record.test_carried_keyword_spans_are_bounded`, `controller/pass_.py`, mutant: "an entry of 25 pull requests carries none" |
| A pull request carries 8 spans and no more | `tests/test_controller.py::Record.test_carried_keyword_spans_are_bounded`, `controller/pass_.py`, mutant: "a pull request's copy carries any number of spans" |
| A pull request of 8 spans still carries | `tests/test_controller.py::Record.test_carried_keyword_spans_are_bounded`, `controller/pass_.py`, mutant: "a pull request's copy of 8 spans is not carried" |
| The record's last span of room is given | `tests/test_controller.py::Record.test_carried_keyword_spans_are_bounded`, `controller/pass_.py`, mutant: "a record's last span of room is not given" |
| Each entry has only the room the entries before it left | `tests/test_controller.py::Record.test_carried_keyword_spans_are_bounded`, `controller/pass_.py`, mutant: "each entry is given the whole record's room" |
| The room counts the spans each entry wrote, not the most it may | `tests/test_controller.py::Record.test_carried_keyword_spans_are_bounded`, `controller/pass_.py`, mutant: "each entry that carries is charged the most it may" |
| The schema refuses more than 25 pull requests on an entry | `tests/test_controller.py::Record.test_carried_keyword_spans_are_bounded`, `schemas/pass.schema.json`, mutant: "a left-out entry may carry any number of pull requests' spans" |
| The schema refuses more than 8 spans to a carried pull request | `tests/test_controller.py::Record.test_carried_keyword_spans_are_bounded`, `schemas/pass.schema.json`, mutant: "a carried pull request may hold any number of spans" |
| The schema refuses a carried pull request with no span | `tests/test_controller.py::Record.test_carried_keyword_spans_are_bounded`, `schemas/pass.schema.json`, mutant: "a carried pull request may hold no span" |
| The schema refuses a carried pull request without its spans | `tests/test_controller.py::Record.test_carried_keyword_spans_are_bounded`, `schemas/pass.schema.json`, mutant: "a carried pull request may come without its spans" |
| The schema refuses a carried pull request without its number | `tests/test_controller.py::Record.test_carried_keyword_spans_are_bounded`, `schemas/pass.schema.json`, mutant: "a carried pull request may come without its number" |
| The schema refuses a carried span without its end | `tests/test_controller.py::Record.test_carried_keyword_spans_are_bounded`, `schemas/pass.schema.json`, mutant: "a carried span may come without its end" |
| The schema refuses a carried span without its start | `tests/test_controller.py::Record.test_carried_keyword_spans_are_bounded`, `schemas/pass.schema.json`, mutant: "a carried span may come without its start" |
| The schema refuses a carried span's property not named | `tests/test_controller.py::Record.test_carried_keyword_spans_are_bounded`, `schemas/pass.schema.json`, mutant: "a carried span may carry more" |
