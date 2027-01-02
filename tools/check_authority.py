"""Mechanical checks on who decides what: who owns each category of Finding, and that nothing speaks for a Lens."""
from __future__ import annotations

import ast
import json
import re
import pathlib

from kernel import terms
from tools import check_apps, walk
from tools.jsonschema_lite import validate

ROOT = pathlib.Path(__file__).resolve().parent.parent
# A Role's name, as role/1 spells one (schemas/role.schema.json).
ROLE_NAME = re.compile(r"[a-z][a-z-]*[a-z]")
MODEL_JUDGED = {"functional", "security", "architecture", "delivery", "reliability",
                "requirements", "uncategorised"}
# What opens a pull request for the Factory, read from the code's syntax (issue 808): an adapter that sends a write to a
# repo's pulls, which only an opening does; a step of the Harness that tools/check_writes.py's CALLERS lists as reaching
# it; and, in that step's module, a call of harness/apply.py's `opened`, which records the Run that opened the pull
# request (decision 0097). The writer of "Acceptance: a pull request the Factory opens is bound to its issue by the Run
# that opened it" (issue 342) is what makes all three true.
HOLE = "\0"         # a value formatted into a path, as `_written` reads one; no text read as written may hold it
OPENS = re.compile(re.escape("/repos/%s/pulls" % HOLE))
CREATES = "PO" + "ST"      # the one write that opens a pull request; spelt apart, as tools/check_writes.py spells its verbs
# What may rebind a name where the syntax cannot see it: a module that names one, as a name, an attribute or an import,
# is read as no opening and no record of one.
DYNAMIC = {"globals", "locals", "vars", "setattr", "delattr", "exec", "eval", "compile", "__import__", "importlib",
           "modules", "__dict__", "__builtins__"}
# A scope of its own inside a function or a module, whose body runs only when it is called, or not as the scope's.
NESTED = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef, ast.ListComp, ast.SetComp, ast.DictComp,
          ast.GeneratorExp)


def _folded(name: str) -> str:
    """A name as a reader that ignores case and the space around it would read it."""
    return name.strip().casefold()


def manifests(root: pathlib.Path = ROOT) -> dict:
    """Each Role manifest in `roles/`, by its file's name; one that cannot be read is None, and `team` says so."""
    out = {}
    for p in sorted((root / "roles").glob("*.json")):
        try:
            out[p.name[: -len(".json")]] = json.loads(p.read_text())
        except (OSError, ValueError):
            out[p.name[: -len(".json")]] = None
    return out


def _parsed(path: pathlib.Path):
    """A Python file's syntax, or None where it cannot be read."""
    try:
        return walk.parse(path.read_text(encoding="utf-8"), str(path))
    except (OSError, SyntaxError, ValueError, UnicodeDecodeError):
        return None


def _functions(tree):
    """Each top-level function of a module, and each method of a top-level class, by the name tools/check_writes.py
    gives a writer: `name`, or `Class.name`. One decorated, or whose name, or its class's, is bound again in the module
    or the class, is passed over: the name may not be the def's."""
    def once(node, scope):
        return not node.decorator_list and len(_binds(scope, node.name)) == 1
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and once(node, tree):
            yield node.name, node
        elif isinstance(node, ast.ClassDef) and once(node, tree):
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and once(item, node):
                    yield "%s.%s" % (node.name, item.name), item


def _own(node):
    """Each node a scope runs as its own: not inside a def, a lambda, a class or a comprehension within it, and not a
    statement after a return or a raise in the same block."""
    for value in (v for _, v in ast.iter_fields(node)):
        for item in value if isinstance(value, list) else [value]:
            if isinstance(item, ast.AST) and not isinstance(item, NESTED):
                yield item
                yield from _own(item)
                if isinstance(item, (ast.Return, ast.Raise)):
                    break


def _compiler(tree, node) -> bool:
    """Whether a node is `re.compile`, the pattern compiler, with `re` bound once in the module, by `import re` at its
    top: it compiles a pattern and rebinds nothing (issue 2584). Any other `compile` is still read as DYNAMIC."""
    return isinstance(node, ast.Attribute) and node.attr == "compile" and isinstance(node.value, ast.Name) \
        and node.value.id == "re" and len(_binds(tree, "re")) == 1 and any(
            isinstance(n, ast.Import) and any(a.name == "re" and a.asname is None for a in n.names) for n in tree.body)


def _dynamic(tree) -> bool:
    """Whether a module names anything in DYNAMIC, as a name, an attribute or an import, but the pattern compiler
    (`_compiler`)."""
    words = (n.id if isinstance(n, ast.Name) else "" if _compiler(tree, n) else n.attr if isinstance(n, ast.Attribute)
             else "%s.%s" % (n.name, n.asname) if isinstance(n, ast.alias) else "" for n in ast.walk(tree))
    return any(set(w.split(".")) & DYNAMIC for w in words)


def _bound(node) -> list:
    """The names a node binds or unbinds, in any scope: a target of any kind, a parameter, a def or a class, an import,
    an exception's or a pattern's name, a global or a nonlocal; the name under an attribute or an item set or deleted,
    which may replace what it holds; `*` for a star import, which may bind any."""
    if isinstance(node, ast.Name):
        return [] if isinstance(node.ctx, ast.Load) else [node.id]
    if isinstance(node, (ast.Attribute, ast.Subscript)) and not isinstance(node.ctx, ast.Load):
        while isinstance(node, (ast.Attribute, ast.Subscript)):
            node = node.value
        return [node.id] if isinstance(node, ast.Name) else []
    if isinstance(node, ast.arg):
        return [node.arg]
    if isinstance(node, ast.alias):
        return [(node.asname or node.name).split(".")[0]]
    if isinstance(node, (ast.Global, ast.Nonlocal)):
        return node.names
    return [n for n in (getattr(node, "name", None), getattr(node, "rest", None)) if isinstance(n, str)]


def _binds(scope, name: str) -> list:
    """Each node in a scope, or in any scope nested in it, that binds `name` or may: more than Python's scopes would
    say, so that a name bound anywhere else is never read as bound once."""
    return [n for n in ast.walk(scope) if name in _bound(n) or "*" in _bound(n)]


def _parameter(node, scopes: tuple) -> bool:
    """Whether a value formatted into a path is a parameter of the function, by place or by keyword and bound by
    nothing else in it, or that parameter's attribute: no literal, no operator, no call, no tuple and no f-string, so
    that nothing after the repo is written in. A parameter that holds a tuple is past what the syntax tells."""
    fn, node = scopes[0], node.value if isinstance(node, ast.Attribute) else node
    if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)) or not isinstance(node, ast.Name):
        return False
    given = [a.arg for a in fn.args.posonlyargs + fn.args.args + fn.args.kwonlyargs]
    return node.id in given and len(_binds(fn, node.id)) == 1


