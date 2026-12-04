# kernel/

Every decision the Factory makes, as pure functions; each module's docstring says what it holds. `derive.py` tries a pull request's
States in order; the first that applies wins. `config/hooks.json` names the files protected or reported at a stop.

| Rule | Held by |
|---|---|
| No I/O: no file, socket, process, environment variable or clock. The time is the argument `now`. Only `__future__` and `kernel` are imported. No `raise`, no special name, nothing read off a value | `tools/check_purity.py` |
| Nothing is kept: a module holds imports, constants and functions, and no function has a default that can change | `tests/test_tools.py::test_state_kept_between_calls_is_caught` |
| Calls only its own functions, listed builtins and methods, and `_decision` | `tests/test_tools.py::test_the_kernel_calls_nothing_it_is_given`, `tests/test_tools.py::test_a_module_is_called_into_only_at_its_functions` |
| Facts in, Decision out, as plain dictionaries and lists. An argument is never changed | `tests/test_decide.py::test_the_same_inputs_give_the_same_decision` |
| No text from outside: no function takes a comment body or a title | `examples/invalid/facts.carries-prose.json` |
| A reason is a code, `^[a-z_]+$`, never a sentence, in `terms.REASONS` or, an issue's alone, `ISSUE_REASONS` (record 0248) | `examples/invalid/decision.sentence-as-reason.json`, `tests/test_reasons.py::test_every_decision_and_every_member_keeps_to_its_set` |
| Fail to a deferral or a Hold. Defaults: `opened_for` unread is no fix (0216); the next rows' | `tests/test_decide.py::test_unreadable_capacity_defers`, `tests/test_decide.py::test_the_authors_fix_is_admitted_only_on_a_pull_request_the_factory_opened` |
| `acceptance_bounded` absent is not cut: its read short defers all the same (record 1147) | `tests/test_decide.py::test_an_acceptance_read_cut_at_its_bound_defers_on_its_own_code_and_calls_a_person` |
| `timeline_bounded` absent is not cut: its read short defers all the same (record 1149) | `tests/test_decide.py::test_a_timeline_cut_at_its_bound_defers_on_its_own_code_and_calls_a_person` |
| `closes_another_issue` absent names none: its read short defers all the same (record 1318) | `tests/test_decide.py::test_a_bound_pull_request_whose_closing_references_name_another_issue_calls_a_person` |
| The gate imports no Kernel code, the brakes only its codes. Nothing else binds their names or their own; no attribute is assigned | `tests/test_tools.py::test_the_brakes_and_the_gate_stand_apart`, `tests/test_tools.py::test_an_attribute_assigned_is_caught` |
| No number but 0 and 1, but the calendar's that `tools/check_purity.py` pins. A limit is read from `config` | `tests/test_tools.py::test_a_limit_written_into_the_kernel_is_caught`, `tests/test_tools.py::test_only_the_calendar_may_write_a_number` |

## Adding a rule: copy this one

First seek an `@pending` test in `tests/test_decide.py` for your rule: unmark it, move it out of `NotYetHeld`,
and drop "not held yet" where `make verify` names it.

"An empty diff never converges" has three parts; write each twin.
1. The boundary case, first, asserting both sides: `tests/test_decide.py::test_empty_diff_never_converges`.
2. The rule: `derive.py`'s line returning `empty_diff`.
3. The mutant "an empty diff converges", placed as `docs/standards/tests.md` says, one more per place a rule acts, and one
   restoring a changed line.

As needed: a reason or a `complete` flag, `terms.py`; a brake, `brakes.py`; what gates, `gate.py`; a reason a person acts on, a limit, `docs/standards/code.md`;
a fact, `docs/standards/tests.md`; a staleness limit or a transition, `lifecycle/`; a new reason's facts,
`tests/test_transitions.py`; a record's boundary, a row in `docs/decisions/` naming your test.
