"""Only the write steps reach a GitHub write (issue 587). Read from the code's syntax, never by importing it.

A write is a request built by `adapters/github.py`'s `request` whose method is POST, PUT, PATCH or DELETE, but for a
GraphQL query, which GitHub reads by POST, and for minting or revoking an installation token, which is a credential:
CREDENTIALS. A writer is an adapter function that holds a write. A function reaches one when it calls it or names it,
names a module constant that names it, or names a class one of whose methods, its bases' among them, reaches it,
through any number of calls, modules and re-exports. Outside `adapters/` and the tests, only the callers in CALLERS
reach a writer, each exactly the writers it lists: a new caller, or a caller reaching a new writer, fails until
CALLERS names it in the same change, and a listing no longer true fails too. What the syntax cannot read is a problem,
never a pass: a method or a query that is not a literal, a name a module does not define, an import of a module a
package of the repo's does not hold, a package's path named, a module that reaches a write
handed on as a value, a request built by hand, an adapter loaded by name or taken from `sys.modules` by any way the
syntax names, a class's attribute set by `setattr` or from outside the class's own module's top level by any name for
the class, an attribute or a key set from another module on what a module of the repo's defines, or `gh` or `git` run
from Python, or from a shell's command line, but where RUNNERS allows it, and code run from text. A package with no `__init__.py`, which Python
imports as a namespace package, is read as one. A bare import of a name the file's own folder holds, `import mutants` in
`tools/`, is a problem too: run as a script, the file has that folder first on its path (issue 1276). Two things are this
check's limits, not read: a change to `sys.path`, which lets a bare name load a file of the folder it adds; and a file
named as a module of Python's own library, `tools/decimal.py`, which a script beside it loads in that module's place
when Python's own code imports it (Astra). Nor are library calls in honest daily use, mostly in tests, that load a
module by a dotted name or run code given as text, such as the `unittest` loaders, `unittest.mock.patch`, the `class`
and `()` keys of `logging.config.dictConfig`, and `timeit` (issue 1348).
"""
from __future__ import annotations

import ast
import pathlib
import re

from tools import walk

ROOT = pathlib.Path(__file__).resolve().parent.parent
GITHUB = "adapters.github"
SENDS = ("request", "download", "tarball")      # adapters/github.py's: a request, and the two that are GETs
VERBS = frozenset({"PO" "ST", "PU" "T", "PAT" "CH", "DEL" "ETE"})     # spelt apart, so this file holds no verb itself
CREDENTIALS = (re.compile(r"/app/installations/%d/access_tokens"), re.compile(r"/installation/token"))     # %d: a hole for text
# could hold another path (the Claude review)
# The callers outside adapters/ that may reach a write, each with the writers it reaches, by module and function. A
# change here is a change to who writes to GitHub, and is the Maintainer's (decision 0153).
CALLERS = {
    "controller/publish.py": {"adapters.view:create"},
    "harness/apply.py": {"adapters.opening:_open", "adapters.opening:close", "adapters.push:make_blob",
                         "adapters.push:make_tree", "adapters.push:make_commit", "adapters.push:make_branch",
                         "adapters.push:move_branch"},
    "harness/apply_step.py": {"adapters.effects:_review", "adapters.effects:_check", "adapters.effects:_comment",
                              "adapters.opening:_open", "adapters.opening:close", "adapters.push:make_blob",
                              "adapters.push:make_tree", "adapters.push:make_commit", "adapters.push:make_branch",
                              "adapters.push:move_branch"},
    "harness/approve.py": {"adapters.effects:approve"},
    "harness/approve_step.py": {"adapters.effects:approve"},
    "harness/open_draft.py": {"adapters.opening:_open", "adapters.opening:close"},
    "harness/push.py": {"adapters.push:make_blob", "adapters.push:make_tree", "adapters.push:make_commit",
                        "adapters.push:make_branch", "adapters.push:move_branch"},
    "harness/queue.py": {"adapters.queue:enqueue", "adapters.queue:dequeue", "adapters.queue:resolve"},
    "harness/queue_step.py": {"adapters.queue:enqueue", "adapters.queue:dequeue", "adapters.queue:resolve"},
    "release/move.py": {"adapters.tags:write", "adapters.deployments:record", "adapters.releases:publish"},
}
# The transport's own: each checks again a request `request` built, whatever its method, and builds none of its own.
TRANSPORT = {(GITHUB, "Live.send"), (GITHUB, "Replay.send")}
# Python outside adapters/ that may hold a write verb as a string: each reads a command to classify or permit it, and
# sends none.
VERB_HOLDERS = ("guards/push.py", "tools/hooks/identity.py", "tools/hooks/protected.py")
# Python that loads a module by a name it is given: tools/mutants.py loads a test under tests/, and checks it is one;
# tools/verify.py loads one check of its CHECKS, a list it holds, in that check's own process (issue 1377).
NAME_LOADERS = ("tools/mutants.py", "tools/verify.py")
# Python outside tests/ that imports a test: tools/make_corpus.py records the Kernel's decisions from tests/test_decide.py.
TEST_IMPORTERS = ("tools/make_corpus.py",)
# Python that sets a name of another module's, with each name it sets: tools/make_corpus.py records the Kernel's decisions
# by putting its recorder in sim.world's place (issue 640). A new one is the Maintainer's to allow.
PATCHERS = {"tools/make_corpus.py": {"sim.world.decide"}}
# Python that may hold `gh` or `git` as a command: each runs git to read, reads a command it is given or a
# workflow's text it checks, or imports tools/mutants.py (record 2456); none runs gh or git to write to GitHub, an
# adapter's (issue 596). The Maintainer allows each new one (tools/untested_verdict.py, 2026-12-23).
RUNNERS = ("harness/steps.py", "tools/check_decisions.py", "tools/check_trials.py", "tools/check_workflows.py",
           "tools/commits_are_the_maintainers.py", "tools/desk.py", "tools/reached.py",
           "tools/hooks/before_stop.py", "tools/hooks/identity.py", "tools/hooks/make.py", "tools/hooks/protected.py",
           "tools/hooks/rules_changed.py", "tools/hooks/shell.py", "tools/untested.py", "tools/untested_verdict.py",
           "tools/verify.py")
# The files of tools/mutants_of/, as data: each names a command as the text a mutant finds in its target, and
# runs none, since it imports no module, and names from no file but another there that imports none either (issue 1101;
# allowed by the Maintainer, 2026-11-21). Its top level is a docstring, imports and assignments, with no def or class
# or lambda anywhere; it calls nothing but DATA_CALLS, binds none of them, sets no attribute or item, reads none of
# REACHERS, nor a name of two underscores. Only its assignments may name one; any other file there is read as any other.
# Only another such file, or one RUNNERS names, may import from one that names a command so; tools/mutants.py reads each
# as data, never importing it (issue 1388), and reads the text as a patch to make, never a command to run.
# It hands the text on through its names (MUTANTS, OUTSIDE, AREAS), read as attributes, which no model of imported
# names could follow; so each file that imports it is a runner (the Solution Architect, 2026-11-21), and one RUNNERS
# does not name fails, as does one that imports a module that imports it when imported, which sets it on `tools` and
# may hand it on (issue 1176). Its limits: an import inside a function, which runs only when called, is not followed,
# even when the module calls it at its top level; nor is `tools.mutants` read off the package where another module set it.
# It is read in good faith, as the rest of this check is: every other rule here still reads it.
MUTANT_DATA = "tools/mutants_of/"
# A command's name as a string, in any case, by a path or not, `.exe` or not: gh or git alone or opening a command line;
# a shell's command after a new line, its `;`, `&`, `|`, `(`, `{` or `!`, or a `case` pattern's `)` after `in`, `;;`,
# `;&` or `;;&`,
# alternatives and an opening `(` too; after a word that runs the next, `eval`, `watch`, `stdbuf`, `setsid` and their
# kind among them, with its options and their values; after `timeout`, `flock`, `taskset` or `chrt` and the word each
# takes first; or after a variable's assignment, ended by a
# space, the text's end or a shell's `;`, `&`, `|`, `)` or `}`; or quoted (issues 640, 655). Spelt apart, and joined only
# when it runs, so this file holds neither.
_NAME = r"(\S*[/\\])?(g" + r"h|gi" + r"t)(\.exe)?"
_LEAD = (r"(^\s*|[;&|({\n!]\s*|(\bin|;;&?|;&)\s*\(?[^;&\n()]*\)\s*|\b(env|exec|command|nohup|xargs|sudo|time|nice|if|elif|while"
         r"|until|then|do|else|eval|watch|stdbuf|setsid|coproc|ionice|unbuffer|caffeinate|doas)(\s+-\S+(\s+[^-\s]\S*)?)*\s+"
         r"|\b(timeout|flock|taskset|chrt)(\s+-\S+(\s+[^-\s]\S*)?)*\s+\S+\s+|\b\w+=\S*\s+)")
