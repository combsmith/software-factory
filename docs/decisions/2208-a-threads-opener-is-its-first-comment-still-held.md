# 2208. A thread's opener is its first comment still held

Status: accepted. Replaces `docs/decisions/2159-a-threads-opener-who-is-no-lens-and-no-writer-gives-no-line.md`, after trial P-108. 2026-12-18, the Solution Architect; issue 2062. Extends decision 1994, which stands as it is.

## Decision

| What | Decided |
|---|---|
| The read | The threads query also reads each thread's opening lines and, from the first comment still held, its commit, whether it replies, and its author's type and id. |
| The opener | A person with write access is `human`; a configured Lens's App, by id and type, is that Lens. Anyone else, the machine user too, gives no line (design 3.3, 8.7). |
| The login | The login only asks the permission read; it is never returned or compared (decision 0005). |
| Settled | A deleted author; a type other than User or Bot; a null opening commit, which reads none, or a null opening line; a deleted opening comment: the reply left first is the opener (P-108). |
| Transient | A first comment that replies; a field left out or malformed; a commit that is no full sha; a permission read that answers another id or type, or fails, a 404 among them. |

`adapters/closed.py` `places` holds the exact form. Limits: a thread of several lines has no location. Write access is read at the run. A permission 404 that never clears, or a first comment that replies, both untrialled, skip that date always. An App with a person's token reads as them. The opener holds only while the opening comment stands: whoever opened a thread can give it to the first account that replied (P-108; decisions 0067, 0069). A thread a read Run recorded is that Run's, whatever its place says (waiting on issue 2062). P-108 read no outdated thread or deleted reply, nor a reply by a person or an App.

## Why

A Finding no Lens opened needs where and by whom; its opener decides whose it is. P-88 and P-88.existing ground the lines and commit across pushes; P-49 the author's type and id; P-53 the permission read; P-108 the query and the reply as opener.

## Boundaries

| Boundary | Check |
|---|---|
| A thread as the trial recorded it reads its opening lines and commit | `tests/test_adapters.py::Closed.test_a_thread_as_the_trial_recorded_reads_the_lines_and_commit_it_was_opened_on`, `adapters/closed.py`; mutant: "a thread's opening commit is not read" |
| A person with write access is human; one without is none | `tests/test_adapters.py::Closed.test_a_person_with_write_access_opens_as_human_and_one_without_as_none`, `adapters/closed.py`; mutant: "a person with no write access opens as human" |
| A configured Lens is matched by id and type | `tests/test_adapters.py::Closed.test_a_configured_lens_opens_as_its_name_by_id_and_type_alone`, `adapters/closed.py`; mutant: "a Lens's App is matched by any id" |
| An unconfigured App and the machine user are none | `tests/test_adapters.py::Closed.test_an_unconfigured_app_and_the_machine_user_open_as_none`, `adapters/closed.py`; mutant: "the machine user opens as a person" |
| A deleted author is none and writes the date | `tests/test_adapters.py::Closed.test_a_deleted_author_opens_as_none_and_the_date_is_written`, `adapters/closed.py`; mutant: "a deleted opener skips the date" |
| A first comment that replies skips the date | `tests/test_adapters.py::Closed.test_a_first_comment_that_replies_skips_the_date`, `adapters/closed.py`; mutant: "a first comment that replies is read" |
| A reply left first by a deleted comment reads as the opener, on the thread's commit | `tests/test_adapters.py::Closed.test_a_reply_left_first_by_a_deleted_comment_reads_as_the_opener_as_the_trial_recorded`, `adapters/closed.py`; mutant: "a first comment that replies to none is read as no opener" |
| A failed permission read skips the date | `tests/test_adapters.py::Closed.test_a_permission_read_that_fails_skips_the_date`, `adapters/closed.py`; mutant: "a failed permission read is settled as none" |
| A login answering another id or type skips the date | `tests/test_adapters.py::Closed.test_a_permission_read_that_fails_skips_the_date`, `adapters/closed.py`; mutant: "an opener's login answering as another type is read" |
| Write access is read on the pull request's own repo alone | `tests/test_adapters.py::Closed.test_an_opener_is_read_on_the_pull_requests_own_repo`, `adapters/closed.py`; mutant: "an opener's write access is read on any repo" |
| A null commit is none; a malformed one skips the date | `tests/test_adapters.py::Closed.test_a_commit_not_known_reads_none_and_one_malformed_skips_the_date`, `adapters/closed.py`; mutant: "a commit that is no sha is read" |
| A new field left out, or an empty comment list, skips the date | `tests/test_adapters.py::Closed.test_a_new_field_left_out_or_malformed_skips_the_date`, `adapters/closed.py`; mutant: "a first comment's field left out is read" |
| A first comment page of more than one skips the date | `tests/test_adapters.py::Closed.test_a_new_field_left_out_or_malformed_skips_the_date`, `adapters/closed.py`; mutant: "a first comment page of two is read" |
| No place holds a login | `tests/test_adapters.py::Closed.test_no_place_holds_an_openers_login`, `adapters/closed.py`; mutant: "a place holds the opener's login" |
