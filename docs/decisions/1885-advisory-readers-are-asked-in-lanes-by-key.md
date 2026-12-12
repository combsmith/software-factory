# 1885. Advisory readers are asked in lanes by key

Status: accepted. 2026-12-12, the Solution Architect, issue 1749. Amends the time of decision 0224's Where it runs row, and the `share` of decision 0243's Configuration row: a reader's turn leaves the shares of the readers after it in its own lane.

## Decision

The advise step asks the readers of each host family in a lane of their own, and the lanes at once.

| What | Decided |
|---|---|
| A lane | The readers whose hosts are of one family, so asked under one key, in `advisory`'s order. A reader with no family's host is in a lane with the others of none. |
| At once | Each lane runs in a thread of its own, the first in the step's; the step goes on once every lane has ended. |
| Turns | Inside a lane the readers are asked one after another, a turn ending where only the shares of the lane's later readers are left of the step's WHOLE seconds. |
| Shares | Each lane's shares together fit in the step's whole, held by `tools/check_examples.py`; two lanes' shares may each fill it. |
| Results | Each reader's Result is written as its lane reaches it, and the step's output lists them in `advisory`'s order. The cost file counts every lane's asks. |
| Faults | What a lane raises is raised once every lane has ended, so no lane's asks go uncounted. |

Limits: a signal reaches the step's own thread alone; the other lanes end within WHOLE seconds of the step's start, and the step's limit bounds them all. WHOLE and the shares are unchanged here.

## Why

A vendor's rate limit is a key's, so two readers on two keys gain nothing by waiting on each other. Asked at once, the readers on a second credit add little time to a Run; asked in turn, each new reader would lengthen every review.

## Boundaries

| Boundary | Check |
|---|---|
| Each family's readers are a lane, and no other lane's share is taken from a turn | `tests/test_advise.py::Advise.test_each_host_familys_readers_are_asked_in_a_lane_of_their_own`, `harness/advise.py`; mutant: "every reader is in one lane" |
| A lane is a family's, not a host's | `tests/test_advise.py::Advise.test_each_host_familys_readers_are_asked_in_a_lane_of_their_own`, `harness/advise.py`; mutant: "a reader's lane is its host's, not its family's" |
| The lanes are asked at once | `tests/test_advise.py::Advise.test_each_host_familys_readers_are_asked_in_a_lane_of_their_own`, `harness/advise.py`; mutant: "the lanes run one after another" |
| Each lane but the first has a worker of its own | `tests/test_advise.py::Advise.test_each_host_familys_readers_are_asked_in_a_lane_of_their_own`, `harness/advise.py`; mutant: "the lanes but the first share one worker" |
| A lane's raise is raised once every lane has ended | `tests/test_advise.py::Advise.test_each_host_familys_readers_are_asked_in_a_lane_of_their_own`, `harness/advise.py`; mutant: "a lane's raise is lost" |
| A stop while another lane asks is counted at the asks reserved | `tests/test_advise.py::Advise.test_each_host_familys_readers_are_asked_in_a_lane_of_their_own`, `harness/advise.py`; mutant: "a stop while a lane asks is counted at the asks sent" |
| The Results are listed in `advisory`'s order | `tests/test_advise.py::Advise.test_each_host_familys_readers_are_asked_in_a_lane_of_their_own`, `harness/advise.py`; mutant: "the Results are written in the order their lanes end" |
| Not in their names' order either | `tests/test_advise.py::Advise.test_each_host_familys_readers_are_asked_in_a_lane_of_their_own`, `harness/advise.py`; mutant: "the Results are written in their names' order" |
| Each lane's shares fit in the step's whole | `tests/test_tools.py::test_a_reader_is_an_advisory_lens_and_the_days_ceiling_has_no_default`, `tools/check_examples.py`; mutant: "every reader's share is summed in one lane" |
| Two hosts of one family are one lane there too | `tests/test_tools.py::test_a_reader_is_an_advisory_lens_and_the_days_ceiling_has_no_default`, `tools/check_examples.py`; mutant: "a lane's shares are summed by host, not family" |
