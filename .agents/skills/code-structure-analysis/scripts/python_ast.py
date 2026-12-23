"""Extract lexical scopes without importing the analyzed modules."""

import ast
import io
import sys
import tokenize
from collections import defaultdict
from pathlib import PurePosixPath


def module(path):
    """Map repository paths to Python import names."""
    parts = list(PurePosixPath(path).with_suffix("").parts)
    if parts[0] == "src":
        parts.pop(0)
    if parts and parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def dotted(node):
    """Extract static names without evaluating descriptors."""
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        prefix = dotted(node.value)
        if prefix:
            return prefix + "." + node.attr
    return ""


def lines(node):
    """Return all source lines covered by a node."""
    return set(range(node.lineno, node.end_lineno + 1))


def describe(node):
    """Map top-level statements to spans without summing overlapping child ranges."""
    if isinstance(node, ast.Lambda):
        return None, [("expression", node.body.lineno, node.body.end_lineno)]
    doc = ast.get_docstring(node)
    blocks = []
    for i, item in enumerate(node.body):
        kind = type(item).__name__
        if i == 0 and doc is not None:
            kind = "docstring"
        elif isinstance(item, ast.If) and isinstance(item.body[-1], (ast.Return, ast.Raise)):
            kind = "guard"
        elif isinstance(item, (ast.Try, ast.TryStar)):
            kind = "try/" + "/".join(ast.unparse(h.type) if h.type else "*" for h in item.handlers)
        blocks.append((kind, item.lineno, item.end_lineno))
    return doc.splitlines()[0] if doc else None, blocks


def signature(node, method):
    """Exclude only bound self/cls parameters from the user argument budget."""
    args = node.args
    positional = args.posonlyargs + args.args
    decorators = {dotted(d) for d in getattr(node, "decorator_list", [])}
    bound = method and "staticmethod" not in decorators and bool(positional) and positional[0].arg in {"self", "cls"}
    count = len(positional + args.kwonlyargs) + bool(args.vararg) + bool(args.kwarg)
    getter = "property" in decorators and len(node.body) == 1 and isinstance(node.body[0], ast.Return)
    return dict(params=count - bound, getter=getter, anonymous=isinstance(node, ast.Lambda))


class Visitor(ast.NodeVisitor):
    """Track lexical owners, direct calls and scoped type hints in one pass."""

    def __init__(self, path):
        """Keep aliases and receiver hints local to this source file."""
        self.path = path
        self.package = module(path).split(".")
        if not path.endswith("/__init__.py"):
            self.package = self.package[:-1]
        self.functions = []
        self.stack = []
        self.scope = ""
        self.depth = self.classes = 0
        self.class_docs = []
        self.class_scopes = []
        self.imports = defaultdict(dict)
        self.import_lines = set()
        self.docs = set()
        self.top = []
        self.references = []
        self.types = defaultdict(dict)

    def block(self, node, name, function):
        """Visit defaults outside the function and reset depth on body entry."""
        prev, depth = self.scope, self.depth
        for decorator in getattr(node, "decorator_list", []):
            self.visit(decorator)
        if function:
            for default in node.args.defaults + node.args.kw_defaults:
                if default:
                    self.visit(default)
        self.scope = f"{prev}.{name}".strip(".")
        if function:
            args = node.args
            for arg in [*args.posonlyargs, *args.args, *args.kwonlyargs, args.vararg, args.kwarg]:
                if arg:
                    self.imports[self.scope][arg.arg] = None
            for arg in args.posonlyargs + args.args + args.kwonlyargs:
                annotation = dotted(arg.annotation)
                if self.imports[""].get(annotation, annotation) == "pathlib.Path":
                    self.types[self.scope][arg.arg] = "Path"
            doc, blocks = describe(node)
            method = bool(self.class_scopes) and prev == self.class_scopes[-1]
            start = min([node.lineno] + [d.lineno for d in getattr(node, "decorator_list", [])])
            f = dict(
                name=self.scope,
                doc=doc,
                blocks=blocks,
                start=start,
                end=node.end_lineno,
                start_col=node.col_offset,
                end_col=node.end_col_offset,
                **signature(node, method),
                depth=0,
                parent=self.stack[-1]["id"] if self.stack else None,
                calls=[],
                id=f"{self.path}:{start}:{node.col_offset}:{self.scope}",
            )
            self.functions.append(f)
            self.stack.append(f)
            self.depth = 0
        if isinstance(node.body, list):
            self.body(node.body)
        else:
            self.visit(node.body)
        if function:
            self.stack.pop()
        self.scope, self.depth = prev, depth

    def body(self, items):
        """Exclude the leading docstring from executable line counts."""
        if items and isinstance(items[0], ast.Expr) and isinstance(items[0].value, ast.Constant) and isinstance(items[0].value.value, str):
            self.docs.update(lines(items[0]))
        for item in items:
            self.visit(item)

    def visit_ClassDef(self, node):
        """Record each class independently of its member methods."""
        self.classes += 1
        name = f"{self.scope}.{node.name}".strip(".")
        doc = ast.get_docstring(node)
        self.class_docs.append(
            dict(
                name=name,
                start=node.lineno,
                end=node.end_lineno,
                start_col=node.col_offset,
                end_col=node.end_col_offset,
                doc=doc.splitlines()[0] if doc else None,
            )
        )
        self.class_scopes.append(name)
        self.block(node, node.name, False)
        self.class_scopes.pop()

    def visit_FunctionDef(self, node):
        """Enter a named function scope for both sync and async definitions."""
        self.block(node, node.name, True)

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_Lambda(self, node):
        """Distinguish lambdas sharing a physical line by their column."""
        self.block(node, f"<lambda@{node.lineno}:{node.col_offset}>", True)

    def visit_Import(self, node):
        """Record the name Python binds in the current scope."""
        self.import_lines.update(lines(node))
        for a in node.names:
            self.imports[self.scope][a.asname or a.name.split(".")[0]] = a.name if a.asname else a.name.split(".")[0]

    def visit_ImportFrom(self, node):
        """Resolve relative imports against the containing package."""
        self.import_lines.update(lines(node))
        prefix = self.package[: len(self.package) + 1 - node.level] if node.level else []
        for a in node.names:
            self.imports[self.scope][a.asname or a.name] = ".".join(filter(None, [*prefix, node.module, a.name]))

    def visit_Assign(self, node):
        """Propagate only simple Path.resolve and re.compile assignments."""
        if len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            types = self.types[self.scope]
            bound = node.targets[0].id
            types.pop(bound, None)
            if isinstance(node.value, ast.Call):
                name = dotted(node.value.func)
                if name == "re.compile" and self.imports[""].get("re") == "re":
                    types[bound] = "Pattern"
                elif name.endswith(".resolve") and types.get(name[:-8]) == "Path":
                    types[bound] = "Path"
        self.generic_visit(node)

    def visit_Call(self, node):
        """Separate invocations from references passed as keyword arguments."""
        for keyword in node.keywords:
            name = dotted(keyword.value)
            if keyword.arg and name:
                self.references.append(dict(name=name, scope=self.scope, keyword=keyword.arg, line=keyword.lineno))
        calls = self.stack[-1]["calls"] if self.stack else self.top
        name = dotted(node.func)
        if not name and isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Call):
            base = dotted(node.func.value.func)
            if base.endswith(".as_posix"):
                name = base + "()." + node.func.attr
        root, _, method = name.partition(".")
        receiver = self.types[self.scope].get(root, self.types[""].get(root))
        call = dict(name=name or "<dynamic>", line=node.lineno, scope=self.scope)
        if (receiver == "Path" and method in {"is_absolute", "as_posix", "as_posix().startswith", "name.casefold", "resolve", "lstat"}) or (
            receiver == "Pattern" and method in {"match", "fullmatch", "search"}
        ):
            call["inferred"] = "stdlib"
        calls.append(call)
        self.generic_visit(node)

    def generic_visit(self, node):
        """Track maximum simultaneous control depth for the current function."""
        nested = isinstance(node, (ast.If, ast.For, ast.AsyncFor, ast.While, ast.Try, ast.TryStar, ast.With, ast.AsyncWith, ast.Match))
        self.depth += nested
        if self.stack:
            f = self.stack[-1]
            f["depth"] = max(f["depth"], self.depth)
        super().generic_visit(node)
        self.depth -= nested


