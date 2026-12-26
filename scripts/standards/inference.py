"""Infer local facts from syntax without importing or executing inspected code."""

import ast
from dataclasses import dataclass

PATH_TYPES = {"pathlib.Path", "pathlib.PosixPath", "pathlib.WindowsPath", "pathlib.PurePath"}
PATH_METHODS = {"resolve", "absolute", "with_suffix", "with_name", "with_stem", "expanduser", "joinpath", "relative_to"}
ARRAY_FACTORIES = {"stack", "concatenate", "ascontiguousarray"}
SQL_RESULT_TYPES = {
    f"{module}.{name}"
    for module in ("sqlalchemy", "sqlalchemy.engine", "sqlalchemy.engine.result")
    for name in ("Result", "ScalarResult", "MappingResult")
} | {"sqlalchemy.CursorResult", "sqlalchemy.engine.CursorResult", "sqlalchemy.engine.cursor.CursorResult"}
SELECT_METHODS = {
    "where",
    "filter",
    "filter_by",
    "select_from",
    "join",
    "outerjoin",
    "limit",
    "offset",
    "correlate",
    "order_by",
    "group_by",
    "distinct",
}
CLOCK_UNITS = {
    f"time.{clock}{suffix}": unit
    for clock in ("time", "monotonic", "perf_counter", "process_time", "thread_time")
    for suffix, unit in (("", "seconds"), ("_ns", "ns"))
}
UNIT_CONVERSIONS = {
    (ast.Mult, "seconds", 1000): "ms",
    (ast.Mult, "seconds", 1_000_000_000): "ns",
    (ast.Div, "ns", 1_000_000): "ms",
    (ast.Div, "ns", 1_000_000_000): "seconds",
    (ast.Div, "ms", 1000): "seconds",
    (ast.Div, "bytes", 1_048_576): "mib",
    (ast.Div, "bytes", 1_073_741_824): "gib",
}
RESOURCES = {
    "threading.Thread": "thread",
    "threading.Lock": "lock",
    "threading.RLock": "lock",
    "concurrent.futures.ThreadPoolExecutor": "executor",
    "concurrent.futures.ProcessPoolExecutor": "executor",
    "concurrent.futures.Future": "future",
    "asyncio.Future": "future",
    "asyncio.create_task": "task",
    "asyncio.Task": "task",
    "asyncio.Lock": "lock",
    "asyncio.Queue": "queue",
    "queue.Queue": "queue",
    "subprocess.Popen": "process",
    "sqlalchemy.create_engine": "engine",
    "sqlalchemy.engine.Engine": "engine",
    "sqlalchemy.engine.Connection": "connection",
    "sqlalchemy.Connection": "connection",
    "sqlalchemy.orm.SessionTransaction": "transaction",
    "sqlalchemy.orm.Session": "session",
    "sqlalchemy.ext.asyncio.AsyncSession": "session",
    "typing.BinaryIO": "stream",
    "typing.TextIO": "stream",
    "io.BytesIO": "stream",
    "io.StringIO": "stream",
}


@dataclass(frozen=True)
class Fact:
    """Record a known representation or measured unit and its evidence."""

    role: str = ""
    unit: str = ""
    origin: str = ""
    literal: str | None = None
    mapped_columns: frozenset[str] = frozenset()
    ndim: int | None = None


UNKNOWN = Fact()


def _argument(call, position, name):
    if len(call.args) > position:
        return call.args[position]
    return next((keyword.value for keyword in call.keywords if keyword.arg == name), None)


def _shape_rank(shape):
    """Count explicit dimensions without guessing what a name or unpacking contains."""
    if isinstance(shape, ast.UnaryOp) and isinstance(shape.op, (ast.USub, ast.UAdd)):
        shape = shape.operand
    if isinstance(shape, (ast.Tuple, ast.List)) and not any(isinstance(item, ast.Starred) for item in shape.elts):
        return len(shape.elts)
    if isinstance(shape, ast.Constant) and type(shape.value) is int:
        return 1
    return None


def _literal_rank(value):
    """Infer rank only from scalar literals and homogeneous literal nesting."""
    if isinstance(value, ast.Constant) and isinstance(value.value, (int, float, complex, str)):
        return 0
    if isinstance(value, (ast.Tuple, ast.List)):
        ranks = {_literal_rank(element) for element in value.elts}
        if not ranks:
            return 1
        if len(ranks) == 1 and None not in ranks:
            return ranks.pop() + 1
    return None


