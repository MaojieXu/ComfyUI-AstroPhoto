"""Session-only node outputs. Hold the lock for bookkeeping, never for computation."""

from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, field, replace
from itertools import count
from pathlib import Path
from shutil import disk_usage
from threading import Condition, Event
from typing import Literal

from ...core.config.system import RuntimeCacheSettings
from ...core.filesystem.paths import resolve_checked_path
from ...core.logging import write_fallback_message
from ...nodes import Registration
from ...nodes.context import RegionReport
from ...storage.media import MediaFileIdentity
from ...storage.media.reading import read_authorized_source_identity
from ...storage.nodes.cache import remove_cache_tree
from ...storage.nodes.results import NodeResultStageStore, NodeWorkingFileStore
from .preview.frames import WorkingFrame, convert_fits, inspect_input

Kind = Literal["output", "preview"]


@dataclass(frozen=True, slots=True)
class NodeResult:
    canvas_id: int
    node_id: str
    generation: int
    port: str


@dataclass(frozen=True, slots=True)
class ImageTrial:
    entry: Registration
    source: NodeResult
    parameters: dict[str, float | int | bool]


@dataclass(frozen=True, slots=True)
class SourceFile:
    path: Path
    identity: MediaFileIdentity
    managed: bool = False

    def read_path(self) -> Path:
        path = resolve_checked_path(self.path)
        if read_authorized_source_identity(path, is_single_link_required=self.managed) != self.identity:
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
    work: NodeResultStageStore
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
    tensor: object | None = field(default=None, repr=False, compare=False)
    references: dict[str, SourceFile | NodeResult] = field(default_factory=dict)
    working: dict[str, "_Working"] = field(default_factory=dict, repr=False)

    @property
    def working_size(self) -> int:
        return sum(item.size for item in self.working.values())


@dataclass
class _Working:
    size: int
    readers: int = 0
    stale: bool = False


@dataclass(frozen=True)
class _SourceLease:
    path: Path
    kind: Kind
    leaf_kind: Kind
    info: ResultInfo
    state: "_Node"
    version: _Version
    ref: NodeResult
    source: SourceFile | None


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

    @property
    def disk(self) -> NodeWorkingFileStore:
        return NodeWorkingFileStore(self.path)