def _written(node, scopes: tuple, depth: int = 0):
    """A method or a path as text, or None: a literal, one formatted with `%` by one value, a parameter
    (`_parameter`), into its one `%s`, an f-string whose holes are such values with no conversion and no format, each
    value read as HOLE, or a name bound once, by `name = ` in the scope's own body and nothing else anywhere in it, to
    one of those, in the function or else in its module, whose value is read in that scope."""
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mod):
        text = _written(node.left, scopes, depth)
        one = _parameter(node.right, scopes) and text is not None
        return text.replace("%s", HOLE) if one and text.count("%") == 1 and "%s" in text else None
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return None if HOLE in node.value else node.value
    if isinstance(node, ast.JoinedStr):
        parts = [_written(v, scopes) if isinstance(v, ast.Constant) else HOLE if v.conversion == -1
                 and v.format_spec is None and _parameter(v.value, scopes) else None for v in node.values]
        return None if None in parts else "".join(parts)
    if isinstance(node, ast.Name) and depth < 4:
        for at, scope in enumerate(scopes):
            bound = _binds(scope, node.id)
            if bound:
                value = [n.value for n in scope.body if isinstance(n, ast.Assign) and n.targets[0] in bound
                         and len(n.targets) == 1]
                return _written(value[0], scopes[at:], depth + 1) if len(bound) == 1 and value else None
    return None


def _requests(tree) -> tuple:
    """The names adapters/github.py's `request` is called by in a module, and the names that module is called by:
    `from adapters.github import request`, `from adapters import github`, `import adapters.github as github`, at the
    module's top, each name bound by its import and by nothing else."""
    names, modules = set(), set()
    for node in tree.body:
        module = node.module if isinstance(node, ast.ImportFrom) and node.level == 0 else None
        if module == "adapters.github":
            names |= {a.asname or a.name for a in node.names if a.name == "request"}
        elif module == "adapters":
            modules |= {a.asname or a.name for a in node.names if a.name == "github"}
        elif isinstance(node, ast.Import):
            modules |= {a.asname for a in node.names if a.name == "adapters.github" and a.asname}
    alone = {n for n in names | modules if len(_binds(tree, n)) == 1}
    return names & alone, modules & alone


def _given(call: ast.Call, at: int, name: str):
    """A call's argument by its place or its keyword, or None."""
    return call.args[at] if len(call.args) > at else next((k.value for k in call.keywords if k.arg == name), None)


def openers(root: pathlib.Path = None) -> set:
    """The adapter functions that open a pull request, as `adapters.module:function`: each calls adapters/github.py's
    `request` (`_requests`) with a method that is the write that creates, CREATES, and a path that is text (`_written`),
    a repo's pulls, formatted once, and nothing after it, in the function's own scope (`_own`), in a module that names
    nothing in DYNAMIC. A method or a path that cannot be read as text is no opening: what is not read is not counted
    as the writer."""
    found = set()
    for path in sorted(((ROOT if root is None else root) / "adapters").glob("*.py")):
        tree = _parsed(path)
        tree = None if tree is None or _dynamic(tree) else tree
        names, modules = _requests(tree) if tree is not None else ((), ())
        for name, fn in _functions(tree) if tree is not None else ():
            for call in (n for n in _own(fn) if isinstance(n, ast.Call)):
                f = call.func
                called = isinstance(f, ast.Name) and f.id in names or isinstance(f, ast.Attribute) \
                    and f.attr == "request" and isinstance(f.value, ast.Name) and f.value.id in modules
                verb, where = _given(call, 0, "method"), _given(call, 1, "path")
                if not called or verb is None or where is None:
                    continue
                verb, where = _written(verb, (fn, tree)), _written(where, (fn, tree))
                if verb == CREATES and where is not None and OPENS.fullmatch(where):
                    found.add("adapters.%s:%s" % (path.stem, name))
    return found


def records_the_opening(tree, rel: str, within=None) -> bool:
    """Whether a module calls harness/apply.py's `opened`: by that name imported from harness.apply, as an attribute of
    harness.apply however it is imported, relatively from the Harness too, or, in harness/apply.py, by its own name, as
    its def at the top binds it, with no decorator, which may replace it. `harness.apply.opened` counts only where
    `import harness.apply` binds it. Each import is at the module's top, and the name called is bound by it, or by that
    def, and by nothing else in the module; a relative import is read only in a module directly in harness/. The call
    is in the module's own scope or a function's (`_own`, `_functions`), or, given `within`, that function's alone, in a
    module that names nothing in DYNAMIC. A module that cannot be read records nothing."""
    if tree is None or _dynamic(tree):
        return False
    own = any(isinstance(n, ast.FunctionDef) and n.name == "opened" and not n.decorator_list for n in tree.body)
    names, modules, whole = {"opened"} if rel == "harness/apply.py" and own else set(), set(), False
    inside = rel.startswith("harness/") and rel.count("/") == 1      # `.` is harness itself only directly inside it
    for node in tree.body:
        module = node.module if isinstance(node, ast.ImportFrom) and node.level == 0 else None
        if isinstance(node, ast.ImportFrom) and node.level == 1 and inside:
            module = "harness" if node.module is None else "harness." + node.module
        if module == "harness.apply":
            names |= {a.asname or a.name for a in node.names if a.name == "opened"}
        elif module == "harness":
            modules |= {a.asname or a.name for a in node.names if a.name == "apply"}
        elif isinstance(node, ast.Import):
            modules |= {a.asname for a in node.names if a.name == "harness.apply" and a.asname}
            whole = whole or any(a.name == "harness.apply" and not a.asname for a in node.names)
    alone = {n for n in names | modules | {"harness"} if len(_binds(tree, n)) == 1}
    scopes = [tree] + [fn for _, fn in _functions(tree)] if within is None else [within]
    for call in (n for scope in scopes for n in _own(scope) if isinstance(n, ast.Call)):
        f = call.func
        if isinstance(f, ast.Name) and f.id in names & alone:
            return True
        if isinstance(f, ast.Attribute) and f.attr == "opened" and (
                isinstance(f.value, ast.Name) and f.value.id in modules & alone
                or whole and isinstance(f.value, ast.Attribute) and f.value.attr == "apply"
                and isinstance(f.value.value, ast.Name) and f.value.value.id == "harness" and "harness" in alone):
            return True
    return False


def _calls_a_recorder(tree, rel: str, read: dict, writers: set) -> bool:
    """Whether a module of the Harness that records nothing reaches the opening only by calling, as a step calls its
    job, a function of another module in `read` (those that reach the opening, read) that records it: the module names
    nothing in DYNAMIC; it imports none of the writers' adapter modules, nor a package that holds one, under any name
    (`import adapters as api` reaches api.opening), nor a name from one; a relative import is read only directly in
    harness/; and each name it binds once for a module in `read`, or for a function of one, is called, never named
    otherwise, as a function that records the opening (`records_the_opening` within it), at least once. A call into a
    module that does the same is not read."""
    adapters, held = {w.partition(":")[0] for w in writers}, {}
    inside = rel.startswith("harness/") and rel.count("/") == 1
    if _dynamic(tree):
        return False
    for node in (n for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom))):
        if isinstance(node, ast.ImportFrom) and node.level and not (node.level == 1 and inside):
            return False
        if isinstance(node, ast.Import):        # `import adapters.x` binds adapters, and any of its modules with it
            pairs = [(a.name, None, a.asname or a.name.split(".")[0], None, a.asname) for a in node.names]
        else:
            base = node.module if not node.level else ".".join(["harness"] + [node.module] * bool(node.module))
            pairs = [(base + "." + a.name, base, a.asname or a.name, (base.replace(".", "/") + ".py", a.name), a.name)
                     for a in node.names]
        for full, base, name, function, alias in pairs:
            if any(full == m or full.startswith(m + ".") or base is not None and (base == m or base.startswith(m + "."))
                   or m.startswith(full + ".") or alias is None and full.split(".")[0] == m.split(".")[0]
                   for m in adapters):
                return False
            module = full.replace(".", "/") + ".py"
            if module in read or function and function[0] in read:
                held[name] = (module, None) if module in read else function
    parents, calls = {id(c): p for p in ast.walk(tree) for c in ast.iter_child_nodes(p)}, 0
    for name in (n for n in ast.walk(tree) if isinstance(n, ast.Name) and n.id in held):
        where, function = held[name.id]
        called = name if function else parents.get(id(name))
        function, call = function or getattr(called, "attr", None), parents.get(id(called))
        fn = dict(_functions(read[where])).get(function) if where != rel else None
        if not (isinstance(call, ast.Call) and call.func is called and fn is not None
                and len(_binds(tree, name.id)) == 1 and records_the_opening(read[where], where, fn)):
            return False
        calls += 1
    return calls > 0