COMMANDS = re.compile(r"(?i)%s%s(\s|$|[;&|)}])|[\"']\s*%s(\s|[\"';&|)}]|$)" % (_LEAD, _NAME, _NAME))
# What a request is, by its keys: edited after `request` built it, it is sent as edited.
FIELDS = ("method", "path", "body")
# A module's names as a value: what is read from them cannot be.
NAMESPACES = ("__dict__", "__getattribute__", "__getattr__")
# The modules by which code loads a module by its name, and every name by which a module is reached as a value: as a
# literal key, `getattr` or `get` argument, each is a load by name (issues 640, 655; imp and zipimport, issue 1335;
# pydoc, issue 1348).
LOADER_MODULES = ("importlib", "builtins", "pkgutil", "runpy", "imp", "zipimport", "pydoc")
BY_NAME = ("sys", "modules", "__builtins__", "__import__") + LOADER_MODULES
# Where a package finds its modules: changed, it loads a file under a name the syntax reads as another (issue 1323).
PACKAGE_PATHS = ("__path__", "submodule_search_locations", "__package__")
# The calls that read a key of a mapping by its name, bound or unbound, `dict.get(d, k)` (Muse's reads of issue 655's
# change): `_keys` gives the argument each reads as its key.
ACCESSORS = ("get", "pop", "setdefault", "__getitem__", "__delitem__")
# What runs code a string holds, by its own name, or as an attribute (issue 640).
TEXT_RUNNERS = ("exec", "eval", "compile")
TEXT_ATTRIBUTES = ("exec", "eval")
# What sets an attribute or a key by its name, as a value: setattr and its kin (issues 596, 640).
SETTERS = ("setattr", "setitem", "__setattr__", "__setitem__")
# The attributes by which code reaches an object's class (issue 640).
CLASS_PARTS = ("__class__", "__mro__", "__bases__", "__base__")
# What `_given` and `_scoped` have read of each function, in this run, keyed on the node itself, never its id, which a
# tree dropped in the run could hand to another (issue 655).
_READ = {}
# The file being read, so that a chain of names deeper than the stack names the file it began in (issue 1551).
_AT = []
# What opens a scope of its own inside a function; and what does so for a walrus too, which a comprehension does not.
OWN_SCOPES = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)
SCOPES = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp, ast.ClassDef)
# The calls on a request that only read it.
READS = ("get", "copy", "items", "keys", "values")
# The calls that fill a container in place, and the types whose unbound one, `dict.update(d, ...)`, fills its first
# argument (issue 655).
FILLS = ("append", "extend", "insert", "update", "setdefault", "add", "__ior__", "__iadd__")
CONTAINERS = ("dict", "list", "set")
CONTAINER_MODULES = ("builtins", "collections", "collections.abc", "typing")


def _name(rel: str) -> str:
    parts = rel[:-len(".py")].split("/")
    return ".".join(parts[:-1] if parts[-1] == "__init__" else parts)


