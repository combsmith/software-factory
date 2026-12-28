# 9999. Each setting a Consumer repo misses has a code; one unread is missing

Status: accepted. 2026-12-28, the Solution Architect; issue 401, part 1. Extends decisions 0092 and 0224.

## Decision

| What | Decided |
|---|---|
| The comparison | `controller/consumers.py`, pure: one `consumer/1` entry and the facts read of its repo give the sorted codes of what it is missing. None means ready. |
| What it asserts | Design sections 3.12 and 4.5: the two scripts, the machine user owning every path, the Advisory reviewers, fork runs waiting, a read-only token, secret scanning with push protection, environments on the default branch alone, no third-party App writing security events. |
| Decision 0092 | The ruleset counts one code owner's approval of the last push alone, and a repo with CodeRabbit installed turns its auto-approval off. |
| Decision 0224 | No ruleset requires an advisory Lens's check. |
| Unread | A fact absent or of another shape has its own `_unread` code, and never reads as ready. The default branch counts with the environments. Apps not read leave CodeRabbit's file asked for. |

Limits: nothing reads these facts from GitHub yet, nor calls the comparison in a pass, nor publishes the view's table of Consumer repos; no Consumer has an entry file. A missing reviewer is one code, without its name. What each third-party reviewer was granted is not recorded here. The review rule's enforcement and bypass are not read, nor whether the workflow token may approve. A private repo's fork policy, which GitHub does not give, is the reader's to state.

## Why

The design says a check in each pass tells a Repo owner what their repo lacks, so they do not find out from a failure. Comparing first, as a function, lets each rule have its case before any GitHub read exists. A fact that could not be read was rejected as a pass, since it would let an unread repo be served.

## Boundaries

| Boundary | Check |
|---|---|
| A repo with every setting misses nothing | `tests/test_consumers.py::Ready.test_a_repo_with_every_setting_is_missing_nothing`, `controller/consumers.py`; mutant: "the Factory's own App writing security events is missing" |
| Each setting missing has its own code | `tests/test_consumers.py::Ready.test_each_setting_missing_is_named_by_its_own_code`, `controller/consumers.py`; mutant: "a required reviewer counts no approval" |
| A repo without CodeRabbit needs no file of it | `tests/test_consumers.py::Ready.test_a_repo_without_coderabbit_needs_no_file_of_it`, `controller/consumers.py`; mutant: "a repo without CodeRabbit is held to its file" |
| A fact absent or of another shape is unread, never ready | `tests/test_consumers.py::Unread.test_a_fact_absent_or_of_another_shape_is_named_unread_and_never_ready`, `controller/consumers.py`; mutant: "a fact in no known word is read" |
| Apps not read still ask for CodeRabbit's file | `tests/test_consumers.py::Unread.test_apps_unread_are_held_to_the_coderabbit_file_as_if_it_were_installed`, `controller/consumers.py`; mutant: "apps not read are taken for no CodeRabbit" |
