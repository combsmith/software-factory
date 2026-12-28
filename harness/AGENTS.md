# harness/
One Run's jobs. `task.py` builds the Task, `engine.py` runs the CLI with no tool or secret but its own, `run.py` writes the Result, its digest, a push's patch. `apply.py` re-reads the item, writes what it may by a narrowed token; `bundle.py` holds a push
to the base's list, `push.py` lands it; `approve.py` approves (decision 0055). Steps: `read.py`, `verify.py`, `apply_step.py`, `outcome.py`, `approve_step.py`, `reread.py`, `work.py`, `queue.py`, `queue_step.py` (decision 0130), `steps.py`.
`draft.py` builds an opening's draft: title held to `tools/pr_title.py`, body led by the closing line (decision 1321), which `open_draft.py` opens.
Not built yet, by the stories holding their rules: ready.py, fix.py. `eval/`: its `AGENTS.md`.
| Rule | Held by |
|---|---|
| A Task is built from the Decision that admitted its Run, and nothing else | `tests/test_harness.py::test_a_task_is_built_from_the_decision_that_admitted_its_run` |
| A Run no Decision admitted is refused; with no credential, nothing is asked | `tests/test_harness.py::test_a_run_no_decision_admitted_finds_none_and_does_nothing`, `tests/test_harness.py::test_no_credential_asks_nothing` |
| A text's trust class is read from who wrote it, never from the text; an issue's is `outside` | `tests/test_harness.py::test_each_text_is_labelled_by_who_wrote_it_never_by_the_text` |
| A Task keeps each text whole or says it left it out; a Run is asked only if shown each Finding it lists | `tests/test_harness.py::test_a_task_says_what_it_left_out_and_how_much`, `tests/test_harness.py::test_a_run_is_asked_only_if_shown_each_finding` |
| The CLI gets the named env, scrub, and one key (`ANTHROPIC_API_KEY`, else OAuth) | `tests/test_harness.py::test_the_cli_is_given_exactly_the_named_environment_and_the_one_credential`, `tests/test_harness.py::test_api_key_fallback` |
| The CLI is given no tool, or a review the read tools alone held to its head (decision 0138), the Task as data after a fixed instruction, and the Task's limits | `tests/test_harness.py::test_the_cli_is_given_no_tool` |
| A Task too long for one argument is refused before the CLI starts | `tests/test_harness.py::test_a_task_too_long_for_one_argument_is_refused_before_the_cli_starts` |
| An issue's Run is found among the issues; an Effect is claimed only from what was read back | `tests/test_harness.py::test_an_issues_run_is_found_among_the_issues`, `tests/test_apply.py::test_an_effect_is_claimed_only_from_what_was_read_back` |
| The CLI is handed `result/1` resolved, the Harness's fields removed, status and Effects narrowed | `tests/test_harness.py::test_the_cli_is_handed_result_1_resolved_and_narrowed` |
| The CLI's version is held to the pin before and after the call; a step runs as its checkout's one Release tag | `tests/test_harness.py::test_the_version_is_held_before_and_after_the_call`, `tests/test_steps.py::test_the_release_is_its_one_tag` |
| The Harness fills `release`, `usage` and `shown`, what the Task showed by digest, and keeps none of the model's prose | `tests/test_harness.py::test_a_result_the_engine_wrote_is_filled_and_kept`, `tests/test_harness.py::test_the_harness_fills_shown` |
| An answer that does not validate is a `failed` Result, `result_invalid`; a CLI with no answer is `no_answer`; both with empty lists | `tests/test_harness.py::test_an_answer_that_does_not_validate_is_no_result` |
| A CLI that fails or runs past its time is a `failed` Result | `tests/test_harness.py::test_a_cli_that_fails_or_runs_past_its_time_is_a_failed_result` |
| The `run` job writes the Result and its digest; the log carries the digest alone | `tests/test_harness.py::test_the_job_writes_the_result_and_its_digest_and_nothing_else`, `tests/test_harness.py::test_the_log_carries_the_digest_alone` |
| The CLI starts in an empty directory, or a review's head, with nothing on its input and only its environment | `tests/test_harness.py::test_the_cli_starts_in_an_empty_directory_with_only_its_environment` |
| A Run that writes code reads its commit as a review reads its head; the Harness fills its push's bundle; `run` hands the patch over | `tests/test_harness.py::test_a_writing_run_reads_its_commit`, `tests/test_harness.py::test_the_job_hands_over_the_patch` |
| `apply` writes nothing on an item closed, held, paused, moved or no longer admitted for the Run, the Kernel asked again with the Run left out | `tests/test_apply.py::test_a_change_under_the_run_writes_nothing_and_is_superseded` |
| `apply` writes nothing for a Result not the Run's, not completed or uncovered | `tests/test_apply.py::test_a_result_not_the_runs_or_not_completed_writes_nothing`, `tests/test_apply.py::test_an_uncovered_result_writes_nothing` |
| `apply` refuses an Effect not permitted, a thread off the item, or a Finding posted other than once or out of place | `tests/test_apply.py::test_effects_the_task_does_not_permit_or_findings_posted_other_than_once_write_nothing` |
| A Disposition is its Role's half, on each Finding shown alone; `security` never on declined or deferred | `tests/test_apply.py::test_a_disposition_gives_one_half_and_only_the_half_its_role_may_make`, `tests/test_apply.py::test_each_finding_shown_is_ruled` |
| A review is a comment on the admitted commit; a check run is named by `apply`; a Finding is written from its surface | `tests/test_apply.py::test_a_result_on_the_item_as_admitted_is_written_and_recorded_from_what_was_read_back` |
| One check run per Run, keyed by it, never retried in it | `tests/test_apply.py::test_a_check_run_is_made_once_a_run_keyed_by_the_run` |
| The Result is taken by the digest `run` reported, held to its schema | `tests/test_apply.py::test_a_result_is_taken_by_the_digest_run_reported_and_held_to_its_schema` |
| A Role's push is held to the base's protected paths and model Lens inputs, read from its bundle, before anything is minted | `tests/test_apply.py::test_a_push_is_held_before_anything_is_minted_and_its_refusal_recorded` |
| Nothing is minted for a refused Result; the token is revoked whatever happens | `tests/test_apply.py::test_nothing_is_minted_for_a_refused_result_and_the_token_is_revoked_whatever_happens` |
| The approving act sends one write, the approval of the commit it read, and claims only what it reads back | `tests/test_approve.py::test_the_act_sends_one_write_and_it_is_the_approval` |
| It approves only through the approver's token, for a Decision that issued the approval, what the Kernel still wants | `tests/test_approve.py::test_the_act_approves_only_what_the_kernel_asked_again_still_wants` |
| The reader reads the Task's inputs, held to the Decision, revokes its token first, and names a read not answered | `tests/test_steps.py::test_the_reader_writes_the_tasks_inputs`, `tests/test_steps.py::test_the_reader_fails_closed` |
| A Run whose own Release is not its pass's, or cannot be named, builds no Task | `tests/test_steps.py::test_a_run_on_another_release_than_its_pass_builds_no_task`, `tests/test_steps.py::test_a_run_whose_own_release_cannot_be_named_builds_no_task` |
| A step writes new files of its own and prints a code; `verify` takes the Result by its digest, checks `not_run` | `tests/test_steps.py::test_a_steps_files_are_new_and_its_own`, `tests/test_steps.py::test_verify_takes_the_results_digest` |
| `apply` waits for `run` and `verify`, and reads the item again with reads alone | `tests/test_steps.py::test_apply_waits_for_its_jobs`, `tests/test_steps.py::test_apply_reads_with_reads`, `tests/test_steps.py::test_the_item_is_read_again` |
| The last step leaves the Run's outcome; the approver reads and writes held to its item | `tests/test_steps.py::test_the_last_step_leaves_the_outcome`, `tests/test_steps.py::test_the_approver_holds_to_its_item` |
| A Result is held to the Decision that admitted its Run; each of these rules has a mutant that a test kills | `tests/test_apply.py::test_what_a_result_is_held_to_is_the_decision_that_admitted_its_run`, `tools/mutants.py` |
