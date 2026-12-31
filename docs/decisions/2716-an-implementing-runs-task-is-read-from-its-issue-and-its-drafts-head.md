# 2716. An implementing Run's Task is read from its issue and its draft's head

Status: accepted. 2026-12-31, the Solution Architect; I-29's read half, issue 2571, pull request 2716. Extends decisions 0219, 0226, 0242, 2618, 2627, 2632, 2706 and 2708.

## Decision

`harness/read.py` reads the author Role's implementing Run's Task inputs: its issue as an opening's, and its draft's head.

| What | Decided |
|---|---|
| Which Run | An issue's `implement` of the Kernel's `author_role`, where it is not the contract writer; else `issue_not_built` before a key is read |
| The manifest | `roles/<Role>.json` first; with none, `file_unreadable` before the issue is read |
| The facts and text | As an opening's (decision 2618), from one `work.facts_of` read that keeps the approved contracts (decision 2706) |
| Which draft | `work.chosen`, split from `implementing` (decision 2708), on that read's `drafts`; none chosen is `issue_moved` |
| The head | The chosen draft's; not the Decision's `branch_head` is `head_moved`; held to its tree, else `head_unreadable` |
| The contract | No text: the model reads the issue's contract file in the head, which `kernel/derive.py` held by digest to the approved one |
| The files | The same seven, the diff empty and no Finding |

Limits:
- `config/defaults.json` names no `author_role` yet: each implementing Run is `issue_not_built`.
- With an author configured, its missing manifest is `file_unreadable` (decision 2627).
- `harness/apply_step.py` gives an implementing Run no work yet.
- The head is fetched at the commit the one read chose; a push after that read is not seen.
- The one text is the issue's body; no thread or comment is read.
- Decision 2708's Limits on a dismissed or newer approval stand.

## Why

An implementing Run needs the code it changes and the contract it is judged by; read apart, they could disagree. One read tells the draft and its contract, and the head is fetched at the commit that read told and the Decision admitted. A contract file beside the head was rejected: the head holds the same bytes, tied by digest to the approved one.

## Boundaries

| Boundary | Check |
|---|---|
| The contract writer never implements | `tests/test_steps.py::Reader.test_an_implementing_run_not_the_authors_or_its_draft_moved_builds_no_task`, `harness/read.py`; mutant: "the contract writer's implementing Run is read" |
| Only the author Role implements | `tests/test_steps.py::Reader.test_an_implementing_run_not_the_authors_or_its_draft_moved_builds_no_task`, `harness/read.py`; mutant: "another Role's implementing Run is read" |
| The author's other Intents are not implementing Runs | `tests/test_steps.py::Reader.test_an_implementing_run_not_the_authors_or_its_draft_moved_builds_no_task`, `harness/read.py`; mutant: "the author's Run of another Intent is read" |
| An implementing Run is read as its draft's | `tests/test_steps.py::Reader.test_the_reader_reads_an_implementing_runs_draft_at_its_head`, `harness/read.py`; mutant: "an implementing Run is read as an opening" |
| The manifest is read before the issue | `tests/test_steps.py::Reader.test_an_implementing_run_not_the_authors_or_its_draft_moved_builds_no_task`, `harness/read.py`; mutant: "an implementing Run's issue is read before its manifest" |
| The one read keeps the contracts | `tests/test_steps.py::Reader.test_the_reader_reads_an_implementing_runs_draft_at_its_head`, `harness/read.py`; mutant: "an implementing Run's read keeps no contract" |
| A draft not chosen stops the read | `tests/test_steps.py::Reader.test_an_implementing_run_not_the_authors_or_its_draft_moved_builds_no_task`, `harness/read.py`; mutant: "a draft not chosen is read" |
| The head is the draft's own | `tests/test_steps.py::Reader.test_an_implementing_run_not_the_authors_or_its_draft_moved_builds_no_task`, `harness/read.py`; mutant: "an implementing Run's head is the admission's, not the draft's" |
| A head that moved stops the read | `tests/test_steps.py::Reader.test_an_implementing_run_not_the_authors_or_its_draft_moved_builds_no_task`, `harness/read.py`; mutant: "a draft's head that moved is read" |
| A head that cannot be read is told apart | `tests/test_steps.py::Reader.test_an_implementing_run_not_the_authors_or_its_draft_moved_builds_no_task`, `harness/read.py`; mutant: "an implementing Run's head that cannot be read is the step's fault" |
| The choice is the work's own | `tests/test_work.py::Work.test_an_implementing_run_is_given_the_contract_a_person_approved`, `harness/work.py`; mutant: "the contract writer implements" |
