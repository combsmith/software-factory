# 9999. An opening's Task is read from its issue and the commit it lands on

Status: accepted. 2026-12-28, the Solution Architect's ruling on issue 838's issue Run, part three; issue 838, pull request 9999. Extends decisions 0064, 0110, 0226 and 2615.

## Decision

`harness/read.py` reads the Task's inputs of the contract writer's opening, and of no other issue's Run.

| What | Decided |
|---|---|
| Which Run | An issue's `open-pull-request` of the Role `guards/contracted.py` names; any other issue's Run stops `issue_not_built` before a key is read |
| The facts | `harness/work.py`'s `facts_of`: as the pass reads them, the admitting record the one before (decision 2615), and no Pause, which the reader is not granted |
| The text | The issue's body alone, `issue:N`, by who opened it (decision 0110); with no body, none |
| The content | The facts and the text must both be the content the Decision admitted, the hash of the title and the body; else `content_moved` |
| An issue that moved | `issue_moved` |
| The head | Where the Task permits a push, the commit the Run was admitted for (decision 0226), held to its tree; an opening that pushes nothing is given none |
| The files | The same seven, the diff empty and no Finding; nothing of the branch, which `apply` reads again |

Limits:
- That the registered reader App answers the issues port's GraphQL read is not verified.
- An issue whose ask is in its title alone gives the model no text; its comments are not read.
- No live issue Run comes before the Maintainer names the opening Role in `config/defaults.json`.
- `apply_step`'s read again is part (iii), after pull request 2570.

## Why

A Task built for a Run whose `apply` refuses it spends a model call for nothing. One read of the issue tells the text and its hash, so they cannot disagree.

## Boundaries

| Boundary | Check |
|---|---|
| Only the contract writer's opening is read among issue Runs | `tests/test_steps.py::Reader.test_an_issues_run_is_read_for_the_contract_writers_opening_alone`, `harness/read.py`; mutant: "another Role's opening is read" |
| An opening is read as its issue, not as a pull request | `tests/test_steps.py::Reader.test_the_reader_reads_the_contract_writers_opening`, `harness/read.py`; mutant: "an opening is read as a pull request's" |
| The admitting record is the facts' one before | `tests/test_steps.py::Reader.test_the_reader_reads_the_contract_writers_opening`, `harness/read.py`; mutant: "an opening's facts are read with no record before" |
| The facts alone read no Pause and tell the branch | `tests/test_work.py::Read.test_the_readers_step_reads_the_facts_alone`, `harness/work.py`; mutant: "the facts alone tell no branch" |
| The text is the issue's body, by who opened it | `tests/test_adapters.py::Texts.test_an_issues_run_is_given_its_issues_body_and_the_content_it_hashes`, `adapters/texts.py`; mutant: "an issue's text is not read of who opened it" |
| The facts must be the content admitted | `tests/test_steps.py::Reader.test_an_opening_read_short_or_moved_builds_no_task`, `harness/read.py`; mutant: "an opening's facts are not held to the content admitted" |
| The text must be the content admitted | `tests/test_steps.py::Reader.test_an_opening_read_short_or_moved_builds_no_task`, `harness/read.py`; mutant: "an opening's text is not held to the content admitted" |
| An issue that moved is told apart | `tests/test_steps.py::Reader.test_an_opening_read_short_or_moved_builds_no_task`, `harness/read.py`; mutant: "an opening that moved is read as one not answered" |
| A pushing opening's head is the commit admitted | `tests/test_steps.py::Reader.test_the_reader_reads_the_contract_writers_opening`, `harness/read.py`; mutant: "an opening's head is not the commit admitted" |
| An opening that pushes nothing is given no head | `tests/test_steps.py::Reader.test_the_reader_reads_the_contract_writers_opening`, `harness/read.py`; mutant: "an opening that pushes nothing is given a head" |