def _text(node):
    """The text a str literal, a `%` format's left side or a `+` of literals holds, or None."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mod):
        return _text(node.left)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left, right = _text(node.left), _text(node.right)
        return left + right if left is not None and right is not None else None
    return None


class Module:
    """A module as its syntax gives it: what its names are bound to, and its units of code, each walked once."""

    def __init__(self, rel: str, tree: ast.Module, known: set):
        self.rel, self.name, self.tree = rel, _name(rel), tree
        package = self.name if rel.endswith("__init__.py") else self.name.rpartition(".")[0]
        self.bindings, self.texts, self.functions, self.classes, self.values, self.stored = {}, {}, {}, {}, {}, set()
        self.conflicts, self.formatted, self.stars = set(), set(), []     # names bound two ways; `%` formats; import *
        self.nodes = list(ast.walk(tree))
        self.imports = []       # (line, module) for each module an import names, `import a.b` and `from .b import c`
        self.froms = []         # (line, module, name) for each name an import takes from a module
        for node in self.nodes:     # an import anywhere, for one made inside a function binds as well
            bound = []
            if isinstance(node, ast.Import):
                for alias in node.names:
                    self.imports.append((node.lineno, alias.name))
                    local = alias.asname or alias.name.split(".")[0]
                    bound.append((local, ("module", alias.name if alias.asname else local)))
            elif isinstance(node, ast.ImportFrom):
                base = package.split(".")[:len(package.split(".")) - node.level + 1] if node.level else []
                source = ".".join(base + ([node.module] if node.module else [])) if node.level else node.module
                self.imports.append((node.lineno, source))
                self.froms += [(node.lineno, source, alias.name) for alias in node.names if alias.name != "*"]
                for alias in node.names:
                    if alias.name == "*":
                        self.stars.append((node.lineno, source))
                    whole = "%s.%s" % (source, alias.name)
                    bound.append((alias.asname or alias.name, ("module", whole) if whole in known else ("attr", source, alias.name)))
            for local, target in bound:
                if self.bindings.get(local, target) != target:
                    self.conflicts.add(local)
                self.bindings[local] = target
        inside = {id(n) for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
                  for n in ast.walk(node)}
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                self.functions[node.name] = node
            elif isinstance(node, ast.ClassDef):
                self.classes[node.name] = node
                for item in node.body:
                    if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        self.functions["%s.%s" % (node.name, item.name)] = item
            elif isinstance(node, (ast.Assign, ast.AnnAssign)) and node.value is not None:
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                for target in targets:
                    if isinstance(target, ast.Name):    # each assignment of one constant, all read as the one
                        self.values.setdefault(target.id, []).append(node.value)
                        if any(isinstance(n, ast.BinOp) and isinstance(n.op, ast.Mod) for n in ast.walk(node.value)):
                            self.formatted.add(target.id)
        # A text constant is one every assignment of which is that same text, and that nothing else at the top level
        # rebinds, under an if or by an augmented assignment: one assigned anything else is no constant.
        rebound = [n.id for n in self.nodes if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)
                   and id(n) not in inside]
        for name, values in self.values.items():
            texts = {_text(v) for v in values}
            if len(texts) == 1 and None not in texts and rebound.count(name) == len(values):
                self.texts[name] = texts.pop()
        # Every name the module's own top level stores, in an if, a try or a loop too: a value, whatever it holds.
        self.stored = {n.id for n in self.nodes if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)
                       and id(n) not in inside}
        self.units = {qual: list(ast.walk(fn)) for qual, fn in self.functions.items()}
        for name, node in self.classes.items():     # a class's bases and its own assignments, its methods aside
            methods = {id(n) for item in node.body if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))
                       for n in ast.walk(item)}
            self.units[name] = [n for n in ast.walk(node) if id(n) not in methods]
        for name, values in self.values.items():
            self.units.setdefault(name, [n for value in values for n in ast.walk(value)])
        for node in tree.body:      # a constant or a class filled at the top level, after it is made, holds what fills it
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            stored = {n.id for n in ast.walk(node) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)} \
                if not isinstance(node, (ast.Assign, ast.AnnAssign)) else set()     # rebound under an if or a try
            for name in (_filled_names(node) | stored) & (set(self.values) | set(self.classes)):
                self.units[name] = self.units[name] + list(ast.walk(node))
        # A constant that is another, registry = STEPS, is the one container: what fills either fills both. Each group
        # of such names is joined once, so a chain A0 = A1, A1 = A2, ... is read in one pass, not one a link (issue 1551).
        links = {name: set() for name in self.values}
        for name, values in self.values.items():
            for other in {v.id for v in values if isinstance(v, ast.Name) and v.id in self.values and v.id != name}:
                links[name].add(other)
                links[other].add(name)
        for seed in self.values:
            group, todo = [], [seed]       # a seed already joined is no longer in links: its group is empty
            while todo:
                name = todo.pop()
                if name in links:
                    group.append(name)
                    todo += links.pop(name)
            union = list({id(n): n for name in group for n in self.units[name]}.values())
            for name in group:
                self.units[name] = union
        held = {id(n) for nodes in {id(u): u for u in self.units.values()}.values() for n in nodes} | inside   # each list once
        self.units["<module>"] = [n for n in self.nodes if id(n) not in held]
        # A name both defined here and imported, or defined twice: which one a function means cannot be told by the syntax.
        self.conflicts |= set(self.bindings) & (set(self.functions) | set(self.classes) | set(self.values))
        defined = [n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]
        self.conflicts |= {name for name in defined if defined.count(name) > 1 or name in self.values}
        # What the top level stores under an if, a try or a walrus, and what a function that declares a name global
        # assigns it, each by name: a name stored so is read back through these (issue 640).
        self.stored_as, self.declared = {}, {}
        for node in self.nodes:
            if id(node) not in inside and isinstance(node, (ast.Assign, ast.AnnAssign, ast.NamedExpr)) and node.value is not None:
                pairs = [(target, node.value) for target in (node.targets if isinstance(node, ast.Assign) else [node.target])]
                while pairs:        # d, e = other.TABLE, 1: each part at its place (issue 655)
                    target, value = pairs.pop()
                    if isinstance(target, ast.Name):
                        self.stored_as.setdefault(target.id, []).append(value)
                    elif isinstance(target, (ast.Tuple, ast.List)) and isinstance(value, (ast.Tuple, ast.List)) \
                            and len(target.elts) == len(value.elts):
                        pairs += list(zip(target.elts, value.elts))
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                for name in {g for n in ast.walk(node) if isinstance(n, ast.Global) for g in n.names}:
                    self.declared.setdefault(name, []).extend((inner or node, value) for value, outer, inner in _given(node, name)
                                                              if not outer)
        # A name a def or a class binds and an assignment at the top level binds too, class P, then P = Port under an if:
        # which one is meant cannot be told (Muse's read of issue 655's change).
        self.conflicts |= (set(self.stored_as) - set(self.values)) & {n.name for n in tree.body
                                                                     if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}


def _filled_names(node) -> set:
    """The names `node` fills in place: `N[k] = v`, `N.a = v`, or `N.append(v)` and its kind."""
    out = set()
    for n in ast.walk(node):
        target = n.value if isinstance(n, (ast.Subscript, ast.Attribute)) and isinstance(n.ctx, ast.Store) else \
            n.func.value if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in FILLS else None
        while isinstance(target, (ast.Subscript, ast.Attribute)):     # TABLE['a']['b'] = w fills TABLE
            target = target.value
        if isinstance(target, ast.Name):
            out.add(target.id)
    return out


def _lookup(mods: dict, module: str, name: str, seen: frozenset = frozenset()):
    """What `name` is in `module`: ("def"|"class"|"value", module, name), ("module", name, ""), ("unknown", module, name),
    or None for what this check does not read: a module outside the repo, or a name its top level stores some other way."""
    other = mods.get(module)
    if other is None:       # a namespace package holds its modules, and nothing else: any other name it lacks
        whole = "%s.%s" % (module, name)
        if _package(mods, whole):
            return ("module", whole, "")
        return ("unknown", module, name) if _package(mods, module) else None
    if (module, name) in seen:      # a re-export that comes back to itself
        return ("unknown", module, name)
    seen = seen | {(module, name)}
    if name in other.conflicts:
        return ("conflict", module, name)
    if name in other.functions:
        return ("def", module, name)
    if name in other.classes:
        return ("class", module, name)
    if name in other.values:
        return ("value", module, name)
    if name in other.bindings:
        return _bound(mods, other.bindings[name], seen)
    if "%s.%s" % (module, name) in mods:
        return ("module", "%s.%s" % (module, name), "")
    if name in NAMESPACES:
        return ("module", module, "")
    if name.startswith("__") and name.endswith("__"):
        return None
    if name in other.stored:    # stored some other way, by an if, a tuple or a loop: whatever the top level reaches
        return ("value", module, "<module>")
    return ("unknown", module, name)


def _origin(mods: dict, module: str, name: str) -> list:
    """Each (module, name) `name` in `module` goes by, read back through each import and re-export of it, `from a import
    P as Q`, as far as one goes: a function in any of them may declare it global and assign it, and any of them may
    store it (issue 655, and Argon's reads)."""
    hops, seen = [(module, name)], set()
    while module in mods and (module, name) not in seen:      # Q = {} beside from a import P as Q: both (Argon)
        seen.add((module, name))
        bound = mods[module].bindings.get(name)
        if not bound or bound[0] != "attr":
            break
        module, name = bound[1], bound[2]
        hops.append((module, name))
    return hops


def _package(mods: dict, name: str) -> bool:
    """Whether `name` is a module of the repo's, or a folder of them with no `__init__.py`, which Python imports as a
    namespace package (issue 596)."""
    return name in mods or any(m.startswith(name + ".") for m in mods)


def _bound(mods: dict, bound: tuple, seen: frozenset = frozenset()):
    if bound[0] == "module":
        return ("module", bound[1], "") if _package(mods, bound[1]) else None
    return _lookup(mods, bound[1], bound[2], seen)


def _resolve(mods: dict, mod: Module, node, cls: str = None):
    """What a Name or a dotted Attribute is in the repo's code, as `_lookup` gives it, or None."""
    if isinstance(node, ast.Name):
        if node.id in mod.conflicts:
            return ("conflict", mod.name, node.id)
        if node.id in mod.functions or node.id in mod.classes or node.id in mod.values:
            return _lookup(mods, mod.name, node.id)
        if node.id in mod.bindings:
            return _bound(mods, mod.bindings[node.id])
        return ("value", mod.name, "<module>") if node.id in mod.stored else None
    if isinstance(node, ast.Attribute):
        own = isinstance(node.value, ast.Name) and node.value.id in ("self", "cls") or isinstance(node.value, ast.Call) \
            and isinstance(node.value.func, ast.Name) and node.value.func.id == "super"
        if own and cls:
            above = isinstance(node.value, ast.Call)        # super(): the bases' method, never the class's own
            found = [m for m in _methods(mods, mod.name, cls, set()) if m[1].rpartition(".")[2] == node.attr
                     and not (above and m[0] == mod.name and m[1].startswith(cls + "."))]
            if found:
                return ("def",) + found[0]
            held = [m for m in _methods(mods, mod.name, cls, set()) if "." not in m[1]
                    and node.attr in _assigned(mods[m[0]].classes[m[1]])]     # write = staticmethod(role_write)
            return ("value",) + held[0] if held else None
        base = _resolve(mods, mod, node.value, cls)
        if base and base[0] == "module":
            return _lookup(mods, base[1], node.attr)
        if base and base[0] == "class":
            qual = "%s.%s" % (base[2], node.attr)
            return ("def", base[1], qual) if qual in mods[base[1]].functions else None
    return None


def _assigned(cls: ast.ClassDef) -> set:
    """The names a class's own body assigns, its methods aside."""
    return {t.id for item in cls.body if isinstance(item, (ast.Assign, ast.AnnAssign))
            for t in (item.targets if isinstance(item, ast.Assign) else [item.target]) if isinstance(t, ast.Name)}


def _scope(fn) -> set:
    """The names a function binds in its own scope: its parameters and what it assigns, but not a nested function's,
    a lambda's or a comprehension's, nor a name it declares global."""
    nested = {id(n) for child in ast.walk(fn) if child is not fn and isinstance(child, SCOPES) for n in ast.walk(child)}
    own = [n for n in ast.walk(fn) if id(n) not in nested]
    names = {n.id for n in own if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}
    names |= {a.arg for a in ast.walk(fn.args) if isinstance(a, ast.arg)}
    names |= {n.name for n in ast.walk(fn) if n is not fn and isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
              and id(n) not in nested}
    imported = {(a.asname or a.name.split(".")[0]) for n in ast.walk(fn) if isinstance(n, (ast.Import, ast.ImportFrom))
                for a in n.names}       # a nested function's import too: its name is the import's wherever it is read
    return names - imported - {g for n in own if isinstance(n, (ast.Global, ast.Nonlocal)) for g in n.names}


def _methods(mods: dict, module: str, cls: str, seen: set) -> list:
    """Each method of a class and of its bases, as far as the repo's code holds them."""
    if (module, cls) in seen or module not in mods or cls not in mods[module].classes:
        return []
    seen.add((module, cls))
    out = [(module, cls)] + [(module, f) for f in mods[module].functions if f.startswith(cls + ".")]
    for base in mods[module].classes[cls].bases:
        got = _resolve(mods, mods[module], base)
        if got and got[0] == "class":
            out += _methods(mods, got[1], got[2], seen)
    return out


class Reading:
    """The repo's code read once: what each unit reaches by one step, its requests, and what cannot be read."""

    def __init__(self, mods: dict):
        self.mods, self.graph, self.problems, self.handed = mods, {}, [], []
        self.below = {}     # (module, class) -> the classes that have it among their bases, at any depth
        for mod in mods.values():
            _AT[:] = [mod.rel]
            for name in mod.classes:
                for base in _methods(mods, mod.name, name, set()):
                    if "." not in base[1] and base != (mod.name, name):
                        self.below.setdefault(base, set()).add((mod.name, name))
        for mod in mods.values():
            _AT[:] = [mod.rel]
            for qual, nodes in mod.units.items():
                self.graph[(mod.name, qual)] = self._edges(mod, qual, nodes)
        _AT.clear()

    def _edges(self, mod: Module, qual: str, nodes: list) -> list:
        cls = qual.split(".")[0] if "." in qual and qual.split(".")[0] in mod.classes else None
        inner = {id(n.value) for n in nodes if isinstance(n, ast.Attribute)}
        # A function's own names, its parameters and what it assigns, shadow the module's; what it assigns them is read.
        local = set() if qual not in mod.functions else _scope(mod.functions[qual]) - {"self", "cls"}     # read as the class
        fn = mod.functions.get(qual)
        defaults = set() if fn is None else {id(n) for d in fn.args.defaults + [k for k in fn.args.kw_defaults if k]
                                             for n in ast.walk(d)}      # approve=approve: the module's approve
        out = []
        for node in nodes:
            if not isinstance(node, (ast.Name, ast.Attribute)) or not isinstance(node.ctx, ast.Load) or id(node) in inner:
                continue
            root = node
            while isinstance(root, ast.Attribute):
                root = root.value
            if isinstance(root, ast.Name) and root.id in local and id(node) not in defaults:
                continue
            if cls and isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id in ("self", "cls"):
                # self.write() or cls.write() runs a subclass's write where the instance is the subclass's.
                out += [(m, "%s.%s" % (c, node.attr)) for m, c in self.below.get((mod.name, cls), ())
                        if "%s.%s" % (c, node.attr) in self.mods[m].functions]
            got, part = None, node
            while got is None and isinstance(part, (ast.Name, ast.Attribute)):
                got = _resolve(self.mods, mod, part, cls)
                part = part.value if isinstance(part, ast.Attribute) else None
            if got is None:
                continue
            if got[0] == "def":
                out.append((got[1], got[2]))
            elif got[0] == "class":
                out += _methods(self.mods, got[1], got[2], set())
            elif got[0] == "value":
                out.append((got[1], got[2]))
            elif got[0] == "module":
                self.handed.append((mod, node.lineno, got[1]))
            elif got[0] == "conflict":
                self.problems.append("%s:%d names %s, which the module binds more than one way, so what it reaches cannot "
                                     "be read; give each its own name" % (mod.rel, node.lineno, got[2]))
            else:
                self.problems.append("%s:%d names %s, which %s does not define, so what it reaches cannot be read"
                                     % (mod.rel, node.lineno, got[2], got[1]))
        if qual == "<module>":
            self.problems += ["%s:%d imports * from %s, so what it reaches cannot be read; name what it imports"
                              % (mod.rel, line, source) for line, source in mod.stars if _package(self.mods, source)]
        return out

    def sends(self, mod: Module, nodes: list) -> list:
        """(call, which) for each call in `nodes` of a function of adapters/github.py's that sends; and each place one is
        named but not called, as (node, None)."""
        called = {id(n.func) for n in nodes if isinstance(n, ast.Call)}
        out = []
        for node in nodes:
            if isinstance(node, (ast.Name, ast.Attribute)) and isinstance(node.ctx, ast.Load):
                got = _resolve(self.mods, mod, node)
                if got and got[0] == "def" and got[1] == GITHUB and got[2] in SENDS:
                    call = next((n for n in nodes if isinstance(n, ast.Call) and n.func is node), None)
                    out.append((call, got[2]) if id(node) in called else (node, None))
        return out


def _argument(call: ast.Call, at: int, name: str):
    return call.args[at] if len(call.args) > at else next((k.value for k in call.keywords if k.arg == name), None)


def _query(mods: dict, mod: Module, node, nodes: list):
    """The text of a GraphQL query, a literal or a module's text constant, or a sentence saying why it cannot be read."""
    if _text(node) is not None:
        formatted = any(isinstance(n, ast.BinOp) and isinstance(n.op, ast.Mod) for n in ast.walk(node))
        return _filled(_text(node), formatted)
    root = node
    while isinstance(root, ast.Attribute):
        root = root.value
    if isinstance(root, ast.Name) and any(isinstance(n, ast.Name) and n.id == root.id and isinstance(n.ctx, ast.Store)
                                          or isinstance(n, ast.arg) and n.arg == root.id for n in nodes):
        return "its GraphQL query is a name the function itself sets"
    got = _resolve(mods, mod, node) if isinstance(node, (ast.Name, ast.Attribute)) else None
    if got and got[0] == "value" and got[2] in mods[got[1]].texts:
        return _filled(mods[got[1]].texts[got[2]], got[2] in mods[got[1]].formatted)
    return "its GraphQL query is not a text constant"


def _filled(text: str, formatted: bool) -> str:
    """A query made by a `%` format is read only where each of its holes takes a number, which holds no operation."""
    return "its GraphQL query is formatted with text" if formatted and re.search(r"%(?![d%])", text) else text


def _kind(mods: dict, mod: Module, call: ast.Call, which: str, nodes: list):
    """"read", "credential", "write", or a sentence saying what the syntax cannot tell."""
    if which != "request":
        return "read"
    method, path = _argument(call, 0, "method"), _argument(call, 1, "path")
    if not (isinstance(method, ast.Constant) and isinstance(method.value, str)):
        return "its method is not a literal"
    if method.value == "GET":
        return "read"
    if method.value not in VERBS:
        return "its method %r is no verb this check knows" % method.value
    if method.value == "PO" "ST" and isinstance(path, ast.Constant) and path.value == "/graphql":
        body = _argument(call, 3, "body")
        if not isinstance(body, ast.Dict) or not all(isinstance(k, ast.Constant) for k in body.keys):
            return "its GraphQL body is not a literal dict"
        found = [v for k, v in zip(body.keys, body.values) if isinstance(k, ast.Constant) and k.value == "query"]
        if len(found) != 1:
            return "its GraphQL body has no one query"
        text = _query(mods, mod, found[0], nodes)
        if text.startswith("its GraphQL query"):
            return text
        if re.search(r"\bmutation\b", text):    # anywhere: a document may hold a query, then a mutation
            return "write"
        return "read" if re.match(r"\s*(query\b|\{)", text) else "its GraphQL document is neither a query nor a mutation"
    if _text(path) is not None and any(c.fullmatch(_text(path)) for c in CREDENTIALS):
        return "credential"
    return "write"


def _by_hand(mod: Module) -> list:
    """A request built as a dict with a method, not by `request`: what it sends cannot be read."""
    out = []
    for node in mod.nodes:
        if isinstance(node, ast.Dict) and any(isinstance(k, ast.Constant) and k.value == "method" for k in node.keys) \
                or isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "dict" \
                and any(k.arg == "method" for k in node.keywords):
            out.append("%s:%d builds a request with a method by hand, so what it sends cannot be read; build it with "
                       "adapters/github.py's request" % (mod.rel, node.lineno))
    return out


def _edited(mod: Module) -> list:
    """A request's method, path or body set after `request` built it, which is sent as set: what it sends cannot be read."""
    out = []
    for node in mod.nodes:
        key = node.slice if isinstance(node, ast.Subscript) and isinstance(node.ctx, ast.Store) else None
        if isinstance(key, ast.Constant) and key.value in FIELDS \
                or isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "update" \
                and any(k.arg in FIELDS for k in node.keywords):
            out.append("%s:%d sets a request's method, path or body after it is built, so what it sends cannot be read; build it with "
                       "adapters/github.py's request" % (mod.rel, node.lineno))
    return out


def _changed(mod: Module, nodes: list, call: ast.Call) -> list:
    """Where a request `request` built, bound to a name, is changed after: by a key set, or a call on it but a read."""
    names = {t.id for n in nodes if isinstance(n, (ast.Assign, ast.AnnAssign)) and n.value is call
             for t in (n.targets if isinstance(n, ast.Assign) else [n.target]) if isinstance(t, ast.Name)}
    grown = True
    while grown:        # alias = req: the alias is the request too
        more = {t.id for n in nodes if isinstance(n, (ast.Assign, ast.AnnAssign)) and isinstance(n.value, ast.Name)
                and n.value.id in names for t in (n.targets if isinstance(n, ast.Assign) else [n.target]) if isinstance(t, ast.Name)}
        grown, names = not more <= names, names | more
    out = []
    for n in nodes:
        base = n.value if isinstance(n, ast.Subscript) and isinstance(n.ctx, (ast.Store, ast.Del)) else \
            n.func.value if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr not in READS else None
        if isinstance(base, ast.Name) and base.id in names:
            out.append("%s:%d changes a request after it is built, so what it sends cannot be read; build it whole with "
                       "adapters/github.py's request" % (mod.rel, n.lineno))
    return out


def _sibling(mod: Module, sources: set) -> list:
    """Each line that imports, by its bare name, a file or a folder of Python beside the file, `__init__.py` among them:
    run as a script, the file has its own folder first on its path, so the name may load that file, which this check
    reads under another name, if at all (issue 1276). Read by path, so a folder whose name holds a dot is its own. A
    file at the root has no other folder: its bare names are the repo's own, and no path names one beside it.
    `tools/check_repo.py` refuses a bare name it does not list; this also holds a name it lists, Python's `json` beside
    a `json.py` of the repo's."""
    folder = mod.rel.rpartition("/")[0]
    out = []
    for n in mod.nodes:
        names = [a.name for a in n.names] if isinstance(n, ast.Import) else \
            [n.module] if isinstance(n, ast.ImportFrom) and not n.level and n.module else []
        for name in names:
            near = "%s/%s" % (folder, name.split(".")[0])
            if near + ".py" in sources or any(rel.startswith(near + "/") for rel in sources):
                out.append("%s:%d imports %s by its bare name, which run as a script may load %s beside it in its place, "
                           "so what it reaches cannot be read; import it from the root, or rename the file beside it"
                           % (mod.rel, n.lineno, name, near))
    return out


def _registry(mod: Module) -> list:
    """In adapters/, a function that fills a constant of its module: what a caller reads from it cannot be read."""
    out = []
    for qual, fn in mod.functions.items():
        for name in sorted(_filled_names(fn) & (set(mod.values) | set(mod.classes))):
            out.append("%s:%d fills %s from a function, so what a caller reads from it cannot be read; fill it at the "
                       "top level" % (mod.rel, fn.lineno, name))
    return out


def _tests(mod: Module) -> list:
    """An import of a test from outside tests/: the check does not read tests/, so what it reaches cannot be told."""
    return ["%s:%d imports %s, a test, which the check does not read" % (mod.rel, n.lineno, name)
            for n in mod.nodes for name in ([a.name for a in n.names] if isinstance(n, ast.Import) else
                                             [n.module or ""] if isinstance(n, ast.ImportFrom) and not n.level else [])
            if name == "tests" or name.startswith("tests.")]


def _sys(mods: dict, mod: Module, name: str, seen: frozenset = frozenset()) -> bool:
    """Whether `name` in `mod` is the module sys, imported here or re-exported from a module of the repo's."""
    bound = mod.bindings.get(name)
    if bound == ("module", "sys") or bound and bound[0] == "attr" and bound[2] == "sys" and bound[1] not in mods:
        return True     # import sys, or from os import sys (issue 640)
    if bound and bound[0] == "attr" and bound[1] in mods and (bound[1], bound[2]) not in seen:
        return _sys(mods, mods[bound[1]], bound[2], seen | {(bound[1], bound[2])})
    return False


def _literal(node):
    """The text a str constant holds, or an f-string of constants alone, f'eval' (Argon's read of issue 655's change); else
    None."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr) and all(isinstance(v, ast.Constant) and isinstance(v.value, str) for v in node.values):
        return "".join(v.value for v in node.values)
    return None


def _keys(call: ast.Call) -> list:
    """The argument an accessor reads as its key: a bound one's first, `d.get(k, default)`, and an unbound one's second,
    `dict.get(d, k)`, whose receiver is a container's type by its name (the Claude review of issue 655's change)."""
    unbound = isinstance(call.func.value, ast.Name) and call.func.value.id in CONTAINERS
    return call.args[1:2] if unbound else call.args[:1]


def _getattr(func) -> bool:
    """Whether `func` names getattr, plainly or as an attribute, `len.__self__.getattr` (Muse's read of issue 655's change)."""
    return isinstance(func, ast.Name) and func.id == "getattr" or isinstance(func, ast.Attribute) and func.attr == "getattr"


def _loaded(mods: dict, mod: Module) -> list:
    """Each line that imports a loader module (LOADER_MODULES), names __import__ or __builtins__, reads `.modules`
    of anything, or imports modules or all of sys; that names sys as a value or its namespace, `s = sys` or
    `getattr(sys, 'modules')`; or that reaches sys through another module, `os.sys`, `getattr(os, 'sys')` or
    `vars(os)['sys']`: a module loaded or taken by its name is one the syntax cannot follow."""
    held = {id(n.value) for n in mod.nodes if isinstance(n, ast.Attribute) and n.attr not in NAMESPACES}
    return sorted({n.lineno for n in mod.nodes if isinstance(n, ast.Import) and any(a.name.split(".")[0] in LOADER_MODULES for a in n.names)
                   or isinstance(n, ast.ImportFrom) and (n.module or "").split(".")[0] in LOADER_MODULES
                   or isinstance(n, ast.Name) and n.id == "__import__"
                   or isinstance(n, ast.ImportFrom) and n.module == "sys" and any(a.name in ("modules", "*") for a in n.names)
                   or isinstance(n, ast.Attribute) and n.attr in ("modules", "__import__")
                   and (isinstance(n.ctx, ast.Load) or isinstance(n.value, ast.Name) and _sys(mods, mod, n.value.id))
                   or isinstance(n, ast.ImportFrom) and any(a.name in LOADER_MODULES for a in n.names)
                   or isinstance(n, ast.Attribute) and n.attr in LOADER_MODULES
                   or isinstance(n, ast.Name) and n.id == "__builtins__"
                   or isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and id(n) not in held and _sys(mods, mod, n.id)
                   or isinstance(n, ast.Attribute) and n.attr == "sys"
                   or isinstance(n, ast.Call) and _getattr(n.func) and len(n.args) > 1 and _literal(n.args[1]) in BY_NAME
                   # issue 655: a loader or __builtins__ by a literal key, getattr or get, and __builtins__ as an attribute
                   or isinstance(n, ast.Subscript) and isinstance(n.ctx, ast.Load) and _literal(n.slice) in BY_NAME
                   or isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in ACCESSORS
                   and any(_literal(a) in BY_NAME for a in _keys(n))
                   or isinstance(n, ast.Attribute) and n.attr == "__builtins__"})


def _unheld(mods: dict, mod: Module) -> list:
    """Each line that imports a module below a package of the repo's that the repo does not hold, `import harness.github`
    with no harness/github.py: Python loads it only where something has changed how the package finds its modules, and
    then it is a file this check reads under another name, if at all (issue 1323). So is a name taken from a package of
    the repo's that neither defines it nor holds it as a module, `from harness import github`: Python looks for the
    module, used or not."""
    return sorted({line for line, name in mod.imports if _package(mods, name.split(".")[0])
                   and not _package(mods, name)}
                  | {line for line, source, name in mod.froms if _package(mods, source)
                     and (source not in mods or mods[source].rel.rpartition("/")[2] == "__init__.py")
                     and (_lookup(mods, source, name) or ("",))[0] == "unknown"})


def _paths(mod: Module) -> list:
    """Each line that names a package's `__path__`, its spec's `submodule_search_locations` or a module's `__package__`,
    as a name, an attribute, any part of an import, anything else that binds a name (a def, a class, a parameter, a
    handler, a pattern's capture), a keyword or a literal text: a package whose path is changed loads a file of another folder under its own
    name, and a module whose package is changed imports another's modules by its relative names, so a write through
    either is read under a name the syntax does not know (issue 1323). The texts of this file's first table aside. Its
    limits: a name built at run time, a pattern's attribute, and a change to `sys.path`, `sys.meta_path` or
    `sys.path_hooks`."""
    first = next((node for node in mod.tree.body if isinstance(node, ast.Assign)
                  and [getattr(t, "id", None) for t in node.targets] == ["PACKAGE_PATHS"]), None)
    table = {id(e) for e in first.value.elts if isinstance(e, ast.Constant)} \
        if mod.rel == "tools/check_writes.py" and first is not None and isinstance(first.value, ast.Tuple) else set()
    return sorted({n.lineno for n in mod.nodes if id(n) not in table and (
                   isinstance(n, ast.Name) and n.id in PACKAGE_PATHS
                   or isinstance(n, ast.Attribute) and n.attr in PACKAGE_PATHS
                   or isinstance(n, (ast.Import, ast.ImportFrom)) and any(part in PACKAGE_PATHS for a in n.names
                                                                         for part in a.name.split(".") + [a.asname])
                   or isinstance(n, ast.ImportFrom) and any(part in PACKAGE_PATHS for part in (n.module or "").split("."))
                   or not isinstance(n, ast.alias) and any(getattr(n, field, None) in PACKAGE_PATHS for field in ("name", "rest"))
                   or isinstance(n, (ast.keyword, ast.arg)) and n.arg in PACKAGE_PATHS
                   or _literal(n) in PACKAGE_PATHS)})


def _runs_text(mod: Module) -> list:
    """The lines of `mod` that name exec, eval or compile where the module's top level neither imports nor defines the
    name unconditionally, `from re import compile`, or that call exec or eval as an attribute: what code a string holds
    is not syntax this check reads. A name only assigned, or a parameter, may still be the builtin, and is refused; so is
    one bound only under an if, a try or in a function, which may never run, one bound two ways, and one deleted
    anywhere, `del exec`, after which it is the builtin again (issue 655)."""
    deleted = {n.id for n in mod.nodes if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Del)} \
        | {n.name for n in mod.nodes if isinstance(n, ast.ExceptHandler) and n.name}      # except E as exec: deleted after
    own = set(TEXT_RUNNERS) - deleted - mod.conflicts
    return sorted({n.lineno for n in mod.nodes if isinstance(n, ast.Name) and n.id in TEXT_RUNNERS
                   and not (n.id in own and _before(mod, n))
                   or isinstance(n, ast.Attribute) and n.attr in TEXT_ATTRIBUTES
                   # by a literal: vars(len.__self__)['eval'], getattr(b, 'exec'), d.get('eval') (issue 655)
                   or isinstance(n, ast.Subscript) and _literal(n.slice) in TEXT_RUNNERS
                   or isinstance(n, ast.Call) and _getattr(n.func) and len(n.args) > 1 and _literal(n.args[1]) in TEXT_RUNNERS
                   or isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in ACCESSORS
                   and any(_literal(a) in TEXT_RUNNERS for a in _keys(n))})


def _before(mod: Module, use) -> bool:
    """Whether a binding of `use`'s name at the module's top level, under no if, try or function, an import from builtins
    aside, ends on a line above `use`. A use in a function's body is held to it too: the function may be called before
    the binding runs, and its own defaults, decorators or class body run before its name is bound (Argon's and Muse's
    reads of issue 655's change)."""
    bindings = [node for node in mod.tree.body if isinstance(node, (ast.Import, ast.ImportFrom)) and
                not (isinstance(node, ast.ImportFrom) and node.module == "builtins") and
                any((a.asname or a.name.split(".")[0]) == use.id for a in node.names)
                or isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.name == use.id]
    return any(b.end_lineno < use.lineno for b in bindings)


def _given(fn, name: str) -> list:
    """What the function `fn` gives `name` in its own scope, each as (value, whether it is read outside `fn`, the nested
    function it is read in or None): a default, read where `fn` is defined, or an assignment, a walrus, a comprehension's
    walrus, the part of a tuple assigned to a tuple at its place, or a nested function's assignment to it as nonlocal,
    read in that function, whose own names it may be (issues 640, 655). Read once for each function and name in a run."""
    if (fn, name) in _READ:
        return _READ[(fn, name)]
    inner = {id(n) for child in ast.walk(fn) if child is not fn and isinstance(child, OWN_SCOPES) for n in ast.walk(child)}
    args = fn.args.posonlyargs + fn.args.args
    out = [(d, True, None) for a, d in zip(args[len(args) - len(fn.args.defaults):], fn.args.defaults) if a.arg == name]
    out += [(d, True, None) for a, d in zip(fn.args.kwonlyargs, fn.args.kw_defaults) if d is not None and a.arg == name]
    for node in ast.walk(fn):
        if id(node) in inner:
            continue
        pairs = [(t, node.value) for t in node.targets] if isinstance(node, ast.Assign) else \
            [(node.target, node.value)] if isinstance(node, (ast.AnnAssign, ast.NamedExpr)) and node.value is not None else []
        while pairs:
            target, value = pairs.pop()
            if isinstance(target, ast.Name) and target.id == name:
                out.append((value, False, None))
            elif isinstance(target, (ast.Tuple, ast.List)) and isinstance(value, (ast.Tuple, ast.List)) \
                    and len(target.elts) == len(value.elts):
                pairs += list(zip(target.elts, value.elts))
    for child in ast.walk(fn):      # def inner(): nonlocal c; c = Port
        if child is not fn and isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)) \
                and any(isinstance(n, ast.Nonlocal) and name in n.names for n in ast.walk(child)):
            out += [(value, False, inner or child) for value, outer, inner in _given(child, name) if not outer]
    _READ[(fn, name)] = out
    return out


