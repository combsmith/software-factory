# config/

The Factory's settings, as data; each file's schema under `schemas/` says what it holds.

| Rule | Held by |
|---|---|
| A new file here is added to `LIVE` in `tools/check_examples.py`, with its schema | `tools/check_examples.py` |
| Every limit the Kernel reads is in `defaults.json`, but a Lifecycle's staleness limits, never copied here | `tests/test_tools.py::test_a_limit_written_into_the_kernel_is_caught`, `examples/invalid/config.a-staleness-limit-copied-from-the-lifecycle.json` |
| The author Role owns no category, and security is never accepted as declined or deferred | `tools/check_authority.py` |
| Each deterministic Lens names its check and its App | `examples/invalid/config.a-required-lens-with-no-app.json`, `examples/invalid/config.a-required-lens-with-no-check.json` |
| No Lens or check is named twice | `tests/test_tools.py::test_a_lens_or_a_check_named_twice_is_refused` |
| The status on the item never carries a required Lens's or check's name | `tests/test_tools.py::test_the_status_on_the_item_never_carries_a_required_lens_name` |
| Every need in `apps.json` maps to one permission and level, or says what it waits on. An App holds a permission only for a need mapped to it, never for a waiting one; a write need has one App; the reader writes nothing | `tools/check_apps.py` |
| A value held in two files agrees | `tests/test_tools.py::test_a_value_held_twice_must_agree` |
| `feed.json` has one row for each reason the Kernel gives `needs_you`, and one rule for each attention class | `tests/test_tools.py::test_every_reason_that_needs_a_person_says_what_is_asked` |
| `feed.json` has one plain sentence for each reason in `REASONS` (`kernel/terms.py`), with no mention, backtick, line break, placeholder or link | `tests/test_tools.py::test_every_reason_a_pull_request_carries_has_one_plain_sentence` |
| The rubric is the review standard. Add a criterion there; no document describes the review | `tests/test_tools.py::test_a_second_copy_of_the_review_standard_is_caught` |
| The protected paths and each Lens's inputs are one list, in `hooks.json`, the Kernel's too, matched as the hooks match | `tests/test_tools.py::test_the_kernels_matcher_and_the_hooks_agree_on_one_corpus` |
| In `rulesets.json`, CodeQL fails on a security alert of any severity, and a thread left open holds a merge | `examples/invalid/rulesets.a-security-alert-below-high-passes.json`, `examples/invalid/rulesets.a-thread-left-open-merges.json` |
| Nobody bypasses `main`, and only the admin role, whoever holds it, moves a `factory/*` tag | `examples/invalid/rulesets.main-with-a-bypass.json`, `examples/invalid/rulesets.a-release-tag-a-writer-may-move.json` |
| Nobody bypasses the refusal of a branch under the Channels' name, created or updated (decision 0124) | `examples/invalid/rulesets.a-channel-branch-someone-may-bypass-to-make.json`, `tools/check_rulesets.py` |
| Each check `main` requires is a deterministic Lens's, pinned to that Lens's App; `verify` is among them; each code-scanning tool is a Lens no workflow runs | `tools/check_rulesets.py` |
| An approval `main` counts is exactly one, a code owner's, of the last push, a stale one dismissed, and `.github/CODEOWNERS` names only the machine user's team on every path (decision 0092) | `tools/check_rulesets.py` |
| A secret a workflow names has a row in `credential-ages.json` naming its workflows | `tests/test_tools.py::test_every_secret_a_workflow_names_has_a_row_and_each_row_names_its_workflows` |
| A credential near its limit in `credential-ages.json`, or a row that cannot be read, is one alert | `tests/test_controller.py::test_a_credential_near_its_limit_raises_one_alert` |
| The machine user holds write, never maintain, and is a code owner only through `org-leads` | `examples/invalid/machine-user.maintain-somewhere.json`, `examples/invalid/machine-user.not-in-the-code-owners-team.json` |
| JSON, with each key written once | `tests/test_tools.py::test_a_key_written_twice_is_refused` |
