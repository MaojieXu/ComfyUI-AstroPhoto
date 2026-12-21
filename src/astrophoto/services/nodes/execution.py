"""Execute a single registered operation inside the host's dependency schedule."""

from collections.abc import Callable
from contextlib import ExitStack
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from ...core.error_catalog import ErrorCode
from ...core.errors import AstroPhotoError
from ...database.repositories.assets.files import node_members
from ...node_sdk import Geometry, Input, NodeContext, Output, Parameter, Rect, RectSelector, Regions, RegionsSelector, Registration
from ...node_sdk.ports import resolve_display_range
from ...storage.media.reading import inspect
from ..media.runtime import MediaRuntime
from ..software import Program
from .preview.frames import image_size, needs_conversion, open_image, reduce_fits, working_range
from .preview.geometry import map_points, map_rect, map_regions, parse_selection
from .results import Kind, NodeResult, NodeResults, ResultInfo


@dataclass(frozen=True)
class AssetMember:
    asset_id: int
    version: int
    file_id: int


def resolve_members(media: MediaRuntime, refs: set[AssetMember]) -> dict[AssetMember, Path]:
    """Resolve once per unique member. Keep the caller's order, including repeated references."""
    with media.database.read() as session:
        rows = node_members(session, {r.asset_id for r in refs}, {r.file_id for r in refs})
        pending = {}
        for ref in refs:
            match = rows.get(ref.file_id)
            if not match or match[0].id != ref.asset_id:
                raise AstroPhotoError(ErrorCode.RESOURCE_NOT_FOUND)
            asset, row = match
            if asset.row_version != ref.version:
                raise AstroPhotoError(ErrorCode.REVISION_CONFLICT)
            if asset.media_type == "video" or row.excluded:
                raise AstroPhotoError(ErrorCode.INVALID_REQUEST)
            pending[ref] = (media.files.asset_relative_key(asset.media_type, asset.name, row.stored_filename), row.registered_fingerprint)
    paths = {}
    for ref, (key, expected) in pending.items():
        try:
            if inspect(media.files, key).as_json() != expected:
                raise ValueError("Changed member")
            paths[ref] = media.files.managed_path(key)
        except (OSError, ValueError) as error:
            raise AstroPhotoError(ErrorCode.ASSET_FILE_UNAVAILABLE) from error
    return paths


@dataclass(frozen=True)
class Publication:
    kind: Kind
    refs: tuple[NodeResult, ...]

    def output(self, port: Output) -> NodeResult | tuple[NodeResult, ...]:
        if port.kind in ("sequence", "folder"):
            return tuple(r for r in self.refs if r.port.startswith(port.id + "."))
        return next(r for r in self.refs if r.port == port.id)


def _frame_indices(results: NodeResults, refs: tuple[NodeResult | AssetMember, ...]) -> tuple[tuple[int, ...], int]:
    first = refs[0]
    if isinstance(first, NodeResult) and "." in first.port:
        prefix = first.port.rpartition(".")[0] + "."
        indices = []
        for ref in refs:
            if (
                not isinstance(ref, NodeResult)
                or (ref.node_id, ref.generation) != (first.node_id, first.generation)
                or not ref.port.startswith(prefix)
                or not ref.port[len(prefix) :].isdecimal()
            ):
                break
            indices.append(int(ref.port[len(prefix) :]))
        else:
            if len(set(indices)) == len(indices):
                return tuple(indices), max(results.info(first).frame_count, max(indices) + 1)
    return tuple(range(len(refs))), len(refs)


@dataclass(frozen=True)
class _InputFrame:
    path: Path
    kind: Kind
    info: ResultInfo
    original_path: Path | None = None

    def prepare(self, target: Path, scale: int) -> tuple[Path, Geometry, tuple[float, float] | None]:
        original = self.info.original_size
        full = self.kind == "output" or self.info.unscaled_source
        bounds = self.info.display_range
        convert = False
        if self.original_path is not None:
            current = image_size(self.path)
            return self.path, Geometry(original or current, current), bounds
        if full and original:
            current = original
        else:
            with open_image(self.path) as hdu:
                height, width = hdu.shape[-2:]
                current = (width, height)
                bounds = bounds or working_range(hdu.header)
                convert = needs_conversion(hdu.header)
        if full and (scale > 1 or convert):
            reduce_fits(self.path, target, scale)
            return target, Geometry(original or current, image_size(target)), bounds
        return self.path, Geometry(original or current, current), bounds


def _original_size(size: tuple[int, int], reference: Geometry | None) -> tuple[int, int]:
    if reference:
        if reference.current_size == size:
            return reference.original_size
        return max(1, round(size[0] / reference.scale_x)), max(1, round(size[1] / reference.scale_y))
    return size


def _output_size(path: Path, factor: int) -> tuple[int, int]:
    with open_image(path) as hdu:
        if needs_conversion(hdu.header):
            raise ValueError("Node output must be unscaled float32 FITS (BITPIX=-32)")
        height, width = hdu.shape[-2:]
        if factor == 1:
            return width, height
        original_width, original_height = hdu.header.get("APORIGW"), hdu.header.get("APORIGH")
        if type(original_width) is int and type(original_height) is int and original_width >= width and original_height >= height:
            return original_width, original_height
    return int(width) * factor, int(height) * factor