def analyze(path, source):
    """Collect module, class and function metadata from a single parse."""
    v = Visitor(path)
    tree = ast.parse(source)
    doc = ast.get_docstring(tree)
    v.body(tree.body)
    comments = set()
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        if token.type == tokenize.COMMENT and not token.line[: token.start[1]].strip():
            comments.add(token.start[0])
    nonblank = {i for i, line in enumerate(source.splitlines(), 1) if line.strip()}
    return dict(
        functions=v.functions,
        file_doc=doc.splitlines()[0] if doc else None,
        classes=v.class_docs,
        class_count=v.classes,
        comment_lines=len(comments),
        docstring_lines=len(v.docs & nonblank),
        import_lines=len(v.import_lines),
        imports=v.imports,
        top=v.top,
        references=v.references,
    )


def resolve(files):
    """Bind unique project targets after all Python files have been parsed."""
    index = defaultdict(list)
    modules = set()
    for path, row in files.items():
        if path.endswith(".py"):
            modules.add(module(path).split(".")[0])
            for f in row["functions"]:
                index[f"{module(path)}.{f['name']}"].append(f["id"])
    for path, row in files.items():
        if not path.endswith(".py"):
            continue
        imports = row.pop("imports", {})
        refs = row.pop("references", [])
        for ref in refs:
            bind(ref, module(path), imports, index, modules)
        row["references"] = [ref for ref in refs if ref.get("target")]
        for fn in [*row["functions"], {"calls": row["top"]}]:
            for call in fn["calls"]:
                bind(call, module(path), imports, index, modules)


def bind(call, mod, imports, index, modules):
    """Resolve names from the innermost scope out, leaving ambiguous calls unresolved."""
    scope = call.pop("scope").split(".")
    name = call["name"]
    root, _, suffix = name.partition(".")
    call["kind"] = call.pop("inferred", "unresolved")
    for i in range(len(scope), -1, -1):
        context = ".".join(scope[:i])
        alias = imports.get(context, {}).get(root)
        if alias is None and root in imports.get(context, {}) and root not in ("self", "cls"):
            return
        if alias:
            key = ".".join(filter(None, [alias, suffix]))
        elif root in ("self", "cls"):
            if not i or i == len(scope):
                continue
            key = f"{mod}.{context}.{suffix}"
        else:
            key = ".".join(filter(None, [mod, context, name]))
        hits = index.get(key) or index.get(key + ".__init__")
        if hits:
            if len(hits) == 1:
                call.update(target=hits[0], kind="project")
            return
        if alias:
            call["kind"] = import_kind(alias.split(".")[0], modules)
            return
    if root in vars(sys.modules["builtins"]):
        call["kind"] = "stdlib"


def import_kind(package, modules):
    """Distinguish host and library boundaries from unresolved local imports."""
    if package in modules:
        return "unresolved"
    if package in sys.stdlib_module_names:
        return "stdlib"
    if package in ("comfy", "comfy_api", "comfy_execution"):
        return "host"
    return "external"
