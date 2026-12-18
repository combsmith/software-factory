# 2068. A later Run that posted no check run has its head settled as none

Status: accepted. 2026-12-17, the Solution Architect; issue 2002. Extends decision 1994, and amends its row on a compared Run given no head.

## Decision

| What | Decided |
|---|---|
| The read | A Run's head is the commit of the check run its apply landed, read by the check run's node id (trial P-90). Only a Run `later` compares is read. |
| Settled none | A Run whose `applied/1` is none, as `recorded` settled it, or holds no `create_check_run` applied or already applied, has the head none. |
| Not known | A check run GitHub does not answer whole skips the date. So do two heads for one Run and a landed check run with no node id: neither is named settled, so each is transient (decision 1994). |
| The earlier Run | A Run with annotations posted them on its check run, so its head settled as none skips the date. |
| The later Run | A later Run whose head is none is compared with nothing: its annotations' answers are none, as after a force push. |
| The amended row | A head absent from the map skips the date; a later Run's head given as none maps nothing. |

`adapters/closed.py` `posted_on` and `later` hold the exact form. Limits: a Run that landed no check run is mostly one that acted on nothing or dropped its Findings. So most of their outcomes are never read. The later Run is the first of the next content, even where a re-run of that content landed a check run. A head kept by apply itself is issue 2064.

## Why

Since decision 1994, a Run given no head skipped its date. A later Run posts a check run only when it lands a non-gating Finding, so most later Runs never have one. Of five review Runs on 2026-12-17, none landed a check run, so those dates would never be written. A second route, the review's commit, was rejected: no trial grounds it.

## Boundaries

| Boundary | Check |
|---|---|
| A Run's head is its landed check run's commit, as the trial read it after a force push | `tests/test_adapters.py::PushedLines.test_a_runs_head_is_its_landed_check_runs_commit_as_the_trial_read_it`, `adapters/closed.py`; mutant: "a check run named twice by one Run is read twice" |
| Only a Run that is compared has its head read | `tests/test_adapters.py::PushedLines.test_a_runs_head_is_its_landed_check_runs_commit_as_the_trial_read_it`, `adapters/closed.py`; mutant: "every Run's head is read, compared or not" |
| A check run already applied has landed | `tests/test_adapters.py::PushedLines.test_a_runs_head_is_its_landed_check_runs_commit_as_the_trial_read_it`, `adapters/closed.py`; mutant: "a check run already applied is read as not landed" |
| An annotation on a check run that did not land is not the Run's own | `tests/test_adapters.py::PushedLines.test_a_run_that_landed_no_check_run_has_its_head_settled_as_none`, `adapters/closed.py`; mutant: "an annotation on a check run that did not land is the Run's own" |
| Two heads or more for one Run skip the date | `tests/test_adapters.py::PushedLines.test_a_check_run_github_does_not_answer_whole_skips_the_date`, `adapters/closed.py`; mutant: "a Run's check runs on three heads give one" |
| A check run's answer must echo its id and give a full commit | `tests/test_adapters.py::PushedLines.test_a_check_run_github_does_not_answer_whole_skips_the_date`, `adapters/closed.py`; mutant: "a check run's answer with no id is read as its own" |
| Two check runs of one Run on one head give it | `tests/test_adapters.py::PushedLines.test_a_runs_head_is_its_landed_check_runs_commit_as_the_trial_read_it`, `adapters/closed.py`; mutant: "two check runs of one Run on one head skip the date" |
| The read asks for the check run's commit | `tests/test_adapters.py::PushedLines.test_a_runs_head_is_its_landed_check_runs_commit_as_the_trial_read_it`, `adapters/closed.py`; mutant: "a check run's commit is not asked for" |
| A Run compared twice has its head read once | `tests/test_adapters.py::PushedLines.test_a_runs_head_is_its_landed_check_runs_commit_as_the_trial_read_it`, `adapters/closed.py`; mutant: "a Run compared twice has its head read twice" |
| A Run with no record, or no check run landed, has its head settled as none | `tests/test_adapters.py::PushedLines.test_a_run_that_landed_no_check_run_has_its_head_settled_as_none`, `adapters/closed.py`; mutant: "a check run that failed or was refused is read as landed" |
| A check run GitHub does not answer whole skips the date | `tests/test_adapters.py::PushedLines.test_a_check_run_github_does_not_answer_whole_skips_the_date`, `adapters/closed.py`; mutant: "a check run not read whole is settled as no head" |
| An annotated Run's head settled as none skips the date | `tests/test_adapters.py::PushedLines.test_an_annotated_runs_head_settled_as_none_skips_the_date`, `adapters/closed.py`; mutant: "an annotated Run's head settled as none maps nothing" |
| A later Run that posted no check run maps nothing | `tests/test_adapters.py::PushedLines.test_a_later_run_that_posted_no_check_run_maps_nothing`, `adapters/closed.py`; mutant: "a later Run that posted no check run skips the date" |
| A later Run's head absent from the map skips the date | `tests/test_adapters.py::PushedLines.test_a_compared_run_given_no_head_skips_the_date`, `adapters/closed.py`; mutant: "a later Run's head absent is read as settled" |
| An item's Runs are given the heads they posted on | `tests/test_adapters.py::ClosedItem.test_an_item_whose_runs_cannot_be_floored_or_given_heads_skips_the_date`, `adapters/closed.py`; mutant: "an item's Runs are given no heads" |
