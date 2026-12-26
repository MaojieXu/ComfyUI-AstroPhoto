"""Classify lexical bindings by scope, type, owner and API contract."""

import ast
import re
from pathlib import PurePosixPath

from .contracts import ENVIRONMENT_KEY, SYSTEM_KEYS, check_dynamic_names, check_model_fields, check_protocol_call, module_exports, port_name
from .database import check_database_class, class_fields
from .diagnostics import Diagnostic
from .inference import UNKNOWN, Fact, ScopeFacts
from .naming import (
    PATH_HINTS,
    SNAKE,
    STREAM_HINTS,
    UPPER,
    binding_issues,
    check_binding_name,
    check_callable_name,
    check_type_name,
    split_identifier_words,
    word_issues,
)
from .types import annotation_bindings, check_type_binding, direct_result

# Only imported external owners qualify. Values are externally named keyword parameters.
EXTERNAL_METHODS = {
    "logging.Handler": {"emit": ("record",), "close": ()},
    "io.BufferedWriter": {"write": (), "seek": ()},
    "io.BytesIO": {"read": ()},
    "threading.Event": {"set": ()},
    "concurrent.futures.ThreadPoolExecutor": {"submit": ()},
    "http.server.BaseHTTPRequestHandler": {"do_POST": (), "log_message": ("format",)},
    "comfy_api.latest.ComfyExtension": {"on_load": (), "get_node_list": ()},
    "comfy_api.latest.io.ComfyNode": {"define_schema": (), "validate_inputs": (), "fingerprint_inputs": (), "execute": ()},
    "fastmcp.server.middleware.Middleware": {"on_call_tool": ("context", "call_next")},
    "fastmcp.tools.Tool": {"run": ("arguments",)},
    "uvicorn.Config": {"configure_logging": ()},
    "uvicorn.Server": {"startup": ("sockets",), "serve": ("sockets",), "capture_signals": ()},
}
SPECIAL_METHODS = {name for base in (object, list, dict, int, type) for name in dir(base) if name.startswith("__")} | {
    "__post_init__",
    "__enter__",
    "__exit__",
    "__aenter__",
    "__aexit__",
    "__await__",
    "__next__",
    "__aiter__",
    "__anext__",
    "__getattr__",
    "__get__",
    "__set__",
    "__delete__",
    "__set_name__",
}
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


def file_resource_roles(annotation, facts):
    """Collect direct union alternatives without treating container elements as inputs."""
    if isinstance(annotation, ast.BinOp) and isinstance(annotation.op, ast.BitOr):
        return file_resource_roles(annotation.left, facts) | file_resource_roles(annotation.right, facts)
    if isinstance(annotation, ast.Constant):
        if annotation.value is None:
            return set()
        if isinstance(annotation.value, str):
            try:
                parsed = ast.parse(annotation.value, mode="eval").body
            except (SyntaxError, ValueError):
                return {"other"}
            if not isinstance(parsed, ast.Constant):
                return file_resource_roles(parsed, facts)
    if isinstance(annotation, ast.Subscript):
        wrapper = facts.qualified(annotation.value)
        if wrapper in {"Union", "typing.Union"} and isinstance(annotation.slice, ast.Tuple):
            return set().union(*(file_resource_roles(member, facts) for member in annotation.slice.elts))
        if wrapper in {"Optional", "typing.Optional", "Final", "typing.Final", "ClassVar", "typing.ClassVar"}:
            return file_resource_roles(annotation.slice, facts)
        if wrapper in {"Annotated", "typing.Annotated"} and isinstance(annotation.slice, ast.Tuple) and annotation.slice.elts:
            return file_resource_roles(annotation.slice.elts[0], facts)
        annotation = annotation.value
    target = facts.qualified(annotation)
    module, _, resource = target.rpartition(".")
    if module in {"", "pathlib", "os"} and resource in PATH_HINTS:
        return {"path"}
    if module in {"", "typing", "io"} and resource in STREAM_HINTS:
        return {"stream"}
    return {"other"}


