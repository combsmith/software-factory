# software-factory

The decision core of the Factory: a set of agent Roles that turn an issue into a reviewed, merged change, and a Kernel that decides what each Role may do next.
It holds the Kernel, its schemas and checks, a simulator, the Lifecycle, the Controller, the Harness, the guards, the evals, the workflows, the Release's rules, the Role `pr-review` and the ports built so far. Only `adapters/github.py` talks to GitHub.

It follows the org's standards, [combsmith/.github/AGENTS.md](https://github.com/combsmith/.github/blob/main/AGENTS.md), except where `docs/decisions/0014-where-this-repo-departs-from-the-orgs-standards.md` says why not.

## Verify

```
make checks; python3 -m tools.mutants PATH...  # the desk's, before a change is finished: the checks, then the mutants of the files it touches, or all of them for a file of more than 40
make checks-first && make checks && make tests  # CI's, never the desk's: six legs on every pull request and merge group; on the merge group, the mutants its change reaches (records 0182, 1618)
```

Python 3.9 or later; nothing to install. Hooks run the checks alone after an edit and before a stop, refuse a commit not the Maintainer's, and ask before a protected edit or a merge, not in bypass mode.

## The rules that are never broken

Each rule names the check that holds it. A rule no check holds does not belong in this file.

| Rule | Held by |
|---|---|
| The Kernel does no I/O, reads no clock, keeps nothing between calls and calls no function it is given but `_decision`; nor do the guards, which import only themselves | `tools/check_purity.py` |
| State is derived from facts and run records at every call, never stored | `tests/test_decide.py::test_the_same_inputs_give_the_same_decision` |
| An unreadable fact yields a deferral or a Hold, never an action | `tests/test_decide.py::test_incomplete_facts_never_converge_or_admit` |
| A reason is a code, never a sentence, and no text from outside reaches a decision | `tools/check_examples.py` |
| Every message has a schema and an example, and counter-examples are rejected | `tools/check_examples.py` |
| The Lifecycle terminates; the Factory cannot cycle without a bound or a person | `tools/check_lifecycle.py` |
| Every category of Finding has one owner; no Role judges its own work | `tools/check_authority.py` |
| Every Kernel rule has a boundary test, and a mutant that the test kills | `tools/mutants.py` |
| The invariants hold under injected faults, on fixed seeds | `tests/test_simulator.py::test_invariants_hold_under_faults` |
| Nothing is installed or fetched; no secret is written down; outside `adapters/`, only the callers a check lists reach a GitHub write | `tools/check_repo.py`, `tools/check_writes.py` |
| A workflow is pinned, least-privileged, logic-free; a pull request's commits name the Maintainer, a listed account opened it here, its title is `area: change (#N)` | `tools/check_workflows.py`, `tools/commits_are_the_maintainers.py`, `tools/pr_title.py` |
| Every rule, lesson and decision names its check; this file stays short | `tools/check_context.py` |

## Changing the Kernel

1. Read `kernel/AGENTS.md`. It names one existing rule to copy, part by part.
2. Write the boundary case in `tests/test_decide.py`, or take `@pending` off the one that states it. Watch it fail.
3. Change the code in `kernel/`.
4. Add a mutant for the new rule to `tools/mutants.py`, or to its target's file in `tools/mutants_of/` where there is one.
5. Run the desk's two commands under Verify.

## Where to read next

Before editing in a directory, read its `AGENTS.md`: it carries the rules of that place only.

| When you are | Read |
|---|---|
| Writing code, a test or a workflow, or touching a credential or a trust boundary | The one page in `docs/standards/` for it |
| Reviewing a change | `config/rubric-pr-review.json`. It is the review standard; there is no other |
| Asking why the structure is as it is | `docs/decisions/`, one decision to a file |
| About to repeat a mistake | `docs/lessons.md`: each failure, its rule and its check |
| Unsure what a capitalised word means | `docs/glossary.md`. One term, one meaning |
| Needing the design itself | `docs/architecture/software-factory-design.md`: section 0 is one page, and 1.2 says which sections are rules |
| Making a change: its branch, pull request, size and record, and the practices no check holds | `docs/development.md` |
| Running a platform trial, or adding its fixture to `trials/` | The skill `.claude/skills/run-a-platform-trial/SKILL.md` |
| Cutting a Release, moving `next` or rolling it back, or merging what the Factory cannot or may not approve | The skill `.claude/skills/cut-a-release/SKILL.md` |

Not built yet, under names that are reserved: every Role but `pr-review`; `adapters/AGENTS.md`, `controller/AGENTS.md`, `guards/AGENTS.md`, `harness/AGENTS.md` and `release/AGENTS.md` name their parts still to come. A rule waiting on one says so.