def _numpy_reduction(call, rank, *, offset):
    """Distinguish a scalar predicate from an axis reduction and an explicit output array."""
    uncertain = Fact("numpy_reduction", origin="NumPy reduction of unknown rank")
    if any(keyword.arg is None for keyword in call.keywords) or any(isinstance(arg, ast.Starred) for arg in call.args):
        return uncertain
    axis = _argument(call, offset, "axis")
    out = _argument(call, offset + 1, "out")
    keepdims = _argument(call, offset + 2, "keepdims")
    if out is not None and not (isinstance(out, ast.Constant) and out.value is None):
        return Fact("array", origin="NumPy reduction out")
    if keepdims is not None:
        if not isinstance(keepdims, ast.Constant):
            return uncertain
        if keepdims.value:
            return Fact("array", origin="NumPy reduction keepdims", ndim=rank)
    if axis is None or isinstance(axis, ast.Constant) and axis.value is None:
        return Fact("bool", origin="NumPy full reduction")
    if rank is None:
        return uncertain
    reduced = _shape_rank(axis)
    if reduced is None or isinstance(axis, ast.List):
        return uncertain
    remaining = rank - reduced
    if remaining <= 0:
        return Fact("bool", origin="NumPy full reduction")
    return Fact("array", origin="NumPy axis reduction", ndim=remaining)


