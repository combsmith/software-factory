# 2650. The test legs are dealt by what each test weighs

Status: accepted. 2026-12-29, the Solution Architect; issue 2649. Extends decision 1451 from the mutant shards to the legs of `make tests`.

## Decision

`tools/verify.py` deals the tests among CI's legs by weight, as decision 1451 deals the mutant shards. A test weighs its row of `tools/mutants_of/weights.json`, timed on the shards' 40 seeds. A test of the simulators runs 300 seeds and then 40 again, so weighs 8.5 times its row. A test with no row, or with a row that is no whole number above 0, weighs the floor. A row of a class or a module weighs none of its tests.

The heaviest test is dealt first, to the lightest leg so far; ties go to the first leg, then to the first test found. Each leg keeps the order the loader found its tests in. With no weights, the legs are dealt by place, as before. The matrix is unchanged.

`weights`, `leg_weight`, `dealt` and `suite` in `tools/verify.py` hold the exact form.

Limits:
- The weights were timed once at a desk; a new slow test weighs the floor until it is timed.
- The factor 8.5 is the ratio of seeds, not a timing of the legs.
- A push may change the weights, and so its own legs' times, never which tests run.
- As in decision 1451, this balances the work, not the runners.
- A test whose row outweighs a leg's share is dealt alone: on run 52438634707 one row was 4.5 times its test's CI time.

## Why

Dealing by place moved every test after an added one to another leg. On run 52420724061, one test added put the two seeded fault tests in one leg, whose tests took 1217 seconds against 659, and the leg was cut at its 22 minutes. Pinning the heavy tests to legs was rejected: each new heavy test would need a pin. A heavy-first list and a clock read at deal time were rejected as in decision 1451.

## Boundaries

| Boundary | Check |
|---|---|
| Each test is dealt to one leg | `tests/test_tools.py::Verify.test_the_legs_of_make_verify_run_every_test_once`, `tools/verify.py`, mutant: "a test is dealt to two legs" |
| The heaviest test is dealt first | `tests/test_tools.py::Verify.test_the_legs_of_make_verify_run_every_test_once`, `tools/verify.py`, mutant: "the legs are dealt in the tests' order, not by weight" |
| A test goes to the lightest leg, never another | `tests/test_tools.py::Verify.test_the_legs_of_make_verify_run_every_test_once`, `tools/verify.py`, mutant: "a test is dealt to the heaviest leg" |
| Each leg keeps the tests' order | `tests/test_tools.py::Verify.test_the_legs_of_make_verify_run_every_test_once`, `tools/verify.py`, mutant: "a leg loses the tests' order" |
| A test with no row weighs the floor | `tests/test_tools.py::Verify.test_the_legs_of_make_verify_run_every_test_once`, `tools/verify.py`, mutant: "a test no leg weight lists weighs nothing" |
| A test of the simulators weighs its two runs | `tests/test_tools.py::Verify.test_the_legs_of_make_verify_run_every_test_once`, `tools/verify.py`, mutant: "a test of the simulators weighs as any other" |
| Weights that cannot be read deal each leg by place | `tests/test_tools.py::Verify.test_the_legs_of_make_verify_run_every_test_once`, `tools/verify.py`, mutant: "an unreadable weights file stops the legs" |
