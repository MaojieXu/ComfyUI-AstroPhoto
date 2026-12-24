"""Execute Core resource declarations using session references and the asset importer."""

import json
from collections.abc import Callable
from concurrent.futures import Future
from contextlib import ExitStack
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, cast

from sqlalchemy import select

from ...core.errors.catalog import ApplicationErrorCode
from ...core.errors.exceptions import AstroPhotoError
from ...core.filesystem.paths import validate_storage_filename
from ...database.models.assets import ManagedFileRecord
from ...database.repositories.assets import get_asset_record
from ...database.repositories.assets.files import load_node_file_members
from ...nodes import Registration
from ...schemas.media import HostPathsSource, MediaImportInput
from ...storage.media.reading import read_authorized_source_identity
from ..media.imports.commit import commit
from ..media.imports.models import _Source
from ..media.imports.preview import preview, revoke_plan
from ..media.imports.sources import external_path
from ..media.operations import _file_identity
from ..media.receipts import lookup_operation
from ..media.runtime import MediaRuntime
from .execution import Publication
from .results import Kind, NodeResult, NodeResults, ResultInfo, SourceFile

_FITS = frozenset({".fit", ".fits", ".fts"})


@dataclass(frozen=True)
class Member:
    name: str
    ref: SourceFile | NodeResult


@dataclass(frozen=True)
class AssetNodeSource:
    node_type: str
    title: str
    source: str


def asset_node_source(media: MediaRuntime, asset_id: int, file_id: int | None) -> AssetNodeSource:
    """Bind a library selection as the sidebar does, without opening the media."""
    with media.database.open_read_session() as session:
        if file_id is None:
            asset = get_asset_record(session, asset_id)
            if asset is None:
                raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
            title = asset.media_asset_name
            folder = asset.asset_media_type == "sequence"
        else:
            match = load_node_file_members(session, {asset_id}, {file_id}).get(file_id)
            if match is None or match[0].asset_media_type != "sequence" or match[1].is_file_excluded:
                raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
            title = match[1].managed_file_original_filename
            folder = False

    source = f"asset:{media.database.library_instance_id}:{asset_id}"
    if media.image_demo:
        matrix_source(media, source)
        if file_id is not None or folder:
            raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST)
        return AssetNodeSource("AstroPhotoImageSource", title, source)
    if file_id is not None:
        source += f":{file_id}"
    return AssetNodeSource("AstroPhotoFolderSource" if folder else "AstroPhotoFileSource", title, source)


def source_members(media: MediaRuntime, value: str, folder: bool) -> tuple[Member, ...]:
    if not value.startswith("asset:"):
        path = external_path(media, value)
        if not folder and path.is_file():
            return (Member(path.name, SourceFile(path, read_authorized_source_identity(path))),)
        if folder and path.is_dir():
            files = sorted(path.iterdir(), key=lambda item: (item.name.casefold(), item.name))
            return tuple(
                Member(item.name, SourceFile(item, read_authorized_source_identity(item)))
                for item in files
                if not item.is_symlink() and item.is_file()
            )
        raise FileNotFoundError("Selected source is unavailable")
    instance, _, source = value[6:].partition(":")
    number, separator, member = source.partition(":")
    if (
        instance != media.database.library_instance_id
        or not number.isascii()
        or not number.isdecimal()
        or (separator and (folder or not member.isascii() or not member.isdecimal()))
    ):
        raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND, details={"reason": "reselect_source"})
    asset_id = int(number)
    with media.database.open_read_session() as session:
        asset = get_asset_record(session, asset_id)
        accepted = ("sequence",) if folder or separator else ("image", "video")
        if asset is None or asset.asset_media_type not in accepted:
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND, details={"reason": "reselect_source"})
        query = (
            select(ManagedFileRecord)
            .where(ManagedFileRecord.media_asset_id == asset.media_asset_id, ManagedFileRecord.is_file_excluded.is_(False))
            .order_by(ManagedFileRecord.managed_file_position, ManagedFileRecord.managed_file_id)
        )
        if separator:
            query = query.where(ManagedFileRecord.managed_file_id == int(member))
        rows = session.scalars(query).all()
        if separator and not rows:
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND, details={"reason": "reselect_source"})
        return tuple(
            Member(
                row.managed_file_stored_filename,
                SourceFile(
                    media.files.resolve_managed_file_path(
                        media.files.build_asset_relative_key(
                            asset.asset_media_type, asset.media_asset_name, row.managed_file_stored_filename
                        )
                    ),
                    _file_identity(cast(dict[str, int], row.managed_file_registered_fingerprint)),
                    managed=True,
                ),
            )
            for row in rows
        )


