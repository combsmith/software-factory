# release/

How the Factory ships itself. `rings.json` names the two Channels, what each serves, and the evidence a Release needs from `next` before it reaches `stable`. `cut.py` and `promote.py` hold the rules that move a Channel, pure: each is given the
refs and the facts, and returns the writes or one code. `current.py` names a commit's one Release. `move.py` prints a step's plan from what was read, and runs the step: it sends each write, reads it back and records the Deployment. The tags themselves are
read by `adapters/tags.py`; `fixtures/` keeps what GitHub answered a Release's reads and steps. How to cut, and who may, is the skill `.claude/skills/cut-a-release/SKILL.md`. `notes.py` writes a cut's notes.

| Rule | Held by |
|---|---|
| A Release is cut only from a verified commit of `main`, newer than every Release, of the Channel's major | `tests/test_release.py::test_each_rule_of_a_cut_refuses_with_its_own_code` |
| `next` moves only through the eval gate, judged for that Release and read before anything is written | `tests/test_release.py::test_a_closed_eval_gate_refuses_every_cut_and_move_and_burns_no_version` |
| A step moves only a Channel the ring file declares, to a commit one Release names alone | `tests/test_release.py::test_only_a_channel_the_ring_file_declares_is_moved`, `tests/test_release.py::test_a_channel_moves_only_to_a_commit_one_release_names_alone` |
| No step writes a Release tag; `stable` moves only by a promotion or a rollback | `tests/test_release.py::test_no_step_writes_a_release_tag_and_none_names_anything_but_a_channel`, `tests/test_release.py::test_stable_moves_only_by_a_promotion_or_a_rollback` |
| A rollback passes no gate and only moves back, by default one Release | `tests/test_release.py::test_a_rollback_passes_no_gate_and_never_moves_forward`, `tests/test_release.py::test_a_rollback_by_default_takes_the_greatest_release_below_the_one_next_is_on` |
| A commit's Release is its one Release tag; a Channel never is one, and two are none | `tests/test_release.py::test_a_commit_with_no_release_or_two_resolves_to_none` |
| The rules import nothing but each other | `tools/check_release.py` |
| Notes list each subject once by area, in merge order; publishing never fails a cut | `tests/test_release.py::test_the_notes_list_each_subject_once_under_its_area_in_the_order_merged`, `tests/test_release_step.py::Notes.test_a_failure_never_changes_the_cut` |
| `cutover.py` cuts a family over to `stable` alone, paused, with its eval set, if no line serves it | `tests/test_release.py::Cutover.test_each_rule_refuses_with_its_own_code` |
| No repo and Intent family is served by two Channels | `examples/invalid/rings.a-repo-on-two-channels.json` |
| `stable` moves forward only on Runs behind the Release, each Effect read back, and every family's eval | `examples/invalid/rings.promotion-with-no-runs.json`, `tests/test_release.py::test_each_rule_of_a_promotion_refuses_with_its_own_code` |
| The tags are read whole or not at all, and nothing is read at any tag | `tests/test_release.py::test_tags_are_read_whole_or_not_at_all`, `tests/test_release.py::test_a_move_reads_refs_and_nothing_at_any_tag` |
| Each page GitHub links is read, of this list alone and to a bound | `tests/test_release.py::test_each_page_github_links_is_read_and_only_this_lists` |
| A fixture holds no credential, and no header a trial's fixture drops | `tests/test_release.py::test_the_refs_github_answered_are_read_as_the_port_reads_them` |
| A fixture of a Release's runs keeps its schema, and says nothing its exchanges do not show; its log keeps the step's lines alone | `tests/test_release.py::test_an_item_that_says_other_than_its_own_exchanges_is_refused` |
| The first cut was refused by the closed gate, and wrote no tag and no Deployment (`fixtures/gate.v0-1-0.json`) | `tests/test_release.py::test_the_first_cut_was_refused_by_the_closed_gate_and_wrote_nothing` |
| Each cut moved `next` and recorded its Deployment; no Release moved or was cut twice | `tests/test_release.py::test_the_first_cut_moved_next_and_its_release_is_neither_moved_nor_cut_again`, `tests/test_release.py::test_the_next_cut_moved_next_on` |
| A rollback asked while one Release stood was refused, as the rules refuse it, and moved and recorded nothing (`fixtures/rollback.refused.json`) | `tests/test_release.py::test_a_rollback_with_no_earlier_release_was_refused_and_moved_nothing` |
| The step sends each write through the token it is given, reads it back, and records each move of `next` | `tests/test_release_step.py::test_a_cut_creates_the_release_moves_next_reads_each_back_and_records_the_deployment` |
| It stops at the first write GitHub refused, or not read back, read twice, on its commit as the one Release planned | `tests/test_release_step.py::test_a_write_not_read_back_stops_the_step_there` |
| It moves a Channel only from where the plan read it (decision 0080) | `tests/test_release_step.py::test_next_moved_since_the_plan_stops_the_step_before_it_moves`, `tests/test_release_step.py::test_stable_moved_since_the_plan_stops_a_promotion` |
| The eval gate is closed by anything not read whole, or not the eval job's own pass for the commit and Release | `tests/test_release_step.py::test_the_eval_gate_is_closed_by_anything_not_read_whole_or_not_passed` |
| `verify` counts only as GitHub Actions' one success on the commit, from `.github/workflows/verify.yml` (decision 0080) | `tests/test_release_step.py::test_verify_counts_only_from_verify_yml_as_the_kernels_lens_reads_it` |
| A commit counts as on `main` only by GitHub's comparison of it with `main`'s head, read by its branch's ref | `tests/test_release_step.py::test_the_facts_of_a_commit_on_main_verified_and_judged` |
| A move forward is gated for the Release it moves to | `tests/test_release_step.py::test_a_move_forward_reads_the_facts_of_the_release_it_moves_to` |
| A rollback reads no fact of the commit it moves to | `tests/test_release_step.py::test_a_rollback_reads_no_fact_and_moves_next_back` |
| A Release is never written twice; a Channel is created once and moved with force after | `tests/test_release_step.py::test_a_release_is_created_and_a_channel_created_once_then_moved_with_force` |
| A Deployment counts only as one of the commit moved to, its status success | `tests/test_release_step.py::test_a_deployment_of_next_is_recorded_with_its_status` |
| Only `.github/workflows/release.yml` runs the step, held to its shape (decisions 0076 and 2113): its dispatcher the Maintainer, a first attempt | `tests/test_release_workflow.py::test_each_counter_example_is_refused_for_its_one_fault` |
| No other workflow names the release job's environment, key, token or step | `tests/test_release_workflow.py::test_only_release_yml_names_the_release_jobs_environment_key_token_or_step` |
| A cut with no version is of the next patch of its major; the schedule's, of its newest eval's commit (decision 2785) | `tests/test_release_step.py::test_the_schedules_cut_is_of_the_commit_the_newest_scheduled_eval_judged` |
| The step keeps its exchanges held to lists and redacted, never changing what it does | `tests/test_release_exchanges.py::test_the_leak_surface_is_left_out`, `tests/test_release_exchanges.py::test_a_step_that_stops_or_fails_still_keeps_what_it_sent` |
