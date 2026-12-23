"""Emit a static JSONL inventory of executable Python source-site candidates.

This tool parses only the files named on the command line. It does not import,
execute, or measure project code, and it does not inspect dependencies. Every
record is a source-level candidate, not proof that the operation ran.
"""

from __future__ import annotations

import ast
import json
import sys
import tokenize
from collections import Counter
from pathlib import Path
from typing import Iterable, Sequence

USAGE = "usage: python python_sites.py FILE [FILE...]"

_OPERATOR_SYMBOLS: dict[type[ast.AST], str] = {
    ast.Add: "+",
    ast.Sub: "-",
    ast.Mult: "*",
    ast.Div: "/",
    ast.FloorDiv: "//",
    ast.Mod: "%",
    ast.Pow: "**",
    ast.LShift: "<<",
    ast.RShift: ">>",
    ast.BitOr: "|",
    ast.BitXor: "^",
    ast.BitAnd: "&",
    ast.MatMult: "@",
    ast.And: "and",
    ast.Or: "or",
    ast.Invert: "~",
    ast.Not: "not",
    ast.UAdd: "+",
    ast.USub: "-",
    ast.Eq: "==",
    ast.NotEq: "!=",
    ast.Lt: "<",
    ast.LtE: "<=",
    ast.Gt: ">",
    ast.GtE: ">=",
    ast.Is: "is",
    ast.IsNot: "is not",
    ast.In: "in",
    ast.NotIn: "not in",
}


class SiteError(Exception):
    """Raised when an explicitly named source file cannot be inventoried."""


def _operator_symbol(operator: ast.AST) -> str:
    return _OPERATOR_SYMBOLS.get(type(operator), type(operator).__name__)


def _context_name(context: ast.expr_context) -> str:
    if isinstance(context, ast.Load):
        return "load"
    if isinstance(context, ast.Store):
        return "store"
    if isinstance(context, ast.Del):
        return "del"
    return type(context).__name__.lower()


def _short_expression(node: ast.AST | None, limit: int = 120) -> str:
    if node is None:
        return ""
    text = " ".join(ast.unparse(node).split())
    if len(text) > limit:
        return text[: limit - 3] + "..."
    return text


def _column_from_offset(line: str, byte_offset: int) -> int:
    prefix = line.encode("utf-8")[:byte_offset].decode("utf-8", errors="ignore")
    return len(prefix) + 1


def _target_leaves(node: ast.expr) -> Iterable[ast.expr]:
    if isinstance(node, (ast.Tuple, ast.List)):
        for element in node.elts:
            yield from _target_leaves(element)
        return
    if isinstance(node, ast.Starred):
        yield from _target_leaves(node.value)
        return
    yield node


