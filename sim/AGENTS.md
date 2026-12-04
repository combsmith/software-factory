# sim/

Fake GitHubs: `world.py` for one pull request, `issues.py` for one issue. Each drives the real Kernel (`kernel/`, `kernel/issue.py`), plays the
poller, the Controller, the Runs and the people, injects faults, and checks the invariants after every step. It decides nothing; every decision is the Kernel's.
It states each invariant in its own words, as a call to `check()` with its name, so a changed rule may need a changed invariant. Time is the counter `minute`.
The issue's queue merges nothing while the issue is held or declined: the Controller dequeues the Factory's pull request on a person's hold or close.

| Rule | Held by |
|---|---|
| Draw only with `random()`, through `pick()`; other draws differ between Python versions | `tools/check_repo.py` |
| Every set of facts made here is valid, so a new fact is added here with its schema | `tests/test_simulator.py::test_invariants_hold_under_faults` |
| Every change of State made here is declared in `lifecycle/pull_request.json`, with who made it | `tests/test_simulator.py::test_every_change_of_state_is_checked_with_who_made_it` |
| Every change of State the issue's world makes is declared, with who made it, and the exploration of every change finds it | `tests/test_issue_simulator.py::test_invariants_hold_under_faults` |
| A failure names its seed, and the seed replays | `tests/test_simulator.py::test_a_seed_replays_exactly`, `tests/test_issue_simulator.py::test_a_seed_replays_exactly` |
| A rule the fake applies about GitHub is marked `# GitHub: <code>` where it is applied, and listed once in `grounding.py` with its trials, each quoting in `ASKS` what its page asks, and its fixture, or none | `tools/check_trials.py` |
| A rule no trial asks is grounded only once a trial for it has a page in docs/architecture/trials | `tests/test_tools.py::test_a_fixture_named_for_a_rule_must_exist_and_validate` |
| Until then it names that trial, or says in one sentence why none can; `make verify` prints which | `tests/test_tools.py::test_a_rule_no_trial_asks_names_one_or_says_why_none_can` |
| A grounded rule is read as it states, or named with why not; a recorded refusal is no answer | `tests/test_adapters.py::test_the_port_reads_each_grounded_rule_as_the_fake_assumes_it`, `tests/test_adapters.py::test_a_recorded_refusal_is_no_answer` |
| Only an agent's pull request names its issue; another rests in addressing only while it waits for its author, and gets no fix Run (decision 0216) | `tests/test_simulator.py::test_only_a_pull_request_the_factory_did_not_open_waits_for_its_author` |

What the world serves, and on which seeds, is stated by the `test_the_seeds_*` tests in `tests/test_simulator.py`: read them, not a list here.
A rule about anything else is not exercised here, so its boundary cases are all that hold it. When a seed finds a fault, the fix goes in the Kernel with a boundary case in `tests/test_decide.py`.
An App's write access is the world's own, true, where the port gives a Bot's as false: the Kernel reads an App's only for its type. Known to differ, by `sim/grounding.py`: P-2's queue rules.