def _scoped(fn) -> frozenset:
    """`_scope`, once for each function in a run, with what a walrus in a comprehension of its own binds, which is the
    function's."""
    if ("scope", fn) in _READ:
        return _READ[("scope", fn)]
    inner = {id(n) for child in ast.walk(fn) if child is not fn and isinstance(child, OWN_SCOPES) for n in ast.walk(child)}
    _READ[("scope", fn)] = frozenset(_scope(fn) | {n.target.id for n in ast.walk(fn) if isinstance(n, ast.NamedExpr) and id(n) not in inner})
    return _READ[("scope", fn)]


def _traced(mods: dict, mod: Module, node, chain: list = (), seen: frozenset = frozenset()) -> list:
    """What `node` may name, each as `_lookup` gives it, read back through the names it is given: a module's constant
    that is another name, `P = Port`, and a name a function in `chain`, innermost first, is given, `cls=Port`, `c = cls`
    or `a, b = Port, 1`. `vars(m)` is m. `type(x)`, `x.__class__`, `x.__mro__` and `x.__bases__`, and what holds them,
    are ("object's class", ...) (issue 640)."""
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in ("type", "vars") and node.args:
        return [("object's class", mod.name, "")] if node.func.id == "type" else _traced(mods, mod, node.args[0], chain, seen)
    if isinstance(node, ast.Attribute) and node.attr in CLASS_PARTS:
        return [("object's class", mod.name, "")]
    if isinstance(node, ast.NamedExpr):     # (c := Port).w
        return _traced(mods, mod, node.value, chain, seen)
    if isinstance(node, ast.Subscript):     # type(x).__mro__[0]
        return [got for got in _traced(mods, mod, node.value, chain, seen) if got[0] == "object's class"]
    root = node
    while isinstance(root, ast.Attribute):
        root = root.value
    local = next((at for at, fn in enumerate(chain) if isinstance(root, ast.Name) and root.id in _scoped(fn)), None)
    if local is not None and isinstance(node, ast.Name):
        fn = chain[local]
        if (id(fn), node.id) in seen:
            return []
        return [got for value, outer, inner in _given(fn, node.id)
                for got in _traced(mods, mod, value, ([inner] if inner else []) + list(chain[local + outer:]),
                                   seen | {(id(fn), node.id)})]
    if local is not None:       # m.PORT, where m = other_module: what other_module's PORT is
        bases = [base[1] for base in _traced(mods, mod, node.value, chain, seen) if base[0] == "module"]
        found = [got for base in bases for got in [_lookup(mods, base, node.attr)] if got]
    else:
        bases = [base[1] for base in _traced(mods, mod, node.value, chain, seen) if base[0] == "module"] \
            if isinstance(node, ast.Attribute) else []      # M = other or M.P, by any name for the module (Argon)
        found = [got for got in [_resolve(mods, mod, node) if isinstance(node, (ast.Name, ast.Attribute)) else None] if got] \
            or [got for base in bases for got in [_lookup(mods, base, node.attr)] if got]       # M.P, M = other (Argon)
    out = list(found)
    for got in found:       # a constant that is another name: what that name is
        if got[0] == "value" and got[2] in mods[got[1]].values and (got[1], got[2]) not in seen:
            out += [more for value in mods[got[1]].values[got[2]]
                    for more in _traced(mods, mods[got[1]], value, (), seen | {(got[1], got[2])})]
    # Where the name is stored, by any name imported for it, `from a import P as Q` (issue 655): what its module's top level
    # stores under an if, a try or a walrus, and what a function there that declares it global assigns it.
    origins = set(_origin(mods, mod.name, node.id)) if isinstance(node, ast.Name) and local is None else \
        {hop for base in bases for hop in _origin(mods, base, node.attr)} if isinstance(node, ast.Attribute) else set()
    for where, name in sorted(origins):
        if where not in mods:
            continue
        if (where, name) not in seen:      # beside a def, a class or an import too (Argon)
            plain = mods[where].values.get(name, [])        # read above as the constant's own
            out += [more for value in mods[where].stored_as.get(name, ()) if all(value is not v for v in plain)
                    for more in _traced(mods, mods[where], value, (), seen | {(where, name)})]
        if ("global", where, name) not in seen:      # global C; C = Port, by any name for its module
            out += [more for fn, value in mods[where].declared.get(name, ())
                    for more in _traced(mods, mods[where], value, [fn], seen | {("global", where, name)})]
    return out


