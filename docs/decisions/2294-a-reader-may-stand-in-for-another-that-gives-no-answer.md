# 2294. A reader may stand in for another that gives no answer

Status: accepted. 2026-12-19, the Solution Architect, issue 2287. Extends decisions 0224 and 1771. Amends by row 0224's What it is and What it is asked, 0243's Configuration, 1885's Turns and Shares, and 1881's Not due.

## Decision

A reader's `fallback_of` names the first reader it stands in for, and it is asked only when that one gives no answer.

| What | Decided |
|---|---|
| The pair | The first is a reader before it in `advisory`, of another host family, itself no fallback, and with no other fallback. The fallback is a Lens with its own Result. |
| Called on | The first's written Result of `transport`, `timed_out`, or `rate_limited` with its second ask spent. Never another reason, one added later included, nor none; never `no_key`. |
| Not called | Its Result is `incomplete`, reason `not_called`, no asks. |
| Time | It is its own family's lane's last, waiting at its turn for the first's Result. The first's turn leaves its share, so the first's lane and that share fit in WHOLE. |
| Cost | The worst case counts it as a reader; last in `advisory`, it is the first `budget`. Whose first is not due is not due, reserves nothing and is `not_called`. |
| What is owed | Issue 2287: part 2 builds `harness/advise.py` and adds its Boundary rows; part 3 adds the reader to `config/harness.json` and raises the worst case to cover it. |

## Why

The same model on another host may answer when the first host fails. Asked only on a fault that brought nothing back, the second credit is spent only when the first bought nothing; a refusal or an answer unread may have been billed already. `no_key` is no outage, and falling over would move spend unseen: spend routing, the Maintainer's to overturn.

Tradeoffs: one more neutral check a Run; an expired key silences its reader. A first that hangs with no deadline (1944) leaves the fallback `timed_out`, never asked while the first may still bill. Its worst case is reserved called or not, so a Run in flight counts more against the day (1881, 1939).

## Boundaries