def opening_problems(config: dict, root: pathlib.Path = None, callers: dict = None) -> list:
    """A configuration that names a Role for `open-pull-request` while `open_pull_request` has no writer, with the first
    part of the writer missing (OPENS): the gap a pull request's author's closing link leaves must not outlive the
    first Role named to open pull requests (issue 808, restating issue 295's limit). Every module of the Harness that
    reaches the opening records it, or reaches it only by calling a function of another that records it
    (`_calls_a_recorder`), as a step calls its job; one that cannot be read does neither. None named, as in slice 1,
    passes."""
    issues = config.get("issues") if isinstance(config, dict) else None
    intents = issues.get("intents") if isinstance(issues, dict) else None
    if not isinstance(intents, dict) or intents.get("open-pull-request") is None:
        return []
    from tools.check_writes import CALLERS
    root, callers = ROOT if root is None else root, CALLERS if callers is None else callers
    said = "the configuration names a Role to open pull requests, and "
    unread = [p.name for p in sorted((root / "adapters").glob("*.py")) if _parsed(p) is None]
    if unread:      # what it sends cannot be told, so nor can whether a step that reaches it records the opening
        return [said + "adapters/%s cannot be read as Python, so whether it opens one cannot be told (issue 1544)"
                % ", adapters/".join(unread)]
    found = openers(root)
    if not found:
        return [said + "no adapter sends a write to a repo's pulls; name none until open_pull_request has its writer (issue 342)"]
    reaching = sorted(rel for rel, writers in callers.items() if rel.startswith("harness/") and set(writers) & found)
    if not reaching:
        return [said + "no step of the Harness reaches %s as tools/check_writes.py's CALLERS lists; name none until one "
                "does (issue 342)" % ", ".join(sorted(found))]
    read = {rel: tree for rel, tree in ((rel, _parsed(root / rel)) for rel in reaching) if tree is not None}
    silent = [rel for rel in reaching if rel not in read
              or not records_the_opening(read[rel], rel) and not _calls_a_recorder(read[rel], rel, read, found)]
    if silent:
        return [said + "%s, which reach the opening, never call harness/apply.py's opened to record the Run that opened "
                "it; name none until each does (issue 342)" % ", ".join(silent)]
    return []


# The issues port's read of a work branch's head (issue 1059). Without it a branch's head is null, read or not, and an
# opening admission could carry the default branch's head where a work branch already stands.
BRANCHES, PORT = "adapters/branches.py", "adapters/issues.py"
# And until trial P-80 has read that branch under the App's token (issue 1075), and a test tells a work branch's head
# the Factory pushed from one it never did, as a branch planted at the next name would be: each is a file read here,
# the trial's fixture and the test's name in its module (the Solution Architect, 2026-11-25; decision 1203).
TRIAL = ("trials/P-80.json", "P-80")
HEAD_MATCH = ("tests/test_adapters.py", "test_a_work_branch_head_the_factory_never_pushed_is_not_its_own")


def imports_branches(tree) -> bool:
    """Whether a module directly in adapters/ imports BRANCHES at its top: `import adapters.branches`, under any name;
    `from adapters import branches`, or a name from `adapters.branches`; or either from `.`, which is adapters there."""
    for node in tree.body:
        if isinstance(node, ast.Import) and any(a.name == "adapters.branches" for a in node.names):
            return True
        if isinstance(node, ast.ImportFrom) and node.level in (0, 1):
            module = node.module if not node.level else ".".join(["adapters"] + [node.module] * bool(node.module))
            if module == "adapters.branches" or module == "adapters" and any(a.name == "branches" for a in node.names):
                return True
    return False


def writes_head_unread(tree) -> bool:
    """Whether a module holds, anywhere, a dict entry whose key is "branch_head" and whose value is the constant None:
    the head written unread, as the issues port writes it until it reads the branch."""
    return any(isinstance(key, ast.Constant) and key.value == "branch_head" and isinstance(value, ast.Constant)
               and value.value is None for node in ast.walk(tree) if isinstance(node, ast.Dict)
               for key, value in zip(node.keys, node.values))


def holds_test(tree, name: str) -> bool:
    """Whether a test module holds a method of that name, undecorated, directly in an undecorated class at its top, as
    unittest collects a test case's: a function nested, guarded, decorated (as `pending` or `skip` is) or in a class so
    decorated, async or alone at the module's top is none."""
    return any(isinstance(node, ast.FunctionDef) and node.name == name and not node.decorator_list
               for top in tree.body if isinstance(top, ast.ClassDef) and not top.decorator_list for node in top.body)


def branch_read_problems(config: dict, root: pathlib.Path = None) -> list:
    """A configuration that names a Role for `open-pull-request` while the issues port does not read the work branch's
    head: BRANCHES exists and parses, and PORT parses, imports it (`imports_branches`) and writes no head as None
    (`writes_head_unread`), each read from the syntax, never by importing it; or while TRIAL's fixture cannot be
    read as JSON recording that trial, or HEAD_MATCH's module holds no test of its name (`holds_test`). A file
    that cannot be read stays red, and the first part missing is named. None named passes."""
    issues = config.get("issues") if isinstance(config, dict) else None
    intents = issues.get("intents") if isinstance(issues, dict) else None
    if (intents.get("open-pull-request") if isinstance(intents, dict) else None) is None:
        return []
    root = ROOT if root is None else root
    said = "the configuration names a Role to open pull requests, and "
    wait = "; name none until the port reads it (issue 1059)"
    if _parsed(root / BRANCHES) is None:
        return [said + "%s, the read of a work branch's head, is missing or cannot be read%s" % (BRANCHES, wait)]
    port = _parsed(root / PORT)
    if port is None or not imports_branches(port):
        return [said + "%s cannot be read or does not import %s at its top%s" % (PORT, BRANCHES, wait)]
    if writes_head_unread(port):
        return [said + "%s still writes a work branch's head as None, unread%s" % (PORT, wait)]
    trial = _read(root / TRIAL[0])
    if not isinstance(trial, dict) or trial.get("trial") != TRIAL[1]:
        return [said + "%s, the trial of that read under the App's token, is missing or cannot be read; name none "
                "until it is run (issue 1075)" % TRIAL[0]]
    tests = _parsed(root / HEAD_MATCH[0])
    if tests is None or not holds_test(tests, HEAD_MATCH[1]):
        return [said + "%s holds no %s, which tells a work branch's head the Factory pushed from one it never did; "
                "name none until it does (issue 1059)" % HEAD_MATCH]
    return []


# qa-lead opens only once STEP calls GUARD's `refusal` (decision 2437; issue 2440); a Role is named to push, as
# author_role or for open-pull-request, only once STEP calls KEPT's (decision 2642).
GUARD, STEP, KEPT = "guards/contracted.py", "harness/push.py", "guards/kept.py"


