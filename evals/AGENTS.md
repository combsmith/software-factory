# evals/

What this repo holds of each held-out eval set: one manifest a directory, `<set>/cases.json`, with the Role, the Intent, whether it is a gate set, the count of cases and each case's id and sha256.
The cases themselves live in a private repo under a different owner (design §3.13), read only by the eval job (§4.9), and never here, in a pull request, issue or note.
No count of a kind is written here, as no session here can read a case: the eval job holds the split (decision 0120). `tools/eval_result.py` scores one `result/1` against one case, at run time, where the case is.
`context/task.json` is the context's test (issue 8, "The context's test: a fresh agent adds a rule to the Kernel without being told how"): the sha256 of its one task sentence and of its held-out answer,
and each run of a fresh agent on it, made by `tools/context_eval.sh` at the Maintainer's terminal and recorded by `tools/context_eval.py` with no text of the model's and no word of the rule.

| Rule | Held by |
|---|---|
| A manifest is `eval-set/1`, its count its list's length; a new file here joins `LIVE` in `tools/check_examples.py`, with its schema | `tests/test_evals.py::test_the_manifest_counts_its_cases_and_holds_no_case`, `tools/check_examples.py` |
| Nothing lives here but a manifest in `LIVE` and these rules, and no file here, of any name, holds a case or a diff | `tests/test_evals.py::test_a_case_dropped_under_evals_in_any_file_is_caught` |
| A Result passes a case by raising the Finding it expects, in its category, severity and place, with the coverage agreeing | `tests/test_evals.py::test_a_result_that_raises_the_expected_finding_passes_and_one_that_does_not_fails` |
| A case may name each place its fault is rightly put, in `also_at`; a Finding at any is at the place, and every place must be readable (decision 0143) | `tests/test_evals.py::test_a_finding_at_any_place_the_case_gives_is_at_the_place` |
| A right change passes by covering its criterion as met, with nothing that would hold it (decision 0144) | `tests/test_evals.py::test_a_right_change_is_scored_by_its_coverage`, `tests/test_evals.py::test_a_gating_finding_fails_a_clean_case` |
| A case or a Result that cannot be read scores nothing, a case whose criterion its Role's rubric lacks among them | `tests/test_evals.py::test_a_case_or_a_result_that_cannot_be_read_scores_nothing` |
| An opening's case is scored by its contract or refusal (decision 2539) | `tests/test_evals.py::test_an_opening_is_scored_by_its_contract` |
| A case expects a Finding in the Finding's own categories and severities | `tests/test_evals.py::test_a_cases_categories_are_the_findings` |
| The eval job ends a set of no case before anything is minted, and reads the Release and commit it judges | `tests/test_evals.py::test_a_set_of_no_case_ends_the_run_before_anything_is_read` |
| Each case is fetched into a scratch outside the workspace and scored; only the report, of hashes and codes, reaches it | `tests/test_evals.py::test_each_case_is_fetched_into_the_scratch_and_scored_and_only_the_report_reaches_the_workspace` |
| A set short of 20 of a kind fails the run and closes the gate; its refusal holds no count of a kind | `tests/test_evals.py::test_a_set_short_of_a_kind_fails_the_run_and_closes_the_gate_saying_no_count` |
| A fault of the Engine or the Factory is unreadable by its own code, and the run says so; `harness/eval/canary.py` checks it weekly (decision 0106) | `tests/test_evals.py::test_a_fault_of_the_engine_or_the_factory_is_not_the_reviewers` |
| A run with a kind under its bar or a fault of the run fails, its report written still, with the scorer's codes (decisions 0120 and 0150) | `tests/test_evals.py::test_a_case_not_read_whole_or_failed_fails_the_run_with_its_report_uploaded` |
| A case whose expected Finding is off its rubric is unreadable by a code alone, and asks nothing | `tests/test_evals.py::test_a_case_off_its_rubric_is_unreadable_by_its_code_and_asks_nothing` |
| The facts the set predates are filled in the job alone, and a field made required later fails until it has a row | `tests/test_evals.py::test_the_facts_the_set_was_made_with_read_as_todays_once_filled` |
| A case whose facts are still no `facts/1` is unreadable by a code alone, and asks nothing | `tests/test_evals.py::test_a_case_whose_facts_are_not_current_says_so_by_a_code_alone` |
| A case whose facts or diff would refuse its Task is unreadable by a code of its own, and asks nothing | `tests/test_evals.py::test_what_would_refuse_a_cases_task_says_so_by_a_code_of_its_own` |
| A case of another set, or no case, is unreadable and asks nothing | `tests/test_evals.py::test_a_case_that_is_no_case_of_this_set_is_unreadable` |
| The gate passes only this set's report on this commit for this Release, each kind's bar cleared; a missed blocking case closes nothing alone (0120, 0150) | `tests/test_evals.py::test_the_gate_passes_only_this_sets_report_on_this_commit_for_this_release` |
| The fetch takes its token from its own environment alone, and reads with it, never writes | `tests/test_evals.py::test_the_fetch_step_takes_its_token_from_its_environment_alone` |
| The job reads and writes a file of its own directory alone, named by one part | `tests/test_evals.py::test_the_job_reads_and_writes_a_file_of_its_own_directory_alone` |
| A case is reviewed by the Task and the Engine a live Run is, with nothing of the home reaching the CLI | `tests/test_evals.py::test_a_case_is_reviewed_by_the_task_and_the_engine_a_live_run_is` |
| A case that names other content, or comes too late, is not reviewed; the step's time is held inside the job's | `tests/test_evals.py::test_a_case_that_names_other_content_or_comes_too_late_is_not_reviewed` |
| The report names the model that answered, the prompt and rubric by sha256, and each case's turns, cost and seconds; another model is said in the run line | `tests/test_evals.py::test_a_report_names_the_model_prompt_and_rubric_and_what_each_case_used` |
| The report is written whatever a case raised; a step prints counts and codes alone | `tests/test_evals.py::test_the_run_step_writes_the_report_whatever_a_case_raised`, `tests/test_evals.py::test_a_step_says_counts_and_codes_and_never_what_it_raised` |
| The review Intent's set has its cases, and the cutover waits on them | `tests/test_evals.py::test_the_review_intents_eval_set_has_its_cases`, for the set; `tests/test_release.py::Cutover.test_each_rule_refuses_with_its_own_code`, for the cutover's gate |
| A run's record holds paths, counts and verdicts, no word of the model's; unread, no record | `tests/test_tools.py::test_the_record_holds_paths_counts_and_verdicts_and_no_model_text`, `tests/test_tools.py::test_what_cannot_be_read_makes_no_record` |
| The runner gives the CLI the named environment alone and judges by the held-out test, `make verify` and the mutation check | `tests/test_tools.py::test_a_run_is_judged_and_recorded_with_no_model_text` |
| The runner refuses before it asks anything of the model | `tests/test_tools.py::test_each_refusal_stops_before_anything_is_asked` |
| The context's test passes three of three on its task, and the slice-0 exit waits on it | `tests/test_evals.py::test_a_fresh_agent_given_the_repo_adds_a_rule_and_passes_the_check`, not held yet |