class _SiteCollector(ast.NodeVisitor):
    def __init__(self, display_path: str, lines: list[str]) -> None:
        self._display_path = display_path
        self._lines = lines
        self._scopes: list[tuple[str, str]] = [("<module>", "module")]
        self._lambda_counts: Counter[str] = Counter()
        self._name_counts: Counter[tuple[str, str, str]] = Counter()
        self._items: list[tuple[int, int, int, dict[str, object]]] = []

    @property
    def scope(self) -> str:
        return self._scopes[-1][0]

    def _position(self, node: ast.AST, *, end: bool) -> tuple[int, int]:
        if end:
            lineno = getattr(node, "end_lineno", None)
            offset = getattr(node, "end_col_offset", None)
        else:
            lineno = getattr(node, "lineno", None)
            offset = getattr(node, "col_offset", None)
        if lineno is None or offset is None:
            lineno = getattr(node, "lineno", None) or 1
            offset = getattr(node, "col_offset", None) or 0
        line = self._lines[lineno - 1] if 1 <= lineno <= len(self._lines) else ""
        return lineno, _column_from_offset(line, offset)

    def _emit(
        self,
        node: ast.AST,
        op: str,
        label: str,
        *,
        end: bool = False,
        **extra: object,
    ) -> None:
        lineno, column = self._position(node, end=end)
        key = (self.scope, op, label)
        count = self._name_counts[key] + 1
        self._name_counts[key] = count
        record: dict[str, object] = {
            "location": f"{self._display_path}:{lineno}",
            "column": column,
            "scope": self.scope,
            "op": op,
            "name": f"{self.scope}|{op}:{label}#{count}",
        }
        record.update(extra)
        self._items.append((lineno, column, len(self._items), record))

    def _push_scope(self, name: str, kind: str) -> None:
        parent, parent_kind = self._scopes[-1]
        if parent_kind == "module":
            qualified = name
        elif parent_kind == "function":
            qualified = f"{parent}.<locals>.{name}"
        else:
            qualified = f"{parent}.{name}"
        self._scopes.append((qualified, kind))

    def _pop_scope(self) -> None:
        self._scopes.pop()

    def _next_lambda_name(self) -> str:
        count = self._lambda_counts[self.scope] + 1
        self._lambda_counts[self.scope] = count
        return f"lambda#{count}"

    def _emit_target(
        self,
        target: ast.expr,
        op: str,
        *,
        operator: str | None = None,
    ) -> None:
        for leaf in _target_leaves(target):
            label = _short_expression(leaf)
            extra: dict[str, object] = {"target": label}
            if operator is not None:
                extra["operator"] = operator
            if isinstance(leaf, ast.Attribute):
                extra["dispatch"] = "attribute_protocol_unresolved"
            elif isinstance(leaf, ast.Subscript):
                extra["dispatch"] = "subscript_protocol_unresolved"
            self._emit(leaf, op, label, **extra)

    def _emit_block_marker(
        self, statements: list[ast.stmt], op: str, label: str
    ) -> None:
        if statements:
            self._emit(statements[0], op, label)

    def _visit_arguments_header(self, arguments: ast.arguments) -> None:
        for argument in [
            *arguments.posonlyargs,
            *arguments.args,
            *arguments.kwonlyargs,
        ]:
            if argument.annotation is not None:
                self.visit(argument.annotation)
        for argument in (arguments.vararg, arguments.kwarg):
            if argument is not None and argument.annotation is not None:
                self.visit(argument.annotation)
        for default in arguments.defaults:
            self.visit(default)
        for default in arguments.kw_defaults:
            if default is not None:
                self.visit(default)

    def _visit_function_header(
        self, node: ast.FunctionDef | ast.AsyncFunctionDef
    ) -> None:
        for decorator in node.decorator_list:
            self.visit(decorator)
        self._visit_arguments_header(node.args)
        if node.returns is not None:
            self.visit(node.returns)
        for type_param in getattr(node, "type_params", ()):
            self.visit(type_param)

    def _visit_function_body(
        self,
        node: ast.FunctionDef | ast.AsyncFunctionDef,
        op: str,
    ) -> None:
        self._emit(node, op, node.name)
        self._visit_function_header(node)
        self._push_scope(node.name, "function")
        try:
            for statement in node.body:
                self.visit(statement)
        finally:
            self._pop_scope()

    def records(self) -> list[dict[str, object]]:
        self._items.sort(key=lambda item: (item[0], item[1], item[2]))
        return [item[3] for item in self._items]

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._visit_function_body(node, "function_def")

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._visit_function_body(node, "async_function_def")

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self._emit(node, "class_def", node.name)
        for decorator in node.decorator_list:
            self.visit(decorator)
        for base in node.bases:
            self.visit(base)
        for keyword in node.keywords:
            self.visit(keyword.value)
        for type_param in getattr(node, "type_params", ()):
            self.visit(type_param)
        self._push_scope(node.name, "class")
        try:
            for statement in node.body:
                self.visit(statement)
        finally:
            self._pop_scope()

    def visit_Lambda(self, node: ast.Lambda) -> None:
        self._emit(node, "lambda", "<lambda>")
        self._visit_arguments_header(node.args)
        self._push_scope(self._next_lambda_name(), "function")
        try:
            self.visit(node.body)
        finally:
            self._pop_scope()

    def visit_Call(self, node: ast.Call) -> None:
        target = _short_expression(node.func)
        if isinstance(node.func, ast.Name):
            dispatch = "name_binding_unresolved"
        elif isinstance(node.func, ast.Attribute):
            dispatch = "dynamic_dispatch_unresolved"
        elif isinstance(node.func, ast.Subscript):
            dispatch = "dynamic_callable_unresolved"
        else:
            dispatch = "callable_value_unresolved"
        self._emit(node, "call", target, target=target, dispatch=dispatch)
        self.generic_visit(node)

    def visit_Await(self, node: ast.Await) -> None:
        label = _short_expression(node.value)
        self._emit(
            node,
            "await",
            label,
            dispatch="await_protocol_unresolved",
        )
        self.generic_visit(node)

    def visit_With(self, node: ast.With) -> None:
        self._visit_with(node, is_async=False)

    def visit_AsyncWith(self, node: ast.AsyncWith) -> None:
        self._visit_with(node, is_async=True)

    def _visit_with(self, node: ast.With | ast.AsyncWith, *, is_async: bool) -> None:
        if is_async:
            enter_op, exit_op = "async_with_enter", "async_with_exit"
            dispatch = "async_context_protocol_unresolved"
        else:
            enter_op, exit_op = "with_enter", "with_exit"
            dispatch = "context_protocol_unresolved"
        for item in node.items:
            label = _short_expression(item.context_expr)
            self._emit(item.context_expr, enter_op, label, dispatch=dispatch)
            self.visit(item.context_expr)
            if item.optional_vars is not None:
                self._emit_target(item.optional_vars, "assign")
                self.visit(item.optional_vars)
        for statement in node.body:
            self.visit(statement)
        for item in reversed(node.items):
            label = _short_expression(item.context_expr)
            self._emit(
                node,
                exit_op,
                label,
                end=True,
                dispatch=dispatch,
            )

    def visit_Attribute(self, node: ast.Attribute) -> None:
        context = _context_name(node.ctx)
        label = _short_expression(node)
        self._emit(
            node,
            f"attribute_{context}",
            label,
            target=label,
            dispatch="attribute_protocol_unresolved",
        )
        self.generic_visit(node)

    def visit_Subscript(self, node: ast.Subscript) -> None:
        context = _context_name(node.ctx)
        label = _short_expression(node)
        self._emit(
            node,
            f"subscript_{context}",
            label,
            target=label,
            dispatch="subscript_protocol_unresolved",
        )
        self.generic_visit(node)

    def visit_Compare(self, node: ast.Compare) -> None:
        operands = [node.left, *node.comparators]
        for index, operator in enumerate(node.ops):
            left = operands[index]
            right = operands[index + 1]
            symbol = _operator_symbol(operator)
            label = (
                f"{_short_expression(left, 60)} {symbol} "
                f"{_short_expression(right, 60)}"
            )
            self._emit(
                left,
                "compare",
                label,
                operator=symbol,
                dispatch="comparison_protocol_unresolved",
            )
        self.generic_visit(node)

    def visit_BoolOp(self, node: ast.BoolOp) -> None:
        symbol = _operator_symbol(node.op)
        self._emit(
            node,
            "bool_op",
            _short_expression(node),
            operator=symbol,
            dispatch="truthiness_protocol_unresolved",
        )
        self.generic_visit(node)

    def visit_BinOp(self, node: ast.BinOp) -> None:
        symbol = _operator_symbol(node.op)
        self._emit(
            node,
            "binary_op",
            _short_expression(node),
            operator=symbol,
            dispatch="operator_protocol_unresolved",
        )
        self.generic_visit(node)

    def visit_UnaryOp(self, node: ast.UnaryOp) -> None:
        symbol = _operator_symbol(node.op)
        self._emit(
            node,
            "unary_op",
            _short_expression(node),
            operator=symbol,
            dispatch="operator_protocol_unresolved",
        )
        self.generic_visit(node)

    def visit_Assign(self, node: ast.Assign) -> None:
        for target in node.targets:
            self._emit_target(target, "assign")
        self.generic_visit(node)

    def visit_AnnAssign(self, node: ast.AnnAssign) -> None:
        op = "assign" if node.value is not None else "annotation"
        self._emit_target(node.target, op)
        self.generic_visit(node)

    def visit_AugAssign(self, node: ast.AugAssign) -> None:
        symbol = _operator_symbol(node.op) + "="
        self._emit_target(node.target, "aug_assign", operator=symbol)
        self.generic_visit(node)

    def visit_NamedExpr(self, node: ast.NamedExpr) -> None:
        self._emit_target(node.target, "assign_expression")
        self.generic_visit(node)

    def visit_Delete(self, node: ast.Delete) -> None:
        for target in node.targets:
            self._emit_target(target, "delete")
        self.generic_visit(node)

    def visit_If(self, node: ast.If) -> None:
        self._emit(
            node,
            "branch_if",
            _short_expression(node.test),
            dispatch="truthiness_protocol_unresolved",
        )
        is_elif = (
            len(node.orelse) == 1
            and isinstance(node.orelse[0], ast.If)
            and node.orelse[0].col_offset == node.col_offset
        )
        if node.orelse and not is_elif:
            self._emit_block_marker(node.orelse, "branch_else", "else")
        self.generic_visit(node)

    def visit_IfExp(self, node: ast.IfExp) -> None:
        self._emit(
            node,
            "branch_if_expression",
            _short_expression(node.test),
            dispatch="truthiness_protocol_unresolved",
        )
        self.generic_visit(node)

    def visit_For(self, node: ast.For) -> None:
        self._visit_for(node, loop_op="loop_for")

    def visit_AsyncFor(self, node: ast.AsyncFor) -> None:
        self._visit_for(node, loop_op="loop_async_for")

    def _visit_for(self, node: ast.For | ast.AsyncFor, *, loop_op: str) -> None:
        self._emit(
            node,
            loop_op,
            _short_expression(node.iter),
            target=_short_expression(node.target),
            dispatch="iteration_protocol_unresolved",
        )
        if node.orelse:
            self._emit_block_marker(node.orelse, "loop_else", "else")
        self.generic_visit(node)

    def visit_While(self, node: ast.While) -> None:
        self._emit(
            node,
            "loop_while",
            _short_expression(node.test),
            dispatch="truthiness_protocol_unresolved",
        )
        if node.orelse:
            self._emit_block_marker(node.orelse, "loop_else", "else")
        self.generic_visit(node)

    def visit_comprehension(self, node: ast.comprehension) -> None:
        op = "loop_async_comprehension" if node.is_async else "loop_comprehension"
        self._emit(
            node.target,
            op,
            _short_expression(node.iter),
            target=_short_expression(node.target),
            dispatch="iteration_protocol_unresolved",
        )
        self.generic_visit(node)

    def visit_ListComp(self, node: ast.ListComp) -> None:
        self._visit_comprehension_container(node, "list")

    def visit_SetComp(self, node: ast.SetComp) -> None:
        self._visit_comprehension_container(node, "set")

    def visit_DictComp(self, node: ast.DictComp) -> None:
        self._visit_comprehension_container(node, "dict")

    def visit_GeneratorExp(self, node: ast.GeneratorExp) -> None:
        self._visit_comprehension_container(node, "generator")

    def _visit_comprehension_container(
        self, node: ast.expr, kind: str
    ) -> None:
        self._emit(node, f"comprehension_{kind}", kind)
        self.generic_visit(node)

    def visit_FormattedValue(self, node: ast.FormattedValue) -> None:
        self._emit(
            node,
            "format_value",
            _short_expression(node.value),
            dispatch="format_protocol_unresolved",
        )
        self.generic_visit(node)

    def visit_Return(self, node: ast.Return) -> None:
        label = _short_expression(node.value) or "<empty>"
        self._emit(node, "return", label)
        self.generic_visit(node)

    def visit_Yield(self, node: ast.Yield) -> None:
        label = _short_expression(node.value) or "<empty>"
        self._emit(node, "yield", label)
        self.generic_visit(node)

    def visit_YieldFrom(self, node: ast.YieldFrom) -> None:
        self._emit(
            node,
            "yield_from",
            _short_expression(node.value),
            dispatch="iteration_protocol_unresolved",
        )
        self.generic_visit(node)

    def visit_Raise(self, node: ast.Raise) -> None:
        label = _short_expression(node.exc) or "active_exception"
        self._emit(node, "raise", label)
        self.generic_visit(node)

    def visit_Assert(self, node: ast.Assert) -> None:
        self._emit(
            node,
            "assert",
            _short_expression(node.test),
            dispatch="truthiness_protocol_unresolved",
        )
        self.generic_visit(node)

    def visit_Break(self, node: ast.Break) -> None:
        self._emit(node, "break", "break")

    def visit_Continue(self, node: ast.Continue) -> None:
        self._emit(node, "continue", "continue")

    def visit_Try(self, node: ast.Try) -> None:
        self._visit_try(node)

    def visit_TryStar(self, node: ast.TryStar) -> None:
        self._visit_try(node)

    def _visit_try(self, node: ast.Try | ast.TryStar) -> None:
        self._emit(node, "try", "try")
        if node.orelse:
            self._emit_block_marker(node.orelse, "try_else", "else")
        if node.finalbody:
            self._emit_block_marker(node.finalbody, "finally", "finally")
        self.generic_visit(node)

    def visit_ExceptHandler(self, node: ast.ExceptHandler) -> None:
        label = _short_expression(node.type) if node.type is not None else "bare"
        if node.name:
            label = f"{label} as {node.name}"
        self._emit(
            node,
            "except",
            label,
            dispatch="exception_match_unresolved",
        )
        self.generic_visit(node)

    def visit_Match(self, node: ast.Match) -> None:
        self._emit(
            node,
            "branch_match",
            _short_expression(node.subject),
            dispatch="pattern_match_unresolved",
        )
        self.generic_visit(node)

    def visit_match_case(self, node: ast.match_case) -> None:
        label = _short_expression(node.pattern)
        if node.guard is not None:
            label = f"{label} if {_short_expression(node.guard, 60)}"
        self._emit(
            node.pattern,
            "branch_case",
            label,
            dispatch="pattern_match_unresolved",
        )
        self.generic_visit(node)

    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            self._emit(
                node,
                "import",
                alias.name,
                dispatch="import_system_unresolved",
            )

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        prefix = "." * node.level + (node.module or "")
        for alias in node.names:
            label = f"{prefix}.{alias.name}" if prefix else alias.name
            self._emit(
                node,
                "import_from",
                label,
                dispatch="import_system_unresolved",
            )


