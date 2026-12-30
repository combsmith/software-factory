"""The mutants of `tools/mutants_of/weights.json`: tools/mutants.py runs them."""

TARGETS = ("tools/mutants_of/weights.json",)
MUTANTS = [
    # Issue 2652: a row is named by a mutant or is a test the loader finds. A class no mutant may name weighs nothing.
    ("a row of a class no mutant names is kept", "tools/mutants_of/weights.json",
     '{\n', '{\n"tests.test_tools.Verify": 20,\n',
     ("tests.test_tools.Mutants.test_the_shards_are_dealt_by_the_weight_of_what_each_mutant_names",)),
]