def guard_names(tree, guard: str = "contracted") -> set:
    """The names a module binds once at its top for `guards/<guard>.py`, as `from guards import <guard>` or `import
    guards.<guard> as X`."""
    names = set()
    for node in tree.body:
        if isinstance(node, ast.ImportFrom) and node.level == 0 and node.module == "guards":
            names |= {a.asname or a.name for a in node.names if a.name == guard}
        elif isinstance(node, ast.Import):
            names |= {a.asname for a in node.names if a.name == "guards." + guard and a.asname}
    return {name for name in names if len(_binds(tree, name)) == 1}


def _unwired(root: pathlib.Path, guard: str, said: str, wait: str, whose: str) -> list:
    """The first part missing of STEP calling `guard`'s top-level `refusal`, as one problem, or none. Limits: syntax
    read in good faith, so an unreached call, a dropped answer or a crafted rebinding passes."""
    parsed = _parsed(root / guard)
    if parsed is None:
        return [said + "%s, %s push guard, is missing or cannot be read%s" % (guard, whose, wait)]
    if _dynamic(parsed) or "refusal" not in dict(_functions(parsed)):
        return [said + "%s defines no refusal at its top%s" % (guard, wait)]
    step = _parsed(root / STEP)
    if step is None:
        return [said + "%s, %s push, is missing or cannot be read%s" % (STEP, whose, wait)]
    if _dynamic(step):
        return [said + "%s names what may rebind a name unseen%s" % (STEP, wait)]
    names = guard_names(step, guard[len("guards/"):-len(".py")])
    if not names:
        return [said + "%s does not import %s at its top%s" % (STEP, guard, wait)]
    if not any(isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "refusal"
               and isinstance(node.func.value, ast.Name) and node.func.value.id in names for node in ast.walk(step)):
        return [said + "%s never calls %s's refusal%s" % (STEP, guard, wait)]
    return []


def contract_problems(config: dict, root: pathlib.Path = None) -> list:
    """qa-lead named for `open-pull-request` while GUARD defines no `refusal`, or STEP never calls it; the first part
    missing is named (`_unwired`)."""
    issues = config.get("issues") if isinstance(config, dict) else None
    intents = issues.get("intents") if isinstance(issues, dict) else None
    who = intents.get("open-pull-request") if isinstance(intents, dict) else None
    if (who.get("role") if isinstance(who, dict) else None) != "qa-lead":
        return []
    return _unwired(ROOT if root is None else root, GUARD, "the configuration names 'qa-lead' to open pull requests, and ",
                    "; name none until it does (issue 2440)", "qa-lead's")


def kept_problems(config: dict, root: pathlib.Path = None) -> list:
    """A Role named to push, as `author_role` or any non-null `open-pull-request` entry, while KEPT defines no
    `refusal` or STEP never calls it (FR-14). The first part missing is named (`_unwired`)."""
    role = config.get("author_role") if isinstance(config, dict) else None
    issues = config.get("issues") if isinstance(config, dict) else None
    intents = issues.get("intents") if isinstance(issues, dict) else None
    who = intents.get("open-pull-request") if isinstance(intents, dict) else None
    if role is not None:
        said = "the configuration names %r as author_role, and " % role
    elif who is not None:
        said = "the configuration names a Role under issues.intents.open-pull-request, and "
    else:
        return []
    return _unwired(ROOT if root is None else root, KEPT, said, "; name none until it does (decision 2642)",
                    "every Role's")


def eval_set_problems(config: dict, root: pathlib.Path = None) -> list:
    """A Role named for `open-pull-request` while no `evals/*/cases.json` of its Role and Intent lists a case (issue
    1907, design 4.8). Any set may be the one. An unread manifest stays red; none named passes."""
    issues = config.get("issues") if isinstance(config, dict) else None
    intents = issues.get("intents") if isinstance(issues, dict) else None
    who = intents.get("open-pull-request") if isinstance(intents, dict) else None
    if who is None:
        return []
    root = ROOT if root is None else root
    said = "the configuration names a Role to open pull requests, and "
    role = who.get("role") if isinstance(who, dict) else None
    sets = {path.relative_to(root).as_posix(): _read(path) for path in sorted(root.glob("evals/*/cases.json"))}
    unread = [rel for rel, found in sets.items() if not isinstance(found, dict)]
    if unread:
        return [said + "%s cannot be read, so whether its eval set has a case cannot be told (issue 1907)"
                % ", ".join(unread)]
    if not isinstance(role, str) or not any(
               (found.get("role"), found.get("intent")) == (role, "open-pull-request")
               and type(found.get("count")) is int and found["count"] > 0
               and isinstance(found.get("cases"), list) and len(found["cases"]) == found["count"]
               for found in sets.values()):
        return [said + "no eval set under evals/ of %r and open-pull-request lists a case; name none until one does "
                "(issue 1907)" % role]
    return []


def agent_problems(config: dict, controller) -> list:
    """A Role named for `open-pull-request` whose bot `accounts.agents` does not list, or is not the named App's: its
    pull request would read as an outsider's (issue 2394)."""
    issues = config.get("issues") if isinstance(config, dict) else None
    intents = issues.get("intents") if isinstance(issues, dict) else None
    named = intents.get("open-pull-request") if isinstance(intents, dict) else None
    role = named.get("role") if isinstance(named, dict) else None
    app = named.get("app") if isinstance(named, dict) else None
    accounts = controller.get("accounts") if isinstance(controller, dict) else None
    accounts = accounts if isinstance(accounts, dict) else {}
    roles = accounts.get("roles") if isinstance(accounts.get("roles"), dict) else {}
    agents = accounts.get("agents") if isinstance(accounts.get("agents"), list) else []
    bot = _account(roles.get(role)) if isinstance(role, str) else None
    if named is not None and (bot is None or bot not in {_account(agent) for agent in agents}):
        return ["the configuration names %r to open pull requests, and config/controller.json's accounts.agents does "
                "not list its bot from accounts.roles; list it there in the same change (issue 2394)" % role]
    if named is not None and bot[0] != "%s[bot]" % app:
        return ["the configuration names %r to open pull requests through the App %r, and accounts.roles gives it the "
                "bot %s; name the Role's own App (issue 2394)" % (role, app, bot[0])]
    return []


def protection_problems(config: dict, hooks) -> list:
    """Each named Role whose manifest and own files `hooks` lists neither protected nor as a model Lens's input: its push
    could widen what it may do (issue 1908). Read as rows: the hooks' reader starts processes."""
    config = config if isinstance(config, dict) else {}
    issues = config.get("issues") if isinstance(config.get("issues"), dict) else {}
    intents = issues.get("intents") if isinstance(issues.get("intents"), dict) else {}
    names = [config.get("owner_role"), config.get("author_role")]
    names += [who.get("role") for who in intents.values() if isinstance(who, dict)]
    lenses = config.get("required_lenses") if isinstance(config.get("required_lenses"), dict) else {}
    models = lenses.get("model") if isinstance(lenses.get("model"), list) else []
    # A model Lens is a Role too, as the Harness reads it; a name not a Role's protects nothing, and run() refuses it.
    names = sorted({name for name in names + models if type(name) is str and ROLE_NAME.fullmatch(name)})
    try:
        data = json.loads(hooks)
        held = {entry["path"] for entry in data["protected"]}
        held |= {entry["path"] for entry in data["lens_inputs"] if entry["lens"] in models}
    except (ValueError, TypeError, KeyError, RecursionError):
        return ["config/hooks.json cannot be read, so whether a Role's push may change %s cannot be told (issue 1908)"
                % ", ".join(names)] if names else []
    return ["the configuration names %r, and config/hooks.json holds no %s from a push; list it under protected in the "
            "same change (issue 1908)" % (name, row)
            for name in names for row in ("roles/%s.*" % name, "roles/%s/" % name) if row not in held]


