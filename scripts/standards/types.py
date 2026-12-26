"""Recognize explicit type declarations and type expressions used as annotations."""

import ast

from .database import keyword
from .naming import SNAKE, check_type_name, word_issues

FACTORIES = {
    "NewType": "alias",
    "TypeAliasType": "alias",
    "TypeVar": "generic",
    "TypeVarTuple": "generic",
    "ParamSpec": "generic",
    "NamedTuple": "record",
    "TypedDict": "record",
    "make_dataclass": "class",
}
TYPE_EXPRESSIONS = {
    "Annotated",
    "Literal",
    "Callable",
    "Union",
    "Optional",
    "Mapping",
    "Sequence",
    "list",
    "tuple",
    "dict",
    "set",
    "frozenset",
    "type",
}


def annotation_bindings(tree):
    references = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.arg, ast.AnnAssign)):
            annotation = node.annotation
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            annotation = node.returns
        else:
            continue
        if annotation:
            references.update(part.id for part in ast.walk(annotation) if isinstance(part, ast.Name))
            if isinstance(annotation, ast.Constant) and isinstance(annotation.value, str):
                references.add(annotation.value)
    return references


def type_name(node, facts):
    qualified = facts.qualified(node)
    module, _, name = qualified.rpartition(".")
    if module in {"", "typing", "typing_extensions", "dataclasses", "collections.abc"}:
        return name
    return ""


def check_type_binding(node, name, annotation, value, facts, references, report):
    """Use annotation consumers to distinguish implicit aliases from runtime constants."""
    factory = type_name(value.func, facts) if isinstance(value, ast.Call) else ""
    if factory in FACTORIES:
        kind = FACTORIES[factory]
        declared = value.args[0] if value.args else keyword(value, "name") or keyword(value, "typename") or keyword(value, "cls_name")
        label = facts.string(declared)
        if label is not None and label != name:
            report(node, name, ("TYP001", f"{factory} declared {label!r} instead of its binding"))
        if factory in {"NamedTuple", "TypedDict", "make_dataclass"}:
            members = value.args[1] if len(value.args) > 1 else keyword(value, "fields")
            if isinstance(members, ast.Dict):
                keys = members.keys
            elif isinstance(members, (ast.List, ast.Tuple)):
                keys = [item.elts[0] if isinstance(item, (ast.List, ast.Tuple)) and item.elts else item for item in members.elts]
            else:
                keys = []
            for key in keys:
                field = facts.string(key)
                if field is not None and not SNAKE.fullmatch(field):
                    report(key, field, ("TYP003", "Use snake_case for project-defined record fields"))
    elif type_name(annotation, facts) == "TypeAlias":
        kind = "alias"
    elif name in references and (
        isinstance(value, ast.Subscript)
        and type_name(value.value, facts) in TYPE_EXPRESSIONS
        or isinstance(value, ast.BinOp)
        and isinstance(value.op, ast.BitOr)
    ):
        if problem := check_type_name(name, "alias"):
            report(node, name, ("TYP002", "Implicit type alias: " + problem[1], "E1"))
        kind = None
    else:
        return False
    if kind:
        report(node, name, check_type_name(name, kind))
    if kind != "generic":
        for issue in word_issues(name):
            report(node, name, issue)
    return True


def direct_result(node, facts):
    """Infer homogeneous returns outside nested scopes and mutation paths."""
    body = list(node.body)
    results = set()
    while body:
        part = body.pop()
        if isinstance(part, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            continue
        if isinstance(part, (ast.Assign, ast.AnnAssign, ast.AugAssign, ast.Delete, ast.Yield, ast.YieldFrom, ast.Await)):
            return ""
        if isinstance(part, ast.Call) and not (
            isinstance(part.func, ast.Name) and part.func.id in {"isinstance", "issubclass", "bool", "all", "any"}
        ):
            return ""
        if isinstance(part, ast.Return):
            value = part.value
            if isinstance(value, ast.Constant):
                results.add(type(value.value).__name__)
            elif isinstance(value, ast.Compare):
                args = node.args
                parameters = [*args.posonlyargs, *args.args, *args.kwonlyargs, args.vararg, args.kwarg]
                facts.scopes.append({arg.arg: facts.annotation(arg.annotation) for arg in parameters if arg})
                try:
                    results.add(facts.infer(value).role or "bool")
                finally:
                    facts.scopes.pop()
            elif (isinstance(value, ast.UnaryOp) and isinstance(value.op, ast.Not)) or isinstance(value, ast.Call):
                results.add("bool")
            else:
                return ""
        body.extend(ast.iter_child_nodes(part))
    return results.pop() if len(results) == 1 else ""
