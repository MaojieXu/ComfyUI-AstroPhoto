"""Execute a single registered operation inside the host's dependency schedule."""

from collections.abc import Callable
from contextlib import ExitStack
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..core.error_catalog import ErrorCode
from ..core.errors import AstroPhotoError
from ..database.repositories.assets.files import node_members
from ..node_sdk import Input, NodeContext, Output, Parameter, Registration
from ..storage.media.reading import inspect
from .media.runtime import MediaRuntime
from .node_results import Kind, NodeResult, NodeResults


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
        if port.kind == "sequence":
            return tuple(r for r in self.refs if r.port.startswith(port.id + "."))
        return next(r for r in self.refs if r.port == port.id)


def execute_node(
    entry: Registration,
    results: NodeResults,
    canvas: int,
    node: str,
    supplied: dict[str, Any],
    preview: bool,
    interrupt: Callable[[], None] | None = None,
    media: MediaRuntime | None = None,
) -> Publication:
    definition = entry.node
    params: dict[Input[Any] | Parameter[Any], object] = {p: supplied.get(p.id, p.default) for p in definition.parameters}
    sources: dict[Input[Any], tuple[NodeResult | AssetMember, ...]] = {}
    for field, actual in zip(definition.inputs, entry.inputs, strict=True):
        value = supplied[field.id]
        refs = value if actual.kind == "sequence" else (value,)
        if (
            not isinstance(refs, tuple)
            or not refs
            or any(not isinstance(ref, AssetMember) and (not isinstance(ref, NodeResult) or ref.canvas_id != canvas) for ref in refs)
        ):
            raise ValueError("Invalid input or canvas")
        sources[field] = refs
    key = (definition.node_id, tuple(sources.values()), tuple(params.values()))
    members_to_read = {ref for group in sources.values() for ref in group if isinstance(ref, AssetMember)}
    if members_to_read and not media:
        raise ValueError("Managed storage unavailable")
    managed = resolve_members(media, members_to_read) if members_to_read and media else {}
    hit = results.lookup(canvas, node, key, node_type=definition.node_id, formal_only=not preview)
    if hit:
        return Publication(*hit)
    kind: Kind = "preview" if preview else "output"
    # Only a source prepares reduced pixels. Transforms consume the delivered geometry.
    factor = results.settings.preview_compute_factor if preview and not sources else 1
    with ExitStack() as resources:
        inputs = {
            f: tuple(
                managed[r] if isinstance(r, AssetMember) else resources.enter_context(results.acquire(r, formal=not preview)) for r in refs
            )
            for f, refs in sources.items()
        }
        batch = definition.execution.source if entry.batch and definition.execution else None
        count = len(inputs[batch]) if batch else 1
        estimate = sum(p.stat().st_size for paths in inputs.values() for p in paths)
        with results.begin(canvas, node, kind, key, estimate, node_type=definition.node_id) as run:

            def checkpoint() -> None:
                if run.cancelled.is_set():
                    raise RuntimeError("Node removed")
                if interrupt:
                    interrupt()

            env = entry.get_env()
            if preview and factor == 1 and results.settings.preview_compute_factor > 1:
                # A reused full-resolution upstream result enters the trial at this boundary.
                from astropy.io import fits

                for source, members in inputs.items():
                    prepared = list(members)
                    for i, (ref, member) in enumerate(zip(sources[source], members, strict=True)):
                        if isinstance(ref, AssetMember) or results.is_formal(ref):
                            reduced = run.work.root / f"{source.id}.{i}.fits"
                            scale = results.settings.preview_compute_factor
                            load: Callable[..., tuple[Any, Any]] = fits.getdata
                            save: Callable[[Path, Any, Any], None] = fits.writeto
                            pixels, header = load(member, header=True)
                            save(reduced, pixels[..., ::scale, ::scale], header)
                            prepared[i] = reduced
                    inputs[source] = tuple(prepared)
            for index in range(count):
                checkpoint()
                values: dict[Input[Any] | Parameter[Any], object] = params.copy()
                for field, paths in inputs.items():
                    values[field] = paths[index] if field is batch else paths if field.kind == "sequence" else paths[0]
                outputs: dict[Output, tuple[Path, ...]] = {}
                for port in definition.outputs:
                    names = (
                        [f"{port.id}.{i}" for i in range(port.members)]
                        if port.kind == "sequence"
                        else [f"{port.id}.{index}" if batch else port.id]
                    )
                    outputs[port] = tuple(run.work.output(name, name + ".fits") for name in names)
                definition.backend(NodeContext(values, outputs, env, factor, checkpoint))
                checkpoint()
        return Publication(kind, tuple(run.ref(name) for name in run.work.ports))