class ScopeFacts:
    """Track lexical imports and straight-line assignments, never executing a factory."""

    def __init__(self):
        self.scopes = [{}]

    def bind(self, name, fact):
        self.scopes[-1][name] = fact

    def lookup(self, name):
        return next((scope[name] for scope in reversed(self.scopes) if name in scope), UNKNOWN)

    def qualified(self, node):
        if isinstance(node, ast.Attribute):
            base = self.qualified(node.value)
            return f"{base}.{node.attr}" if base else ""
        if isinstance(node, ast.Name):
            fact = self.lookup(node.id)
            if fact.role == "import":
                return fact.origin
            if not any(node.id in scope for scope in self.scopes):
                return node.id
        return ""

    def string(self, node):
        """Resolve string literals and proven constant concatenations."""
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return node.value
        if isinstance(node, ast.Name):
            return self.lookup(node.id).literal
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            left, right = self.string(node.left), self.string(node.right)
            if left is not None and right is not None and len(left) + len(right) <= 4096:
                return left + right
        return None

    def annotation(self, node):
        if isinstance(node, ast.Subscript) and self.qualified(node.value).split(".")[-1] in {"Optional", "Final", "Mapped", "ClassVar"}:
            return self.annotation(node.slice)
        if (
            isinstance(node, ast.BinOp)
            and isinstance(node.op, ast.BitOr)
            and isinstance(node.right, ast.Constant)
            and node.right.value is None
        ):
            return self.annotation(node.left)
        target = self.qualified(node)
        base_type = self.qualified(node.value) if isinstance(node, ast.Subscript) else target
        if base_type in {"sqlalchemy.ColumnElement", "sqlalchemy.Column", "sqlalchemy.orm.InstrumentedAttribute"}:
            return Fact("sql_expression", origin=base_type)
        if base_type in SQL_RESULT_TYPES:
            return Fact("sql_result", origin=base_type)
        if target in PATH_TYPES or target == "Path":
            return Fact("path", origin=target)
        if target in {"zarr.Array", "zarr.Group"}:
            return Fact("zarr_array" if target == "zarr.Array" else "group", origin=target)
        if isinstance(node, ast.Subscript) and self.qualified(node.value) in {"numpy.typing.NDArray", "numpy.ndarray"}:
            return Fact("array", origin=self.qualified(node.value))
        if target in {"numpy.ndarray", "numpy.typing.NDArray", "torch.Tensor"}:
            return Fact("tensor" if target == "torch.Tensor" else "array", origin=target)
        if target in RESOURCES:
            return Fact(RESOURCES[target], origin=target)
        if target in {"int", "float", "bytes", "bool", "str"}:
            return Fact(target, origin=target)
        return UNKNOWN

    def infer(self, node):
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            return Fact("bool", origin="logical negation")
        if isinstance(node, ast.Compare) and all(isinstance(operator, (ast.Is, ast.IsNot, ast.In, ast.NotIn)) for operator in node.ops):
            return Fact("bool", origin="identity or membership")
        if isinstance(node, (ast.AugAssign, ast.BinOp)) and isinstance(node.op, (ast.BitAnd, ast.BitOr, ast.BitXor)):
            # Integers, flags, arrays and query expressions can overload the same operators.
            left, right = (node.target, node.value) if isinstance(node, ast.AugAssign) else (node.left, node.right)
            if self.infer(left).role == "bool" and self.infer(right).role == "bool":
                return Fact("bool", origin="boolean bitwise operation")
            return UNKNOWN
        if (
            isinstance(node, ast.Compare)
            and len(node.ops) == 1
            and isinstance(node.ops[0], (ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE))
        ):
            # Membership and identity always yield scalar booleans. Rich comparisons can build expressions.
            operand = self.infer(node.left)
            if operand.role in {"sql_expression", "array", "tensor"}:
                return Fact(operand.role, origin=f"{operand.role} comparison")
        if isinstance(node, ast.Name):
            return self.lookup(node.id)
        if isinstance(node, ast.Constant):
            return Fact(type(node.value).__name__, origin="literal", literal=self.string(node))
        if isinstance(node, ast.IfExp):
            positive = self.infer(node.body)
            return positive if positive == self.infer(node.orelse) else UNKNOWN
        if isinstance(node, ast.Subscript):
            parent = self.infer(node.value)
            indices = node.slice.elts if isinstance(node.slice, ast.Tuple) else [node.slice]
            if parent.role in {"array", "tensor", "zarr_array"} and any(isinstance(index, ast.Slice) for index in indices):
                return Fact("tensor" if parent.role == "tensor" else "array", origin=f"{parent.role} slice")
        if isinstance(node, ast.BinOp):
            if isinstance(node.op, ast.Add) and (literal := self.string(node)) is not None:
                return Fact("str", origin="literal", literal=literal)
            left = self.infer(node.left)
            if left.role == "path" and isinstance(node.op, ast.Div):
                return left
            if isinstance(node.op, ast.Sub) and left.unit and left.unit == self.infer(node.right).unit:
                return left
            if left.unit and isinstance(node.right, ast.Constant):
                operator = ast.Div if isinstance(node.op, ast.FloorDiv) else type(node.op)
                if unit := UNIT_CONVERSIONS.get((operator, left.unit, node.right.value)):
                    return Fact("number", unit, f"conversion from {left.unit}")
        if isinstance(node, ast.Attribute):
            parent = self.infer(node.value)
            if node.attr in parent.mapped_columns:
                return Fact("sql_expression", origin=f"{parent.origin}.{node.attr}")
            if parent.role == "path" and node.attr == "parent":
                return parent
            if parent.role == "stat" and node.attr == "st_size":
                return Fact("int", "bytes", "stat().st_size")
            if parent.role in {"array", "tensor", "zarr_array"}:
                origin = f"{parent.role}.{node.attr}"
                if node.attr in {"shape", "dtype"}:
                    return Fact(node.attr, origin=origin)
                if node.attr == "nbytes":
                    return Fact("int", "bytes", origin)
                if node.attr == "size" and parent.role != "tensor":
                    return Fact("elements", origin=origin)
                if node.attr == "T" and parent.role != "zarr_array":
                    return parent
        if isinstance(node, ast.ListComp):
            item = self.infer(node.elt)
            if item.role:
                return Fact("list:" + item.role, origin=item.origin)
        if not isinstance(node, ast.Call):
            return UNKNOWN
        target = self.qualified(node.func)
        if target in {"sqlalchemy.select", "sqlalchemy.sql.select"}:
            return Fact("sql_select", origin=target)
        if target in {"sqlalchemy.column", "sqlalchemy.literal", "sqlalchemy.bindparam", "sqlalchemy.exists", "sqlalchemy.sql.exists"}:
            return Fact("sql_expression", origin=target)
        if target in CLOCK_UNITS:
            return Fact("number", CLOCK_UNITS[target], target)
        if target in {"open", "io.open", "builtins.open"}:
            return Fact("stream", origin=target)
        if target == "os.stat":
            return Fact("stat", origin=target)
        if target in {"zarr.open_array", "zarr.array", "zarr.create_array", "zarr.zeros", "zarr.ones"}:
            return Fact("zarr_array", origin=target)
        if target in {"zarr.open_group", "zarr.group", "zarr.create_group"}:
            return Fact("group", origin=target)
        if target in {"torch.numel", "numpy.size"}:
            return Fact("elements", origin=target)
        if target in {"torch.any", "torch.all"}:
            return Fact("tensor", origin=target)
        if target in {"numpy.any", "numpy.all"}:
            source = _argument(node, 0, "a")
            rank = self.infer(source).ndim
            return _numpy_reduction(node, rank if rank is not None else _literal_rank(source), offset=1)
        if target in {"numpy.isnan", "numpy.isinf", "numpy.isfinite"} and node.args:
            rank = self.infer(node.args[0]).ndim
            if rank is None:
                rank = _literal_rank(node.args[0])
            # A scalar input can produce a NumPy scalar rather than an array.
            return Fact("array" if rank else "numpy_mask", origin=target, ndim=rank)
        if target == "numpy.reshape" and node.args and self.infer(node.args[0]).role == "array":
            return Fact("array", origin=target, ndim=_shape_rank(_argument(node, 1, "shape")))
        if target in {"numpy.moveaxis", "numpy.swapaxes", "numpy.transpose", "torch.permute", "torch.transpose"} and node.args:
            operand = self.infer(node.args[0])
            if (operand.role, target.split(".")[0]) in {("tensor", "torch"), ("array", "numpy")}:
                return operand
        if target == "numpy.shape":
            return Fact("shape", origin=target)
        if target in {"numpy.zeros", "numpy.ones", "numpy.empty", "numpy.full"}:
            return Fact("array", origin=target, ndim=_shape_rank(_argument(node, 0, "shape")))
        if target == "numpy.arange":
            return Fact("array", origin=target, ndim=1)
        if target in {"numpy.array", "numpy.asarray"}:
            source = _argument(node, 0, "object" if target == "numpy.array" else "a")
            rank = _literal_rank(source)
            if any(keyword.arg in {"ndmin", "dtype", "like", None} for keyword in node.keywords):
                rank = None
            return Fact("array", origin=target, ndim=rank)
        if target.startswith("numpy.") and target[6:] in ARRAY_FACTORIES:
            return Fact("array", origin=target)
        if target in {"torch.tensor", "torch.from_numpy", "torch.as_tensor", "torch.zeros", "torch.ones", "torch.empty"}:
            return Fact("tensor", origin=target)
        if isinstance(node.func, ast.Attribute):
            receiver = self.infer(node.func.value)
            method = node.func.attr
            if receiver.role == "sql_select":
                if method == "exists":
                    return Fact("sql_expression", origin="Select.exists")
                if method in SELECT_METHODS:
                    return receiver
            if method in {"execute", "scalars"} and (
                receiver.role in {"session", "connection"} or (node.args and self.infer(node.args[0]).role == "sql_select")
            ):
                return Fact("sql_result", origin=method)
            if receiver.role == "sql_result":
                if method == "all":
                    return Fact("sql_rows", origin="Result.all")
                if method in {"unique", "scalars", "mappings"}:
                    return receiver
            if receiver.role == "path":
                if method in PATH_METHODS:
                    return receiver
                if method in {"stat", "lstat"}:
                    return Fact("stat", origin=method)
                if method == "read_bytes":
                    return Fact("bytes", origin="Path.read_bytes")
                if method == "open":
                    return Fact("stream", origin="Path.open")
            if receiver.role == "group" and method in {"create_array", "require_array"}:
                return Fact("zarr_array", origin=f"Group.{method}")
            if receiver.role == "group" and method in {"create_group", "require_group"}:
                return receiver
            if receiver.role in {"array", "numpy_mask", "numpy_reduction"} and method in {"all", "any"}:
                return _numpy_reduction(node, receiver.ndim, offset=0)
            if receiver.role == "array":
                if method in {"transpose", "astype", "copy", "swapaxes"}:
                    return receiver
                if method in {"ravel", "flatten"}:
                    return Fact("array", origin=method, ndim=1)
                if method == "reshape":
                    rank = _shape_rank(_argument(node, 0, "shape"))
                    if len(node.args) > 1:
                        rank = None if any(isinstance(arg, ast.Starred) for arg in node.args) else len(node.args)
                    return Fact("array", origin=method, ndim=rank)
            if receiver.role == "tensor":
                if method in {"any", "all"}:
                    return Fact("tensor", origin=f"Tensor.{method}")
                if method in {"reshape", "permute", "transpose", "contiguous", "detach", "cpu", "clone", "unsqueeze", "squeeze"}:
                    return receiver
                if method == "numpy":
                    return Fact("array", origin="Tensor.numpy")
                if method == "numel":
                    return Fact("elements", origin="Tensor.numel")
            if receiver.role == "engine" and method == "connect":
                return Fact("connection", origin="Engine.connect")
            if receiver.role in {"connection", "session"} and method in {"begin", "begin_nested"}:
                return Fact("transaction", origin=f"{receiver.role}.{method}")
            if receiver.role == "executor" and method == "submit":
                return Fact("future", origin="executor.submit")
        return self.annotation(node.func)
