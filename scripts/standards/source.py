"""Classify lexical bindings by scope, type, owner and API contract."""

import ast
import re
from pathlib import PurePosixPath

from .diagnostics import Diagnostic
from .naming import POLICY, SNAKE, check_binding_name, check_callable_name, check_type_name, split_identifier_words

CLASS_PROTOCOLS = POLICY["interfaces"]
FILENAME_PLACEHOLDERS = {"misc", "utils", "common", "stuff", "helpers", "general"}
RESOURCE_ENDINGS = {
    "Lock": "lock",
    "RLock": "lock",
    "Event": "event",
    "Queue": "queue",
    "Session": "session",
    "ThreadPoolExecutor": "executor",
    "Popen": "process",
}
IGNORED_BUILTINS = {"__all__", "__version__", "__slots__", "__tablename__", "__table_args__", "__mapper_args__"}


def expression_name(node):
    """Return an uncalled base name without evaluating the program."""
    if isinstance(node, ast.Call):
        return expression_name(node.func)
    if isinstance(node, ast.Subscript):
        return expression_name(node.value)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
        return expression_name(node.left)
    if isinstance(node, ast.Attribute):
        return expression_name(node.value) + "." + node.attr
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Constant):
        return type(node.value).__name__
    return ""


def leaf(node):
    """Resolve the visible final component of a type or factory."""
    return expression_name(node).rsplit(".", 1)[-1]


def binding_hint(annotation, value):
    """Distinguish file paths, actual predicates and collection roles."""
    if isinstance(annotation, ast.Constant) and isinstance(annotation.value, str):
        return annotation.value.split(".")[-1]
    hint = leaf(annotation)
    if hint in {"Final", "ClassVar", "Mapped", "Optional"} and isinstance(annotation, ast.Subscript):
        hint = leaf(annotation.slice)
    if hint:
        return hint
    if isinstance(value, (ast.Compare, ast.UnaryOp)):
        return "bool" if isinstance(value, ast.Compare) or isinstance(value.op, ast.Not) else ""
    if isinstance(value, (ast.List, ast.ListComp, ast.Set, ast.SetComp)):
        return "list"
    if isinstance(value, ast.DictComp):
        return "keyed"
    if isinstance(value, ast.Call) and leaf(value) in {"isinstance", "hasattr", "issubclass", "any", "all", "exists", "is_file", "is_dir"}:
        return "bool"
    if (
        isinstance(value, ast.Call)
        and isinstance(value.func, ast.Attribute)
        and leaf(value) in {"set", "list", "dict", "float", "int", "str"}
    ):
        return ""
    return leaf(value) if isinstance(value, (ast.Constant, ast.Call)) else ""


def check_source_path(path):
    """Require a stable capability path and a responsibility-bearing module."""
    source_path = PurePosixPath(path)
    for index, part in enumerate(source_path.parts[:-1]):
        if index == 0 or part in {"__pycache__", ".."}:
            continue
        if not SNAKE.fullmatch(part) or part in FILENAME_PLACEHOLDERS:
            yield Diagnostic(path, 1, "NAM016" if index == 1 else "NAM017", part, "Expected a named capability in snake_case")
    stem = source_path.stem
    if stem in {"__init__", "__main__", "conftest"}:
        return
    if not SNAKE.fullmatch(stem) or stem in FILENAME_PLACEHOLDERS or len(source_path.parts) < 3 and len(split_identifier_words(stem)) < 2:
        yield Diagnostic(path, 1, "NAM015", stem, "Name the module by its owning capability and responsibility")