class _Unread(Exception):
    """Syntax of an admission that this check does not know, and its module's path where that is another than the
    admission's: a problem, never a pass."""


def _way(fn, node) -> tuple:
    """The tests of the `if`s that hold `node` in their body, and the statements before it, in `fn`. Any other block on
    the way, as an `else` or a loop is, is unread."""
    tests, before, body = [], [], fn.body
    while True:
        at = [node in ast.walk(step) for step in body].index(True)
        step, before = body[at], before + body[:at]
        if isinstance(step, (ast.Assign, ast.Return)):
            return tests, before
        if not isinstance(step, ast.If) or not any(node in ast.walk(inner) for inner in step.body):
            raise _Unread(step)
        tests, body = tests + [step.test], step.body


def _value(fn, name: str):
    """The value of the one `name = ` that binds `name` in `fn`, which reads it once and names it nowhere else."""
    values = [n.value for n in ast.walk(fn) if isinstance(n, ast.Assign) and [ast.unparse(t) for t in n.targets] == [name]]
    if not values or len(_binds(fn, name)) != 1 or len([n for n in ast.walk(fn) if isinstance(n, ast.Name) and n.id == name]) != 2:
        raise _Unread(fn)
    return values[0]


def _function(tree, name: str):
    """The module's top-level function of this name, undecorated and bound once, or None."""
    return next((n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name and not n.decorator_list
                 and len(_binds(tree, name)) == 1), None)


def _held(fn, name: str) -> bool:
    """Whether `config`, or its `intents`, is in `fn` what the Kernel was given under that name: bound once, as its own
    parameter, or the Intents as `intents = config['issues'].get('intents')` in its own body."""
    return _parameter(ast.Name(name), (fn,)) or name == "intents" and _held(fn, "config") and any(
        n.targets == _binds(fn, name) and ast.unparse(n.value) == "config['issues'].get('intents')"
        for n in fn.body if isinstance(n, ast.Assign))


def _handed(fn, name: str, given) -> bool:
    """Whether a call in `fn` hands a name `_roles` trusts the value `fn` has under that name: the configuration or its
    Intents (`_held`), or a reason or its evidence, bound once, also as an item so named."""
    said = ast.unparse(given)
    # Limits: where a reason or its evidence, bound once, comes from is unseen.
    if name in ("evidence", "reason"):
        return said == name and len(_binds(fn, name)) == 1 or bool(re.fullmatch(r"\w+\['%s'\]" % name, said))
    return name not in ("config", "intents") or said == name and _held(fn, name)


def _wanted_runs(fn, node, tree, brakes, seen: list) -> list:
    """Each Run an expression of `fn` may give, as (function, tuple), through each arm, each value of a name and each
    return of a function here. Null, a Decision and a brake given `_decision` to Hold with give none."""
    def each(nodes, where=fn):
        return [run for one in nodes for run in _wanted_runs(where, one, tree, brakes, seen)]
    if isinstance(node, ast.Tuple):
        return [(fn, node)]
    if node is None or isinstance(node, ast.Constant) and node.value is None:
        return []
    if isinstance(node, ast.IfExp):
        return each([node.body, node.orelse])
    if isinstance(node, ast.BoolOp):
        return each(node.values)
    if isinstance(node, ast.Name):
        bound = _binds(fn, node.id)
        given = [n.value for n in ast.walk(fn) if isinstance(n, ast.Assign) and len(n.targets) == 1 and n.targets[0] in bound]
        if (fn.name, node.id) in seen:
            return []
        if bound and len(given) == len(bound):
            seen.append((fn.name, node.id))
            return each(given)
    if isinstance(node, ast.Call):
        called = ast.unparse(node.func)
        if called == "_decision":
            return []
        inner = _function(tree, called)
        taken = [n.arg for n in ast.walk(inner.args) if isinstance(n, ast.arg)] if inner else []
        if inner and len(node.args) == len(taken) and all(_handed(fn, *pair) for pair in zip(taken, node.args)):
            if called in seen:
                return []
            seen.append(called)
            return each([n.value for n in ast.walk(inner) if isinstance(n, ast.Return)], inner)
        brake = _function(brakes, called[len("brakes."):]) if called.startswith("brakes.") else None
        if brake and node.args and ast.unparse(node.args[0]) == "_decision":
            # A tuple compared with, unpacked into, or given `isinstance` as its types is no Run. Limits: a Run given as a
            # list, bound by `:=` in a comparison, or taken from a helper, a constant or an argument, is unseen.
            compared = {part for n in ast.walk(brake) if isinstance(n, ast.Compare) for part in ast.walk(n)}
            types = {n.args[1] for n in ast.walk(brake) if isinstance(n, ast.Call) and ast.unparse(n.func) == "isinstance" and n.args[1:]}
            maybe = [n for n in ast.walk(brake) if isinstance(n, ast.Tuple) and isinstance(n.ctx, ast.Load) and n not in compared | types]
            if maybe:
                raise _Unread(maybe[0], "kernel/brakes.py")
            return []
    raise _Unread(node)


def _roles(fn, run, tree) -> tuple:
    """Where the configuration holds the Role, or the Roles, of a Run's first part: `config["<key>"]`; `who["role"]`, of
    the last `who = intents[<Intent>]` before it; or `evidence[0]`, a model Lens where the reason is `awaiting_review`."""
    role, (tests, before) = run.elts[0], _way(fn, run)
    said = ast.unparse(role)
    if re.fullmatch(r"config\['\w+'\]", said) and _held(fn, "config"):
        return (role.slice.value,)
    if said == "evidence[0]" and len(_binds(fn, "evidence")) == 1 == len(_binds(fn, "reason")) and any(
            isinstance(test, ast.BoolOp) and isinstance(test.op, ast.And)
            and "reason == 'awaiting_review'" in [ast.unparse(part) for part in test.values] for test in tests):
        return ("required_lenses", "model")
    if said == "who['role']" and _held(fn, "intents"):
        # The last in the text must be one that always runs: an assignment in a branch is unread.
        # An import has no line before Python 3.10, and is taken as the last.
        at = {n: (getattr(n, "lineno", run.lineno), getattr(n, "col_offset", run.col_offset)) for n in _binds(fn, "who")}
        last = max((n for n in at if at[n][0] <= run.lineno), key=at.get, default=None)
        given = [n.value for n in before if isinstance(n, ast.Assign) and n.targets == [last]]
        if given and re.fullmatch(r"intents\[\w+\]", ast.unparse(given[0])):
            return ("issues", "intents", _written(given[0].slice, (fn, tree)), "role")
    raise _Unread(run)


def _named(config: dict, path: tuple) -> list:
    """The Roles at `path` in the configuration, none where it is null there. Raises KeyError where it holds no such."""
    for part in path:
        if config is None:
            return []
        config = config[part]
    return [name for name in (config if isinstance(config, list) else [config]) if name is not None]