def exception_binding_hint(node, parent, facts):
    """Recognize caught exceptions and the exception information yielded by pytest."""
    if isinstance(node, ast.ExceptHandler):
        return "BaseException"
    if isinstance(parent, ast.withitem) and parent.optional_vars is node and isinstance(parent.context_expr, ast.Call):
        factory = parent.context_expr.func
        root = expression_name(factory).split(".", 1)[0]
        if facts.lookup(root).role == "import" and facts.qualified(factory) in {"pytest.raises", "pytest.RaisesExc", "pytest.RaisesGroup"}:
            return "ExceptionInfo"
    return ""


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
    """Track the owner of each declaration without importing application code."""

    def __init__(self, path, tree):
        self.path = path
        self.stack = []
        self.facts = ScopeFacts()
        self.methods = {}
        self.exports = module_exports(tree)
        self.annotation_names = annotation_bindings(tree)
        self.diagnostics = list(check_source_path(path))
        self.testing = "tests" in PurePosixPath(path).parts
        self.parents = {child: parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}

    def report(self, node, name, issue):
        if issue:
            code, message, *level = issue
            symbol = ".".join([owner.name for owner in self.stack] + ([name] if name else []))
            self.diagnostics.append(Diagnostic(self.path, node.lineno, code, symbol or "<module>", message, *level))

    def visit_Import(self, node):
        for alias in node.names:
            root = alias.name.split(".")[0]
            self.facts.bind(alias.asname or root, Fact("import", origin=alias.name if alias.asname else root))
        self.generic_visit(node)

    def visit_ImportFrom(self, node):
        for alias in node.names:
            target = f"{node.module}.{alias.name}" if not node.level else ""
            self.facts.bind(alias.asname or alias.name, Fact("import", origin=target))
        self.generic_visit(node)

    def visit_If(self, node):
        """Keep facts after a branch only if both paths agree on their source."""
        self.visit(node.test)
        original = self.facts.scopes[-1].copy()
        for statement in node.body:
            self.visit(statement)
        positive = self.facts.scopes[-1]
        self.facts.scopes[-1] = original
        for statement in node.orelse:
            self.visit(statement)
        negative = self.facts.scopes[-1]
        for name in positive.keys() | negative.keys():
            if positive.get(name) != negative.get(name):
                negative[name] = UNKNOWN

    def check_type_parameters(self, node):
        for param in node.type_params:
            self.report(param, param.name, check_type_name(param.name, "generic"))

    def visit_alias(self, node):
        """Check local import names while leaving upstream public spellings intact."""
        local = node.asname
        if not local or local == node.name:
            return
        if local.lstrip("_").istitle() or local.lstrip("_")[:1].isupper() and not local.isupper():
            problem = check_type_name(local, "class")
        else:
            problem = check_binding_name(local, "constant" if local.isupper() else "variable")
        if problem:
            self.report(node, local, ("NAM007", "Give the imported binding an explicit local role"))

    def visit_ClassDef(self, node):
        bases = [leaf(base) for base in node.bases]
        fields = {target.id: value for target, value in class_fields(node)}
        kind = "class"
        if any(b.endswith(("Error", "Exception")) or b == "BaseException" for b in bases):
            kind = "exception"
        elif set(bases) & {"Enum", "IntEnum", "StrEnum", "Flag", "IntFlag"}:
            kind = "enum"
        elif any(self.facts.qualified(base).split(".")[-1] == "TypedDict" for base in node.bases):
            kind = "record"
        elif set(bases) & {"Protocol", "ABC"}:
            kind = "interface"
        elif "__tablename__" in fields:
            kind = "entity"
        methods = {}
        for base in node.bases:
            target = base.value if isinstance(base, ast.Subscript) else base
            root = expression_name(target).split(".")[0]
            if self.facts.lookup(root).role == "import":
                methods.update(EXTERNAL_METHODS.get(self.facts.qualified(target), {}))
        self.facts.bind(node.name, UNKNOWN)
        self.methods[node] = methods
        self.report(node, node.name, check_type_name(node.name, kind))
        for issue in word_issues(node.name):
            self.report(node, node.name, issue)
        check_model_fields(node, self.facts, self.report)
        if kind == "entity":
            check_database_class(node, fields, self.facts, self.report)
            mapped_columns = frozenset(
                statement.target.id
                for statement in node.body
                if isinstance(statement, ast.AnnAssign)
                and isinstance(statement.target, ast.Name)
                and isinstance(statement.annotation, ast.Subscript)
                and self.facts.qualified(statement.annotation.value) == "sqlalchemy.orm.Mapped"
            )
            self.facts.bind(node.name, Fact("mapped_class", origin=node.name, mapped_columns=mapped_columns))
        self.stack.append(node)
        self.facts.scopes.append({})
        self.check_type_parameters(node)
        self.generic_visit(node)
        self.facts.scopes.pop()
        self.stack.pop()

    def visit_TypeAlias(self, node):
        alias_name = leaf(node.name)
        self.report(node, alias_name, check_type_name(alias_name, "alias"))
        for issue in word_issues(alias_name):
            self.report(node, alias_name, issue)
        self.check_type_parameters(node)
        self.generic_visit(node)

    def visit_FunctionDef(self, node):
        name = node.name
        self.facts.bind(name, UNKNOWN)
        parent = self.stack[-1] if self.stack else None
        method = isinstance(parent, ast.ClassDef)
        decorations = {leaf(decorator) for decorator in node.decorator_list}
        fixture = self.testing and "fixture" in decorations
        test = self.testing and name.startswith("test_") and not fixture
        external = self.methods.get(parent, {}).get(name)
        reserved = name in SPECIAL_METHODS if method else not self.stack and name in {"__getattr__", "__dir__"}
        entry = self.path == "__init__.py" and not self.stack and name == "comfy_entrypoint"
        hook = self.testing and self.path.endswith("conftest.py") and not self.stack
        if hook:
            external = {
                "pytest_configure": ("config",),
                "pytest_collection_modifyitems": ("session", "config", "items"),
                "pytest_addoption": ("parser", "pluginmanager"),
                "pytest_sessionfinish": ("session", "exitstatus"),
                "pytest_sessionstart": ("session",),
            }.get(name)
        if fixture:
            self.report(node, name, check_binding_name(name, "fixture"))
        elif method and {"property", "setter", "cached_property", "deleter"} & decorations:
            self.check_binding(node, name, "member", node.returns, None)
        elif external is None and not (entry or reserved):
            self.report(
                node,
                name,
                check_callable_name(
                    name,
                    method=method,
                    test=test,
                    returns=binding_hint(node.returns, None) if node.returns else direct_result(node, self.facts),
                ),
            )
            if not test:
                for issue in word_issues(name):
                    self.report(node, name, issue)
        self.stack.append(node)
        self.facts.scopes.append({})
        self.check_type_parameters(node)
        args = node.args
        arguments = [*args.posonlyargs, *args.args, *args.kwonlyargs, args.vararg, args.kwarg]
        defaults = dict(zip([*args.posonlyargs, *args.args][::-1], args.defaults[::-1], strict=False))
        defaults.update(zip(args.kwonlyargs, args.kw_defaults, strict=True))
        for index, arg in enumerate(arguments):
            if arg:
                self.facts.bind(arg.arg, self.facts.annotation(arg.annotation))
            if (
                not arg
                or (method and not index and arg.arg in {"self", "cls"})
                or (external and arg.arg in external and arg not in args.posonlyargs)
            ):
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
        self.facts.scopes.pop()
        self.stack.pop()

    visit_AsyncFunctionDef = visit_FunctionDef

    def check_binding(self, node, name, kind, annotation, value, owner=None):
        if name in {"__slots__", "__all__"} and value is not None:
            check_dynamic_names(name, value, self.facts, self.exports, self.report)
        if self.path == "__init__.py" and not self.stack and name == "WEB_DIRECTORY":
            return
        if (
            name == "_"
            or (name in IGNORED_BUILTINS and (not self.stack or isinstance(self.stack[-1], ast.ClassDef)))
            or (self.testing and not self.stack and name == "pytestmark")
        ):
            return
        fact = self.facts.infer(value)
        if isinstance(value, ast.Call) and (port := port_name(value, self.facts)) is not None:
            fact = Fact("node_port", origin=port)
        if annotation and (fact == UNKNOWN or (fact.origin == "literal" and fact.literal is None)):
            fact = self.facts.annotation(annotation)
        hint = exception_binding_hint(node, self.parents.get(node), self.facts) or binding_hint(annotation, value)
        if kind in {"variable", "constant"} and owner is None:
            self.facts.bind(name, fact)
        if isinstance(annotation, (ast.BinOp, ast.Subscript, ast.Constant)) and file_resource_roles(annotation, self.facts) == {
            "path",
            "stream",
        }:
            hint = "path|stream"
        if annotation is None and (
            fact.role == "sql_expression"
            or (isinstance(value, ast.Call) and fact.role in {"bool", "array", "tensor", "numpy_reduction"})
            or (isinstance(value, ast.Compare) and fact.role)
            or (isinstance(value, (ast.BinOp, ast.AugAssign)) and fact.role == "bool")
        ):
            hint = fact.role
        if annotation is None and fact.role == "sql_rows":
            hint = "Sequence"
        if isinstance(value, ast.Lambda):
            hint = "Callable"
        if check_type_binding(node, name, annotation, value, self.facts, self.annotation_names, self.report):
            return
        if kind == "enum_member":
            self.report(node, name, check_binding_name(name, kind))
            return
        for issues in (word_issues(name), binding_issues(name, fact)):
            for issue in issues:
                self.report(node, name, issue)
        is_node_constant = False
        if isinstance(value, ast.Call):
            target = expression_name(value)
            if target.split(".")[0] in {"NodeParameterDescriptor", "NodeInputPort", "NodeOutputPort"} or hint == "HostNodeDefinition":
                is_node_constant = (
                    not self.stack
                    or isinstance(self.stack[-1], ast.ClassDef)
                    or (isinstance(node, ast.Attribute) and expression_name(node.value) == "cls")
                )
                if is_node_constant and not UPPER.fullmatch(name):
                    self.report(node, name, ("NAM005", "Module and class node declarations are constants"))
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
        if is_node_constant or name.isupper() and kind in {"collection", "mapping", "callback", "event"}:
            name_to_check = name.lower()
        else:
            name_to_check = name
        issue = check_binding_name(name_to_check, kind, hint)
        if not issue and hint in RESOURCE_ENDINGS and not name.lower().endswith("_" + RESOURCE_ENDINGS[hint]):
            issue = ("NAM042", "Expected resource role " + RESOURCE_ENDINGS[hint])
        self.report(node, name, issue)

    def check_environment(self, node, key):
        name = self.facts.string(key)
        if name is not None and name not in SYSTEM_KEYS and not ENVIRONMENT_KEY.fullmatch(name):
            self.report(node, name, ("NAM020", "Use ASTROPHOTO_ for extension environment variables"))

    def visit_Call(self, node):
        check_protocol_call(node, self.facts, self.report)
        target = self.facts.qualified(node.func)
        if target == "os.environ.update":
            for argument in node.keywords:
                if argument.arg:
                    self.check_environment(argument, ast.Constant(value=argument.arg))
        if node.args:
            label = node.args[0]
            if target in {"os.getenv", "os.putenv", "os.unsetenv", "os.environ.get", "os.environ.setdefault", "os.environ.pop", "getenv"}:
                self.check_environment(node, label)
            if target == "os.environ.update" and isinstance(label, ast.Dict):
                for key in label.keys:
                    self.check_environment(node, key)
            if (
                (target == "logging.getLogger" or expression_name(node.func) == "get_module_logger")
                and isinstance(label, ast.Constant)
                and isinstance(label.value, str)
                and not self.testing
            ):
                if not re.fullmatch(r"astrophoto(?:\.[a-z][a-z0-9_]*)+", label.value):
                    self.report(node, label.value, ("NAM019", "Use __name__ or an application logging domain"))
        self.generic_visit(node)

    def visit_Lambda(self, node):
        self.facts.scopes.append({})
        for arg in (*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs, node.args.vararg, node.args.kwarg):
            if arg:
                self.facts.bind(arg.arg, self.facts.annotation(arg.annotation))
                self.check_binding(arg, arg.arg, "parameter", arg.annotation, None)
        self.generic_visit(node)
        self.facts.scopes.pop()

    def visit_comprehension_scope(self, node):
        self.facts.scopes.append({})
        for generator in node.generators:
            self.visit(generator)
        if isinstance(node, ast.DictComp):
            self.visit(node.key)
            self.visit(node.value)
        else:
            self.visit(node.elt)
        self.facts.scopes.pop()

    visit_ListComp = visit_SetComp = visit_DictComp = visit_GeneratorExp = visit_comprehension_scope

    def visit_MatchAs(self, node):
        if node.name:
            self.check_binding(node, node.name, "variable", None, None)
        self.generic_visit(node)

    visit_MatchStar = visit_MatchAs

    def visit_AugAssign(self, node):
        self.visit_target(node.target, value=node if isinstance(node.target, ast.Name) else None)
        self.generic_visit(node)

    def visit_Subscript(self, node):
        if self.facts.qualified(node.value) == "os.environ":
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
            if target.attr == "__name__" and (generated := self.facts.string(value)) is not None:
                if not generated.isidentifier():
                    self.report(target, generated, ("API004", "Generated names must be identifiers"))
            if expression_name(target.value) not in {"self", "cls"}:
                return
            for index in reversed(range(len(self.stack))):
                if not isinstance(self.stack[index], ast.ClassDef):
                    continue
                self.check_binding(target, leaf(target), "member", annotation, value, self.stack[: index + 1])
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

    def is_algorithm_binding(self, node, parent):
        iterator = parent.iter
        if isinstance(iterator, ast.Call) and self.facts.qualified(iterator.func) == "range":
            return True
        if node.id not in {"x", "y", "z"}:
            return False
        if isinstance(parent.target, (ast.List, ast.Tuple)):
            return True
        # A scalar consumed directly by a known math function is a mathematical operand.
        expression = getattr(self.parents.get(parent), "elt", None)
        return (
            isinstance(expression, ast.Call)
            and self.facts.qualified(expression.func).startswith("math.")
            and any(isinstance(arg, ast.Name) and arg.id == node.id for arg in expression.args)
        )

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
                    if self.is_algorithm_binding(node, parent):
                        self.facts.bind(node.id, UNKNOWN)
                        return
                    self.report(node, node.id, ("NAM027", "Distinguish the business position or member from an algorithm index"))
                    self.facts.bind(node.id, UNKNOWN)
                    return
                if isinstance(parent, ast.withitem) and parent.optional_vars is node:
                    context = parent.context_expr
                    if self.facts.infer(context).role in {"stream", "session", "connection", "transaction"}:
                        self.visit_target(node, value=context)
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
