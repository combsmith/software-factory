# schemas/

One JSON Schema for each message that crosses a boundary, and for each data file.

| Rule | Held by |
|---|---|
| Use only the keywords `tools/jsonschema_lite.py` implements; any other is refused | `tests/test_tools.py::test_rejects_a_schema_it_cannot_enforce` |
| `role.schema.json` is protected, at its own path alone: its only job is the authority check's verdict. The other schemas stay pushable (record 0240) | `tests/test_apply.py::Push.test_the_checks_that_hold_a_trust_boundary_are_on_the_repos_own_list` |
| An object never accepts unknown fields: `additionalProperties` is false, or a schema | `tests/test_tools.py::test_a_schema_that_accepts_unknown_fields_is_caught` |
| Every schema has an example in `examples/`, or is the schema of a data file | `tools/check_examples.py` |
| What a schema exists to refuse is a file in `examples/invalid/`, which must be rejected | `tools/check_examples.py` |
| Facts and a Decision have no field for prose: no title, no body, no sentence | `examples/invalid/facts.carries-prose.json`, `examples/invalid/decision.sentence-as-reason.json` |
| A time is UTC to the second in one text format, so that times compare as text | `examples/invalid/facts.time-in-another-format.json` |
| In what one Run carries (`task`, `result`, `effect`, `disposition`, `run-name`) a string is a code: an `enum`, a `const` or an anchored pattern, unless named `body` | `tests/test_tools.py::test_a_string_that_is_neither_a_code_nor_a_body_is_caught` |
| A Result names no Role, App, actor, content id or commit: each is the Task's. Effects are one list for each type | `examples/invalid/result.carries-a-commit-hash.json`, `tests/test_tools.py::test_each_effect_type_is_requested_by_its_own_list` |
| A push's patch is text under `body` and names nothing of where it lands; its bundle stays required | `tests/test_tools.py::test_a_pushs_patch_is_text_under_body_and_names_nothing_else` |
| A draft is the model's title and body, each text under `body` within GitHub's bounds less `apply`'s closing line, and names nothing of where it opens | `tests/test_tools.py::test_a_draft_is_the_models_title_and_body_alone_within_githubs_bounds` |
| A definition is referenced by file, `<kind>.schema.json#/$defs/<name>`, in the mapping the caller passes, and read against that schema; nothing is read from disk | `tests/test_tools.py::test_a_reference_to_another_schema_is_followed` |
| A `$ref` stands alone, and one that comes round to itself is refused | `tests/test_tools.py::test_a_reference_with_keywords_beside_it_is_refused`, `tests/test_tools.py::test_a_reference_that_comes_round_to_itself_is_refused` |
| Each schema is in one class of `ENVELOPE`: a document carries `schema`, its identity and `release`; a record or a data file `schema` alone; a part nothing | `tests/test_tools.py::test_a_schema_without_its_envelope_is_caught` |
| The feed's one text is the title, under `untrusted`; the facts have no field for one | `tests/test_tools.py::test_text_is_let_through_only_untrusted_or_in_a_body`, `examples/invalid/facts.carries-the-title.json` |
| `feed/1`'s one text is `sentences`, in its shape alone: strings under the one plain pattern, at most 100 characters | `tests/test_tools.py::test_the_feeds_sentences_are_text_only_on_the_feed_and_in_their_shape` |