def _container(mods: dict, mod: Module, node, chain: list, seen: frozenset = frozenset()) -> bool:
    """Whether `node` may be a container's type, whose unbound fill fills its first argument: dict, list or set, or a name
    from builtins, collections or typing, `MutableMapping`, or a name given one, `D = dict` (issue 655)."""
    root = node
    while isinstance(root, ast.Attribute):
        root = root.value
    if not isinstance(root, ast.Name):
        return False
    local = next((at for at, fn in enumerate(chain) if root.id in _scoped(fn)), None)
    key = (mod.name, None if local is None else id(chain[local]), root.id)
    if key in seen:
        return False
    seen = seen | {key}
    if local is not None:
        return any(_container(mods, mod, value, ([inner] if inner else []) + list(chain[local + outer:]), seen)
                   for value, outer, inner in _given(chain[local], root.id))
    bound = mod.bindings.get(root.id)
    if bound and bound[0] == "attr" and bound[1] in mods:     # from a import D, where a holds D = dict (Argon)
        return _container(mods, mods[bound[1]], ast.Name(id=bound[2], ctx=ast.Load()), [], seen)
    if bound:
        return bound[1] in CONTAINER_MODULES
    if root.id in mod.stored:       # read where the module stores it, in no function's scope (the Claude review)
        return any(_container(mods, mod, value, [], seen) for value in mod.stored_as.get(root.id, ()))
    return node is root and root.id in CONTAINERS


