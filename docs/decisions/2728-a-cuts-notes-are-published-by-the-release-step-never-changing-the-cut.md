# 2728. A cut's notes are published by the release step, never changing the cut

Status: accepted. 2026-12-31, the Solution Architect and the Factory Builder; issue 2658, part 5 of issue 2654. Extends decision 0076.

## Decision

Once a cut is read back, `release/move.py` publishes its notes as the tag's GitHub Release, through the release App's token.

| What | Decided |
|---|---|
| The subjects | The commits from the Release before to the cut, by GitHub's comparison of the two tags, read whole or not at all (`adapters/releases.py`) |
| The notes | `release/notes.py`'s, as the Maintainer's line made them |
| The index | The cut's own checkout prints it, under the heading "Decision records" in the Release's body |
| Past the cap | The notes alone, and `index_left_out` says why |
| A failure | `unpublished` and its code in the step's last line; the cut's result and exit never change |
| The fallback | The Maintainer's line in the skill, where the step printed `unpublished` |

The index is in the body, not attached as the file decision-records.md that issue 1173 asked for. An attached file goes to GitHub's upload host, and the transport sends to `api.github.com` alone.

Limits:
- A history of more than 500 commits is not read, and publishes nothing.
- A Release already on the tag is refused by GitHub, `publish_unanswered`, as is one made but not answered: the cut skill looks before the Maintainer's line.
- A step re-run publishes nothing more: the cut is refused before it.

## Why

A cut's notes waited on the Maintainer's terminal, and factory/v0.1.35 has none. The release App can already write the repo's contents, so the step can publish without a new grant. Widening the transport to a second host was rejected: one host is the adapter's trust boundary.

## Boundaries

| Boundary | Check |
|---|---|
| A cut read back publishes its notes, the index under them | `tests/test_release_step.py::Notes.test_a_cut_publishes_its_notes_since_the_release_before_with_the_index_under_them`, `release/move.py`; mutant: "a cut publishes no notes" |
| Only a cut publishes | `tests/test_release_step.py::Step.test_a_move_forward_reads_the_facts_of_the_release_it_moves_to`, `release/move.py`; mutant: "every step publishes notes" |
| A notes failure never changes the cut's result | `tests/test_release_step.py::Notes.test_a_failure_never_changes_the_cut`, `release/move.py`; mutant: "a notes failure fails the step" |
| An index past the cap is left out, and said | `tests/test_release_step.py::Notes.test_an_index_that_would_pass_the_cap_or_cannot_be_printed_is_left_out`, `release/move.py`; mutant: "an index past the cap is kept" |
| The subjects are read whole, every page | `tests/test_release_step.py::Notes.test_the_subjects_are_read_whole_from_every_page_or_not_at_all`, `adapters/releases.py`; mutant: "only the first page is read" |
| A Release counts only as made on its tag | `tests/test_release_step.py::Notes.test_a_release_counts_as_published_only_as_made_on_its_tag`, `adapters/releases.py`; mutant: "a Release on another tag counts" |
| A cut whose Deployment went unrecorded still publishes its notes | `tests/test_release_step.py::Notes.test_a_cut_whose_deployment_went_unrecorded_still_publishes_its_notes`, `release/move.py`; mutant: "an unrecorded Deployment publishes no notes" |
| Notes alone past the cap are never sent, `notes_too_large` | `tests/test_release_step.py::Notes.test_notes_alone_past_the_cap_are_never_sent`, `release/move.py`; mutant: "notes alone past the cap are sent" |
| A history past five pages is refused at the first | `tests/test_release_step.py::Notes.test_the_subjects_are_read_whole_from_every_page_or_not_at_all`, `adapters/releases.py`; mutant: "a history past five pages is read to the fifth" |