| Boundary | Check |
|---|---|
| A fallback stands in for a reader before it in `advisory` | `tests/test_tools.py::Repo.test_a_fallback_stands_in_for_one_reader_before_it_of_another_family`, `tools/check_examples.py`; mutant: "a fallback may stand in for a reader after it" |
| A fallback stands in for a reader, not a name of nothing | `tests/test_tools.py::Repo.test_a_fallback_stands_in_for_one_reader_before_it_of_another_family`, `tools/check_examples.py`; mutant: "a fallback may stand in for no reader" |
| A fallback is the last of its own family's lane | `tests/test_tools.py::Repo.test_a_fallback_stands_in_for_one_reader_before_it_of_another_family`, `tools/check_examples.py`, `examples/invalid/harness.a-fallback-before-a-reader-of-its-lane.json`; mutant: "a fallback may stand before a reader of its own lane" |
| The reader it stands in for is no fallback itself | `tests/test_tools.py::Repo.test_a_fallback_stands_in_for_one_reader_before_it_of_another_family`, `tools/check_examples.py`; mutant: "a fallback may stand in for a fallback" |
| A fallback is of another host family than its first reader | `tests/test_tools.py::Repo.test_a_fallback_stands_in_for_one_reader_before_it_of_another_family`, `tools/check_examples.py`, `examples/invalid/harness.a-fallback-of-its-first-readers-family.json`; mutant: "a fallback may be of its first reader's family" |
| A reader has one fallback at most | `tests/test_tools.py::Repo.test_a_fallback_stands_in_for_one_reader_before_it_of_another_family`, `tools/check_examples.py`; mutant: "a reader may have two fallbacks" |
| The first reader's lane and the fallback's share fit in the step's whole | `tests/test_tools.py::Repo.test_a_fallback_stands_in_for_one_reader_before_it_of_another_family`, `tools/check_examples.py`; mutant: "a fallback's share is not counted with its first's lane" |
| A whole of exactly WHOLE fits | `tests/test_tools.py::Repo.test_a_fallback_stands_in_for_one_reader_before_it_of_another_family`, `tools/check_examples.py`; mutant: "a first's lane and its fallback's share as long as the step's whole are refused" |
| Only the first reader's own family's lane is counted | `tests/test_tools.py::Repo.test_a_fallback_stands_in_for_one_reader_before_it_of_another_family`, `tools/check_examples.py`; mutant: "a first's lane is every reader's" |
| `fallback_of` holds a Lens's name and nothing else | `tests/test_tools.py::Repo.test_a_fallback_stands_in_for_one_reader_before_it_of_another_family`, `schemas/harness.schema.json`; mutant: "a fallback may name any text" |
| `not_called` is a reason in `advice/1` | `tests/test_advisory.py::Schemas.test_an_advisory_result_holds_codes_and_findings_that_are_advisory_annotations`, `schemas/advice.schema.json`; mutant: "advice/1 holds no reason for a fallback not called" |
| `not_called` is a reason a read never asked may give | `tests/test_advisory.py::Parser.test_a_result_says_what_the_read_cost_and_a_read_never_asked_says_why`, `adapters/advice.py`; mutant: "a fallback not called is no reason a read never asked may give" |
| A counter-example's fallback is held to its rules | `tests/test_tools.py::Repo.test_a_fallback_stands_in_for_one_reader_before_it_of_another_family`, `tools/check_examples.py`; mutant: "a counter-example's fallback is not held to its rules" |
| A first that answered does not call its fallback | `tests/test_advise.py::Advise.test_a_fallback_is_asked_only_where_its_first_reader_was_not_reached_in_time`, `harness/advise.py`; mutant: "a first that answered calls its fallback" |
| A first out of time calls its fallback | `tests/test_advise.py::Advise.test_a_fallback_is_asked_only_where_its_first_reader_was_not_reached_in_time`, `harness/advise.py`; mutant: "a first out of time does not call its fallback" |
| A first rate limited calls its fallback only at its second ask | `tests/test_advise.py::Advise.test_a_fallback_is_asked_only_where_its_first_reader_was_not_reached_in_time`, `harness/advise.py`; mutant: "a first rate limited at its first ask calls its fallback" |
| A first rate limited at its second ask calls its fallback | `tests/test_advise.py::Advise.test_a_fallback_is_asked_only_where_its_first_reader_was_not_reached_in_time`, `harness/advise.py`; mutant: "a first rate limited never calls its fallback" |
| A fallback whose first is not to be asked is not to be asked | `tests/test_advise.py::Advise.test_a_fallback_is_asked_only_where_its_first_reader_was_not_reached_in_time`, `harness/advise.py`; mutant: "a fallback whose first is not to be asked is to be asked" |
| A fallback whose first is not to be asked is `not_called` | `tests/test_advise.py::Advise.test_a_fallback_is_asked_only_where_its_first_reader_was_not_reached_in_time`, `harness/advise.py`; mutant: "a fallback whose first is not to be asked is asked" |
| A first's Result that does not call its fallback leaves it `not_called` | `tests/test_advise.py::Advise.test_a_fallback_is_asked_only_where_its_first_reader_was_not_reached_in_time`, `harness/advise.py`; mutant: "a fallback is asked whatever its first's Result" |
| A first's turn leaves its fallback's share | `tests/test_advise.py::Advise.test_a_fallback_is_asked_only_where_its_first_reader_was_not_reached_in_time`, `harness/advise.py`; mutant: "a first's turn takes its fallback's share" |
| A fallback waits for its first's Result | `tests/test_advise.py::Advise.test_a_fallback_waits_for_its_first_readers_result_until_its_turn_ends`, `harness/advise.py`; mutant: "a fallback does not wait for its first's Result" |
| A fallback whose first has no Result by its turn's end is `timed_out` | `tests/test_advise.py::Advise.test_a_fallback_waits_for_its_first_readers_result_until_its_turn_ends`, `harness/advise.py`; mutant: "a fallback whose first has no Result by its turn's end is asked" |