class SourceInspector(ast.NodeVisitor):
    """Preserve lexical owners to match protocol exceptions and precise legacy signatures."""

    def __init__(self, path, tree):
        self.path = path
        self.stack = []
        self.diagnostics = list(check_source_path(path))
        self.testing = "tests" in PurePosixPath(path).parts
        self.node_entries = set()
        self.parents = {child: parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}
        self.known_fields = POLICY.get("contracts", {}).get(path, {})
        self.imported_types = {
            alias.asname or alias.name: f"{statement.module}.{alias.name}"
            for statement in tree.body
            if isinstance(statement, ast.ImportFrom) and statement.module and not statement.level
            for alias in statement.names
        }
        for statement in tree.body:
            if not isinstance(statement, (ast.Assign, ast.AnnAssign)):
                continue
            call = statement.value
            if isinstance(call, ast.Call) and leaf(call) == "NodeDefinition":
                for keyword in call.keywords:
                    if keyword.arg in {"backend", "image_backend"} and isinstance(keyword.value, ast.Name):
                        self.node_entries.add(keyword.value.id)

    def report(self, node, name, issue):
        if issue:
            code, message = issue
            symbol = ".".join([owner.name for owner in self.stack] + [name])
            self.diagnostics.append(Diagnostic(self.path, node.lineno, code, symbol, message))

    def check_type_parameters(self, node):
        for param in node.type_params:
            self.report(param, param.name, check_type_name(param.name, "generic"))

    def visit_alias(self, node):
        """Check local import names while leaving upstream public spellings intact."""
        local = node.asname
        if not local or local == node.name or POLICY.get("imports", {}).get(node.name) == local:
            return
        if local.lstrip("_").istitle() or local.lstrip("_")[:1].isupper() and not local.isupper():
            problem = check_type_name(local, "class")
        else:
            problem = check_binding_name(local, "constant" if local.isupper() else "variable")
        if problem:
            self.report(node, local, ("NAM007", "Give the imported binding an explicit local role"))

    def visit_ClassDef(self, node):
        bases = [leaf(base) for base in node.bases]
        kind = "class"
        if any(b.endswith(("Error", "Exception")) or b == "BaseException" for b in bases):
            kind = "exception"
        elif set(bases) & {"Enum", "IntEnum", "StrEnum", "Flag", "IntFlag"}:
            kind = "enum"
        elif "TypedDict" in bases:
            kind = "record"
        elif "Protocol" in bases:
            kind = "interface"
        elif any(isinstance(child, ast.Assign) and any(leaf(t) == "__tablename__" for t in child.targets) for child in node.body):
            kind = "entity"
        self.report(node, node.name, check_type_name(node.name, kind))
        self.stack.append(node)
        self.check_type_parameters(node)
        self.generic_visit(node)
        self.stack.pop()

    def visit_TypeAlias(self, node):
        self.report(node, leaf(node.name), check_type_name(leaf(node.name), "alias"))
        self.check_type_parameters(node)
        self.generic_visit(node)

    def visit_FunctionDef(self, node):
        name = node.name
        parent = self.stack[-1] if self.stack else None
        method = isinstance(parent, ast.ClassDef)
        bases = {expression_name(base) for base in parent.bases} if method else set()
        decorations = {leaf(decorator) for decorator in node.decorator_list}
        fixture = self.testing and "fixture" in decorations
        test = self.testing and name.startswith("test_") and not fixture
        host = (
            method
            and name in {"INPUT_TYPES", "IS_CHANGED", "VALIDATE_INPUTS", "VALIDATE_CLASS", "RETURN_TYPES"}
            and ("host/" in self.path or "astrophoto_software/" in self.path)
            and (
                any(base.split(".")[-1] in {"ComfyNode", "ComfyExtension"} for base in bases)
                or any(isinstance(item, ast.Assign) and any(leaf(target) == "FUNCTION" for target in item.targets) for item in parent.body)
            )
        )
        override = method and any(
            name in CLASS_PROTOCOLS.get(base, ()) or name in CLASS_PROTOCOLS.get(self.imported_types.get(base), ()) for base in bases
        )
        reserved = (
            method
            and (
                name in dir(object)
                or name
                in {
                    "__enter__",
                    "__exit__",
                    "__iter__",
                    "__next__",
                    "__len__",
                    "__getitem__",
                    "__aenter__",
                    "__aexit__",
                    "__call__",
                    "__bool__",
                    "__setitem__",
                    "__contains__",
                    "__getattr__",
                    "__class_getitem__",
                    "__await__",
                }
            )
        ) or (not method and name in {"__getattr__", "__dir__"})
        entry = not self.stack and name in self.node_entries and name == "execute" and "astrophoto_software/" in self.path
        hook = self.testing and name.startswith("pytest_") and self.path.endswith("conftest.py")
        if self.path == "__init__.py" and not self.stack and name == "comfy_entrypoint":
            entry = True
        if fixture:
            self.report(node, name, check_binding_name(name, "fixture"))
        elif method and {"property", "setter", "cached_property", "deleter"} & decorations:
            self.check_binding(node, name, "member", node.returns, None)
        elif not (entry or override or reserved or host or hook):
            self.report(node, name, check_callable_name(name, method=method, test=test, returns=binding_hint(node.returns, None)))
        self.stack.append(node)
        self.check_type_parameters(node)
        args = node.args
        arguments = [*args.posonlyargs, *args.args, *args.kwonlyargs, args.vararg, args.kwarg]
        defaults = dict(zip([*args.posonlyargs, *args.args][::-1], args.defaults[::-1], strict=False))
        defaults.update(zip(args.kwonlyargs, args.kw_defaults, strict=True))
        for index, arg in enumerate(arguments):
            if not arg or (method and not index and arg.arg in {"self", "cls"}) or override or hook or host:
                continue
            if (
                self.testing
                and (test or fixture)
                and arg.arg
                in {"tmp_path", "monkeypatch", "capsys", "caplog", "capfd", "request", "pytestconfig", "tmp_path_factory", "recwarn"}
            ):
                continue
            self.check_binding(arg, arg.arg, "parameter", arg.annotation, defaults.get(arg))
        self.generic_visit(node)
        self.stack.pop()

    visit_AsyncFunctionDef = visit_FunctionDef

    def check_binding(self, node, name, kind, annotation, value):
        if self.path == "__init__.py" and not self.stack and name == "WEB_DIRECTORY":
            return
        if name == "_" or name in IGNORED_BUILTINS or (self.testing and not self.stack and name == "pytestmark"):
            return
        qualified = ".".join([obj.name for obj in self.stack] + [name])
        if kind in {"member", "parameter"} and qualified in self.known_fields.get("fields", ()):
            return
        hint = binding_hint(annotation, value)
        if isinstance(value, ast.Lambda):
            hint = "Callable"
        if hint == "TypeAlias":
            self.report(node, name, check_type_name(name, "alias"))
            return
        if hint in {"TypeVar", "ParamSpec", "TypeVarTuple"}:
            self.report(node, name, check_type_name(name, "generic"))
            return
        if kind == "enum_member":
            self.report(node, name, check_binding_name(name, kind))
            return
        if isinstance(value, ast.Call):
            target = expression_name(value)
            if target.split(".")[0] in {"Parameter", "Input", "Output"} or hint == "NodeDefinition":
                if not name.isupper():
                    self.report(node, name, ("NAM005", "Node declarations are constants"))
                kind = "node"
        if kind == "constant":
            issue = check_binding_name(name, "constant", hint)
            if issue:
                self.report(node, name, issue)
                return
        if hint in {"Callable", "function"}:
            kind = "callback"
        elif hint in {"list", "set", "Sequence", "Iterable", "frozenset"}:
            kind = "collection"
        elif hint == "keyed" or (
            hint in {"dict", "Mapping"}
            and isinstance(annotation, ast.Subscript)
            and isinstance(annotation.slice, ast.Tuple)
            and leaf(annotation.slice.elts[-1]) not in {"object", "Any", "str", "int", "float", "bool"}
        ):
            kind = "mapping"
        elif hint == "Event":
            kind = "event"
        if kind == "node" or name.isupper() and kind in {"collection", "mapping", "callback", "event"}:
            if kind == "node" and name in self.known_fields.get("ports", ()):
                return
            name_to_check = name.lower()
        else:
            name_to_check = name
        issue = check_binding_name(name_to_check, kind, hint)
        if not issue and hint in RESOURCE_ENDINGS and not name.lower().endswith("_" + RESOURCE_ENDINGS[hint]):
            issue = ("NAM042", "Expected resource role " + RESOURCE_ENDINGS[hint])
        self.report(node, name, issue)

    def check_environment(self, node, key):
        if (
            isinstance(key, ast.Constant)
            and isinstance(key.value, str)
            and not re.fullmatch("ASTROPHOTO_[A-Z][A-Z0-9_]*", key.value)
            and key.value not in POLICY.get("environment", {}).get("external", ())
        ):
            self.report(node, key.value, ("NAM020", "Use ASTROPHOTO_ for extension environment variables"))

    def visit_Call(self, node):
        target = expression_name(node)
        if node.args:
            label = node.args[0]
            if target in {"os.getenv", "os.environ.get", "os.environ.setdefault", "getenv"}:
                self.check_environment(node, label)
            if (
                target in {"logging.getLogger", "get_module_logger"}
                and isinstance(label, ast.Constant)
                and isinstance(label.value, str)
                and not self.testing
            ):
                if not re.fullmatch(r"astrophoto(?:\.[a-z][a-z0-9_]*)+", label.value):
                    self.report(node, label.value, ("NAM019", "Use __name__ or an application logging domain"))
        self.generic_visit(node)

    def visit_Lambda(self, node):
        for arg in (*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs, node.args.vararg, node.args.kwarg):
            if arg:
                self.check_binding(arg, arg.arg, "parameter", arg.annotation, None)
        self.generic_visit(node)

    def visit_MatchAs(self, node):
        if node.name:
            self.check_binding(node, node.name, "variable", None, None)
        self.generic_visit(node)

    visit_MatchStar = visit_MatchAs

    def visit_AugAssign(self, node):
        self.visit_target(node.target)
        self.generic_visit(node)

    def visit_Subscript(self, node):
        if expression_name(node.value) == "os.environ":
            self.check_environment(node, node.slice)
        self.generic_visit(node)

    def visit_target(self, target, annotation=None, value=None):
        if isinstance(target, (ast.Tuple, ast.List)):
            for part in target.elts:
                self.visit_target(part)
            return
        if isinstance(target, ast.Starred):
            self.visit_target(target.value)
            return
        if isinstance(target, ast.Attribute):
            if expression_name(target.value) not in {"self", "cls"}:
                return
            kind = "member"
        elif isinstance(target, ast.Name):
            owner = self.stack[-1] if self.stack else None
            kind = "variable"
            if isinstance(owner, ast.ClassDef):
                kind = "member"
                if value and any(leaf(b) in {"Enum", "StrEnum", "IntEnum", "Flag", "IntFlag"} for b in owner.bases):
                    kind = "enum_member"
            if not owner or kind == "member":
                if kind != "enum_member" and (
                    target.id.isupper() or leaf(annotation) == "Final" or (not owner and isinstance(value, (ast.Constant, ast.Tuple)))
                ):
                    kind = "constant"
        else:
            return
        self.check_binding(target, leaf(target), kind, annotation, value)

    def visit_Assign(self, node):
        for target in node.targets:
            self.visit_target(target, value=node.value)
        self.generic_visit(node)

    def visit_AnnAssign(self, node):
        self.visit_target(node.target, node.annotation, node.value)
        self.generic_visit(node)

    def visit_Name(self, node):
        if isinstance(node.ctx, ast.Store) and isinstance(
            self.parents.get(node),
            (ast.NamedExpr, ast.For, ast.AsyncFor, ast.withitem, ast.comprehension, ast.Tuple, ast.List, ast.Starred),
        ):
            parent = self.parents[node]
            while isinstance(parent, (ast.Tuple, ast.List, ast.Starred)):
                parent = self.parents.get(parent)
            if not isinstance(parent, (ast.Assign, ast.AnnAssign)):
                if len(node.id) == 1 and node.id in {"i", "j", "k", "x", "y", "z"} and isinstance(parent, (ast.For, ast.comprehension)):
                    return
                self.visit_target(node)

    def visit_MatchMapping(self, node):
        if node.rest:
            self.check_binding(node, node.rest, "variable", None, None)
        self.generic_visit(node)

    def visit_ExceptHandler(self, node):
        if node.name:
            self.check_binding(node, node.name, "variable", None, None)
        self.generic_visit(node)


def inspect_python_source(path: str, tree: ast.Module) -> list[Diagnostic]:
    """Apply the repository naming contract to a parsed source file."""
    visitor = SourceInspector(path, tree)
    visitor.visit(tree)
    return visitor.diagnostics