def _admitted(fn, call, tree, brakes) -> list:
    """The (line, `_roles`, Intent) of each Run a call given `admit=` in `fn` admits: a dict, or `dict(<a dict>, **more)`,
    whose `role` and `intent` are the names one assignment unpacks from the Run wanted."""
    admit = next(k.value for k in call.keywords if k.arg == "admit")
    if isinstance(admit, ast.Name):
        admit = _value(fn, admit.id)
    more = []
    if isinstance(admit, ast.Call) and ast.unparse(admit.func) == "dict" and len(admit.args) == 1 \
            and not any(k.arg for k in admit.keywords):
        admit, more = admit.args[0], [_binds(fn, ast.unparse(k.value)) for k in admit.keywords]
    if not isinstance(admit, ast.Dict):
        raise _Unread(call)
    held = {ast.unparse(k): ast.unparse(v) for k, v in zip(admit.keys, admit.values) if isinstance(k, ast.Constant)}
    pair = [_binds(fn, held.get("'%s'" % part, "")) for part in ("role", "intent")]
    wanted = [n.value for n in ast.walk(fn) if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Tuple)
              and [[name] for name in n.targets[0].elts[:2]] == pair
              and all(carried in [[name] for name in n.targets[0].elts[2:]] for carried in more)]
    if len(held) != len(admit.keys) or not wanted:
        raise _Unread(call)
    out = []
    for where, run in _wanted_runs(fn, wanted[0], tree, brakes, []):
        intent = _written(run.elts[1], (where, tree)) if len(run.elts) > 1 else None
        # What else an admission carries is written out, so that no part of it replaces the Role or the Intent.
        more = [ast.unparse(k) if isinstance(k, ast.Constant) else "**" for part in run.elts[2:] for k in getattr(part, "keys", [None])]
        if intent is None or HOLE in intent or {"**", "'role'", "'intent'"} & set(more):
            raise _Unread(run)
        out.append((run.lineno, _roles(where, run, tree), intent))
    return out


def _strays(tree) -> list:
    """Each mention of the outcome `ADMIT` or the key `admit` that is no reading and no call given `admit=`: an
    admission made another way. A reading compares it, or takes it by `.get` or an item nothing is set under."""
    known, under = set(), set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Compare):
            known |= {n.left, *n.comparators, *(part for one in n.comparators for part in getattr(one, "elts", []))}
        elif isinstance(n, ast.Call) and (getattr(n.func, "attr", "") == "get" or "admit" in [k.arg for k in n.keywords]):
            known |= set(n.args)
        elif isinstance(n, ast.Subscript):
            known.add(n.slice)
            under |= set() if isinstance(n.ctx, ast.Load) else set(ast.walk(n))
        elif isinstance(n, ast.Assign) and isinstance(n.value, ast.Constant) and ast.unparse(n) == "ADMIT = 'admit'":
            known |= {n.value, *n.targets}
    return [n for n in ast.walk(tree) if (getattr(n, "value", None) == "admit" and isinstance(n, ast.Constant)
                                          or "ADMIT" in (getattr(n, "attr", ""), getattr(n, "id", ""), getattr(n, "name", "")))
            and (n not in known or n in under)]


# Kept by the modules' text: reading takes half a second. Limits: only the Kernel's forms are known. What a
# call does to a value, or gives as `config` to a helper that admits, is unseen; hundreds of chained names crash.
ADMISSIONS = {}


def _admissions(texts: tuple) -> tuple:
    """Each admission of the Kernel's modules, given as (path, text), as (path, line, `_roles`, Intent); the (path,
    line) of each this check cannot read; and the path of each module it cannot."""
    trees = {}
    for rel, text in texts:
        try:
            trees[rel] = None if text is None else walk.parse(text, rel)
        except (SyntaxError, ValueError):
            trees[rel] = None
    closed = [rel for rel, tree in trees.items() if tree is None or _dynamic(tree)]
    brakes = trees.get("kernel/brakes.py") or ast.Module([], [])
    runs, unread = [], set()
    for rel, tree in trees.items():
        if rel in closed:
            continue
        unread |= {(rel, getattr(n, "lineno", 1)) for n in _strays(tree)}      # an import's has no line before Python 3.10
        for call in ast.walk(tree):
            if not isinstance(call, ast.Call) or "admit" not in [k.arg for k in call.keywords]:
                continue
            fn = next((n for n in tree.body if isinstance(n, ast.FunctionDef) and call in ast.walk(n)), None)
            try:
                if fn is None:
                    raise _Unread(call)
                runs += [(rel,) + run for run in _admitted(fn, call, tree, brakes)]
            except _Unread as found:
                unread.add(((found.args[1:] or [rel])[0], found.args[0].lineno))
    return runs, unread, closed


def admission_problems(config: dict, roles: dict, root: pathlib.Path = None) -> list:
    """Each Run the Kernel can admit under `config` whose Role's manifest declares no such Intent, and each admission in
    a module of kernel/ this check cannot read (issue 2774). An act, as an approval is, admits no Run."""
    root = ROOT if root is None else root
    texts = tuple((path.relative_to(root).as_posix(), _text(path)) for path in walk.files(root, "kernel") if path.suffix == ".py")
    if texts not in ADMISSIONS:
        ADMISSIONS.clear()
        ADMISSIONS[texts] = _admissions(texts)
    runs, unread, closed = ADMISSIONS[texts]
    problems, unread = [], set(unread)
    for rel, line, path, intent in runs:
        try:
            names = _named(config, path)
        except (KeyError, TypeError):
            unread.add((rel, line))
            continue
        for role in names:
            held = roles.get(role) if isinstance(role, str) else None
            declared = held.get("intents") if isinstance(held, dict) else None
            if intent not in [i.get("name") for i in (declared if isinstance(declared, list) else ()) if isinstance(i, dict)]:
                problems.append("%s:%d admits a Run of the Role %r and the Intent %s, which its manifest in roles/ does not "
                                "declare; declare it there, or admit no such Run (issue 2774)" % (rel, line, role, intent))
    problems += ["%s:%d admits a Run in a form this check cannot read; write it as the Kernel's others are, or teach "
                 "tools/check_authority.py the form (issue 2774)" % at for at in sorted(unread)]
    problems += ["%s cannot be read, or may rebind a name unseen, so which Runs it admits cannot be told (issue 2774)" % rel
                 for rel in closed]
    return problems if runs or problems else ["kernel/ holds no admission this check can find (issue 2774)"]


def _account(entry):
    """An account's (login, id), or None unless the login is a string and the id an int, not a bool, since True equals 1."""
    login, number = (entry.get("login"), entry.get("id")) if isinstance(entry, dict) else (None, None)
    return (login, number) if isinstance(login, str) and type(number) is int else None


def _read(path: pathlib.Path):
    """A JSON file, or None where it cannot be read."""
    try:
        return json.loads(path.read_text()) if path.is_file() else None
    except (OSError, ValueError):
        return None


def _text(path: pathlib.Path):
    """A file's text, or None where it cannot be read."""
    try:
        return path.read_text()
    except (OSError, ValueError):
        return None


