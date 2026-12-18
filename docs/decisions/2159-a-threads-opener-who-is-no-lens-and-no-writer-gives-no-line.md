# 2159. A thread's opener who is no Lens and no writer gives no line

Status: replaced by `docs/decisions/0000-a-threads-opener-is-its-first-comment-still-held.md`, which holds the rule in force.

## Decision

| What | Decided |
|---|---|
| The read | The one threads query also reads each thread's opening lines and, from its first comment, its opening commit, whether it replies, and its author's type and id. |
| The opener | A person with write access is `human`; a configured Lens's App, by account id and type, is that Lens. Anyone else, the machine user among them, gives no line (design 3.3, 8.7). |
| The login | The login only asks the permission read. It is never returned and never compared (decision 0005). |
| Settled | A deleted author; a type other than User or Bot; a first comment that replies, its first deleted, so no opener and no commit; a null opening commit, whose commit is none; a null opening line. |
| Transient | A field left out or malformed, a reply's among them; a login the permission read answers with another id or type; a commit that is no full sha; any permission read that fails, a 404 among them. |

`adapters/closed.py` `places` holds the exact form. Limits: a thread of several lines is read as before, with no location. The combined query was never run as one. Write access is read when the job runs. A permission 404 that never clears, untrialled, skips that date always. An App acting with a person's token reads as that person. A reply whose parent comment was deleted may read `replyTo` null, its author then read as the opener; untrialled.

## Why

A third party's or a person's Finding is a thread no Lens opened; its outcome needs where and by whom. Who opened it decides whose it is, so only accounts the configuration names, or people who can write, are kept. Trials P-88 and P-88.existing ground the opening lines and commit across pushes. P-49 grounds the author's type and id, and P-53 the permission read.

## Boundaries

| Boundary | Check |
|---|---|
| A thread as the trial recorded it reads its opening lines and commit | `tests/test_adapters.py::Closed.test_a_thread_as_the_trial_recorded_reads_the_lines_and_commit_it_was_opened_on`, `adapters/closed.py`; mutant: "a thread's opening commit is not read" |
| A person with write access is human; one without is none | `tests/test_adapters.py::Closed.test_a_person_with_write_access_opens_as_human_and_one_without_as_none`, `adapters/closed.py`; mutant: "a person with no write access opens as human" |
| A configured Lens is matched by id and type | `tests/test_adapters.py::Closed.test_a_configured_lens_opens_as_its_name_by_id_and_type_alone`, `adapters/closed.py`; mutant: "a Lens's App is matched by any id" |
| An unconfigured App and the machine user are none | `tests/test_adapters.py::Closed.test_an_unconfigured_app_and_the_machine_user_open_as_none`, `adapters/closed.py`; mutant: "the machine user opens as a person" |
| A deleted opener, or a reply first, is none and writes the date; a reply's commit is none | `tests/test_adapters.py::Closed.test_a_deleted_opener_or_a_reply_first_opens_as_none_and_the_date_is_written`, `adapters/closed.py`; mutant: "a reply's commit is read as the thread's opening commit" |
| A failed permission read skips the date | `tests/test_adapters.py::Closed.test_a_permission_read_that_fails_skips_the_date`, `adapters/closed.py`; mutant: "a failed permission read is settled as none" |
| A login answering another id or type skips the date | `tests/test_adapters.py::Closed.test_a_permission_read_that_fails_skips_the_date`, `adapters/closed.py`; mutant: "an opener's login answering as another type is read" |
| Write access is read on the pull request's own repo alone | `tests/test_adapters.py::Closed.test_an_opener_is_read_on_the_pull_requests_own_repo`, `adapters/closed.py`; mutant: "an opener's write access is read on any repo" |
| A null commit is none; a malformed one skips the date | `tests/test_adapters.py::Closed.test_a_commit_not_known_reads_none_and_one_malformed_skips_the_date`, `adapters/closed.py`; mutant: "a commit that is no sha is read" |
| A new field left out, or an empty comment list, skips the date | `tests/test_adapters.py::Closed.test_a_new_field_left_out_or_malformed_skips_the_date`, `adapters/closed.py`; mutant: "a first comment's field left out is read" |
| A first comment page of more than one, or a malformed reply, skips the date | `tests/test_adapters.py::Closed.test_a_new_field_left_out_or_malformed_skips_the_date`, `adapters/closed.py`; mutant: "a malformed reply is read as a reply" |
| No place holds a login | `tests/test_adapters.py::Closed.test_no_place_holds_an_openers_login`, `adapters/closed.py`; mutant: "a place holds the opener's login" |
