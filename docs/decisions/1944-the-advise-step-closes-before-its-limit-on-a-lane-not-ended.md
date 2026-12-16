# 1944. The advise step closes before its limit on a lane not ended

Status: accepted. 2026-12-14, the Solution Architect, issue 1846. Amends decision 1885's At once and Faults rows, its fourth boundary and its Limits, and in decision 0224 the `run` job row's limit "not past the name lookup".

## Decision

The advise step ends by itself before run-jobs.yml's limit can kill it, whatever a lane still does.

| What | Decided |
|---|---|
| At once | Each lane runs in a thread of its own that holds up no exit, none in the step's. |
| The close | The step waits GRACE seconds past WHOLE for the lanes, then closes on one that has not ended, and the job goes on. |
| After the close | No Result is written and no request begun; one in flight is not ended. The digests handed on are of the Results written before it. |
| Faults | What a lane raises is raised once every lane has ended, the first lane's first. A closed step raises none. |
| The cost | Written at the asks reserved before the first ask, and once more as the step ends: the asks sent, or the asks reserved where a lane still asks. |
| Size | No Result larger than `apply` takes is written, so none is uploaded. Its asks are counted. |

Limits: a lane left at the close may hold a stored response, which is not cancelled, deleted or counted as undeleted. `advice.<lens>.sha256` shows that a file is whole and is no trust anchor. A download of the advice that hangs in `apply` runs to that job's limit, and the Run leaves no outcome. A forged `advice-cost` stays with issue 1846.

## Why

A read that is only advice must not fail a review. A host's name that is never found has no deadline, and a step killed at its limit fails the job. A thread that holds up no exit lets the step end with a lane still stuck, which a pool's worker does not; so `threading` joins the modules `tools/check_repo.py` allows.

## Boundaries

| Boundary | Check |
|---|---|
| Every lane, the first too, has a thread of its own that holds up no exit | `tests/test_advise.py::Advise.test_each_host_familys_readers_are_asked_in_a_lane_of_their_own`, `harness/advise.py`; mutant: "a lane left running holds up the step's exit" |
| The first error by the lanes' order is the one raised | `tests/test_advise.py::Advise.test_each_host_familys_readers_are_asked_in_a_lane_of_their_own`, `harness/advise.py`; mutant: "the lanes' error is the first raised, not the first lane's" |
| The step closes on a lane that has not ended | `tests/test_advise.py::Advise.test_the_step_closes_on_a_lane_that_has_not_ended_and_writes_nothing_after`, `harness/advise.py`; mutant: "a lane that has not ended is waited for without end" |
| No Result is written after the close | `tests/test_advise.py::Advise.test_the_step_closes_on_a_lane_that_has_not_ended_and_writes_nothing_after`, `harness/advise.py`; mutant: "a Result is written after the step has closed" |
| No request is begun after the close | `tests/test_advise.py::Advise.test_the_step_closes_on_a_lane_that_has_not_ended_and_writes_nothing_after`, `harness/advise.py`; mutant: "a closed step reaches a host" |
| The close falls after the last reader's delete and before the step's limit | `tests/test_advise.py::Advise.test_the_steps_limit_outlasts_the_share_and_the_last_readers_cancel_and_delete`, `harness/advise.py`; mutant: "the step closes before the last reader's delete" |
| The cost is written once as the step ends | `tests/test_advise.py::Advise.test_each_host_familys_readers_are_asked_in_a_lane_of_their_own`, `harness/advise.py`; mutant: "the cost is written twice as the step ends" |
| No Result larger than `apply` takes is written | `tests/test_advise.py::Advise.test_a_result_larger_than_apply_takes_is_not_written`, `harness/advise.py`; mutant: "a Result larger than apply takes is written" |
