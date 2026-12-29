# guards/
Pure guards on a Role's writes: what each may land, or a code why not. `patch.py` a patch, `push.py` a push, `opening.py` a draft, `workflows.py` a job, `judged.py` a Role's judges, `grant.py` push grants, `contracted.py` qa-lead's push, `kept.py` tests.
A guard binds the Role that writes this repo's code. So it lives here, never in `kernel/` or `adapters/`, where that Role may push; a port hands a guard what it read, and the Harness calls it. A guard reads nothing itself.

| Rule | Held by |
|---|---|
| No I/O: no file, socket, process, environment variable or clock. Nothing is kept between calls. No `raise`, no special name, no number but 0 and 1; each rule here has a mutant a test kills | `tools/check_purity.py`, `tools/mutants.py` |
| A guard calls nothing it is given, no `_decision`; no module is named as the Kernel's terms, gate or brakes are | `tests/test_tools.py::test_the_guards_are_held_as_the_kernel_is_and_import_themselves_alone` |
| Only `__future__` and `guards` are imported, `guards` by its name and never relatively. Never the Kernel: it is not protected whole, so no guard rests on it | `tests/test_tools.py::test_the_guards_are_held_as_the_kernel_is_and_import_themselves_alone` |
| Every folder here has an `__init__.py` and holds the source the check reads and an `AGENTS.md` alone, no link: Python imports what was read | `tests/test_tools.py::test_the_guards_are_the_package_python_imports_and_read_nothing_off_a_value` |
| Nothing is read of a value but by a built-in type's method called; a module's name is bound by its import alone | `tests/test_tools.py::test_the_guards_are_the_package_python_imports_and_read_nothing_off_a_value` |
| A Role's push touching `guards/` is refused: a protected path | `tests/test_apply.py::test_a_push_is_held_to_the_bases_list_by_each_class_of_path` |
| A package at the top of the repo is one of verify's inputs, whole, and this one is | `tests/test_tools.py::test_every_package_at_the_top_of_the_repo_is_a_lens_input_whole` |
| A patch is read section by section as git writes it: each one's kind, its two names and its modes | `tests/test_guards.py::test_a_patch_is_read_section_by_section_as_git_writes_it` |
| A name is read one way: unquoted, of a narrow set of characters and no more parts than a bound; each line that names a file agrees with the header | `tests/test_guards.py::test_a_name_is_read_one_way_or_not_at_all` |
| Unreadable, never fewer changes: what git does not write, a path on two new sides, named once renamed or removed, read once made, moved once changed, a file under one made | `tests/test_guards.py::test_what_is_not_a_patch_as_git_writes_it_is_unreadable` |
| A section's hunks are read as their headers count them, each line on its side, with git's marker of a last line that ends in no newline | `tests/test_guards.py::test_a_sections_hunks_are_read_as_their_headers_count_them` |
| A hunk or a side git does not write makes its patch unreadable: out of order or place, changing nothing, in a form or with no index line git never writes; so does a NUL | `tests/test_guards.py::test_a_hunk_or_a_side_git_does_not_write_is_unreadable` |
| The files a patch reads are named once each, and a new file reads none | `tests/test_guards.py::test_sources_names_each_file_a_patch_reads_once_and_no_new_file` |
| A hunk stands in the file where its header says: nothing is searched for, and no line is matched loosely | `tests/test_guards.py::test_a_hunk_stands_where_its_header_says_and_nowhere_else` |
| The newline at a file's end is as the patch says: git's marker stands only where a last line has none, and no line follows it | `tests/test_guards.py::test_the_newline_at_a_files_end_is_as_the_patch_says` |
| A patch lands the bytes it says and no others, or nothing | `tests/test_guards.py::test_a_patch_lands_the_bytes_it_says_and_no_others` |
| A new, a removed, a renamed and a copied file are each what the patch says; a copy reads the admitted commit's file | `tests/test_guards.py::test_a_new_a_removed_a_renamed_and_a_copied_file_are_each_what_the_patch_says` |
| No file is written twice or copied twice, and none where the tree holds one the patch does not name | `tests/test_guards.py::test_a_file_is_written_once_and_only_where_the_patch_says_it_stands` |
| What is no file is never written: a link, a submodule, a path under a file, or one where a directory stands, in the tree the push leaves | `tests/test_guards.py::test_what_is_no_file_is_never_written` |
| No file lands where it, or a directory above it, differs by case, canonical form or an ignorable character alone from another path the push leaves | `tests/test_guards.py::test_no_file_lands_beside_another_that_differs_by_case_alone` |
| A name is folded as macOS folds it, decomposed, folded in case and decomposed again, wherever that is ASCII, and Unicode 13.0's ignorable characters dropped | `tests/test_guards.py::test_a_name_is_folded_as_macos_folds_it_wherever_that_is_ascii` |
| A tree in no shape a port gives, and a file's bytes it did not hand over, are refused under a code of their own, never one of the Role's | `tests/test_guards.py::test_what_a_port_did_not_read_is_refused_under_its_own_code` |
| What it lands is what git lands, on fixed seeds, of a patch as git writes it and of the same patch broken | `tests/test_guards.py::test_a_patch_as_git_writes_it_lands_what_git_would` |
| A push is told whole, each part of its exact type, or begins nothing under a code | `tests/test_guards.py::test_a_push_is_told_whole_or_begins_nothing`, `tests/test_guards.py::test_a_pushs_changes_are_what_applied_gives_path_by_path` |
| `apply` is asked about the paths that land; a state in no shape lets nothing leave | `tests/test_guards.py::test_the_paths_apply_is_asked_about_are_the_paths_that_land`, `tests/test_guards.py::test_a_state_in_no_shape_lets_nothing_leave` |
| A push reads its branch, its commit, the commit's tree and any of its files, once each and in order | `tests/test_guards.py::test_a_push_reads_its_branch_commit_tree_and_files_once_each_in_order` |
| The tree's listing is the port's, marked whole, at the tree the commit names | `tests/test_guards.py::test_a_listing_the_port_did_not_mark_whole_or_read_at_another_tree_is_refused` |
| Every stop of a read or a write gives the code of its class: a 429 its own, a write's 401 the port's | `tests/test_guards.py::test_each_read_says_whose_a_stop_is`, `tests/test_guards.py::test_each_write_says_whose_a_stop_is` |
| Writes follow and end the branch and listing reads; tree, commit and branch read back | `tests/test_guards.py::test_nothing_is_written_before_the_branch_and_the_listing_were_read`, `tests/test_guards.py::test_a_push_lands_its_commit_and_branch_read_back` |
| One blob of each written content, and one tree naming exactly the changes | `tests/test_guards.py::test_a_blob_is_made_once_of_each_written_content`, `tests/test_guards.py::test_the_one_tree_names_exactly_the_changes_by_the_blobs_made` |
| A draft's title and body, as GitHub renders them, link no issue by its syntax, mention no one, close nothing | `tests/test_guards.py::test_a_drafts_title_and_body_are_text_this_reads`, `tests/test_guards.py::test_a_draft_links_mentions_and_closes_nothing` |
| A job's settings files and its workflow are on the base's list, word for word or under a folder | `tests/test_guards.py::Settings.test_a_jobs_settings_on_the_bases_list_pass_and_off_it_are_refused` |
| What a job's table of keys, actions at their pins, inputs and `env:` names does not name is refused, never passed | `tests/test_guards.py::Settings.test_what_the_table_does_not_name_is_refused` |
| An unseen rule or report refuses a push grant | `tests/test_guards.py::Grant.test_each_rule_the_read_cannot_see_refuses_the_grant_by_its_code`, `tests/test_guards.py::Grant.test_each_report_from_outside_the_workflows_refuses_the_grant_by_its_code` |