def matrix_source(media: MediaRuntime, value: str):
    prefix = f"asset:{media.database.library_instance_id}:"
    key = value.removeprefix(prefix)
    if not media.image_demo or key == value or not key.isascii() or not key.isdecimal():
        raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST)
    with media.database.open_read_session() as session:
        asset = get_asset_record(session, int(key))
        if asset is None or asset.asset_media_type != "image":
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        row = session.scalars(select(ManagedFileRecord).where(ManagedFileRecord.media_asset_id == asset.media_asset_id)).one_or_none()
        if not row or row.managed_file_format != "npy" or row.is_file_excluded:
            raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST)
        name = media.files.build_asset_relative_key("image", asset.media_asset_name, row.managed_file_stored_filename)
        source = SourceFile(
            media.files.resolve_managed_file_path(name), _file_identity(row.managed_file_registered_fingerprint), managed=True
        )
        return asset.asset_row_version, row.managed_file_id, source


def _references(raw: object, canvas: int) -> tuple[NodeResult, ...]:
    values = raw if isinstance(raw, tuple) else (raw,)
    if any(not isinstance(value, NodeResult) or value.canvas_id != canvas for value in values):
        raise ValueError("Connect an available AstroPhoto source in this canvas")
    return values


def _members(results: NodeResults, refs: tuple[NodeResult, ...], formal: bool) -> tuple[Member, ...]:
    members = []
    for ref in refs:
        info = results.info(ref)
        if formal and not results.is_formal(ref):
            raise ValueError("Formal execution requires formal input")
        members.append(Member(info.name or ref.port + ".fits", ref))
    return tuple(members)


def _distinct(members: tuple[Member, ...]) -> tuple[Member, ...]:
    reserved = {item.name.casefold() for item in members}
    used: set[str] = set()
    result = []
    for item in members:
        name = item.name
        path = Path(name)
        number = 2
        if name.casefold() in used:
            while True:
                name = f"{path.stem}_{number}{path.suffix}"
                if name.casefold() not in reserved and name.casefold() not in used:
                    break
                number += 1
        validate_storage_filename(name)
        used.add(name.casefold())
        result.append(replace(item, name=name))
    return tuple(result)


def _select(members: tuple[Member, ...], raw: str, many: bool) -> tuple[Member, ...]:
    names = json.loads(raw) if many else [raw]
    if not isinstance(names, list) or not names or any(not isinstance(name, str) or not name for name in names):
        raise ValueError("Select at least one file from the input folder")
    if len(set(names)) != len(names):
        raise ValueError("Selection repeats a file")
    available = {item.name: item for item in members}
    try:
        return tuple(available[validate_storage_filename(name)] for name in names)
    except KeyError as exc:
        raise FileNotFoundError("Selected file is no longer in the input folder") from exc


def _copy_members(
    entry: Registration,
    results: NodeResults,
    canvas: int,
    node: str,
    output: str,
    members: tuple[Member, ...],
    checkpoint: Callable[[], None],
) -> Publication:
    with ExitStack() as leases:
        sources = []
        for item in members:
            if isinstance(item.ref, NodeResult):
                path, _, info = leases.enter_context(results.acquire_with_info(item.ref))
            else:
                path, info = item.ref.read_path(), ResultInfo()
            sources.append((path, info))
        total = sum(path.stat().st_size for path, _ in sources)
        with results.begin(canvas, node, "output", members, total, node_type=entry.node.node_id) as run:
            for i, (item, (path, upstream)) in enumerate(zip(members, sources, strict=True)):
                port = f"{output}.{i}"
                target = run.work.allocate_output_file_path(port, item.name)
                with path.open("rb") as source, target.open("xb") as destination:
                    while block := source.read(1024 * 1024):
                        checkpoint()
                        if run.cancelled.is_set():
                            raise RuntimeError("Node removed")
                        destination.write(block)
                origin = results.origin(item.ref) if isinstance(item.ref, NodeResult) else item.ref.path
                run.metadata[port] = replace(upstream, frame_count=len(members), name=item.name, origin=origin)
        return Publication("output", tuple(run.ref(port) for port in run.work.port_relative_file_keys))