def _namespaces(mods: dict, mod: Module, node, chain: list, seen: frozenset = frozenset()) -> list:
    """(value, its module, the functions round it) for each value a name stands for, read back through what it is given
    as `_traced` reads them: a function's own, or where the name is stored, through any import of it, what its module
    stores it as and what a function there that declares it global assigns it. So `vars(m)` or `m.__dict__` held by a
    name is seen where the name is handed on (issue 655)."""
    if isinstance(node, ast.Call) and _getattr(node.func) and len(node.args) > 1 and isinstance(node.args[1], ast.Constant) \
            and isinstance(node.args[1].value, str):      # getattr(holder, 'd') is holder.d (the Claude review)
        node = ast.copy_location(ast.Attribute(value=node.args[0], attr=node.args[1].value, ctx=ast.Load()), node)
    if isinstance(node, ast.NamedExpr):     # sink(d := vars(m)): the walrus's value, and what that is
        found = [(node.value, mod, chain)]
        return found + _namespaces(mods, mod, node.value, chain, seen)
    if isinstance(node, ast.Attribute):     # sink(holder.d), by any name for holder: what its d is, where it is stored
        bases = [base[1] for base in _traced(mods, mod, node.value, chain) if base[0] == "module"]
        found = [item for base in bases for where, name in _origin(mods, base, node.attr) if where in mods
                 for item in [(value, mods[where], []) for value in mods[where].stored_as.get(name, [])]
                 + [(value, mods[where], [fn]) for fn, value in mods[where].declared.get(name, ())]]
        return found + [more for value, at, around in found for more in _namespaces(mods, at, value, around, seen)]
    if not isinstance(node, ast.Name):
        return []
    local = next((at for at, fn in enumerate(chain) if node.id in _scoped(fn)), None)
    if (mod.name, None if local is None else id(chain[local]), node.id) in seen:
        return []
    seen = seen | {(mod.name, None if local is None else id(chain[local]), node.id)}
    if local is not None:
        found = [(value, mod, ([inner] if inner else []) + list(chain[local + outer:]))
                 for value, outer, inner in _given(chain[local], node.id)]
    else:
        found = [item for where, name in _origin(mods, mod.name, node.id) if where in mods
                 for item in [(value, mods[where], []) for value in mods[where].stored_as.get(name, [])]
                 + [(value, mods[where], [fn]) for fn, value in mods[where].declared.get(name, ())]]
    return found + [more for value, at, around in found for more in _namespaces(mods, at, value, around, seen)]


