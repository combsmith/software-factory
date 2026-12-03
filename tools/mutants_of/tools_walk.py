"""The mutants of `tools/walk.py`: tools/mutants.py runs them."""

BOUNDED = ("tests.test_tools.Verify.test_a_text_too_deep_for_ast_parse_is_refused_before_it_is_parsed",)

TARGETS = ("tools/walk.py",)
MUTANTS = [
    # Issue 1537: a text is bounded from its tokens before ast.parse, which on Python 3.9.6 crashes the process on one
    # deep enough, and its tree after.
    ("a text is parsed however deep its lines", "tools/walk.py",
     "    shallow(text, filename)\n    try:\n", "    try:\n", BOUNDED),
    ("a line at the bound on its operators and keywords is refused", "tools/walk.py",
     "            if count > DEEPEST:\n", "            if count >= DEEPEST:\n", BOUNDED),
    ("a keyword is not counted toward a line's bound", "tools/walk.py",
     " not in FLAT \\\n                    or token.type == tokenize.NAME and keyword.iskeyword(token.string):\n",
     " not in FLAT:\n", BOUNDED),
    ("an opening bracket is not counted toward a line's bound", "tools/walk.py",
     'FLAT = (")", "]", "}", ",")\n', 'FLAT = ("(", ")", "[", "]", "{", "}", ",")\n', BOUNDED),
    ("a logical line over many is counted apart in each", "tools/walk.py",
     "            if token.type == tokenize.NEWLINE:\n", "            if token.type in (tokenize.NEWLINE, tokenize.NL):\n",
     BOUNDED),
    ("a text's elif are not counted", "tools/walk.py",
     '                elifs += token.string == "elif"\n', "                elifs += 0\n", BOUNDED),
    ("a line ended by a carriage return alone is not read as ast.parse reads it", "tools/walk.py",
     '    lines = io.StringIO(text.replace("\\r\\n", "\\n").replace("\\r", "\\n")).readline\n',
     "    lines = io.StringIO(text).readline\n", BOUNDED),
    ("a text tokenize cannot finish is not refused", "tools/walk.py",
     "    except tokenize.TokenError as err:\n", "    except LookupError as err:\n", BOUNDED),
    ("a text too deep for ast.parse on Python 3.12 is not refused", "tools/walk.py",
     "    except (RecursionError, MemoryError):", "    except LookupError:", BOUNDED),
    ("a tree is given however deep", "tools/walk.py",
     "        if depth > DEPTH:\n", "        if False:\n", BOUNDED),
    ("a tree at the bound on depth is refused", "tools/walk.py",
     "        if depth > DEPTH:\n", "        if depth >= DEPTH:\n", BOUNDED),
]
