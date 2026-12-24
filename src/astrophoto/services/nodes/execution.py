"""Execute a single registered operation inside the host's dependency schedule."""

from collections.abc import Callable
from contextlib import ExitStack
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ...core.errors.catalog import ApplicationErrorCode
from ...core.errors.exceptions import AstroPhotoError
from ...database.repositories.assets.files import load_node_file_members
from ...nodes import Input, NodeContext, Output, Parameter, Rect, RectSelector, RegionsSelector, Registration
from ...nodes.declarations.ports import resolve_display_range
from ...storage.media.reading import read_managed_file_identity
from ..media.runtime import MediaRuntime
from ..software import Program
from .preview.frames import WorkingFrame, convert_fits, inspect_input, needs_conversion, open_image
from .preview.geometry import check_rect, parse_selection
from .results import Kind, NodeResult, NodeResults, ResultInfo


@dataclass(frozen=True)
class AssetMember:
    asset_id: int
    version: int
    file_id: int


def resolve_members(media: MediaRuntime, refs: set[AssetMember]) -> dict[AssetMember, Path]:
    """Resolve once per unique member. Keep the caller's order, including repeated references."""
    with media.database.open_read_session() as session:
        rows = load_node_file_members(session, {r.asset_id for r in refs}, {r.file_id for r in refs})
        pending = {}
        for ref in refs:
            match = rows.get(ref.file_id)
            if not match or match[0].media_asset_id != ref.asset_id:
                raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
            asset, row = match
            if asset.asset_row_version != ref.version:
                raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
            if asset.asset_media_type == "video" or row.is_file_excluded:
                raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST)
            pending[ref] = (
                media.files.build_asset_relative_key(asset.asset_media_type, asset.media_asset_name, row.managed_file_stored_filename),
                row.managed_file_registered_fingerprint,
            )
    paths = {}
    for ref, (key, expected) in pending.items():
        try:
            if read_managed_file_identity(media.files, key).encode_file_identity() != expected:
                raise ValueError("Changed member")
            paths[ref] = media.files.resolve_managed_file_path(key)
        except (OSError, ValueError) as error:
            raise AstroPhotoError(ApplicationErrorCode.ASSET_FILE_UNAVAILABLE) from error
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


def _output_size(path: Path) -> tuple[int, int]:
    with open_image(path) as hdu:
        if needs_conversion(hdu.header):
            raise ValueError("Node output must be unscaled float32 FITS (BITPIX=-32)")
        height, width = hdu.shape[-2:]
        return width, height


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
    if selection >= 0:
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
    with ExitStack() as resources:
        frames_by_ref: dict[NodeResult | AssetMember, WorkingFrame] = {}
        conversions: list[AssetMember] = []
        estimate = 0
        for refs in sources.values():
            for ref in refs:
                if ref in frames_by_ref:
                    continue
                if interrupt:
                    interrupt()
                if isinstance(ref, AssetMember):
                    frame, required = inspect_input(managed[ref])
                    if required:
                        conversions.append(ref)
                        estimate += required
                else:
                    frame = resources.enter_context(results.acquire_working(ref, formal=not preview, interrupt=interrupt))
                frames_by_ref[ref] = frame
                estimate += frame.path.stat().st_size
        with results.begin(canvas, node, kind, key, estimate, node_type=definition.node_id) as run:

            def checkpoint() -> None:
                if run.cancelled.is_set():
                    raise RuntimeError("Node removed")
                if interrupt:
                    interrupt()

            env = entry.bundle.external.create(program.path) if program and entry.bundle.external else entry.bundle.get_env()
            for number, member in enumerate(conversions):
                checkpoint()
                frame = frames_by_ref[member]
                target = run.work.stage_directory_path / f"member.{number}.fits"
                convert_fits(frame.path, target)
                frames_by_ref[member] = frame._replace(path=target)
            prepared = {field: tuple(frames_by_ref[ref] for ref in refs) for field, refs in sources.items()}
            if policy and policy.require_same_size and len({frame.size for frame in prepared[policy.source]}) > 1:
                raise ValueError("Batch input dimensions differ")

            for position, index in enumerate(indices):
                checkpoint()
                values = params.copy()
                for field in missing_inputs:
                    values[field] = None
                input_sizes: dict[Input[Any], tuple[int, int]] = {}
                input_ranges: dict[Input[Any], tuple[float, float]] = {}
                for field, frames in prepared.items():
                    if not frames:
                        continue
                    frame = frames[position if field is batch else 0]
                    if frame.bounds is not None:
                        input_ranges[field] = frame.bounds
                    if field.kind == "sequence":
                        values[field] = tuple(item.path for item in frames)
                    else:
                        input_sizes[field] = frame.size
                        values[field] = frame.path
                crops = _geometry_parameters(entry, values, input_sizes)
                outputs: dict[Output, tuple[Path, ...]] = {}
                for port in definition.outputs:
                    names = (
                        [f"{port.id}.{i}" for i in range(port.members)]
                        if port.kind == "sequence"
                        else [f"{port.id}.{index}" if batch else port.id]
                    )
                    outputs[port] = tuple(run.work.allocate_output_file_path(name, name + ".fits") for name in names)
                context = NodeContext(
                    values,
                    outputs,
                    env,
                    checkpoint,
                    input_sizes=input_sizes,
                    input_ranges=input_ranges,
                )
                backend(context)
                checkpoint()
                reference = batch or next((field for field, frames in prepared.items() if frames), None)
                inherited = input_ranges.get(reference) if reference else None
                first_path = outputs[definition.outputs[0]][0]
                single_frame = len(indices) == 1
                for port, paths in outputs.items():
                    for path in paths:
                        placement = crops.get(port)
                        size = _output_size(path)
                        if placement is not None and size != placement[2:]:
                            raise ValueError(f"Crop output {port.id} has dimensions {size}, expected {placement[2:]}")
                        run.metadata[path.stem] = ResultInfo(
                            size,
                            resolve_display_range(port.display_range, context) or inherited,
                            placement,
                            frame_count if batch else len(paths),
                            region_report=tuple(context.region_report) if single_frame and path == first_path else (),
                            sampling_size=context.sampling_size if single_frame and path == first_path else None,
                        )
        return Publication(kind, tuple(run.ref(name) for name in run.work.port_relative_file_keys))


def _geometry_parameters(
    entry: Registration, values: dict[Input[Any] | Parameter[Any], object], input_sizes: dict[Input[Any], tuple[int, int]]
) -> dict[Output, Rect]:
    rectangles: dict[Parameter[Any], Rect] = {}
    for field in entry.node.parameters:
        if field.relative_to is None:
            continue
        size = input_sizes[field.relative_to]
        if field.geometry == "rect":
            rect = parse_selection("rect", values[field])
            if rect is not None:
                check_rect(rect, size)
            rectangles[field] = rect or (0, 0, *size)
            values[field] = rect
        elif field.geometry == "points":
            points = parse_selection("points", values[field])
            if points is not None and any(x >= size[0] or y >= size[1] for x, y in points):
                raise ValueError("Point outside the original image")
            values[field] = points
        elif field.geometry == "regions":
            regions = parse_selection("regions", values[field])
            for region in regions or ():
                check_rect((region.x, region.y, region.width, region.height), size)
            values[field] = regions
    return {
        component.crop_output: rectangles[component.bind]
        for component in entry.components
        if isinstance(component, RectSelector) and component.crop_output is not None
    }