def execute_node(
    entry: Registration,
    results: NodeResults,
    canvas: int,
    node: str,
    supplied: dict[str, Any],
    preview: bool,
    interrupt: Callable[[], None] | None = None,
    media: MediaRuntime | None = None,
    readonly: bool = False,
    program: Program | None = None,
    preview_compute_factor: int = 2,
) -> Publication:
    definition = entry.node
    backend = definition.backend
    if backend is None:
        raise ValueError("Expected an image computation")
    policy = definition.execution if entry.batch else None
    batch = policy.source if policy else None
    params: dict[Input[Any] | Parameter[Any], object] = {p: supplied.get(p.id, p.default) for p in definition.parameters}
    sources: dict[Input[Any], tuple[NodeResult | AssetMember, ...]] = {}
    for field, actual in zip(definition.inputs, entry.inputs, strict=True):
        if field.optional:
            value = supplied.get(field.id)
            if value is None:
                sources[field] = ()
                continue
        else:
            value = supplied[field.id]
        refs = value if actual.kind == "sequence" else (value,)
        if (
            not isinstance(refs, tuple)
            or not refs
            or any(not isinstance(ref, AssetMember) and (not isinstance(ref, NodeResult) or ref.canvas_id != canvas) for ref in refs)
        ):
            raise ValueError("Invalid input or canvas")
        sources[field] = refs
    parameter_key = tuple(params.values())
    if entry.bundle.external:
        if program is None:
            raise ValueError("External program is not configured")
        parameter_key += (program,)
    full_key = (definition.node_id, tuple(sources.values()), parameter_key)
    key: object = full_key
    selection = supplied.get("astrophoto_frame", -1) if batch is not None and preview else -1
    if type(selection) is not int or selection < -1:
        raise ValueError("Invalid Batch trial frame")
    indices, frame_count = _frame_indices(results, sources[batch]) if batch is not None else ((0,), 1)
    if selection >= 0 and batch is not None:
        if selection not in indices:
            raise ValueError("Batch trial frame is unavailable")
        sources[batch] = (sources[batch][indices.index(selection)],)
        indices = (selection,)
        key = (definition.node_id, tuple(sources.values()), parameter_key, selection, frame_count)
    elif len(indices) != frame_count:
        raise ValueError("Complete Batch execution requires the whole input sequence")
    members_to_read = {ref for group in sources.values() for ref in group if isinstance(ref, AssetMember)}
    if members_to_read and not media:
        raise ValueError("Managed storage unavailable")
    managed = resolve_members(media, members_to_read) if members_to_read and media else {}
    scale = preview_compute_factor if preview else 1
    if scale > 1:
        key = (key, scale)
    if selection >= 0 and scale == 1:
        full = results.lookup(canvas, node, full_key, node_type=definition.node_id, formal_only=True)
        # A multi-frame receipt omits region diagnostics. A frame preview needs its own report.
        needs_report = frame_count > 1 and any(
            isinstance(control, RegionsSelector) and control.auto_filter is not None and params[control.auto_filter]
            for control in entry.components
        )
        if full and not needs_report:
            return Publication(*full)
    if readonly:
        found = results.lookup(canvas, node, full_key, node_type=definition.node_id, formal_only=True)
        if found:
            return Publication(*found)
        raise ValueError("Run the upstream image operation before previewing its files")
    hit = results.lookup(canvas, node, key, node_type=definition.node_id, formal_only=not preview)
    if hit:
        return Publication(*hit)
    kind: Kind = "preview" if preview else "output"
    missing_inputs = tuple(field for field, refs in sources.items() if not refs)
    # Only a source prepares reduced pixels. Transforms consume the delivered geometry.
    factor = scale if not any(sources.values()) else 1
    with ExitStack() as resources:
        inputs: dict[Input[Any], tuple[_InputFrame, ...]] = {}
        for field, refs in sources.items():
            input_frames = []
            for ref in refs:
                if isinstance(ref, AssetMember):
                    input_frames.append(_InputFrame(managed[ref], "output", ResultInfo()))
                else:
                    path, source_kind, info = resources.enter_context(results.acquire_with_info(ref, formal=not preview))
                    if source_kind == "output" or info.unscaled_source:
                        if interrupt:
                            interrupt()
                        convert = False
                        if info.unscaled_source or info.original_size is None:
                            with open_image(path) as hdu:
                                height, width = hdu.shape[-2:]
                                convert = needs_conversion(hdu.header)
                                info = replace(
                                    info,
                                    original_size=info.original_size or (width, height),
                                    display_range=working_range(hdu.header) or info.display_range,
                                )
                        if scale > 1 or convert:
                            working = resources.enter_context(results.acquire_reduced(ref, scale))
                            input_frames.append(_InputFrame(working, source_kind, info, original_path=path))
                            continue
                    input_frames.append(_InputFrame(path, source_kind, info))
            inputs[field] = tuple(input_frames)
        estimate = sum(frame.path.stat().st_size for frames in inputs.values() for frame in frames)
        with results.begin(canvas, node, kind, key, estimate, node_type=definition.node_id) as run:

            def checkpoint() -> None:
                if run.cancelled.is_set():
                    raise RuntimeError("Node removed")
                if interrupt:
                    interrupt()

            env = entry.bundle.external.create(program.path) if program and entry.bundle.external else entry.bundle.get_env()
            prepared: dict[Input[Any], tuple[tuple[Path, Geometry, tuple[float, float] | None], ...]] = {}
            for field, members in inputs.items():
                prepared_members = []
                for position, member in enumerate(members):
                    checkpoint()
                    prepared_members.append(member.prepare(run.work.root / f"{field.id}.{position}.fits", scale))
                prepared[field] = tuple(prepared_members)
            if policy and policy.require_same_size and len({g.original_size for _, g, _ in prepared[policy.source]}) > 1:
                raise ValueError("Batch input original dimensions differ")

            for position, index in enumerate(indices):
                checkpoint()
                values = params.copy()
                for field in missing_inputs:
                    values[field] = None
                geometry: dict[Input[Any], Geometry] = {}
                input_ranges: dict[Input[Any], tuple[float, float]] = {}
                range_sources: dict[Input[Any], Path] = {}
                for field, frames in prepared.items():
                    if not frames:
                        continue
                    current = position if field is batch else 0
                    path, geometry[field], bounds = frames[current]
                    if bounds is not None:
                        input_ranges[field] = bounds
                    if field.kind == "image":
                        original_path = inputs[field][current].original_path or inputs[field][current].path
                        if scale > 1 and path != original_path:
                            range_sources[field] = original_path
                    values[field] = tuple(p for p, _, _ in frames) if field.kind == "sequence" else path
                crops, original_regions = _geometry_parameters(entry, values, geometry)
                outputs: dict[Output, tuple[Path, ...]] = {}
                for port in definition.outputs:
                    names = (
                        [f"{port.id}.{i}" for i in range(port.members)]
                        if port.kind == "sequence"
                        else [f"{port.id}.{index}" if batch else port.id]
                    )
                    outputs[port] = tuple(run.work.output(name, name + ".fits") for name in names)
                context = NodeContext(
                    values,
                    outputs,
                    env,
                    factor,
                    checkpoint,
                    geometry=geometry,
                    input_ranges=input_ranges,
                    range_sources=range_sources,
                    original_regions=original_regions,
                )
                backend(context)
                checkpoint()
                reference = batch or next((field for field, frames in prepared.items() if frames), None)
                inherited = input_ranges.get(reference) if reference else None
                first_path = outputs[definition.outputs[0]][0]
                single_frame = len(indices) == 1
                for port, paths in outputs.items():
                    for path in paths:
                        placement, mapped = crops.get(port, (None, None))
                        size = _output_size(path, factor if placement is None else 1)
                        if placement is not None:
                            if mapped != size:
                                raise ValueError(f"Crop output {port.id} has dimensions {size}, expected {mapped}")
                            original_size = (placement[2], placement[3])
                        elif preview and port in context.output_sizes:
                            original_size = context.output_sizes[port]
                        elif factor > 1:
                            original_size = size
                        else:
                            original_size = _original_size(size, geometry.get(reference) if reference else None)
                        run.metadata[path.stem] = ResultInfo(
                            original_size,
                            resolve_display_range(port.display_range, context) or inherited,
                            placement,
                            frame_count if batch else len(paths),
                            region_report=tuple(context.region_report) if single_frame and path == first_path else (),
                            sampling_size=context.sampling_size if single_frame and path == first_path else None,
                        )
        return Publication(kind, tuple(run.ref(name) for name in run.work.ports))