def _class_set(mods: dict, mod: Module) -> tuple:
    """An attribute set by `setattr`, or set on a class from a function or from another module than the class's to
    anything but text, by an assignment, a `for` or a `with`, and the class named by any name for it; one set on an
    object's class; and an attribute or a key set, or a container filled, from another module on what a module of the
    repo's defines or is, by any name for it: what a caller reaches through it cannot be read (issues 596, 640). The
    last are given apart, each as (what, problem), as PATCHERS may set them."""
    parents, names = {id(child): node for node in mod.nodes for child in ast.iter_child_nodes(node)}, {}

    def around(node) -> list:
        """The functions round `node`, innermost first."""
        out, at = [], parents.get(id(node))
        while at is not None:
            out += [at] if isinstance(at, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)) else []
            at = parents.get(id(at))
        return out

    def shadows(node) -> set:
        """What the functions round `node` bind: their parameters, and what they or a function in them assign, define
        or catch, any of which may shadow a text constant. One a function imports is bound two ways, and refused."""
        out = set()
        for fn in around(node):
            if id(fn) not in names:
                walked = list(ast.walk(fn))
                names[id(fn)] = {m.id for m in walked if isinstance(m, ast.Name) and isinstance(m.ctx, ast.Store)} \
                    | {m.arg for m in walked if isinstance(m, ast.arg)} \
                    | {m.name for m in walked if m is not fn and isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))} \
                    | {m.name for m in walked if isinstance(m, ast.ExceptHandler) and m.name}
            out |= names[id(fn)]
        return out

    out, patched = [], []
    for node in mod.nodes:
        if isinstance(node, ast.Name) and node.id in SETTERS or isinstance(node, ast.Attribute) and node.attr in SETTERS:
            out.append("%s:%d sets an attribute by setattr, or may, so what it reaches cannot be read; assign it where it is "
                       "defined" % (mod.rel, node.lineno))
        for arg in node.args + [k.value for k in node.keywords] if isinstance(node, ast.Call) else ():
            # dict.update(vars(other), w=...), or d = vars(other) first, by any name it is given (issue 655)
            for given, where, within in [(arg, mod, around(arg))] + _namespaces(mods, mod, arg, around(arg)):
                if isinstance(given, ast.Call) and isinstance(given.func, ast.Name) and given.func.id == "vars" \
                        or isinstance(given, ast.Attribute) and given.attr == "__dict__":
                    patched += [("a key of %s" % got[1], "%s:%d hands on %s's names, which a call may set, so what they "
                                 "reach cannot be read; name what it sets" % (mod.rel, arg.lineno, got[1]))
                                for got in _traced(mods, where, given, within) if got[0] == "module" and got[1] != mod.name]
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in FILLS \
                and node.args and _container(mods, mod, node.func.value, around(node)):
            # dict.update(other.TABLE, w=...), by any name for a container's type: the container is its first argument,
            # and the receiver is read too, which may be no type at all (issue 655)
            targets = [node.func, ast.copy_location(ast.Attribute(value=node.args[0], attr=node.func.attr, ctx=ast.Load()),
                                                    node.args[0])]
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in FILLS:
            targets = [node.func]       # other.TABLE.update(w=...): a key of TABLE set
        elif isinstance(node, ast.AugAssign) and isinstance(node.target, ast.Name):
            # TABLE |= {...}, LIST += [...]: an imported container filled in place (Muse's read of issue 655's change)
            targets = [ast.copy_location(ast.Attribute(value=ast.Name(id=node.target.id, ctx=ast.Load()), attr="__ior__",
                                                       ctx=ast.Load()), node.target)]
        elif isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign)) and node.value is not None:
            if _text(node.value) is not None or isinstance(node.value, ast.Name) and node.value.id in mod.texts \
                    and node.value.id not in shadows(node):
                continue
            targets = list(node.targets if isinstance(node, ast.Assign) else [node.target])
        elif isinstance(node, (ast.For, ast.AsyncFor, ast.comprehension)):      # for Port.w in [...]
            targets = [node.target]
        elif isinstance(node, (ast.With, ast.AsyncWith)):       # with x as Port.w
            targets = [item.optional_vars for item in node.items if item.optional_vars is not None]
        else:
            continue
        while any(isinstance(target, (ast.Tuple, ast.List, ast.Starred)) for target in targets):     # a, Port.w = ...
            targets = [part for target in targets for part in (target.elts if isinstance(target, (ast.Tuple, ast.List))
                       else [target.value] if isinstance(target, ast.Starred) else [target])]
        for target in targets:
            if not isinstance(target, (ast.Attribute, ast.Subscript)):
                continue
            chain, filled = around(node), not isinstance(node, ast.Call) \
                and not (isinstance(node, ast.AugAssign) and isinstance(node.target, ast.Name))
            found, part, direct = [], target.value, True
            while part is not None and not found:       # TABLE['a']['b'] = w sets a key of TABLE
                found = _traced(mods, mod, part, chain)
                if not found:
                    part, direct = part.value if isinstance(part, (ast.Attribute, ast.Subscript)) else None, False
            classes = [got for got in found if got[0] == "class"] if direct and filled and isinstance(target, ast.Attribute) else []
            others = [got for got in found if got[0] in ("value", "class", "def", "module") and got[1] != mod.name]
            conflicted = [got for got in found if got[0] == "conflict"]
            if conflicted:      # class P, then P = Port under an if: which one is set cannot be told (Muse's read)
                out.append("%s:%d names %s, which the module binds more than one way, so what it reaches cannot be read; "
                           "give each its own name" % (mod.rel, target.lineno, conflicted[0][2]))
            elif any(got[0] == "object's class" for got in found):
                out.append("%s:%d sets %s on an object's class, so what it reaches cannot be read; assign it in the class"
                           % (mod.rel, target.lineno, target.attr if isinstance(target, ast.Attribute) else "a key"))
            elif any(got[1] != mod.name or chain for got in classes):       # each class it may be (issue 655)
                outside = next(got for got in classes if got[1] != mod.name or chain)
                out.append("%s:%d sets %s on the class %s from outside its module's top level, so what it reaches "
                           "cannot be read; assign it in the class" % (mod.rel, target.lineno, target.attr, outside[2]))
            else:
                for owner in sorted({".".join(p for p in got[1:] if p) for got in others}):     # each owner, apart
                    what = "a key of %s" % owner if not filled or direct and isinstance(target, ast.Subscript) else \
                        "%s.%s" % (owner, target.attr) if direct else "an attribute or a key of %s" % owner
                    patched.append((what, "%s:%d sets %s from another module, so what it reaches cannot be read; set it in "
                                          "its own module" % (mod.rel, target.lineno, what)))
    return list(dict.fromkeys(out)), list(dict.fromkeys(patched))


