"""Demand-driven previews over a trusted subset of registered Python nodes."""

from __future__ import annotations

import asyncio
from contextlib import ExitStack
from copy import deepcopy
from dataclasses import asdict, dataclass, replace
from shutil import copyfile, rmtree
from threading import Event, Lock
from weakref import WeakValueDictionary

from ...assets.fits import image_hdu, inspect_fits
from ...core.config import validate_preview_input_factor
from ...core.errors import StorageError
from ...storage.node_results import tab_node_scope
from ...storage.paths import safe_join_workspace
from .schemas import Edge
from .cache import PreviewCache, Version
from .compute import Link, Node, Planner, SkippedFrame, execute, image_members, preview_rect, revision, source_pixels
from .display import DisplayRequest, render_pixels
from .stretch import DisplayStretch
from ..registry import Registration
from ..components import RectSelector
from ..execution.batch import FrameFailure, frame_failure

__all__ = ["PreviewService", "Node", "Link", "PreviewImage"]


@dataclass(frozen=True)
class PreviewImage:
    """One selected frame, with a version token for explicit comparison."""
    slot: tuple
    version: str
    filename: str
    index: int
    count: int
    png: bytes
    view: tuple
    direction: str
    failures: tuple[FrameFailure, ...] = ()
    total: int = 1
    original: tuple[int, int] = (0, 0)
    dimensions: tuple[int, int] = (0, 0)
    curve: DisplayStretch | None = None
    target: tuple[str, str, Node] | None = None
    placement: tuple[int, int, int, int] | None = None

    @property
    def state(self):
        """Expose partial results independently of the selected frame index."""
        return "partial" if self.failures else "ready"

    @property
    def succeeded(self):
        """Report successful input members for an aggregate."""
        return self.total - len(self.failures)

    @property
    def frame_id(self):
        """Retain the original source identity across channels and parameter changes."""
        return self.slot[-1]


async def _plan_in_thread(func, *args):
    """Keep the caller's storage lease until a directory scan has really stopped."""
    task = asyncio.create_task(asyncio.to_thread(func, *args))
    try:
        return await asyncio.shield(task)
    except asyncio.CancelledError:
        await asyncio.gather(task, return_exceptions=True)
        raise


def get_preview_service(storage, previews, tab, node):
    """Use the same lifecycle and version store for the browser and the agent."""
    if storage is None:
        raise StorageError("STORAGE_NOT_OPEN")
    store = storage.node_results
    with store.lock:
        store.check_active(tab_node_scope(tab, node))
        service = getattr(store, "declared_preview", None)
        if service is None:
            entries = tuple(previews.values())
            store.declared_preview = service = PreviewService(storage, entries)
        return service


def snapshot_graph(body):
    """Preserve ordered links and distinguish them from rectangle and point controls."""
    return {key: Node(item.type, {
        name: Link(value.node, value.port) if isinstance(value, Edge) else
        tuple(Link(edge.node, edge.port) for edge in value) if isinstance(value, list) and value and isinstance(value[0], Edge) else value
        for name, value in item.inputs.items()
    }) for key, item in body.graph.items()}