def team(roles: dict, authority: dict, apps: dict, live, root: pathlib.Path = ROOT) -> list:
    """Section 5.4's checks over every Role manifest (issue 194's ruling 8, decision 0059): each category one owner, the
    one the authority table names, whose `owns` is exactly what it names; each permitted Effect within the ceiling of
    the Role's own App, which no other Role shares (L-44); every Intent of class `gate` naming an eval set of its own
    Role and Intent; a shadow's Intents writing nothing and spending from `shadow`; each manifest named as its file and
    held to `role/1`."""
    problems = []
    cats = authority["categories"]
    # An App whose key `check_apps.HOLDER` holds outside `ROLE_HOLDER` (apply) is no Role's; a Role writes through none.
    no_role = {entry.get("name") for key, entry in apps["apps"].items() if key in check_apps.HOLDER}
    unread = sorted(stem for stem, m in roles.items() if not isinstance(m, dict))
    for stem in unread:
        problems.append("roles/%s.json cannot be read as a manifest" % stem)
    # A manifest is held to role/1 before anything is read from it: one of another shape is a problem, never a
    # traceback, and nothing else is read from it (issue 330).
    # role/1 and the one schema it refers to, and no other, so a fault elsewhere is not this check's (CodeRabbit's read).
    schemas = {name: json.loads((ROOT / "schemas" / ("%s.schema.json" % name)).read_text()) for name in ("role", "effect")}
    shaped = {}
    for stem, m in sorted(roles.items()):
        if not isinstance(m, dict):
            continue
        wrong = validate(m, schemas["role"], schemas=schemas)
        if wrong:
            problems.append("roles/%s.json does not hold to role/1: %s" % (stem, wrong[0]))
        else:
            shaped[stem] = m
    roles = shaped
    # The authority table names a person and nobody by these words: no Role is either.
    for stem, m in sorted(roles.items()):
        if m["name"] in ("human", "none"):
            problems.append("roles/%s.json names a Role %r, which the authority table reads as no Role" % (stem, m["name"]))
    for stem, m in sorted(roles.items()):
        name = m.get("name")
        if name != stem:
            problems.append("roles/%s.json names the Role %r; a manifest is named as its file" % (stem, name))
        if live.get("roles/%s.json" % stem) != "role":
            problems.append("roles/%s.json is held to no schema; add it to LIVE in tools/check_examples.py" % stem)
        owns = set(m.get("owns", ()))
        named = {c for c, entry in cats.items() if entry.get("owner") == name}
        # A Role the table names an owner is an owner, owning exactly what the table names (Argon's read).
        if named and m.get("kind") != "owner":
            problems.append("%s is named the owner of %s by the authority table, and is no owner" % (name, sorted(named)))
        if (m.get("kind") == "owner" or named) and owns != named:
            problems.append("%s owns %s, and the authority table names it the owner of %s; they must agree"
                            % (name, sorted(owns), sorted(named)))
        if m.get("kind") != "owner" and owns:
            problems.append("%s owns %s, and only an owner owns a category" % (name, sorted(owns)))
        intents = m.get("intents", [])
        if m.get("kind") == "shadow":
            for i in intents:
                if i.get("permitted_effects") or i.get("budget_class") != "shadow":
                    problems.append("%s is a shadow, and its Intent %s writes or spends from %s; a shadow writes "
                                    "nothing and spends from shadow" % (name, i.get("name"), i.get("budget_class")))
        # An Intent that writes spends from gate, so it is held to an eval set before it can write.
        for i in intents:
            if i.get("permitted_effects") and i.get("budget_class") != "gate":
                problems.append("%s's Intent %s writes and spends from %s; an Intent that writes spends from gate"
                                % (name, i.get("name"), i.get("budget_class")))
        if m.get("app") in no_role:
            problems.append("%s names %s, which is no Role's App" % (name, m["app"]))
        effects = sorted({e for i in intents for e in i.get("permitted_effects", ())})
        app = next((entry for entry in apps["apps"].values() if entry.get("name") == m.get("app")), None)
        if (effects or "app" in m) and app is None:
            problems.append("%s permits %s and names no App of config/apps.json to write them through"
                            % (name, effects))
        for effect in effects if app is not None else ():
            need = "effect:" + effect
            grant = apps["needs"].get(need, {})
            grants = app.get("permissions") if isinstance(app.get("permissions"), dict) else {}
            held = grants.get(grant.get("permission"), {}) if "permission" in grant else {}
            levels = ("read", "write")
            if (need not in held.get("needs", ()) or held.get("level") not in levels
                    or levels.index(held["level"]) < levels.index(grant.get("level", "write"))):
                problems.append("%s permits %s, beyond the ceiling of its App %s; grant it, or permit it no more"
                                % (name, effect, m.get("app")))
        for i in intents:
            if i.get("budget_class") != "gate":
                continue
            found = _read(root / (i.get("evals", "") + "/cases.json"))
            if not isinstance(found, dict) or (found.get("role"), found.get("intent")) != (name, i.get("name")):
                problems.append("%s's Intent %s spends from gate and names no eval set of its own at %s"
                                % (name, i.get("name"), i.get("evals")))
    # One owner a category: a Role the table names as owner has a manifest that owns it, and no two own one.
    owners = {}
    for m in roles.values():
        for c in m.get("owns", ()):
            owners.setdefault(c, []).append(m.get("name"))
    for c, names in sorted(owners.items()):
        if len(names) > 1:
            problems.append("%s is owned by %s; a category has one owner" % (c, sorted(names)))
    for c, entry in sorted(cats.items()):
        owner = entry.get("owner")
        if owner not in ("none", "human") and owner not in {m.get("name") for m in roles.values()}:
            problems.append("%s's owner %s has no manifest in roles/" % (c, owner))
    # Each Role writes through its own App, and no two share one (L-44).
    used = {}
    for m in roles.values():
        if m.get("app"):
            used.setdefault(m["app"], []).append(m.get("name"))
    for app, names in sorted(used.items()):
        if len(names) > 1:
            problems.append("%s write through one App, %s; each Role has its own" % (sorted(names), app))
    return problems