def collect_records(display_path: str, source: str) -> list[dict[str, object]]:
    """Return candidate records for one source string without importing it."""
    tree = ast.parse(source, filename=display_path)
    collector = _SiteCollector(display_path, source.splitlines())
    collector.visit(tree)
    return collector.records()


def _resolve_source(raw: str, root: Path) -> tuple[Path, str]:
    candidate = Path(raw)
    if not candidate.is_absolute():
        candidate = root / candidate
    try:
        resolved = candidate.resolve(strict=True)
    except OSError as exc:
        raise SiteError(f"{raw}: {exc}") from exc
    if not resolved.is_file():
        raise SiteError(f"{raw}: not a regular file")
    try:
        display = resolved.relative_to(root).as_posix()
    except ValueError as exc:
        raise SiteError(f"{raw}: outside workspace root {root}") from exc
    return resolved, display


def _load_records(path: Path, display_path: str) -> list[dict[str, object]]:
    try:
        with tokenize.open(path) as stream:
            source = stream.read()
    except (OSError, SyntaxError, UnicodeError, LookupError) as exc:
        raise SiteError(f"{display_path}: cannot read source: {exc}") from exc
    try:
        return collect_records(display_path, source)
    except (SyntaxError, ValueError) as exc:
        raise SiteError(f"{display_path}: cannot parse source: {exc}") from exc


def main(argv: Sequence[str] | None = None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    if not arguments:
        print(USAGE, file=sys.stderr)
        return 2
    root = Path.cwd().resolve()
    targets: list[tuple[Path, str]] = []
    seen: set[Path] = set()
    try:
        for raw in arguments:
            resolved, display = _resolve_source(raw, root)
            if resolved not in seen:
                seen.add(resolved)
                targets.append((resolved, display))
        for path, display in targets:
            for record in _load_records(path, display):
                line = json.dumps(record, ensure_ascii=True, separators=(",", ":"))
                sys.stdout.write(line + "\n")
    except SiteError as exc:
        print(f"python_sites.py: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
