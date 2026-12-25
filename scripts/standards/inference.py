"""Infer local facts from syntax without importing or executing inspected code."""

import ast
from dataclasses import dataclass

PATH_TYPES = {"pathlib.Path", "pathlib.PosixPath", "pathlib.WindowsPath", "pathlib.PurePath"}
PATH_METHODS = {"resolve", "absolute", "with_suffix", "with_name", "with_stem", "expanduser", "joinpath", "relative_to"}
ARRAY_FACTORIES = {"array", "asarray", "empty", "zeros", "ones", "full", "arange", "stack", "concatenate", "ascontiguousarray"}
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


UNKNOWN = Fact()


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
        if target in PATH_TYPES or target == "Path":
            return Fact("path", origin=target)
        if target in {"numpy.ndarray", "torch.Tensor"}:
            return Fact("array" if target == "numpy.ndarray" else "tensor", origin=target)
        if target in RESOURCES:
            return Fact(RESOURCES[target], origin=target)
        if target in {"int", "float", "bytes", "bool", "str"}:
            return Fact(target, origin=target)
        return UNKNOWN

    def infer(self, node):
        if isinstance(node, ast.Name):
            return self.lookup(node.id)
        if isinstance(node, ast.Constant):
            return Fact(type(node.value).__name__, origin="literal")
        if isinstance(node, ast.BinOp):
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
            if parent.role == "path" and node.attr == "parent":
                return parent
            if parent.role == "stat" and node.attr == "st_size":
                return Fact("int", "bytes", "stat().st_size")
            if parent.role == "array" and node.attr == "nbytes":
                return Fact("int", "bytes", "ndarray.nbytes")
        if isinstance(node, ast.ListComp):
            item = self.infer(node.elt)
            if item.role:
                return Fact("list:" + item.role, origin=item.origin)
        if not isinstance(node, ast.Call):
            return UNKNOWN
        target = self.qualified(node.func)
        if target in CLOCK_UNITS:
            return Fact("number", CLOCK_UNITS[target], target)
        if target in {"open", "io.open", "builtins.open"}:
            return Fact("stream", origin=target)
        if target == "os.stat":
            return Fact("stat", origin=target)
        if target.startswith("numpy.") and target[6:] in ARRAY_FACTORIES:
            return Fact("array", origin=target)
        if target in {"torch.tensor", "torch.from_numpy", "torch.as_tensor", "torch.zeros", "torch.ones", "torch.empty"}:
            return Fact("tensor", origin=target)
        if isinstance(node.func, ast.Attribute):
            receiver = self.infer(node.func.value)
            method = node.func.attr
            if receiver.role == "path":
                if method in PATH_METHODS:
                    return receiver
                if method in {"stat", "lstat"}:
                    return Fact("stat", origin=method)
                if method == "read_bytes":
                    return Fact("bytes", origin="Path.read_bytes")
                if method == "open":
                    return Fact("stream", origin="Path.open")
            if receiver.role == "array" and method in {"reshape", "transpose", "astype", "copy"}:
                return receiver
            if receiver.role == "executor" and method == "submit":
                return Fact("future", origin="executor.submit")
        return self.annotation(node.func)
