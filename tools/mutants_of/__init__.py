"""The mutants of every file, the Kernel's among them, one file to a target: tools/mutants.py runs them.

A file here is named for its target, as `area_named` in tools/mutants.py names it, and holds TARGETS, the paths its mutants
break, and MUTANTS. tools/mutants.py finds each by the walk, in the order of the names, so no list names one. What two
or more files use is in common.py. This file holds its docstring alone, so that importing a file here runs no code but
the file's own, which is data (tools/check_decisions.py, issue 1388).
"""