def _commands(mod: Module) -> list:
    """The lines of `mod` that hold gh or git as a command's name, its docstrings aside: run from Python, either may
    write to GitHub by no request of adapters/github.py's (issue 596)."""
    docs = {id(n.body[0].value) for n in mod.nodes
            if isinstance(n, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and n.body
            and isinstance(n.body[0], ast.Expr) and isinstance(n.body[0].value, ast.Constant)}
    return sorted({n.lineno for n in mod.nodes if isinstance(n, ast.Constant) and isinstance(n.value, (str, bytes))
                   and COMMANDS.search(n.value.decode("latin-1") if isinstance(n.value, bytes) else n.value)
                   and id(n) not in docs})


def _verbs(mod: Module) -> list:
    """The lines of `mod` that hold a write verb as a whole string, its docstrings aside."""
    docs = {id(n.body[0].value) for n in mod.nodes
            if isinstance(n, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and n.body
            and isinstance(n.body[0], ast.Expr) and isinstance(n.body[0].value, ast.Constant)}
    return sorted({n.lineno for n in mod.nodes if isinstance(n, ast.Constant) and n.value in VERBS and id(n) not in docs})


def reaching(graph: dict, writers: set) -> dict:
    """{unit: the writers it reaches, through any number of steps}, read back from each writer."""
    back = {}
    for here, theres in graph.items():
        for there in theres:
            back.setdefault(there, set()).add(here)
    out = {}
    for writer in writers:
        seen, todo = {writer}, [writer]
        while todo:
            here = todo.pop()
            out.setdefault(here, set()).add(writer)
            for caller in back.get(here, ()):
                if caller not in seen:
                    seen.add(caller)
                    todo.append(caller)
    return out


def _adapter(mod: Module) -> bool:
    return mod.name == "adapters" or mod.name.startswith("adapters.")


# Names and attributes a file of the mutants' data never reads: each reaches code by a name it is given, or a builtin
# that could, so a file that reads one is no data however it imports.
REACHERS = {"eval", "exec", "compile", "open", "getattr", "setattr", "delattr", "globals", "locals", "vars", "breakpoint",
            "input", "memoryview", "help"}
# The calls a file of the mutants' data may make, named: a text's replace and tuple; any other call is code.
DATA_CALLS = {"replace", "tuple"}


def _inert(mod, mods: dict, seen: frozenset = frozenset(), known: dict = None) -> bool:
    """Whether `mod` is under MUTANT_DATA, holds at its top level nothing but a docstring, imports and assignments, and
    anywhere in it no def or class; imports no module, and names from none but another file there that is inert
    as well, read through each in turn; and reads, imports or binds none of REACHERS and no name or attribute of two
    underscores; and calls nothing but DATA_CALLS, binds none of them to another value, and sets or deletes no
    attribute or item. It holds no lambda, which is code that a file it hands one to could call. It names from a file
    directly in MUTANT_DATA alone, whose package is the one above them all; a module it names from a package must be
    inert as well, and an import that comes back round is not. Each file is read once in a run
    (`known`)."""
    known = {} if known is None else known
    if mod.name in known:
        return known[mod.name]
    if not mod.rel.startswith(MUTANT_DATA) or mod.name in seen:
        return False
    inert = all(isinstance(node, (ast.ImportFrom, ast.Assign)) or (isinstance(node, ast.Expr) and isinstance(
        node.value, ast.Constant) and isinstance(node.value.value, str)) for node in mod.tree.body)
    for node in mod.nodes if inert else ():
        said = [node.id] if isinstance(node, ast.Name) else [node.attr] if isinstance(node, ast.Attribute) else \
            [n for alias in node.names for n in (alias.name, alias.asname) if n] if isinstance(node, ast.ImportFrom) else []
        bound = [node.id] if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store) else \
            [alias.asname or alias.name for alias in node.names] if isinstance(node, ast.ImportFrom) else []
        called = node.func if isinstance(node, ast.Call) else None
        if isinstance(node, ast.Lambda) or DATA_CALLS.intersection(bound):    # code another file calls; any call
            inert = False
        elif isinstance(node, (ast.Attribute, ast.Subscript)) and not isinstance(node.ctx, ast.Load):  # sets another's
            inert = False
        elif called is not None and getattr(called, "attr", getattr(called, "id", None)) not in DATA_CALLS:
            inert = False
        elif any(n in REACHERS or n.startswith("__") for n in said):     # a def, class or import: refused above
            inert = False
        elif isinstance(node, ast.ImportFrom):
            source = None if node.level or node.module.count(".") != MUTANT_DATA.count("/") else mods.get(node.module)
            inert = source is not None and _inert(source, mods, seen | {mod.name}, known) and all(
                _inert(mods[whole], mods, seen | {mod.name}, known) for whole in (
                    "%s.%s" % (node.module, alias.name) for alias in node.names) if whole in mods)
        if not inert:
            break
    known[mod.name] = inert
    return inert


def _mutant_data(mod, mods: dict, known: dict = None) -> set:
    """The lines of `mod` that are the mutants' data: each line of an assignment at its top level, none in a def or a
    class, where `mod` is inert; else none. So a command such a line names is text, and nothing the file can reach can
    run one."""
    if not _inert(mod, mods, known=known):
        return set()
    return {line for node in mod.tree.body if isinstance(node, ast.Assign)
            for line in range(node.lineno, node.end_lineno + 1)}


def _imported(mod, nodes=None) -> list:
    """(the line, each module an import there may load) for each import in `mod`, or in `nodes` of it: each package
    above the module it names, which Python runs first, and a name from a module, which may be one."""
    package = mod.name if mod.rel.rpartition("/")[2] == "__init__.py" else mod.name.rpartition(".")[0]
    out = []
    for node in mod.nodes if nodes is None else nodes:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            if isinstance(node, ast.Import):
                named = [alias.name for alias in node.names]
            else:
                base = package.split(".")[:len(package.split(".")) - node.level + 1] if node.level else []
                source = ".".join(base + ([node.module] if node.module else [])) if node.level else node.module
                named = [source] + ["%s.%s" % (source, alias.name) for alias in node.names]
            out.append((node.lineno, sorted({".".join(name.split(".")[:n]) for name in named
                                             for n in range(1, name.count(".") + 2)})))
    return out


def _run_on_import(tree) -> list:
    """The nodes of `tree` that run when it is imported: all but what a function or a lambda holds."""
    out, todo = [], [tree]
    while todo:
        node = todo.pop()
        out.append(node)
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            todo.extend(ast.iter_child_nodes(node))
    return out


def _loading(mods: dict) -> set:
    """The names of the modules that import tools/mutants.py: the loader, and each module that imports one of them
    when it is itself imported, which sets the loader on the package as an attribute and may hand it on, to a fixed
    point (issue 1176)."""
    found = {"tools.mutants"}
    while True:
        more = {mod.name for mod in mods.values() if mod.name not in found
                and any(n in found for _, names in _imported(mod, _run_on_import(mod.tree)) for n in names)}
        if not more:
            return found
        found |= more


def _texting(mods: dict, known: dict) -> set:
    """The names of the modules a file that runs code imports from only where RUNNERS names it: each file of the
    mutants' data that names a command as text by that rule, then each such file or runner that imports from one,
    which hands it on, to a fixed point."""
    found = {name for name, mod in mods.items()
             if mod.rel.startswith(MUTANT_DATA) and set(_commands(mod)) & _mutant_data(mod, mods, known)}
    carriers = [mod for mod in mods.values() if mod.rel in RUNNERS or _inert(mod, mods, known=known)]
    grown = True
    while grown:
        grown = False
        for mod in carriers:
            if mod.name not in found and any(n in found for _, names in _imported(mod) for n in names):
                found.add(mod.name)
                grown = True
    return found


def run(root: pathlib.Path = ROOT) -> list:
    _AT.clear()
    try:
        return _run(root)
    except RecursionError:      # class A1(A0), class A2(A1), ...: a chain of names longer than the stack (issue 1551)
        why = "a class's bases or what a name is bound to, runs deeper than this check can follow, so what %s cannot be told"
        if _AT:
            return ["%s cannot be read: a chain of names met in reading it, %s; shorten it" % (_AT[0], why % "it writes")]
        return ["a chain of names, %s; shorten it" % (why % "the repo writes")]


def _run(root: pathlib.Path) -> list:
    _READ.clear()
    problems, mods = [], {}
    sources = [p.relative_to(root).as_posix() for p in walk.files(root) if p.suffix == ".py"]
    sources = [rel for rel in sources if not rel.startswith("tests/")]
    known = {_name(rel) for rel in sources}
    for rel in sources:
        try:
            tree = walk.parse((root / rel).read_text(encoding="utf-8"), rel)
        except (SyntaxError, ValueError, UnicodeDecodeError) as err:
            problems.append("%s cannot be read as Python (%s), so what it writes cannot be told" % (rel, err))
            continue
        if _name(rel) in mods:      # harness/x.py and harness/x/__init__.py: which Python imports cannot be told
            problems.append("%s and %s are one module, %s, so what it reaches cannot be read; keep one"
                            % (mods[_name(rel)].rel, rel, _name(rel)))
            continue
        mods[_name(rel)] = Module(rel, tree, known)
    # harness/x.py beside a folder harness/x/ of modules: Python imports the file, whose own __getattr__ may give it a
    # path, so what the folder holds is read under a name that may load another file (issue 1323).
    problems += ["%s and the folder %s/ are one name, %s, which Python imports as the file, so what the folder holds "
                 "cannot be read; keep one" % (mod.rel, mod.rel[:-len(".py")], name) for name, mod in sorted(mods.items())
                 if mod.rel.rpartition("/")[2] != "__init__.py" and any(other.startswith(name + ".") for other in mods)]
    reading = Reading(mods)
    problems += reading.problems
    inert = {}      # each file of the mutants read once in a run, whichever file names from it
    texting = _texting(mods, inert)
    loaders = _loading(mods)
    writers, commanding, loading, patching = set(), set(), set(), set()
    for mod in mods.values():
        _AT[:] = [mod.rel]
        if mod.name != GITHUB:
            problems += _by_hand(mod) + _edited(mod)
        if _adapter(mod):
            problems += _registry(mod)
        if mod.rel not in TEST_IMPORTERS:
            problems += _tests(mod)
        problems += _sibling(mod, set(sources))
        if mod.rel not in NAME_LOADERS:
            problems += ["%s:%d loads a module by its name, or may, so what it reaches cannot be read; import it" % (mod.rel, line)
                         for line in _loaded(mods, mod)]
        problems += ["%s:%d runs code from text, so what it reaches cannot be read" % (mod.rel, line) for line in _runs_text(mod)]
        problems += ["%s:%d imports a module that no file of the repo is, below a package of the repo's, so what it reaches "
                     "cannot be read; import a module the repo holds" % (mod.rel, line) for line in _unheld(mods, mod)]
        problems += ["%s:%d names where a package finds its modules, so what it imports may be a file of another folder "
                     "under its name and what it reaches cannot be read; import the module by its own name"
                     % (mod.rel, line) for line in _paths(mod)]
        sets, patched = _class_set(mods, mod)
        problems += sets + [problem for what, problem in patched if what not in PATCHERS.get(mod.rel, ())]
        patching |= {(mod.rel, what) for what, _ in patched}
        if _commands(mod):
            commanding.add(mod.rel)
        if mod.rel not in RUNNERS and not _inert(mod, mods, known=inert):
            problems += ["%s:%d imports from a file of the mutants' data that names a command as text, which only "
                         "another such file, or one tools/check_writes.py's RUNNERS names, may do" % (mod.rel, line)
                         for line, names in _imported(mod) if texting.intersection(names)]
        importing = [line for line, names in _imported(mod) if loaders.intersection(names)]
        loading |= {mod.rel} if importing else set()
        if mod.rel not in RUNNERS:
            problems += ["%s:%d imports tools/mutants.py, or a module that imports it when imported, which hands on the "
                         "text of every file of the mutants' data; only a file tools/check_writes.py's RUNNERS names may"
                         % (mod.rel, line) for line in importing]
        if mod.rel not in RUNNERS:
            data = _mutant_data(mod, mods, inert)
            problems += ["%s:%d names gh or git as a command, which may write to GitHub past adapters/; a write is an "
                         "adapter's, and Python that runs either to read is named in tools/check_writes.py's RUNNERS"
                         % (mod.rel, line) for line in _commands(mod) if line not in data]
        read = {}       # a group of aliases shares one list of nodes: what it sends is read once, not once a name (issue 1551)
        for qual, nodes in mod.units.items():
            if id(nodes) not in read:
                read[id(nodes)] = [(call, which, None if which is None else _kind(mods, mod, call, which, nodes),
                                    [] if which is None or mod.name == GITHUB else _changed(mod, nodes, call))
                                   for call, which in reading.sends(mod, nodes)]
            for call, which, kind, changed in ([] if (mod.name, qual) in TRANSPORT else read[id(nodes)]):
                if which is None:
                    if mod.name != GITHUB:
                        problems.append("%s:%d names adapters/github.py's request without calling it, so what it "
                                        "sends cannot be read" % (mod.rel, call.lineno))
                    continue
                problems += changed
                if kind == "write" and _adapter(mod):
                    writers.add((mod.name, qual))
                elif kind == "write" or (kind not in ("read", "credential") and not _adapter(mod)):
                    problems.append("%s:%d sends a request that is not a read outside adapters/; a write to GitHub is an "
                                    "adapter's, which a caller in tools/check_writes.py's CALLERS reaches" % (mod.rel, call.lineno))
                elif kind not in ("read", "credential"):
                    problems.append("%s:%d sends a request whose kind cannot be read: %s; write it as a literal" %
                                    (mod.rel, call.lineno, kind))
        if not _adapter(mod) and mod.rel not in VERB_HOLDERS and mod.rel != "tools/check_writes.py":
            problems += ["%s:%d holds a write verb; a write to GitHub is an adapter's, and Python that only reads "
                         "a command's verb is named in tools/check_writes.py's VERB_HOLDERS" % (mod.rel, line)
                         for line in _verbs(mod)]
    _AT.clear()
    reach = reaching(reading.graph, writers)
    writing = {name for (name, _), found in reach.items() if found}
    for mod, line, module in reading.handed:
        if mod.name != GITHUB and (module in writing or module == "adapters" or module.startswith("adapters.")):
            problems.append("%s:%d uses the module %s as a value, so what it reaches cannot be read; name what it calls"
                            % (mod.rel, line, module))
    for node_mod in sorted(mods.values(), key=lambda m: m.rel):
        if _adapter(node_mod):
            continue
        found = {"%s:%s" % w for qual in node_mod.units for w in reach.get((node_mod.name, qual), ())}
        listed = CALLERS.get(node_mod.rel)
        if found and listed is None:
            problems.append("%s reaches a GitHub write, %s, and is not in tools/check_writes.py's CALLERS; a new writer "
                            "is the Maintainer's to allow, in the change that adds it" % (node_mod.rel, ", ".join(sorted(found))))
        elif listed is not None and found != listed:
            problems.append("%s reaches %s, and CALLERS lists %s; name what it reaches, in the change that changes it" %
                            (node_mod.rel, ", ".join(sorted(found)) or "no write", ", ".join(sorted(listed))))
    problems += ["CALLERS names %s, which is not here; take it off" % rel for rel in sorted(CALLERS) if _name(rel) not in mods]
    problems += ["RUNNERS names %s, which holds no command and imports neither tools/mutants.py nor a "
                 "module that imports it when imported; take it off" % rel
                 for rel in RUNNERS if rel not in commanding | loading]
    problems += ["PATCHERS names %s for %s, which it does not set; take it off" % (rel, what) for rel, names in
                 sorted(PATCHERS.items()) for what in sorted(names) if (rel, what) not in patching]
    return problems
