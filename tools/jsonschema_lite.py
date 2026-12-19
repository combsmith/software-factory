"""A small JSON Schema validator: the subset the Factory's schemas use.

It fails closed. A schema that uses a keyword this file does not implement is
rejected, so a schema can never silently promise more than is checked.
"""
from __future__ import annotations

import json
import re

ANNOTATIONS = {"$schema", "$id", "title", "description", "$defs", "$comment"}
KEYWORDS = {
    "type", "properties", "required", "additionalProperties", "items", "enum", "const",
    "minimum", "maximum", "minLength", "maxLength", "minItems", "maxItems", "uniqueItems", "pattern", "$ref",
    "if", "then", "allOf",
}
TYPES = {
    "object": dict, "array": list, "string": str, "boolean": bool,
    "null": type(None), "integer": int, "number": (int, float),
}


class SchemaError(Exception):
    """The schema itself is not one this validator can enforce."""


def _is(value, name: str) -> bool:
    if name not in TYPES:
        raise SchemaError("unknown type: %s" % name)
    if name in ("integer", "number") and isinstance(value, bool):
        return False
    return isinstance(value, TYPES[name])


FILE = re.compile(r"^([a-z][a-z0-9-]*)\.schema\.json(#.*)?$")


def _resolve(ref: str, root: dict, schemas: dict = None) -> tuple:
    """(the schema `ref` names, the root its own references are read against).

    `#/$defs/<name>` is read in `root`. `<kind>.schema.json`, with `#/$defs/<name>` or nothing after it, is read in
    `schemas`, the mapping of kind to schema the caller passed, and that schema is the root of what it references.
    A reference with no mapping, or to a kind the mapping lacks, is a SchemaError: nothing is read from a file.
    """
    named = FILE.match(ref)
    if named:
        kind, fragment = named.group(1), named.group(2) or "#"
        if schemas is None or kind not in schemas:
            raise SchemaError("%s refers to a schema that was not given" % ref)
        root = schemas[kind]        # its own references are read in it, not in the referrer
        if fragment == "#":
            return root, root
        ref = fragment
    if not ref.startswith("#/$defs/"):
        raise SchemaError("only $defs references, local or by file, are supported: %s" % ref)
    name = ref[len("#/$defs/"):]
    try:
        return root["$defs"][name], root
    except (KeyError, TypeError):
        raise SchemaError("unresolved reference: %s" % ref)


LOWEST, HIGHEST = float("-inf"), float("inf")


def _infinite(value) -> bool:
    """Whether `value` is a float that is NaN or an infinity: no number, though json.loads reads both (issue 922). A
    finite float lies strictly between the two infinities; NaN, below and above nothing, does not."""
    return isinstance(value, float) and not LOWEST < value < HIGHEST


def _not_finite(value, path: str) -> list:
    """Each path under `value` that holds a float that is NaN or an infinity, where no schema describes it, in order;
    read with a list of what is left, not by recursion, so that no depth of nesting stops it."""
    found, left = [], [(value, path)]
    while left:
        value, path = left.pop()
        if _infinite(value):
            found.append(path)
        elif isinstance(value, list):
            left += [(item, "%s[%d]" % (path, i)) for i, item in reversed(list(enumerate(value)))]
        elif isinstance(value, dict):
            left += [(item, "%s.%s" % (path, name)) for name, item in reversed(list(value.items()))]
    return found


# What may stand beside an allOf's if and then: notes alone, never a $defs or an $id that no reference reaches.
NOTES = {"$comment", "title", "description"}


def _pair(member) -> bool:
    """Whether `member` of an allOf is an if and its then, with nothing beside them but notes."""
    return isinstance(member, dict) and set(member) - NOTES == {"if", "then"}


