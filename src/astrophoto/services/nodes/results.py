"""Session-only node outputs. Hold the lock for bookkeeping, never for computation."""

from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, field, replace
from itertools import count
from pathlib import Path
from shutil import disk_usage
from threading import Condition, Event
from typing import Literal

from ...core.config.cache import CacheSettings
from ...core.logging import fallback
from ...core.paths import checked_path
from ...node_sdk.context import RegionReport
from ...storage.cache import remove
from ...storage.media import FileIdentity
from ...storage.media.reading import fingerprint_authorized_source
from ...storage.node_results import Work

Kind = Literal["output", "preview"]


@dataclass(frozen=True, slots=True)
class NodeResult:
    canvas_id: int
    node_id: str
    generation: int
    port: str


@dataclass(frozen=True, slots=True)
class SourceFile:
    path: Path
    identity: FileIdentity
    managed: bool = False

    def read_path(self) -> Path:
        path = checked_path(self.path)
        if fingerprint_authorized_source(path, single_link=self.managed) != self.identity:
            raise ValueError("Node source changed. Refresh the source.")
        return path


@dataclass(frozen=True, slots=True)
class ResultInfo:
    original_size: tuple[int, int] | None = None
    display_range: tuple[float, float] | None = None
    placement: tuple[int, int, int, int] | None = None
    frame_count: int = 1
    name: str | None = None
    origin: Path | NodeResult | None = None
    unscaled_source: bool = False
    region_report: tuple[RegionReport, ...] = ()
    sampling_size: tuple[int, int] | None = None


@dataclass
class Run:
    work: Work
    canvas_id: int
    node_id: str
    generation: int
    cancelled: Event
    metadata: dict[str, ResultInfo] = field(default_factory=dict)

    def ref(self, port: str) -> NodeResult:
        return NodeResult(self.canvas_id, self.node_id, self.generation, port)


@dataclass
class _Version:
    generation: int
    ports: dict[str, str]
    size: int
    inputs: object
    metadata: dict[str, ResultInfo]
    readers: int = 0
    references: dict[str, SourceFile | NodeResult] = field(default_factory=dict)


@dataclass
class _Node:
    path: Path
    node_type: str
    current: dict[Kind, _Version] = field(default_factory=dict)
    stamps: dict[Kind, tuple[object, int]] = field(default_factory=dict)
    writers: set[Kind] = field(default_factory=set)
    users: int = 0
    retiring: bool = False
    cancelled: Event = field(default_factory=Event)

    def directory(self, kind: Kind, version: _Version) -> Path:
        return self.path / kind / str(version.generation)