def _geometry_parameters(
    entry: Registration, values: dict[Input[Any] | Parameter[Any], object], geometry: dict[Input[Any], Geometry]
) -> tuple[dict[Output, tuple[Rect, tuple[int, int]]], dict[Parameter[Any], Regions]]:
    rectangles: dict[Parameter[Any], tuple[Rect, tuple[int, int]]] = {}
    original_regions: dict[Parameter[Any], Regions] = {}
    for field in entry.node.parameters:
        relative = field.relative_to
        if relative is None:
            continue
        grid = geometry[relative]
        if field.geometry == "rect":
            rect = parse_selection("rect", values[field])
            mapped = map_rect(rect, grid) if rect is not None else None
            values[field] = mapped
            if rect is None or mapped is None:
                rectangles[field] = ((0, 0, *grid.original_size), grid.current_size)
            else:
                rectangles[field] = (rect, (mapped[2], mapped[3]))
        elif field.geometry == "points":
            points = parse_selection("points", values[field])
            values[field] = map_points(points, grid) if points is not None else None
        elif field.geometry == "regions":
            regions = parse_selection("regions", values[field])
            if regions is not None:
                original_regions[field] = regions
            values[field] = map_regions(regions, grid) if regions is not None else None
    return (
        {
            component.crop_output: rectangles[component.bind]
            for component in entry.components
            if isinstance(component, RectSelector) and component.crop_output is not None
        },
        original_regions,
    )