class PreviewService:
    """Serve isolated preview calculations without publishing formal node results."""

    def __init__(self, storage, registrations: tuple[Registration, ...], *, memory_limit: int | None = None):
        self.storage = storage
        self.store = storage.node_results
        self.registry = {item.node_id: item for item in registrations}
        self.cache = PreviewCache(self.store, memory_limit, getattr(getattr(storage, "cache", None), "node_write", None))
        self.graphs = {}
        self.sequences = {}
        self.locks = WeakValueDictionary()
        self.pending = {}
        self.demands = {}
        if self.store.preview_retire is not None:
            raise ValueError("Use one PreviewService per node result store")
        self.store.preview_retire = self._retire

    def _retire(self, scope):
        self.cache.retire(scope)
        for tab, (nodes, binning) in list(self.graphs.items()):
            remaining = {k: v for k, v in nodes.items() if tab_node_scope(tab, k) != scope}
            if not remaining:
                del self.graphs[tab]
                self.sequences.pop(tab, None)
            elif len(remaining) != len(nodes):
                self.update(tab, remaining, binning=binning)

    def update(self, tab: str, graph: dict[str, Node], *, binning: int = 2,
               sequence: int | None = None) -> tuple[dict[str, Node], int]:
        """Replace a canvas snapshot and invalidate downstream nodes without rendering."""
        validate_preview_input_factor(binning)
        with self.store.lock:
            old, previous = self.graphs.get(tab, ({}, binning))
            if sequence is not None:
                if sequence <= self.sequences.get(tab, -1) and (previous != binning or old != graph):
                    raise StorageError("OPERATION_CANCELLED", f"Preview snapshot {sequence} superseded on {tab}")
                self.sequences[tab] = max(sequence, self.sequences.get(tab, -1))
            if tab in self.graphs and previous == binning and graph == old:
                return self.graphs[tab]
            nodes = deepcopy(graph)
            changed = {k for k in old.keys() | nodes.keys() if previous != binning or old.get(k) != nodes.get(k)}
            reset = {k for k in changed if previous != binning or k not in old or k not in nodes
                     or old[k].type != nodes[k].type}
            for k in changed - reset:
                entry = self.registry.get(nodes[k].type)
                if not entry or any(old[k].inputs.get(p.id) != nodes[k].inputs.get(p.id)
                                    for p in entry.node.inputs + entry.node.extra_inputs):
                    reset.add(k)
            while True:
                affected = {k for k, node in nodes.items()
                            if any(isinstance(edge, Link) and edge.node in changed for v in node.inputs.values()
                                   for edge in (v if isinstance(v, tuple) else (v,)))}
                reset.update(affected)
                if affected <= changed:
                    break
                changed.update(affected)
            for k in nodes.keys() - changed:
                nodes[k] = old[k]
            self.graphs[tab] = nodes, binning
            reset_scopes = {tab_node_scope(tab, k) for k in reset}
            for keys, table, role in ((changed, self.cache.current, "current"), (reset, self.cache.best, "best")):
                scopes = {tab_node_scope(tab, k) for k in keys}
                for slot in list(table):
                    if slot[0] in scopes and (slot[1] != "input" or slot[0] in reset_scopes):
                        self.cache.point(role, slot)
            return self.graphs[tab]

    def _lock(self, key):
        with self.store.lock:
            return self.locks.setdefault(key, Lock())

    def _plan(self, tab, node, port, direction, snapshot=None):
        with self.store.lock:
            self.store.check_active(tab_node_scope(tab, node))
            graph, binning = snapshot or self.graphs.get(tab, ({}, 2))
        if node not in graph or graph[node].type not in self.registry:
            raise StorageError("PREVIEW_UNAVAILABLE", f"No registered preview for {tab}/{node}")
        entry = self.registry[graph[node].type]
        fields = entry.node.inputs + entry.node.extra_inputs if direction == "input" else entry.node.outputs
        if direction not in ("input", "output") or not any(p.id == port and p.preview for p in fields):
            raise StorageError("PREVIEW_UNAVAILABLE", f"No preview for {node}/{direction}/{port}")
        planner = Planner(self.storage, self.registry, tab, graph, binning)
        return planner, image_members(planner.frames(node, port, direction))

    def inspect(self, tab: str, node: str, port: str, *, direction="output") -> int:
        """Count available source identities without evaluating the backend."""
        _, frames = self._plan(tab, node, port, direction)
        return len(frames)

    async def candidates(self, tab, node, port, snapshot):
        """List current input members without invoking the renderer or any backend."""
        def resolve():
            graph, binning = snapshot
            entry = self.registry.get(graph[node].type) if node in graph else None
            if not entry or not any(p.relative_to and p.relative_to.id == port
                                    and p.type in ("FileSelection", "FileSelections") for p in entry.node.parameters):
                raise StorageError("INVALID_REQUEST", f"No file selector for {node}/{port}")
            planner = Planner(self.storage, self.registry, tab, graph, binning)
            items = planner.frames(node, port, "input")
            return [{"id": call.frame, "name": call.name} for call, _ in items]

        return await _plan_in_thread(resolve)

    async def browse(self, tab, node, port, direction, frame, mode, linked, compare_input=None, *, snapshot=None):
        """Select a stable frame and optional input using one dependency snapshot."""
        planner, items = await _plan_in_thread(self._plan, tab, node, port, direction, snapshot)
        frames = [{"id": item.frame, "name": item.name} for item, _ in items]
        file_count = len(planner.frames(node, port, direction))
        if not items or (frame is not None and not any(item.frame == frame for item, _ in items)):
            return frames, None, None, file_count
        frame = frame or items[0][0].frame
        try:
            image, before = await self._render_pair(planner, items, tab, node, port, direction, frame, mode, linked, compare_input)
        except StorageError as exc:
            if exc.code == "OPERATION_CANCELLED":
                raise
            # Keep navigation available even if the first selected frame cannot be decoded.
            details = {**(exc.details or {}), "frames": frames, "frame": frame}
            if exc.code == "INVALID_REQUEST" and str(exc) != exc.code:
                details["preview_reason"] = str(exc)
            raise StorageError(exc.code, str(exc), details=details, diagnostic=exc.diagnostic) from exc
        return frames, image, before, file_count

    async def _render_pair(self, planner, items, tab, node, port, direction, frame, mode, linked, compare_input):
        before = None
        if compare_input and direction == "output":
            inputs = image_members(await _plan_in_thread(planner.frames, node, compare_input, "input"))
            # A group output (e.g. RGB) has no single source ID. A unique direct
            # input is unambiguous, but never select an arbitrary member of a directory.
            input_frame = inputs[0][0].frame if frame == "group" and len(inputs) == 1 else frame
            if any(item.frame == input_frame for item, _ in inputs):
                before = await self.request(tab, node, compare_input, direction="input", frame_id=input_frame,
                                            mode=mode, linked=linked, planned=(planner, inputs))
        image = await self.request(tab, node, port, direction=direction, frame_id=frame,
                                   mode=mode, linked=linked, planned=(planner, items),
                                   curve=before.curve if before else None)
        if before is not None:
            call = items[image.index][0]
            for selector in (call.entry.components if call.entry else ()):
                if (isinstance(selector, RectSelector) and selector.crop_output is not None
                        and selector.crop_output.id == port and selector.bind.relative_to.id == compare_input):
                    rect = preview_rect(call.params.get(selector.bind.id), before.original, before.dimensions, call.scope)
                    if rect[2:] != image.dimensions:
                        raise StorageError("INVALID_RESPONSE", f"{call.scope}/{port} expected crop {rect}, got {image.dimensions}")
                    # The first crop can materialize a display-only source as FITS.
                    # Its linear pixels are unchanged, but publication assigns a new ID.
                    with self.store.lock:
                        current = self.cache.current.get(before.slot)
                        if current is None or current.call.key != inputs[before.index][0].key:
                            raise StorageError("PREVIEW_STALE", f"{call.scope}/{compare_input} changed during crop")
                        before = replace(before, version=current.id)
                    image = replace(image, placement=rect)
                    break
        return image, before

    async def request(self, tab: str, node: str, port: str, *, direction="output", index: int | None = None,
                      frame_id: str | None = None, mode="normal", linked=True, region=None, size=None,
                      curve=None, planned=None) -> PreviewImage:
        """Request a view without changing another reader's frame or display mode."""
        view = DisplayRequest(mode=mode, linked=linked), tuple(region) if region else None, tuple(size) if size else None
        loop = asyncio.get_running_loop()
        with self.store.lock:
            snapshot = self.graphs.get(tab)
            if planned and (not snapshot or snapshot[0].get(node) is not planned[0].graph.get(node)):
                raise StorageError("OPERATION_CANCELLED", f"Preview changed while listing {node}/{port}")
            key = loop, id(snapshot), tab, node, port, direction, index, frame_id, view, curve
            if key not in self.pending:
                stop = Event()
                task = loop.create_task(asyncio.to_thread(
                    self._request, tab, node, port, direction, index, frame_id, view, stop, snapshot, curve, planned,
                ))
                self.pending[key] = task, stop, 0
            task, stop, readers = self.pending[key]
            self.pending[key] = task, stop, readers + 1
        try:
            image = await asyncio.shield(task)
            # A selector may share the producer's pixels but only its current selection can win.
            return replace(image, target=(tab, node, snapshot[0][node]))
        finally:
            with self.store.lock:
                _, _, readers = self.pending[key]
                if readers == 1:
                    del self.pending[key]
                    stop.set()
                else:
                    self.pending[key] = task, stop, readers - 1
            # Cancelling a to_thread task does not stop its worker. Never wait under the store lock.
            if readers == 1 and not task.done():
                await asyncio.gather(task, return_exceptions=True)

    def _request(self, tab, node, port, direction, index, frame_id, view, stop, snapshot, curve, planned):
        planner, items = planned or self._plan(tab, node, port, direction)
        if snapshot is None or snapshot[0].get(node) is not planner.graph.get(node):
            raise StorageError("OPERATION_CANCELLED", f"Preview changed before resolving {node}/{port}")
        if not items:
            raise StorageError("SOURCE_NOT_FOUND", f"Empty preview collection {node}/{port}")
        if frame_id is not None:
            if index is not None:
                raise StorageError("INVALID_REQUEST", "Choose either index or frame_id")
            index = next((i for i, (item, _) in enumerate(items) if item.frame == frame_id), -1)
        if index is None and len(items) == 1:
            index = 0
        if type(index) is not int or not 0 <= index < len(items):
            raise StorageError("SOURCE_NOT_FOUND", f"No frame {frame_id or index} for {node}/{port} ({len(items)} frames)")
        call, output = items[index]

        def checkpoint(key=None):
            with self.store.lock:
                current = self.graphs.get(tab, ({},))[0]
                cancelled = stop.is_set() and not any(not event.is_set() for event in self.demands.get(key, ()))
                if cancelled or any(current.get(k) is not planner.graph.get(k) for k, _, _ in planner.memo):
                    raise StorageError("OPERATION_CANCELLED", f"Superseded preview {tab}/{node}/{port}")
                self.store.check_active(tab_node_scope(tab, node))

        with ExitStack() as resources:
            software = getattr(self.storage, "software", None)
            if software is not None:
                resources.enter_context(software.use(
                    self.registry[planner.graph[k].type].bundle_id for k, _, _ in planner.memo
                ))
            for k in {k for k, _, _ in planner.memo}:
                resources.enter_context(self.store.use(tab_node_scope(tab, k)))
            for path in call.sources:
                if path.is_relative_to(self.store.root):
                    resources.enter_context(self.store.read_execution(path))
            checkpoint()
            with self.store.lock:
                keys = set()
                consumers = set()
                stack = [call]
                while stack:
                    dependency = stack.pop()
                    if dependency.key not in keys:
                        keys.add(dependency.key)
                        if dependency.scope in planner.sequences:
                            consumers.add(dependency.scope)
                        self.demands.setdefault(dependency.key, set()).add(stop)
                        stack.extend(c for items in dependency.inputs.values() for c, _ in items)
                resources.callback(self._release_demand, keys, stop)
            if consumers:
                def delivered_size(producer, port):
                    # Only the upstream skip policy can decide if this member is delivered.
                    with ExitStack() as reader:
                        try:
                            return self._compute(producer, port, planner.binning, reader, checkpoint).original[port]
                        except SkippedFrame:
                            return None

                planner.check_sequence_dimensions(consumers, checkpoint, delivered_size)
            if call.source:
                return self._view_source(call, output, planner.binning, index, len(items), view, checkpoint, resources, direction, curve)
            version = self._compute(call, output, planner.binning, resources, checkpoint)
            checkpoint()
            png, curve = self._render(version, output, view, checkpoint, curve)
            checkpoint()
            self._verify(call)
            return PreviewImage(version.slot(output), version.id, call.name, index, len(items), png, view, direction,
                                tuple(version.failures), sum(map(len, version.members.values())) + len(version.failures) or 1,
                                version.original[output], version.dimensions[output], curve)

    def _release_demand(self, keys, stop):
        with self.store.lock:
            for key in keys:
                self.demands[key].discard(stop)
                if not self.demands[key]:
                    del self.demands[key]

    @staticmethod
    def _verify(call):
        for path, stamp in call.sources.items():
            if revision(path) != stamp:
                raise StorageError("SOURCE_CHANGED", f"Preview source changed during computation: {path.name}")

    def _view_source(self, call, port, binning, index, count, view, checkpoint, resources, direction, curve):
        """A display-only source never requires a new FITS file."""
        with self._lock(call.key):
            slot = call.scope, "input", port, call.frame
            with self.store.lock:
                version = self.cache.current.get(slot)
                if version is None or version.call.key != call.key or version.paths and not version.valid(port):
                    version = Version(call, self.store.for_scope(call.scope).root / "preview", binning)
                self.cache.hold(version, resources)
            if (not version.paths and self.cache.get((version, port, view, None)) is None
                    and self.cache.get((version, port)) is None):
                pixels, header, version.display_ranges[port] = source_pixels(call, binning, lambda: checkpoint(call.key))
                self._dimensions(version, port, pixels)
                self.cache.put((version, port), (pixels, header), pixels.nbytes)
            with self.store.lock:
                checkpoint(call.key)
                self._verify(call)
                prior = self.cache.best.get(slot)
                if prior and prior.call.group != call.group:
                    self.cache.point("best", slot)
                if not version.paths and self.cache.current.get(slot) is not version:
                    self.cache.point("current", slot)
                    self.cache.current[slot] = version
        # Publish the shared linear frame before doing view-specific work.
        checkpoint()
        png, curve = self._render(version, port, view, checkpoint, curve)
        self._verify(call)
        checkpoint()
        return PreviewImage(slot, version.id, call.name, index, count, png, view, direction, original=version.original[port],
                            dimensions=version.dimensions[port], curve=curve)

    def _compute(self, call, port, binning, resources, check_reader):
        # Per-invocation lock, shared across output ports. A waiter rechecks after the producer exits.
        def checkpoint():
            check_reader(call.key)

        with self._lock(call.key):
            checkpoint()
            version = Version(call, self.store.for_scope(call.scope).root / "preview", binning)
            slot = version.slot(port)
            with self.store.lock:
                current = self.cache.current.get(slot)
                best = self.cache.best.get(slot)
                for hit in (current, best):
                    if hit and hit.call.key == call.key and hit.valid(port):
                        self._verify(call)
                        checkpoint()
                        self.cache.hold(hit, resources)
                        self.cache.point("current", slot, hit)
                        return hit
                self.cache.hold(version, resources)
            try:
                if call.source:
                    self._source(version, port, binning, checkpoint)
                else:
                    self._run(version, binning, check_reader)
                if port not in version.paths:
                    raise StorageError("OUTPUT_NOT_FOUND", f"Inactive preview port {call.scope}/{port}")
                self._verify(call)
                self._metadata(version, binning)
                with self.store.lock:
                    checkpoint()
                    self._verify(call)
                    self.cache.point("current", slot, version)
                    for name in version.paths:
                        prior = self.cache.best.get(version.slot(name))
                        if prior and (prior.call.group != call.group or prior.members != version.members):
                            self.cache.point("best", version.slot(name))
                return version
            except StorageError:
                raise
            except Exception as exc:
                reason = {"preview_reason": str(exc)} if isinstance(exc, ValueError) else None
                raise StorageError("PREVIEW_UNAVAILABLE", f"{call.scope}/{port} computing {call.name}: {exc}",
                                   details=reason) from exc

    def _metadata(self, version, binning):
        from astropy.io import fits

        call = version.call
        for name, path in version.paths.items():
            version.stamps[name] = revision(path)
            if not path.is_relative_to(version.directory):
                continue
            with fits.open(path, do_not_scale_image_data=True) as hdus:
                _, image = image_hdu(hdus)
                height, width = image.shape[-2:]
                version.dimensions[name] = width, height
                version.original.setdefault(name, (width, height))
                channels = image.shape[0] if len(image.shape) == 3 else 1
                version.frame_bytes[name] = max(version.stamps[name][0], 4 * width * height * channels)
            self.cache.write_json(path.parent / "meta.json", {
                "node_type": call.entry.node_id if call.entry else "source",
                "version": version.id, "bin": binning, "parameters": call.params,
                "display_range": version.display_ranges[name],
                "port": name, "frame_id": call.frame, "width": width, "height": height,
                "sources": [{"name": p.name, "revision": rev} for p, rev in call.sources.items()],
                "inputs": {k: [(c.scope, out, c.frame) for c, out in items] for k, items in call.inputs.items()},
                "members": version.members, "failures": [asdict(failure) for failure in version.failures],
            })

    @staticmethod
    def _dimensions(version, port, pixels):
        info, _ = inspect_fits(version.call.source)
        version.original[port] = info.width, info.height
        version.dimensions[port] = pixels.shape[-1], pixels.shape[-2]

    def _source(self, version, port, binning, checkpoint):
        from astropy.io import fits

        call = version.call
        with self.store.lock:
            prior = self.cache.current.get(version.slot(port))
            frame = self.cache.get((prior, port)) if prior and prior.call.key == call.key else None
        if frame:
            pixels, header = frame
            version.display_ranges[port] = prior.display_ranges[port]
        else:
            pixels, header, version.display_ranges[port] = source_pixels(call, binning, checkpoint)
        self.cache.put((version, port), (pixels, header), pixels.nbytes)
        self._dimensions(version, port, pixels)
        version.frame_bytes[port] = max(pixels.nbytes, call.sources[call.source][0] if binning == 1 else 0)
        path = call.source
        if binning != 1:
            path = safe_join_workspace(version.directory, f"input/{port}/{call.frame}/image.fit")
            path.parent.mkdir(parents=True, exist_ok=True)
            with self.cache.writing(pixels.nbytes + len(header.tostring()) + 5760):
                fits.writeto(path, pixels, header, overwrite=True)
        version.paths[port] = path

    def _run(self, version, binning, check_reader):
        call = version.call

        def checkpoint():
            check_reader(call.key)

        paths = {}
        geometry = {}
        expected_size = None
        scratch = version.directory / "inputs"
        inherited_range = None
        input_bytes = 0
        with ExitStack() as inputs:
            for field in call.entry.node.inputs + call.entry.node.extra_inputs:
                if field.id not in call.inputs:
                    continue
                items = call.inputs[field.id]
                largest = 0
                folder = field.type == "FOLDER_PATH"
                if folder:
                    members = []
                    path = safe_join_workspace(scratch, field.id)
                    path.mkdir(parents=True)
                    inputs.callback(rmtree, path)
                for upstream, output in items:
                    if folder:
                        # A folder consumer needs an exact member set. Release each producer
                        # once its private directory entry is ready instead of pinning N arrays.
                        with ExitStack() as member:
                            try:
                                data = self._compute(upstream, output, binning, member, check_reader)
                            except SkippedFrame as exc:
                                version.failures.append(exc.failure)
                                continue
                            source = data.paths[output]
                            with self.cache.writing(source.stat().st_size):
                                copyfile(source, safe_join_workspace(path, upstream.name))
                            members.append(upstream.frame)
                    else:
                        try:
                            data = self._compute(upstream, output, binning, inputs, check_reader)
                        except SkippedFrame:
                            raise
                        except StorageError as exc:
                            if not call.entry.batch or field is not call.entry.node.execution.source or not upstream.source:
                                raise
                            checkpoint()
                            raise SkippedFrame(exc, frame_failure(exc, call.name, "source", call.on_error)) from exc
                        path = data.paths[output]
                        version.members.update(data.members)
                        version.failures.extend(data.failures)
                    if call.entry.node.require_same_size:
                        width, height = data.original[output]
                        if expected_size is not None and expected_size != (width, height):
                            raise StorageError("INVALID_REQUEST", f"{call.entry.node_id}: original shape for "
                                               f"{field.id}/{upstream.name} is {width}x{height}, expected "
                                               f"{expected_size[0]}x{expected_size[1]}")
                        expected_size = width, height
                    geometry.setdefault(field.id, (data.original[output], data.dimensions[output]))
                    largest = max(largest, data.frame_bytes[output])
                    if inherited_range is None:
                        inherited_range = data.display_ranges[output]
                if folder:
                    if not members:
                        raise StorageError("OUTPUT_NOT_FOUND", f"{call.scope}/{field.id}: no successful frames of {len(items)}")
                    version.members[field.id] = tuple(members)
                paths[field.id] = str(path)
                # A merged output can contain all input planes. Count a folder as one frame.
                input_bytes += largest
            count = sum(p.generated for p in call.entry.node.outputs)
            with self.cache.writing(count * (input_bytes + 5760)):
                version.paths, version.display_ranges = execute(
                    self.storage, call, version.directory, paths, checkpoint, geometry, inherited_range or (0.0, 1.0),
                )
            sizes = {name: pair[0] for name, pair in geometry.items()}
            project = call.entry.node.output_size
            for name in version.paths:
                if project:
                    version.original[name] = project(name, sizes, call.params)
                elif sizes:
                    version.original[name] = next(iter(sizes.values()))

    def _render(self, version, port, view, checkpoint, curve=None):
        from astropy.io import fits

        request, region, size = view
        key = version, port, view, curve
        with self._lock(key):
            cached = self.cache.get(key)
            if cached:
                return cached
            frame = self.cache.get((version, port))
            if frame is None:
                with fits.open(version.paths[port], memmap=False) as hdus:
                    _, hdu = image_hdu(hdus)
                    pixels = hdu.data.astype("float32", copy=False)
                    pixels.setflags(write=False)
                    frame = pixels, hdu.header.copy()
                self.cache.put((version, port), frame, pixels.nbytes)
            # Incompatible input/output channels need independent display statistics.
            channels = frame[0].shape[0] if frame[0].ndim == 3 else 1
            if curve is not None and curve.channels != channels:
                curve = None
            image = render_pixels(*frame, version.display_ranges[port], request, checkpoint,
                                  curve=curve, region=region, size=size)
            self.cache.put(key, image, len(image[0]))
            return image

    def _check_target(self, image):
        if image.target:
            tab, node, observed = image.target
            if self.graphs.get(tab, ({},))[0].get(node) is not observed:
                raise StorageError("SOURCE_CHANGED", f"Preview target {tab}/{node} changed after rendering")

    def _current(self, image):
        self._check_target(image)
        if image.direction != "output":
            raise StorageError("INVALID_REQUEST", "Only output previews can participate in best selection")
        version = self.cache.current.get(image.slot)
        if not version or version.id != image.version or not version.valid(image.slot[2]):
            raise StorageError("SOURCE_CHANGED", f"Preview {image.version} no longer current")
        self._verify(version.call)
        return version

    def set_best(self, image: PreviewImage) -> None:
        """Promote only a readable, still-current candidate."""
        if image.direction != "output":
            raise StorageError("INVALID_REQUEST", "Cannot promote an input preview")
        with ExitStack() as resources:
            resources.enter_context(self.store.use(image.slot[0]))
            with self.store.lock:
                self._check_target(image)
                version = self.cache.current.get(image.slot)
                if not version or version.id != image.version:
                    raise StorageError("SOURCE_CHANGED", f"Candidate {image.version} was replaced")
                self.cache.hold(version, resources)
            self._hold_versions(resources, version)
            with self._lock(version.call.key):
                self._verify(version.call)
                if not version.paths:
                    binning = version.binning
                    self._source(version, image.slot[2], binning, lambda: self.store.check_active(image.slot[0]))
                    self._metadata(version, binning)
                    with self.store.lock:
                        self._current(image)
                        self.cache.current.pop(image.slot)
                        self.cache.point("current", image.slot, version)
                with self.store.lock:
                    self.store.check_active(image.slot[0])
                    self.cache.point("best", image.slot, self._current(image))

    def _best(self, image):
        current = self._current(image)
        best = self.cache.best.get(image.slot)
        if not best or best.call.group != current.call.group or best.members != current.members or not best.valid(image.slot[2]):
            raise StorageError("OUTPUT_NOT_FOUND", f"No matching baseline for {image.slot}")
        return best

    async def compare(self, image: PreviewImage) -> tuple[bytes, bytes]:
        """Return best then current using the same actual display curve."""
        return (await _plan_in_thread(self._compare, image))[:2]

    def _hold_versions(self, resources, *versions):
        """A cached comparison can render after the original request has finished."""
        software = getattr(self.storage, "software", None)
        if software is None:
            return
        pending = [version.call for version in versions]
        seen = set()
        keys = set()
        while pending:
            call = pending.pop()
            if call in seen:
                continue
            seen.add(call)
            if call.entry:
                keys.add(call.entry.bundle_id)
            pending.extend(source for inputs in call.inputs.values() for source, _ in inputs)
        resources.enter_context(software.use(keys))

    def _compare(self, image):
        scope, _, port, _ = image.slot
        with ExitStack() as resources:
            resources.enter_context(self.store.use(scope))
            with self.store.lock:
                best = self._best(image)
                current = self._current(image)
                for version in (best, current):
                    self.cache.hold(version, resources)
            self._hold_versions(resources, best, current)

            def checkpoint():
                self.store.check_active(scope)

            before, curve = self._render(best, port, image.view, checkpoint)
            after, actual = self._render(current, port, image.view, checkpoint, curve)
            if actual.channels != curve.channels:
                raise StorageError("INVALID_REQUEST", "Best and current previews have different channel counts")
            with self.store.lock:
                if best is not self._best(image):
                    raise StorageError("SOURCE_CHANGED", "Preview baseline changed during comparison")
            return before, after, best, current

    async def count_ports(self, snapshot, tab, node, ports):
        """Count only, without publishing a new graph or allocating version files."""
        def count():
            rows = []
            for item in ports:
                try:
                    _, frames = self._plan(tab, node, item["port"], item["direction"], snapshot)
                    rows.append({**item, "count": len(frames)})
                except StorageError as exc:
                    rows.append({**item, "count_error": exc.code})
            return rows

        return await _plan_in_thread(count)

    async def confirm_restore(self, snapshot, tab, node, port, frame_id, winner):
        """Re-read the winning pixels and close only this exact comparison group."""
        plan = await _plan_in_thread(self._plan, tab, node, port, "output", snapshot)
        image = await self.request(tab, node, port, frame_id=frame_id, planned=plan)
        if (image.version != winner or image.slot != (tab_node_scope(tab, node), "output", port, frame_id)):
            raise StorageError("PREVIEW_STALE")
        await _plan_in_thread(self.finish, image)

    async def observe(self, snapshot, tab, node, port, direction, compare, **view):
        """Render an explicit target without touching the browser's viewer selection."""
        planned = await _plan_in_thread(self._plan, tab, node, port, direction, snapshot)
        image = await self.request(tab, node, port, direction=direction, planned=planned, **view)
        call = planned[1][image.index][0]
        own = direction == "output" and image.slot[:3] == (tab_node_scope(tab, node), "output", port)
        meta = dict(state=image.state, index=image.index, count=image.count, frame_id=image.frame_id,
                    filename=image.filename, binning=snapshot[1], total=image.total, succeeded=image.succeeded,
                    failed=len(image.failures), failures=[asdict(f) for f in image.failures[:10]], comparable=own,
                    current=image.version, images=[])
        if not own:
            if compare:
                raise StorageError("PREVIEW_UNAVAILABLE", f"{node}/{port} only forwards pixels")
            meta["images"] = [dict(side="current", version=image.version, parameters={})]
            return meta, [image.png]
        return await _plan_in_thread(self._observed, image, call, compare, meta)

    def _observed(self, image, call, compare, meta):
        with self.store.use(image.slot[0]), self.store.lock:
            current = self._current(image)
            if call.key != current.call.key:
                raise StorageError("PREVIEW_STALE")
            try:
                best = self._best(image)
            except StorageError as exc:
                if exc.code != "OUTPUT_NOT_FOUND":
                    raise
                if compare:
                    return {**meta, "state": "baseline_required"}, []
                self.cache.point("best", image.slot, current)
                best = current
            meta["best"] = best.id
            if not compare:
                meta["images"] = [_side("current", current)]
                return meta, [image.png]
            if best is current:
                return {**meta, "state": "same_version"}, []
            _aligned(best, current, image.slot[2])
        before, after, observed, current = self._compare(image)
        if observed is not best:
            raise StorageError("PREVIEW_STALE")
        meta["images"] = [_side("best", best), _side("current", current)]
        return meta, [before, after]

    async def decide(self, snapshot, tab, node, port, frame, best, current, choice, names):
        """Validate both existing references against the live computation, without rendering."""
        return await _plan_in_thread(self._decide, snapshot, tab, node, port, frame, best, current, choice, names)

    def _decide(self, snapshot, tab, node, port, frame, best, current, choice, names):
        _, items = self._plan(tab, node, port, "output", snapshot)
        call = next((item for item, output in items if item.frame == frame and output == port), None)
        scope = tab_node_scope(tab, node)
        if call is None or call.source or call.scope != scope:
            raise StorageError("PREVIEW_UNAVAILABLE", f"No own output {node}/{port}/{frame}")
        image = PreviewImage((scope, "output", port, frame), current, call.name, 0, len(items), b"", (), "output",
                             target=(tab, node, snapshot[0][node]))
        with self.store.use(scope), self.store.lock:
            candidate = self._current(image)
            winner = self._best(image)
            if candidate.call.key != call.key or winner.id != best:
                raise StorageError("PREVIEW_STALE", f"Version pair changed for {node}/{port}/{frame}")
            if choice == "accept_current":
                _aligned(winner, candidate, port)
                winner = candidate
            if not set(names) <= {p.id for p in call.entry.node.parameters}:
                raise StorageError("INVALID_REQUEST", "Unknown tuning parameter")
            changes = {k: value for k, value in winner.call.params.items() if value != candidate.call.params.get(k)}
            if names and not changes.keys() <= set(names):
                raise StorageError("PREVIEW_STALE", "Other parameters differ from the selected result")
            if choice == "accept_current":
                self.cache.point("best", image.slot, candidate)
            if names and not changes:
                self.finish(image)
            return dict(choice=choice, best=winner.id, current=current, parameters=_side("best", winner)["parameters"]), changes

    def restore_best(self, image):
        """Return winning parameters for the caller to apply to the visible graph."""
        with self.store.lock:
            return deepcopy(self._best(image).call.params)

    def finish(self, image):
        """Require the restored winner to be current before concluding comparison."""
        with self.store.lock:
            if self._best(image).id != image.version:
                raise StorageError("INVALID_REQUEST", "Apply the winning parameters before finishing preview comparison")
            return self.restore_best(image)


def _side(side, version):
    return dict(side=side, version=version.id, parameters={
        field.id: version.call.params[field.id] for field in version.call.entry.node.parameters
    })


def _aligned(best, current, port):
    if (best.original[port] != current.original[port] or best.dimensions[port] != current.dimensions[port]
            or best.display_ranges[port] != current.display_ranges[port]
            or (best.call.entry.node.output_size and best.call.params != current.call.params)):
        raise StorageError("PREVIEW_UNAVAILABLE", f"Incompatible geometry or display range for {port}")