class NodeResults:
    def __init__(self, settings: RuntimeCacheSettings):
        from .preview.frames import DisplayCache

        self.display_cache = DisplayCache()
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
            for version in state.current.values():
                if version.tensor is not None:
                    self.display_cache.discard(version.generation)
            self.used -= sum(item.size + item.working_size for item in state.current.values())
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
                remove_cache_tree(state.path, state.directory(kind, version))
        except (OSError, ValueError) as error:
            write_fallback_message(f"stage=retire_result exception={type(error).__name__}")
        else:
            self.used -= version.size
        if version.tensor is not None:
            self.display_cache.discard(version.generation)
        if state.current.get(kind) is version:
            del state.current[kind]
            state.stamps.pop(kind, None)
        self._invalidate_working(state, version)

    def _invalidate_working(self, state: _Node, version: _Version) -> None:
        for key, entry in list(version.working.items()):
            entry.stale = True
            if not entry.readers:
                self._remove_working(state, version, key, entry)

    def _remove_working(self, state: _Node, version: _Version, key: str, entry: _Working) -> None:
        if version.working.get(key) is not entry:
            return
        if entry.readers:
            return
        try:
            state.disk.remove_working_file(version.generation, key)
        except (OSError, ValueError) as error:
            write_fallback_message(f"stage=retire_working exception={type(error).__name__}")
            return
        if version.working.get(key) is entry:
            del version.working[key]
        self.used -= entry.size

    def _evict_working(self) -> Iterator[int]:
        for candidate in self.nodes.values():
            for version in candidate.current.values():
                for key, entry in list(version.working.items()):
                    if entry.readers:
                        continue
                    before = self.used
                    self._remove_working(candidate, version, key, entry)
                    yield before - self.used

    def _capacity(self, state: _Node, required: int, *, staged: bool = False) -> None:
        limit = self.settings.cache_limit_bytes
        # Free space already reflects staged files, including other writers' bytes.
        # Reservations still count against the logical cache limit until publication.
        available = disk_usage(state.path).free - self.settings.minimum_free_bytes
        available += required if staged else -self._reserved
        if limit:
            available = min(available, limit - self.used - self._reserved)
        if available >= required:
            return
        for candidate in self.nodes.values():
            preview = candidate.current.get("preview")
            # An output writer may reclaim its own idle preview even after staging.
            if preview and not preview.readers and "preview" not in candidate.writers:
                before = self.used
                self._drop(candidate, "preview", preview)
                available += before - self.used
                if available >= required:
                    return
        for freed in self._evict_working():
            available += freed
            if available >= required:
                return
        raise OSError(f"Insufficient cache space: need {required} bytes, available {available} bytes")

    def fingerprint(self, canvas: int, node: str, kind: Kind, inputs: object, *, node_type: str) -> int:
        with self.lock:
            state = self._node(canvas, node, node_type)
            # A trial can have returned a formal reference. Invalidate it if that file disappeared.
            candidates: tuple[Kind, ...] = ("output", "preview") if kind == "preview" else ("output",)
            for candidate in candidates:
                item = state.current.get(candidate)
                if item and not all(
                    resolve_checked_path(state.directory(candidate, item) / file).is_file() for file in item.ports.values()
                ):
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
            work = NodeResultStageStore(state.path, resolve_checked_path(state.path / "temp" / str(generation)))
            work.stage_directory_path.mkdir(parents=True)
            state.writers.add(kind)
            state.users += 1
            self._reserved += expected_bytes
        try:
            run = Run(work, canvas, node, generation, state.cancelled)
            yield run
            size = work.measure_staged_output_bytes()
            with self.lock:
                if self.nodes.get((canvas, node)) is not state:
                    raise RuntimeError("Node removed during calculation")
                self._reserved -= expected_bytes
                expected_bytes = 0
                self._capacity(state, size, staged=True)
                item = _Version(generation, work.port_relative_file_keys.copy(), size, inputs, run.metadata.copy())
                work.publish_staged_outputs(state.directory(kind, item))
                old = state.current.get(kind)
                state.current[kind] = item
                if kind == "output":
                    state.stamps.pop("preview", None)
                self.used += size
                if old:
                    self._invalidate_working(state, old)
                    if not old.readers:
                        self._drop(state, kind, old)
        finally:
            with self.lock:
                self._reserved -= expected_bytes
                state.writers.remove(kind)
                try:
                    work.remove_staged_outputs()
                except (ValueError, OSError) as error:
                    write_fallback_message(f"stage=clean_work exception={type(error).__name__}")
                self._release(state)

    @contextmanager
    def image_writer(self, canvas: int, node: str, kind: Kind, node_type: str):
        with self.lock:
            state = self._node(canvas, node, node_type)
            if kind in state.writers:
                raise RuntimeError("Node already running")
            state.writers.add(kind)
            state.users += 1

        def publish(
            port: str, tensor: object, info: ResultInfo, parent: NodeResult | None, *, trial: ImageTrial | None = None
        ) -> NodeResult:
            with self.lock:
                if self._node(canvas, node, node_type) is not state or state.cancelled.is_set():
                    raise RuntimeError("Node removed during calculation")
                if parent:
                    self._published(self._node(canvas, parent.node_id), parent, formal=kind == "output")
                generation = next(self._numbers)
                previous = state.current.get(kind)
                if previous is not None and previous.tensor is not None:
                    self.display_cache.discard(previous.generation)
                state.current[kind] = _Version(generation, {}, 0, trial, {port: info}, tensor=tensor)
                if kind == "output":
                    state.stamps.pop("preview", None)
                return NodeResult(canvas, node, generation, port)

        try:
            yield state.cancelled, publish
        finally:
            with self.lock:
                state.writers.remove(kind)
                self._release(state)

    def image_trial(self, ref: NodeResult) -> ImageTrial:
        with self.lock:
            _, item, _ = self._published(self._node(ref.canvas_id, ref.node_id), ref)
            if not isinstance(item.inputs, ImageTrial):
                raise ValueError("PREVIEW_UNSUPPORTED")
            source = item.inputs.source
            self._published(self._node(ref.canvas_id, source.node_id), source)
            return item.inputs

    def image_ref(self, canvas: int, node: str, slot: int, tensor: object, *, formal: bool) -> NodeResult:
        with self.lock:
            for kind, item in self._node(canvas, node).current.items():
                if slot == 0 and tensor is not None and item.tensor is tensor and (not formal or kind == "output"):
                    return NodeResult(canvas, node, item.generation, next(iter(item.metadata)))
        raise RuntimeError("Stale IMAGE publication")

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
            if previous:
                self._invalidate_working(state, previous)
                if not previous.readers:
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
                if item.tensor is not None and ref.port in item.metadata:
                    return kind, item, ref
                if ref.port in item.references:
                    return kind, item, item.references[ref.port]
                relative = item.ports.get(ref.port)
                if relative is None:
                    raise KeyError(ref.port)
                return kind, item, resolve_checked_path(state.directory(kind, item) / relative)
        raise RuntimeError("Stale or incompatible result")

    def describe(self, canvas: int, node: str, generation: int, port: str) -> tuple[NodeResult, Kind]:
        ref = NodeResult(canvas, node, generation, port)
        with self.observe_image(ref) as (_, kind, _):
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
            return self.origin(source) if isinstance(source, NodeResult) and source != ref else ref

    @contextmanager
    def observe_image(self, ref: NodeResult):
        from .preview.frames import MatrixFrame

        with self.lock:
            state = self._node(ref.canvas_id, ref.node_id)
            kind, item, _ = self._published(state, ref)
            if item.tensor is not None:
                state.users += 1
        if item.tensor is None:
            with self.acquire_with_info(ref, formal=False) as value:
                yield value
            return
        try:
            yield MatrixFrame(item.tensor, self.display_cache, item.generation), kind, item.metadata[ref.port]
        finally:
            with self.lock:
                if state.current.get(kind) is not item:
                    self.display_cache.discard(item.generation)
                self._release(state)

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
                    and all(resolve_checked_path(state.directory(kind, item) / file).is_file() for file in item.ports.values())
                ):
                    return kind, tuple(NodeResult(canvas, node, item.generation, key) for key in item.ports)
            return None

    def view(self, canvas: int, node: str, inputs: object, port: str, *, node_type: str, formal_only: bool = False) -> NodeResult | None:
        """Prefer matching formal results. Looking never starts a calculation."""
        with self.lock:
            state = self._node(canvas, node, node_type)
            kinds: tuple[Kind, ...] = ("output",) if formal_only else ("output", "preview")
            for kind in kinds:
                item = state.current.get(kind)
                if item and item.inputs == inputs and port in item.ports:
                    path = state.directory(kind, item) / item.ports[port]
                    if resolve_checked_path(path).is_file():
                        return NodeResult(canvas, node, item.generation, port)
            return None

    @contextmanager
    def acquire(self, ref: NodeResult, *, formal: bool = True) -> Iterator[Path]:
        with self.acquire_with_info(ref, formal=formal) as (path, _, _):
            yield path

    def _leaf(self, ref: NodeResult, *, formal: bool = False) -> tuple[_Node, Kind, _Version, NodeResult, SourceFile | None]:
        seen: set[NodeResult] = set()
        while True:
            if ref in seen:
                raise RuntimeError("Node reference cycle")
            seen.add(ref)
            state = self._node(ref.canvas_id, ref.node_id)
            kind, item, value = self._published(state, ref, formal=formal)
            if item.tensor is not None:
                raise ValueError("Native IMAGE has no file path")
            if not isinstance(value, NodeResult):
                return state, kind, item, ref, value if isinstance(value, SourceFile) else None
            ref = value

    @contextmanager
    def _acquire_source(self, ref: NodeResult, *, formal: bool) -> Iterator[_SourceLease]:
        leases: list[tuple[_Node, Kind, _Version]] = []
        with self.lock:
            chain: list[tuple[_Node, Kind, _Version, NodeResult, ResultInfo]] = []
            current = ref
            seen: set[NodeResult] = set()
            while True:
                if current in seen:
                    raise RuntimeError("Node reference cycle")
                seen.add(current)
                state = self._node(current.canvas_id, current.node_id)
                kind, item, value = self._published(state, current, formal=formal)
                if item.tensor is not None:
                    raise ValueError("Native IMAGE has no file path")
                local = item.metadata.get(current.port, ResultInfo())
                chain.append((state, kind, item, current, local))
                if isinstance(value, NodeResult):
                    current = value
                    continue
                if isinstance(value, SourceFile):
                    path = value.read_path()
                    info = replace(local, unscaled_source=True)
                    source = value
                else:
                    path = value
                    if not path.is_file():
                        raise FileNotFoundError("Missing node output")
                    info = local
                    source = None
                break
            for _, _, _, _, outer in reversed(chain[:-1]):
                info = replace(info, frame_count=outer.frame_count, name=outer.name)
            for node, node_kind, version, _, _ in chain:
                version.readers += 1
                node.users += 1
                leases.append((node, node_kind, version))
            leaf_state, leaf_kind, leaf_version, leaf_ref, _ = chain[-1]
        try:
            yield _SourceLease(
                path=path,
                kind=chain[0][1],
                leaf_kind=leaf_kind,
                info=info,
                state=leaf_state,
                version=leaf_version,
                ref=leaf_ref,
                source=source,
            )
        finally:
            with self.lock:
                for node, node_kind, version in reversed(leases):
                    version.readers -= 1
                    if not version.readers and node.current.get(node_kind) is not version:
                        self._drop(node, node_kind, version)
                    self._release(node)

    @contextmanager
    def acquire_with_info(self, ref: NodeResult, *, formal: bool = True) -> Iterator[tuple[Path, Kind, ResultInfo]]:
        with self._acquire_source(ref, formal=formal) as source:
            yield source.path, source.kind, source.info

    def _working_file(self, source: _SourceLease) -> tuple[Path, _Working] | None:
        """Check and pin a conversion under the cache lock, also after a concurrent write."""
        key = source.ref.port
        entry = source.version.working.get(key)
        if entry is None:
            return None
        path = source.state.disk.resolve_working_file_path(source.version.generation, key)
        if not entry.stale and path.is_file():
            entry.readers += 1
            return path, entry
        if entry.readers:
            raise RuntimeError("Working file unavailable during read")
        self._remove_working(source.state, source.version, key, entry)
        return None

    @contextmanager
    def acquire_working(
        self, ref: NodeResult, *, formal: bool = True, interrupt: Callable[[], None] | None = None
    ) -> Iterator[WorkingFrame]:
        """Lease the full reference chain and any decoded file for the same lifetime."""
        with ExitStack() as stack:
            try:
                source = stack.enter_context(self._acquire_source(ref, formal=formal))
            except (OSError, ValueError):
                self._invalidate_working_ref(ref)
                raise
            info = source.info
            if not info.unscaled_source and info.original_size is not None:
                yield WorkingFrame(source.path, info.original_size, info.display_range)
                return
            frame, estimate = inspect_input(source.path)
            if not estimate:
                yield frame
                return
            key = source.ref.port
            with self.lock:
                cached = self._working_file(source)
                if not cached:
                    self._capacity(source.state, estimate)
                    stage = source.state.disk.allocate_working_stage_path(next(self._numbers))
                    self._reserved += estimate
            if cached:
                path, entry = cached
                stack.callback(self._release_working, source, key, entry)
                yield frame._replace(path=path)
                return

            try:
                convert_fits(source.path, stage)
                if interrupt:
                    interrupt()
                if source.source is not None:
                    source.source.read_path()
                size = stage.stat().st_size
                with self.lock:
                    self._reserved -= estimate
                    estimate = 0
                    if self.nodes.get((source.ref.canvas_id, source.ref.node_id)) is not source.state:
                        raise RuntimeError("Node removed during calculation")
                    cached = self._working_file(source)
                    if cached:
                        path, entry = cached
                    else:
                        self._capacity(source.state, size, staged=True)
                        path = source.state.disk.publish_working_file(stage, source.version.generation, key)
                        entry = _Working(size, readers=1)
                        source.version.working[key] = entry
                        entry.stale = source.state.current.get(source.leaf_kind) is not source.version
                        self.used += size
                    stack.callback(self._release_working, source, key, entry)
            finally:
                with self.lock:
                    self._reserved -= estimate
                    source.state.disk.remove_working_stage(stage)
            yield frame._replace(path=path)

    def _invalidate_working_ref(self, ref: NodeResult) -> None:
        with self.lock:
            try:
                state, _, version, leaf, _ = self._leaf(ref, formal=False)
            except (KeyError, OSError, RuntimeError, ValueError):
                return
            entry = version.working.get(leaf.port)
            if entry is not None:
                entry.stale = True
                if not entry.readers:
                    self._remove_working(state, version, leaf.port, entry)

    def _release_working(self, source: _SourceLease, key: str, entry: _Working) -> None:
        with self.lock:
            entry.readers -= 1
            if entry.stale and not entry.readers:
                self._remove_working(source.state, source.version, key, entry)