def execute_resources(
    entry: Registration,
    results: NodeResults,
    media: MediaRuntime,
    canvas: int,
    node: str,
    supplied: dict[str, Any],
    trial: bool,
    checkpoint: Callable[[], None],
    prompt_id: str | None,
) -> Publication | int:
    action = entry.node.resource
    kind: Kind = "preview" if trial else "output"
    checkpoint()
    if action in ("file", "folder"):
        members = source_members(media, supplied["source"], action == "folder")
    elif action in ("collect_image", "collect_folder"):
        if trial:
            raise ValueError("Import nodes require a formal run")
        if not prompt_id:
            raise ValueError("Import requires a host prompt")
        members = _members(results, _references(supplied["source"], canvas), True)
        return _import(media, results, members, supplied["catalog"], action == "collect_folder", prompt_id, node)
    elif action == "aggregate":
        connected: list[NodeResult] = []
        for group in entry.inputs:
            dynamic = supplied.get(group.id, {})
            for key in sorted(dynamic, key=lambda item: int(item.removeprefix(group.prefix or ""))):
                connected.extend(_references(dynamic[key], canvas))
        unique: dict[Path | NodeResult, Member] = {}
        for item in _members(results, tuple(connected), not trial):
            identity = results.origin(item.ref) if isinstance(item.ref, NodeResult) else item.ref.path
            unique.setdefault(identity, item)
        members = _distinct(tuple(unique.values()))
    else:
        members = _select(
            _members(results, _references(supplied["folder_path"], canvas), not trial),
            supplied.get("selection", ""),
            action == "select",
        )
        if action == "extract" and Path(members[0].name).suffix.lower() not in _FITS:
            raise ValueError("Select a FITS image")
    if not members:
        raise ValueError("The source contains no available files")
    output = entry.outputs[0]
    if action in ("aggregate", "select"):
        if not trial:
            return _copy_members(entry, results, canvas, node, output.id, members, checkpoint)
        if formal := results.lookup(canvas, node, members, node_type=entry.node.node_id, formal_only=True):
            return Publication(*formal)
    ports = {f"{output.id}.{i}" if output.kind == "folder" else output.id: item for i, item in enumerate(members)}
    metadata = {port: ResultInfo(frame_count=len(members), name=item.name) for port, item in ports.items()}
    kind, refs = results.publish_references(
        canvas, node, kind, {port: item.ref for port, item in ports.items()}, metadata, node_type=entry.node.node_id
    )
    return Publication(kind, refs)


def _catalog(raw: str, *, folder: bool) -> dict[str, object]:
    try:
        settings = json.loads(raw or "{}")
    except json.JSONDecodeError as exc:
        raise ValueError("Edit import settings") from exc
    if not isinstance(settings, dict):
        raise ValueError("Edit import settings")
    catalog = settings.get("catalog")
    if not isinstance(catalog, dict) or {"asset_type", "kind", "master_type"}.intersection(catalog):
        raise ValueError("Edit import settings")
    roles = ("intermediate", "result") if folder else ("result", "intermediate", "master")
    role = catalog.get("role", roles[0])
    if role not in roles:
        raise ValueError("Edit import settings")
    fields = {
        name: value
        for name, value in catalog.items()
        if name
        in (
            "name",
            "notes",
            "frame_type",
            "is_calibrated",
            "capture_fields",
            "camera_id",
            "primary_optics_id",
            "equipment_setup_id",
            "filter_id",
            "historical",
        )
    }
    if not isinstance(fields.get("name"), str) or not str(fields["name"]).strip():
        raise ValueError("Enter the asset name in import settings")
    return {**fields, "role": role}


def _import(
    media: MediaRuntime,
    results: NodeResults,
    members: tuple[Member, ...],
    raw: str,
    folder: bool,
    prompt_id: str,
    node: str,
) -> int:
    key = f"workflow-{prompt_id}-{node.replace('.', '_')}"
    try:
        return lookup_operation(media, "import", key, caller_scope="workbench").operation_id
    except AstroPhotoError as lookup_error:
        if lookup_error.code != ApplicationErrorCode.RESOURCE_NOT_FOUND:
            raise
    fields = _catalog(raw, folder=folder)
    leases = ExitStack()
    committed = False
    plan_id: str | None = None

    def transfer(job: Future[None]) -> None:
        held = leases.pop_all()
        job.add_done_callback(lambda _: held.close())

    try:
        sources = [
            _Source(leases.enter_context(results.acquire(item.ref)), item.name, None, path_admitted=True)
            for item in members
            if isinstance(item.ref, NodeResult)
        ]
        data = MediaImportInput.model_validate(
            {
                **fields,
                "media_type": "sequence" if folder else "image",
                "order": "explicit",
                "source": HostPathsSource(kind="host_paths", paths=[str(item.path) for item in sources]),
            }
        )
        plan = preview(media, data, workflow_sources=sources)
        plan_id = plan.preview_id
        accepted = commit(media, plan_id, key, on_scheduled=transfer)
        committed = True
        return accepted.operation_id
    except AstroPhotoError as exc:
        if exc.code == ApplicationErrorCode.WRITE_UNCONFIRMED:
            committed = True
            return lookup_operation(media, "import", key, caller_scope="workbench").operation_id
        raise
    finally:
        leases.close()
        if plan_id and not committed:
            revoke_plan(media, plan_id, caller_scope="workbench")