def run(authority: dict = None, config: dict = None, facts: dict = None, result: dict = None, role: dict = None,
        case: dict = None, roles: dict = None, apps: dict = None, controller: dict = None, hooks: str = None) -> list:
    a = json.loads((ROOT / "config" / "authority.json").read_text()) if authority is None else authority
    c = json.loads((ROOT / "config" / "defaults.json").read_text()) if config is None else config
    problems = []
    # The configuration names the author Role the authority table names, or none while that Role has no manifest: a fix
    # Run dispatched to a Role with none fails at its read, on every pass, until the Run ceiling holds it (issue 675).
    if c["author_role"] is not None and a["author_role"] != c["author_role"]:
        problems.append("the author Role differs between the authority table and the configuration")
    # Each a Role's own name, as role/1 spells one, so it names no file outside roles/ (Muse); the owner always, the
    # author or none.
    for field in ("author_role", "owner_role"):
        name = c[field]
        if name is None and field == "author_role":
            continue
        if not (isinstance(name, str) and ROLE_NAME.fullmatch(name)):
            problems.append("the configuration's %s is %r, which is no Role's name" % (field, name))
        elif not (ROOT / "roles" / ("%s.json" % name)).is_file():
            problems.append("the configuration's %s is %r, and roles/ holds no %s.json%s"
                            % (field, name, name, "; name none until it does" if field == "author_role" else ""))
    # So is each Role an Intent or a model Lens names, which protection_problems reads, lest a typo pass unread;
    # and it has a manifest, or its read fails on every pass (issue 675).
    issues = c.get("issues") if isinstance(c.get("issues"), dict) else {}
    intents = issues.get("intents") if isinstance(issues.get("intents"), dict) else {}
    lenses = c.get("required_lenses") if isinstance(c.get("required_lenses"), dict) else {}
    fed = [("intent %s's role" % key, who.get("role")) for key, who in sorted(intents.items()) if isinstance(who, dict)]
    fed += [("model Lens", lens) for lens in (lenses.get("model") if isinstance(lenses.get("model"), list) else [])]
    for field, name in fed:
        if not (type(name) is str and ROLE_NAME.fullmatch(name)):
            problems.append("the configuration's %s is %r, which is no Role's name" % (field, name))
        elif not (ROOT / "roles" / (name + ".json")).is_file():
            problems.append("the configuration's %s is %r, and roles/ holds no %s.json" % (field, name, name))
    problems += opening_problems(c)
    problems += branch_read_problems(c)
    problems += contract_problems(c)
    problems += kept_problems(c)
    problems += eval_set_problems(c)
    problems += agent_problems(c, _read(ROOT / "config" / "controller.json") if controller is None else controller)
    problems += protection_problems(c, _text(ROOT / "config" / "hooks.json") if hooks is None else hooks)
    problems += admission_problems(c, manifests() if roles is None else roles)
    if a["max_rounds"] != c["limits"]["max_rounds"]:
        problems.append("max_rounds differs between the authority table and the configuration")
    # A Lens or a check named twice, deterministic or model, could pin two Apps or be read as the other, and which one
    # judges would be unclear. Names are compared folded, as a reader of names may fold them.
    lenses = c["required_lenses"]
    names = [lens["lens"] for lens in lenses["deterministic"]] + list(lenses["model"])
    checks = [lens["check"] for lens in lenses["deterministic"]]
    for what, listed in (("Lens", names), ("check", checks)):
        seen = set()
        for name in listed:
            if _folded(name) in seen:
                problems.append("the %s %r is named twice in required_lenses; name each once" % (what, name))
            seen.add(_folded(name))
    # The Controller posts the status on the item as a check run. Under a required Lens's name, or the name of its
    # check, it would speak for that Lens.
    if _folded(c["status_on_item"]) in {_folded(name) for name in names + checks}:
        problems.append("the status on the item is named %r, a required Lens's or its check's; give it a name no Lens "
                        "or check has" % c["status_on_item"])
    cats = a["categories"]
    finding = json.loads((ROOT / "schemas" / "finding.schema.json").read_text())
    known = set(finding["properties"]["category"]["enum"])
    for name in sorted(known - set(cats)):
        problems.append("a Finding may carry the category %s, and nobody owns it" % name)
    for name in sorted(set(cats) - known):
        problems.append("%s has an owner, and no Finding can carry it" % name)
    # A thread in the facts carries its Finding's category, in the same terms, or null where a Lens writes it as prose.
    # The Kernel reads a required Lens's thread only in those terms, and its severity only in the Finding's.
    f = json.loads((ROOT / "schemas" / "facts.schema.json").read_text()) if facts is None else facts
    fields = f.get("properties", {}).get("threads", {}).get("items", {}).get("properties", {})
    if not isinstance(fields.get("category"), dict) or not isinstance(fields["category"].get("enum"), list):
        problems.append("a thread in the facts carries no category")
        on_threads = set()
    else:
        on_threads = set(fields["category"]["enum"]) - {None}
    for name in sorted(on_threads - known):
        problems.append("a thread may carry the category %s, and no Finding can" % name)
    for name in sorted(known - on_threads):
        problems.append("a Finding may carry the category %s, and no thread can" % name)
    # A Role raises a Finding in its Result, in the same terms as the Finding record apply writes from it.
    r = json.loads((ROOT / "schemas" / "result.schema.json").read_text()) if result is None else result
    raised = r.get("$defs", {}).get("raised", {}).get("properties", {})
    for field, held in (("category", known), ("severity", set(finding["properties"]["severity"]["enum"]))):
        if not isinstance(raised.get(field), dict) or not isinstance(raised[field].get("enum"), list):
            problems.append("a raised Finding in a Result carries no %s" % field)
            continue
        for name in sorted(set(raised[field]["enum"]) - held):
            problems.append("a raised Finding may carry the %s %s, and no Finding record can" % (field, name))
        for name in sorted(held - set(raised[field]["enum"])):
            problems.append("a Finding record may carry the %s %s, and no raised Finding can" % (field, name))
    # A Role manifest names what it owns, shadows and raises in the Finding's categories, and no others.
    m = json.loads((ROOT / "schemas" / "role.schema.json").read_text()) if role is None else role
    named = {"owns": m.get("properties", {}).get("owns"), "shadows": m.get("properties", {}).get("shadows"),
             "raises": m.get("properties", {}).get("lens", {}).get("properties", {}).get("raises")}
    for field, held in sorted(named.items()):
        listed = held.get("items", {}).get("enum") if isinstance(held, dict) else None
        if not isinstance(listed, list):
            problems.append("a Role manifest's %s names no category" % field)
            continue
        for name in sorted(set(listed) - known):
            problems.append("a Role manifest may %s the category %s, and no Finding can carry it" % (field.rstrip("s"), name))
        for name in sorted(known - set(listed)):
            problems.append("a Finding may carry the category %s, and no Role manifest can %s it" % (name, field.rstrip("s")))
    # A held-out case expects a Finding in the Finding's own categories and severities, and no others: a review's answer,
    # as an opening's is a contract and raises none (issue 1906).
    e = json.loads((ROOT / "schemas" / "eval-case.schema.json").read_text()) if case is None else case
    answer = e.get("$defs", {}).get("answer", {}).get("properties", {}).get("finding", {}).get("properties", {})
    expected_in = (("category", known), ("severity", set(finding["properties"]["severity"]["enum"])))
    for field, held in expected_in:
        listed = answer.get(field, {}).get("enum") if isinstance(answer.get(field), dict) else None
        if not isinstance(listed, list):
            problems.append("a held-out case's expected Finding carries no %s" % field)
            continue
        for name in sorted(set(listed) - held):
            problems.append("a held-out case may expect the %s %s, and no Finding can carry it" % (field, name))
        for name in sorted(held - set(listed)):
            problems.append("a Finding may carry the %s %s, and no held-out case can expect it" % (field, name))
    if set(terms.CATEGORIES) != known:
        problems.append("the Kernel reads the categories %s, and a Finding carries %s"
                        % (sorted(terms.CATEGORIES), sorted(known)))
    if set(terms.SEVERITIES) != set(finding["properties"]["severity"]["enum"]):
        problems.append("the Kernel reads the severities %s, and a Finding carries %s"
                        % (sorted(terms.SEVERITIES), sorted(finding["properties"]["severity"]["enum"])))
    for name in sorted(MODEL_JUDGED - set(cats)):
        problems.append("category has no owner: %s" % name)
    for name, c in sorted(cats.items()):
        owner = c["owner"]
        if name in MODEL_JUDGED and owner in ("none", "human"):
            problems.append("%s is judged by a model and needs a Role as owner" % name)
        if owner == a["author_role"]:
            problems.append("%s: the author Role may not own a category" % name)
        if c.get("shadow") == owner:
            problems.append("%s: a Role cannot shadow itself" % name)
        if c.get("shadow") == a["author_role"]:
            problems.append("%s: the author Role may not shadow a category" % name)
    weak = set(cats.get("security", {}).get("may_accept", [])) & {"declined", "deferred"}
    if weak:
        problems.append("a security Finding may never be accepted as: %s" % sorted(weak))
    from tools.check_examples import LIVE
    problems += team(manifests() if roles is None else roles, a,
                     json.loads((ROOT / "config" / "apps.json").read_text()) if apps is None else apps, LIVE)
    return problems