def validate(value, schema: dict, root: dict = None, path: str = "$", schemas: dict = None, chain: tuple = ()) -> list:
    """Return a list of error strings; empty means valid. `schemas` maps a kind to the schema a `$ref` by file names.
    `chain` is the references followed so far at this value, so that a reference that comes round to itself is refused."""
    root = schema if root is None else root
    unknown = set(schema) - KEYWORDS - ANNOTATIONS
    if unknown:
        raise SchemaError("unsupported keyword(s) at %s: %s" % (path, sorted(unknown)))
    if "$ref" in schema:
        beside = set(schema) - ANNOTATIONS - {"$ref"}
        if beside:
            raise SchemaError("a $ref stands alone, and at %s it has %s beside it" % (path, sorted(beside)))
        target, root = _resolve(schema["$ref"], root, schemas)
        if id(target) in chain:
            raise SchemaError("%s comes round to itself at %s" % (schema["$ref"], path))
        return validate(value, target, root, path, schemas, chain + (id(target),))

    errors = []
    if "if" in schema or "then" in schema:
        if not (isinstance(schema.get("if"), dict) and isinstance(schema.get("then"), dict)):
            raise SchemaError("an if and its then stand together, each a schema, and at %s they do not" % path)
        # Both are read whatever the value, so a keyword this file does not implement is refused in either (L-29). The
        # if's own errors say only whether its then applies; they are never reported (issue 2168).
        said = validate(value, schema["if"], root, path, schemas, chain)
        then = validate(value, schema["then"], root, path, schemas, chain)
        errors += then if not said else []
    if "allOf" in schema:
        # A list of if and then pairs alone, each read whatever the value, and every pair's errors reported (issue 2192).
        members = schema["allOf"]
        if not (isinstance(members, list) and members and all(_pair(m) for m in members)):
            raise SchemaError("an allOf is a list of if and then pairs alone, and at %s it is not" % path)
        for member in members:
            errors += validate(value, member, root, path, schemas, chain)
    if "type" in schema:
        names = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
        if not any(_is(value, n) for n in names):
            return ["%s: expected %s" % (path, " or ".join(names))]
    if "const" in schema and value != schema["const"]:
        errors.append("%s: must be %r" % (path, schema["const"]))
    if "enum" in schema and value not in schema["enum"]:
        errors.append("%s: %r is not one of %s" % (path, value, schema["enum"]))
    if isinstance(value, str):
        if len(value) < schema.get("minLength", 0):
            errors.append("%s: shorter than %d" % (path, schema["minLength"]))
        if "maxLength" in schema and len(value) > schema["maxLength"]:
            errors.append("%s: longer than %d" % (path, schema["maxLength"]))
        # A pattern is the schema's own, never the value's: the Release's where a Run acts, and a pull request's only in
        # the checks that already run its code with no secret. So S2631, which reads a file as outside data, crosses no
        # boundary. tests/test_tools.py::test_no_schema_pattern_backtracks_on_a_long_value holds the patterns themselves.
        if "pattern" in schema and (re.search(schema["pattern"], value) is None or value.endswith("\n")):  # NOSONAR
            errors.append("%s: does not match %s" % (path, schema["pattern"]))
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        # NaN is below no minimum and above no maximum, and an infinity passes where no bound stands; json.loads reads
        # both from a file, which no other JSON reader would. So a number here is finite, whatever the schema says
        # (issue 922). An int is always finite.
        if _infinite(value):
            errors.append("%s: %r is no finite number" % (path, value))
        if "minimum" in schema and value < schema["minimum"]:
            errors.append("%s: below %s" % (path, schema["minimum"]))
        if "maximum" in schema and value > schema["maximum"]:
            errors.append("%s: above %s" % (path, schema["maximum"]))
    if isinstance(value, list):
        if len(value) < schema.get("minItems", 0):
            errors.append("%s: fewer than %d items" % (path, schema["minItems"]))
        if "maxItems" in schema and len(value) > schema["maxItems"]:
            errors.append("%s: more than %d items" % (path, schema["maxItems"]))
        if schema.get("uniqueItems") is True and len({json.dumps(item, sort_keys=True) for item in value}) < len(value):
            errors.append("%s: an item is given twice" % path)
        if "items" in schema:
            for i, item in enumerate(value):
                errors += validate(item, schema["items"], root, "%s[%d]" % (path, i), schemas)
        else:       # items no schema describes hold no number that is not finite either
            errors += ["%s: no finite number" % where for where in _not_finite(value, path)]
    if isinstance(value, dict):
        props = schema.get("properties", {})
        for name in schema.get("required", []):
            if name not in value:
                errors.append("%s: missing %s" % (path, name))
        extra = schema.get("additionalProperties", True)
        for name, item in value.items():
            if name in props:
                errors += validate(item, props[name], root, "%s.%s" % (path, name), schemas)
            elif extra is False:
                errors.append("%s: unexpected %s" % (path, name))
            elif isinstance(extra, dict):
                errors += validate(item, extra, root, "%s.%s" % (path, name), schemas)
            else:
                errors += ["%s: no finite number" % where for where in _not_finite(item, "%s.%s" % (path, name))]
    return errors