class NodeResults:
    def __init__(self, settings: CacheSettings):
        self.settings = settings
        self.lock = Condition()
        self._numbers = count(1)
        self.nodes: dict[tuple[int, str], _Node] = {}
        self.used = 0
        self._reserved = 0

    def attach(self, canvas: int, node: str, path: Path, node_type: str) -> None:
        state = self.nodes.setdefault((canvas, node), _Node(path, node_type))
        state.path = path

    def drain(self, canvas: int, keep: dict[str, str], moving: set[str]) -> None:
        """Called under the condition by the serialized directory reconciler."""
        waiting = []
        retired = []
        for key, state in list(self.nodes.items()):
            if key[0] != canvas:
                continue
            if keep.get(key[1]) != state.node_type:
                state.retiring = True
                state.cancelled.set()
                del self.nodes[key]
                retired.append(state)
                waiting.append(state)
            elif key[1] in moving:
                state.retiring = True
                waiting.append(state)
        self.lock.wait_for(lambda: all(not state.users for state in waiting))
        for state in retired:
            self.used -= sum(item.size for item in state.current.values())
        for state in waiting:
            state.retiring = False

    def _node(self, canvas: int, node: str, expected_type: str | None = None) -> _Node:
        state = self.nodes.get((canvas, node))
        if not state or state.retiring:
            raise RuntimeError("Cache node is unavailable")
        if expected_type is not None and state.node_type != expected_type:
            raise RuntimeError("Cache node type changed")
        return state

    def _drop(self, state: _Node, kind: Kind, version: _Version) -> None:
        try:
            if version.ports:
                remove(state.directory(kind, version))
        except (OSError, ValueError) as error:
            fallback(f"stage=retire_result exception={type(error).__name__}")
        else:
            self.used -= version.size
        if state.current.get(kind) is version:
            del state.current[kind]
            state.stamps.pop(kind, None)

    def _capacity(self, state: _Node, required: int, *, staged: bool = False) -> None:
        limit = self.settings.cache_limit_bytes
        needed = required + self._reserved
        available = disk_usage(state.path).free - self.settings.minimum_free_bytes
        if limit:
            available = min(available + (required if staged else 0), limit - self.used)
        elif staged:
            available += required
        if available >= needed:
            return
        for candidate in self.nodes.values():
            preview = candidate.current.get("preview")
            # An output writer may reclaim its own idle preview even after staging.
            if preview and not preview.readers and "preview" not in candidate.writers:
                before = self.used
                self._drop(candidate, "preview", preview)
                available += before - self.used
                if available >= needed:
                    return
        raise OSError(f"Insufficient cache space: need {needed} bytes, available {available} bytes")

    def fingerprint(self, canvas: int, node: str, kind: Kind, inputs: object, *, node_type: str) -> int:
        with self.lock:
            state = self._node(canvas, node, node_type)
            # A trial can have returned a formal reference. Invalidate it if that file disappeared.
            candidates: tuple[Kind, ...] = ("output", "preview") if kind == "preview" else ("output",)
            for candidate in candidates:
                item = state.current.get(candidate)
                if item and not all(checked_path(state.directory(candidate, item) / file).is_file() for file in item.ports.values()):
                    state.stamps.pop(kind, None)
                    break
            stamp = state.stamps.get(kind)
            if stamp is None or stamp[0] != inputs:
                stamp = state.stamps[kind] = (inputs, next(self._numbers))
            return stamp[1]

    @contextmanager
    def begin(self, canvas: int, node: str, kind: Kind, inputs: object, expected_bytes: int, *, node_type: str) -> Iterator[Run]:
        with self.lock:
            state = self._node(canvas, node, node_type)
            if kind in state.writers:
                raise RuntimeError("Node already running")
            self._capacity(state, expected_bytes)
            generation = next(self._numbers)
            work = Work(checked_path(state.path / "temp" / str(generation)))
            work.root.mkdir(parents=True)
            state.writers.add(kind)
            state.users += 1
            self._reserved += expected_bytes
        try:
            run = Run(work, canvas, node, generation, state.cancelled)
            yield run
            size = work.size()
            with self.lock:
                if self.nodes.get((canvas, node)) is not state:
                    raise RuntimeError("Node removed during calculation")
                self._reserved -= expected_bytes
                expected_bytes = 0
                self._capacity(state, size, staged=True)
                item = _Version(generation, work.ports.copy(), size, inputs, run.metadata.copy())
                work.publish(state.directory(kind, item))
                old = state.current.get(kind)
                state.current[kind] = item
                if kind == "output":
                    state.stamps.pop("preview", None)
                self.used += size
                if old and not old.readers:
                    self._drop(state, kind, old)
        finally:
            with self.lock:
                self._reserved -= expected_bytes
                state.writers.remove(kind)
                try:
                    work.clean()
                except (ValueError, OSError) as error:
                    fallback(f"stage=clean_work exception={type(error).__name__}")
                self._release(state)

    def _release(self, state: _Node) -> None:
        state.users -= 1
        self.lock.notify_all()

    def publish_references(
        self,
        canvas: int,
        node: str,
        kind: Kind,
        references: dict[str, SourceFile | NodeResult],
        metadata: dict[str, ResultInfo],
        *,
        node_type: str,
    ) -> tuple[Kind, tuple[NodeResult, ...]]:
        with self.lock:
            state = self._node(canvas, node, node_type)
            for candidate in ("output", "preview") if kind == "preview" else ("output",):
                saved = state.current.get(candidate)
                if saved and saved.references == references:
                    return candidate, tuple(NodeResult(canvas, node, saved.generation, port) for port in references)
            generation = next(self._numbers)
            previous = state.current.get(kind)
            state.current[kind] = _Version(generation, {}, 0, None, metadata, references=references.copy())
            if previous and not previous.readers:
                self._drop(state, kind, previous)
            return kind, tuple(NodeResult(canvas, node, generation, port) for port in references)

    def is_formal(self, ref: NodeResult) -> bool:
        with self.lock:
            item = self._node(ref.canvas_id, ref.node_id).current.get("output")
            return item is not None and item.generation == ref.generation

    @staticmethod
    def _published(state: _Node, ref: NodeResult, *, formal: bool = False) -> tuple[Kind, _Version, Path | SourceFile | NodeResult]:
        for kind, item in state.current.items():
            if item.generation == ref.generation and (not formal or kind == "output"):
                if ref.port in item.references:
                    return kind, item, item.references[ref.port]
                relative = item.ports.get(ref.port)
                if relative is None:
                    raise KeyError(ref.port)
                return kind, item, checked_path(state.directory(kind, item) / relative)
        raise RuntimeError("Stale or incompatible result")

    def describe(self, canvas: int, node: str, generation: int, port: str) -> tuple[NodeResult, Kind]:
        ref = NodeResult(canvas, node, generation, port)
        with self.acquire_with_info(ref, formal=False) as (_, kind, _):
            pass
            return ref, kind

    def info(self, ref: NodeResult) -> ResultInfo:
        with self.lock:
            _, item, _ = self._published(self._node(ref.canvas_id, ref.node_id), ref)
            return item.metadata.get(ref.port, ResultInfo())

    def origin(self, ref: NodeResult) -> Path | NodeResult:
        with self.lock:
            _, item, source = self._published(self._node(ref.canvas_id, ref.node_id), ref)
            info = item.metadata.get(ref.port)
            if info and info.origin is not None:
                return info.origin
            if isinstance(source, SourceFile):
                return source.path
            return self.origin(source) if isinstance(source, NodeResult) else ref

    def member_names(self, ref: NodeResult) -> list[str]:
        with self.lock:
            _, item, _ = self._published(self._node(ref.canvas_id, ref.node_id), ref)
            stem, sep, _ = ref.port.rpartition(".")
            if not sep:
                return [item.metadata.get(ref.port, ResultInfo()).name or ref.port]
            return [info.name or key + ".fits" for key, info in item.metadata.items() if key.startswith(stem + ".")]

    def lookup(
        self, canvas: int, node: str, inputs: object, *, node_type: str, formal_only: bool
    ) -> tuple[Kind, tuple[NodeResult, ...]] | None:
        """Resolve a complete publication, including ordered sequence members."""
        with self.lock:
            state = self._node(canvas, node, node_type)
            kinds: tuple[Kind, ...] = ("output",) if formal_only else ("output", "preview")
            for kind in kinds:
                item = state.current.get(kind)
                if (
                    item
                    and item.inputs == inputs
                    and all(checked_path(state.directory(kind, item) / file).is_file() for file in item.ports.values())
                ):
                    return kind, tuple(NodeResult(canvas, node, item.generation, key) for key in item.ports)
            return None

    def view(self, canvas: int, node: str, inputs: object, port: str, *, node_type: str, formal_only: bool = False) -> NodeResult | None:
        """Prefer matching full-resolution results. Looking never starts a calculation."""
        with self.lock:
            state = self._node(canvas, node, node_type)
            kinds: tuple[Kind, ...] = ("output",) if formal_only else ("output", "preview")
            for kind in kinds:
                item = state.current.get(kind)
                if item and item.inputs == inputs and port in item.ports:
                    path = state.directory(kind, item) / item.ports[port]
                    if checked_path(path).is_file():
                        return NodeResult(canvas, node, item.generation, port)
            return None

    @contextmanager
    def acquire(self, ref: NodeResult, *, formal: bool = True) -> Iterator[Path]:
        with self.acquire_with_info(ref, formal=formal) as (path, _, _):
            yield path

    @contextmanager
    def acquire_with_info(self, ref: NodeResult, *, formal: bool = True) -> Iterator[tuple[Path, Kind, ResultInfo]]:
        with ExitStack() as leases:
            with self.lock:
                state = self._node(ref.canvas_id, ref.node_id)
                kind, item, value = self._published(state, ref, formal=formal)
                info = item.metadata.get(ref.port, ResultInfo())
                if isinstance(value, NodeResult):
                    path, _, inherited = leases.enter_context(self.acquire_with_info(value, formal=formal))
                    info = replace(inherited, frame_count=info.frame_count, name=info.name)
                elif isinstance(value, SourceFile):
                    path = value.read_path()
                    info = replace(info, unscaled_source=True)
                else:
                    path = value
                    if not path.is_file():
                        raise FileNotFoundError("Missing node output")
                item.readers += 1
                state.users += 1
            try:
                yield path, kind, info
            finally:
                with self.lock:
                    item.readers -= 1
                    if not item.readers and state.current.get(kind) is not item:
                        self._drop(state, kind, item)
                    self._release(state)
