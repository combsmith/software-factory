"""The mutants of `sim/issues.py`: tools/mutants.py runs them."""

F849_WORLD = ("tests.test_issue.Unreadable.test_the_issue_world_meets_a_timeline_past_the_bound_under_faults_and_calls_a_person",)

F849_BROKEN_WORLD = ("tests.test_issue.Unreadable.test_the_issue_world_meets_a_broken_chain_of_spans_under_faults_and_calls_a_person",)
I29 = ("tests.test_issue_simulator.IssueSimulation.test_no_implementing_round_is_admitted_on_a_contract_no_person_approved",)
CONVERTS = ("tests.test_issue_simulator.IssueSimulation.test_an_app_converting_the_factorys_draft_takes_nothing_back",)
TARGETS = ("sim/issues.py",)
MUTANTS = [
    # Issue 1223: an issue's Run killed past its limit may end on a person's code, and the issue is held for a person.
    ("the issue world never ends a Run on a person's code", 'sim/issues.py',
     '        self.persons = random.Random("persons %d" % seed) if seed % PERSON_EVERY == PERSON else None\n',
     '        self.persons = None\n',
     ("tests.test_issue_simulator.IssueSimulation.test_the_seeds_end_a_run_on_a_persons_code",)),
    # Issue 1216: a head is told pushed only where a listed opening Run recorded pushing it.
    ("a planted branch is told as pushed", 'sim/issues.py',
     '            "branch_pushed": None if self.branch_head is None else self.branch_head in {\n'
     '                self.pushed.get(r["run"]) for r in self.records() if r["intent"] == issue.OPENING},\n',
     '            "branch_pushed": None if self.branch_head is None else True,\n',
     ("tests.test_issue_simulator.IssueSimulation.test_the_seeds_plant_a_branch_the_factory_never_pushed",)),
    # Issue 838: where the branch does not exist, the opening Run is admitted for the commit it lands on.
    ("the issue world serves no default branch's head", "sim/issues.py",
     '            "base_head": "%040x" % (0xba5e0000 + self.minute),\n', "",
     ("tests.test_issue_simulator.IssueSimulation.test_invariants_hold_under_faults",)),
    ("the issue world's default branch never moves", "sim/issues.py",
     '"%040x" % (0xba5e0000 + self.minute),\n', '"%040x" % 0xba5e0000,\n',
     ("tests.test_issue_simulator.IssueSimulation.test_invariants_hold_under_faults",)),
    ("the issue world's apply asks again with no base", "sim/issues.py",
     '            if run["base"] is not None:\n                admitted["admit"]["base_head"] = run["base"]\n', "",
     ("tests.test_issue_simulator.IssueSimulation.test_invariants_hold_under_faults",)),
    ("the issue world's apply forwards another base", "sim/issues.py",
     '                admitted["admit"]["base_head"] = run["base"]\n', '                admitted["admit"]["base_head"] = "f" * 40\n',
     ("tests.test_issue_simulator.IssueSimulation.test_invariants_hold_under_faults",)),
    ("the issue world keeps no base for a Run", "sim/issues.py",
     '"base": d["admit"].get("base_head")}', '"base": None}',
     ("tests.test_issue_simulator.IssueSimulation.test_invariants_hold_under_faults",)),
    ("the issue world lists a Run with the base it keeps", "sim/issues.py",
     'if k not in ("minute", "head", "base")}', 'if k not in ("minute", "head")}',
     ("tests.test_issue_simulator.IssueSimulation.test_invariants_hold_under_faults",)),
    # Issue 299: every actor's write access, in both worlds, read from the permission each serves (decision 0048).
    ("the issue world asks a person's fixed write access", 'sim/issues.py',
     'by["kind"] == "human" and told(by)["can_write"] is True',
     'by["kind"] == "human" and by["can_write"] is True', ("tests.test_issue_simulator.IssueSimulation.test_every_actors_write_access_is_read_from_the_permission",)),
    ("the issue world's facts keep each actor's fixed write access", 'sim/issues.py',
     '        return told({\n            "schema": "issue-facts/1"',
     '        return ({\n            "schema": "issue-facts/1"', ("tests.test_issue_simulator.IssueSimulation.test_every_actors_write_access_is_read_from_the_permission",)),
    # Issue 251: P-44's lane, one Run holding it and at most one waiting, kept by one function for both worlds.
    ("the issue's world queues past the lane", "sim/issues.py", "        self.enqueue(run)\n", "        self.runs.append(run)\n",
     ("tests.test_simulator.Simulation.test_a_newer_run_cancels_the_one_waiting_in_each_world",)),
    ("the issue's lane is not the shared one", "sim/issues.py", "        queue_in_lane(self.runs, run, self.note)\n",
     "        self.runs.append(run)\n", ("tests.test_simulator.Simulation.test_a_newer_run_cancels_the_one_waiting_in_each_world",)),
    # Decision 0234: an issue's timeline and its linked pull requests' are read to a bound, and past it the issue defers on
    # its own code and calls a person.
    ("the issue world never bounds a timeline", 'sim/issues.py',
     'facts["timeline_bounded"] = short in ("linked", "timeline") and fault < 0.11', 'facts["timeline_bounded"] = False', F849_WORLD),
    ("the issue world bounds only a linked read", 'sim/issues.py',
     'facts["timeline_bounded"] = short in ("linked", "timeline") and fault < 0.11', 'facts["timeline_bounded"] = short == "linked" and fault < 0.11', F849_WORLD),
    ("the issue world bounds a read it did not read short", 'sim/issues.py',
     'facts["timeline_bounded"] = short in ("linked", "timeline") and fault < 0.11', 'facts["timeline_bounded"] = short not in ("linked", "timeline") and fault < 0.11', F849_WORLD),
    ("the issue world never breaks a chain of spans", 'sim/issues.py',
     'facts["spans_broken"] = short == "linked" and 0.11 <= fault < 0.125', 'facts["spans_broken"] = False', F849_BROKEN_WORLD),
    ("the issue world breaks a chain beside a list it read whole", 'sim/issues.py',
     'facts["spans_broken"] = short == "linked" and 0.11 <= fault < 0.125', 'facts["spans_broken"] = short != "linked" and 0.11 <= fault < 0.125', F849_BROKEN_WORLD),
    # Issue 1457: the issue world carries a deferral's start and count as the pass does.
    ("the issue world carries no deferral", 'sim/issues.py',
     '            return {"deferred_since": self.deferring["since"], "deferred_passes": self.deferring["passes"] + 1}\n',
     '            return {"deferred_since": self.now(), "deferred_passes": 1}\n', ('tests.test_simulator.Simulation.test_a_short_read_that_lasts_calls_a_person_in_each_world',)),
    ("the issue world counts a carried deferral two passes on", 'sim/issues.py',
     '            return {"deferred_since": self.deferring["since"], "deferred_passes": self.deferring["passes"] + 1}\n',
     '            return {"deferred_since": self.deferring["since"], "deferred_passes": self.deferring["passes"] + 2}\n', ('tests.test_simulator.Simulation.test_a_short_read_that_lasts_calls_a_person_in_each_world',)),
    ("the issue world's short timeline ends before a deferral lasts", 'sim/issues.py',
     'LASTING_EVERY, LASTING, LASTING_FROM, LASTING_FOR = 13, 9, 5, 60\n',
     'LASTING_EVERY, LASTING, LASTING_FROM, LASTING_FOR = 13, 9, 5, 30\n', ('tests.test_simulator.Simulation.test_a_short_read_that_lasts_calls_a_person_in_each_world',)),
    # Issue 2635: no implementing Run admitted or applied on a contract no person approved, changed or unreadable (I-29).
    ("the issue world admits a round on any contract", 'sim/issues.py',
     '        self.check(draft.get("contract") in ("approved", "none"),\n', '        self.check(True,\n', I29),
    ("the issue world names no author Role", 'sim/issues.py', ', author_role="dev-lead")', ')', I29),
    ("the issue world applies a round on any contract", 'sim/issues.py',
     '            self.approved(self.linked, self.implemented[run["run"]], "applied")\n', '            pass\n', I29),
    ("the issue world draws no contract no person approved", 'sim/issues.py',
     'CONTRACTS = ("approved", "not_approved", "changed")\n', 'CONTRACTS = ("approved", "approved", "approved")\n', I29),
    ("the issue world reads every contract", 'sim/issues.py',
     '        if self.faults and mine and self.drafts.random() < 0.05:\n', '        if False:\n', I29),
    ("the issue world's draft never fails its checks", 'sim/issues.py',
     '"failing" if self.drafts.random() < 0.5 else "passing"', '"passing"', I29),
    # Issue 2635 after decision 2646: nor a draft marked ready on a contract no person approved.
    ("the issue world marks a draft ready on any contract", 'sim/issues.py',
     '            self.check(ready and p.get("contract") in ("approved", "none"),\n',
     '            self.check(True,\n', I29),
    ("the issue world's person never approves a contract", 'sim/issues.py',
     '            mine[0]["contract"] = "approved"\n', '            pass\n', I29),
    # Issue 2692: another App, or the machine user, converts the Factory's ready pull request to a draft (fault 10).
    ("no App converts the Factory's draft in the issue world", 'sim/issues.py',
     '        self.converter = random.Random("converts %d" % seed) if seed % CONVERTS_EVERY == CONVERTS else None\n',
     '        self.converter = None\n', CONVERTS),
    ("the issue world lets any conversion take the draft back", 'sim/issues.py',
     '        self.check(d["reason"] != "returned_to_draft" or any(\n', '        self.check(True or any(\n', CONVERTS),
    ("the issue world reads the machine user as a stranger", 'sim/issues.py',
     '        return PLATFORM if actor["kind"] in (t.APP, t.MACHINE_USER) else STRANGER_BY\n',
     '        return PLATFORM if actor["kind"] == t.APP else STRANGER_BY\n', CONVERTS),
]
