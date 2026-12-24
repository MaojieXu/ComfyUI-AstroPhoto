"""Imports sources for managed media."""

from __future__ import annotations

import mimetypes
import re
from pathlib import Path

from pydantic import MISSING
from sqlalchemy import select

from ....core.errors.catalog import ApplicationErrorCode
from ....core.errors.exceptions import AstroPhotoError
from ....core.filesystem.paths import resolve_checked_path
from ....database.models.assets import Asset, ManagedFile
from ....database.repositories.assets import get_asset
from ....domain.assets import AssetMediaType
from ....schemas.assets import CaptureFieldsInput, CaptureFieldsOutput
from ....schemas.media import HostDirectorySource, HostPathsSource, ImportDefaults, ImportPrefillSource, MediaImportInput
from ....storage.media import FileIdentity, ManagedMediaFiles
from ....storage.media import reading as media_reading
from ..decoding import MediaFacts, ProbeResult
from ..imports.models import _Entry, _Source
from ..operations import _file_identity
from ..runtime import MediaRuntime

_EXPLICIT_NONMEDIA_SUFFIXES = frozenset({".json", ".log", ".txt", ".csv", ".xml", ".md", ".ini", ".db", ".sqlite"})


_FITS_SUFFIX = ".fits"


def external_path(runtime: MediaRuntime, value: str | Path) -> Path:
    try:
        path = resolve_checked_path(Path(value))
        if path.is_relative_to(runtime.files.layout.root):
            raise ValueError("Managed source")
        return path
    except (ValueError, OSError) as exc:
        raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, details={"reason": "invalid_external_source"}) from exc


def _resolve_sources(runtime: MediaRuntime, source: HostPathsSource | HostDirectorySource) -> list[_Source]:
    if isinstance(source, HostPathsSource):
        return [_Source(external_path(runtime, value), Path(value).name, None, path_admitted=True) for value in source.paths]
    directory = external_path(runtime, source.directory)
    if not directory.is_dir():
        raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, details={"reason": "source_directory_unavailable"})
    return [_Source(item, item.name, None, path_admitted=True) for item in directory.iterdir() if not item.is_symlink() and item.is_file()]


def _asset_names(data: MediaImportInput, sources: list[_Source], *, append_name: str | None = None) -> list[str]:
    if data.media_type == "sequence":
        if append_name is not None:
            requested = append_name
        elif data.name is not None:
            requested = data.name
        elif data.directory_name is not None:
            requested = data.directory_name
        else:
            parents = {source.path.parent.name for source in sources if not source.upload_id and source.source_asset_id is None}
            requested = next(iter(parents)) if len(parents) == 1 else "未命名序列"
        return [requested for _ in sources]
    overrides = {item.source_index: item.name for item in (data.names or [])}
    if data.name is not None:
        if len(sources) != 1:
            raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, details={"reason": "single_name_requires_one_asset"})
        return [data.name]
    return [
        overrides.get(
            source.source_index if source.source_index is not None else index,
            Path(source.name).stem or source.name,
        )
        for index, source in enumerate(sources)
    ]


def _append_target(runtime: MediaRuntime, data: MediaImportInput):
    if data.append_to is None:
        return None
    with runtime.database.read() as session:
        asset = get_asset(session, data.append_to.asset_id)
        if asset is None:
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        if asset.media_type != "sequence":
            raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, details={"reason": "sequence_target_required"})
        if asset.row_version != data.append_to.expected_version:
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
        files = list(
            session.scalars(select(ManagedFile).where(ManagedFile.asset_id == asset.id).order_by(ManagedFile.position, ManagedFile.id))
        )
        expected_manifest = {row.stored_filename: _file_identity(row.registered_fingerprint) for row in files}
        actual_manifest = dict(media_reading.list_asset_entries(runtime.files, asset.media_type, asset.name))
        if actual_manifest != expected_manifest:
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, details={"reason": "managed_files_changed"})
        return {
            "asset_id": asset.id,
            "asset_name": asset.name,
            "row_version": asset.row_version,
            "structures": {(row.width, row.height, row.channels) for row in files},
            "is_calibrated": asset.is_calibrated,
            "configuration": _asset_configuration(asset),
            "manifest": actual_manifest,
            "before_count": len(files),
        }


def _occupied_names(runtime: MediaRuntime, media_type: AssetMediaType) -> set[str]:
    with runtime.database.read() as session:
        return set(session.scalars(select(Asset.name_key).where(Asset.media_type == media_type)))


def _library_checks(runtime: MediaRuntime, entries: tuple[_Entry, ...]) -> dict[int, tuple[str, dict]]:
    """Read one checkpoint's source records without holding a transaction during file I/O."""
    ids = {entry.source_file_id for entry in entries if entry.source_asset_id is not None}
    if not ids:
        return {}
    statement = (
        select(
            ManagedFile.id,
            ManagedFile.asset_id,
            Asset.row_version,
            Asset.media_type,
            Asset.name,
            ManagedFile.stored_filename,
            ManagedFile.registered_fingerprint,
        )
        .join(Asset, Asset.id == ManagedFile.asset_id)
        .where(ManagedFile.id.in_(ids))
    )
    with runtime.database.read() as session:
        rows = {row.id: row for row in session.execute(statement)}
    checks = {}
    for entry in entries:
        if entry.source_asset_id is None:
            continue
        row = rows.get(entry.source_file_id)
        if row is None or row.asset_id != entry.source_asset_id or row.row_version != entry.source_row_version:
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
        relative = runtime.files.asset_relative_key(row.media_type, row.name, row.stored_filename)
        checks[entry.item_index] = (relative, row.registered_fingerprint)
    return checks


def _verify_library_source(runtime: MediaRuntime, entry: _Entry, checks: dict[int, tuple[str, dict]]) -> None:
    relative, expected = checks[entry.item_index]
    current = media_reading.inspect(runtime.files, relative)
    if current != entry.fingerprint or current.as_json() != expected:
        raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, details={"reason": "managed_file_changed"})


def _library_source(files: ManagedMediaFiles, asset: Asset, media_file: ManagedFile) -> _Source:
    path = files.asset_directory(asset.media_type, asset.name) / media_file.stored_filename
    current = media_reading.inspect(files, files.asset_relative_key(asset.media_type, asset.name, media_file.stored_filename))
    if current.as_json() != media_file.registered_fingerprint:
        raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, details={"reason": "managed_file_changed"})
    source_summary: dict[str, object] = {
        "asset_id": asset.id,
        "name": asset.name,
        "media_type": asset.media_type,
        "row_version": asset.row_version,
        "file_id": media_file.id,
        "original_filename": media_file.original_filename,
        "stored_filename": media_file.stored_filename,
        "file_format": media_file.file_format,
        "size_bytes": media_file.size_bytes,
        "registered_fingerprint": media_file.registered_fingerprint,
        "frame_type": asset.frame_type,
        "role": asset.role,
        "is_calibrated": asset.is_calibrated,
        "notes": asset.notes,
        "camera_id": asset.camera_id,
        "primary_optics_id": asset.primary_optics_id,
        "equipment_setup_id": asset.equipment_setup_id,
        "filter_id": asset.filter_id,
        "capture_fields": {
            "target": asset.target,
            "captured_at": asset.captured_at_utc,
            "exposure_s": asset.exposure_s,
            "gain": asset.gain,
            "offset": asset.offset,
            "iso": asset.iso,
            "temperature_c": asset.temperature_c,
            "bin": asset.bin,
            "focal_length_mm": asset.focal_length_mm,
            "f_number": asset.f_number,
        },
    }
    facts = MediaFacts(
        media_file.file_format,
        media_file.size_bytes,
        media_file.width,
        media_file.height,
        media_file.channels,
        media_file.pixel_representation,
        media_file.bit_depth,
        media_file.sample_type,
        media_file.media_properties,
    )
    return _Source(
        path=path,
        name=media_file.original_filename,
        upload_id=None,
        source_asset_id=asset.id,
        source_file_id=media_file.id,
        source_row_version=asset.row_version,
        source_summary=source_summary,
        fingerprint=current,
        probe=ProbeResult(
            "copy",
            facts.file_format,
            facts.file_format,
            facts.pixel_representation,
            facts.bit_depth,
            "unknown",
            facts.media_properties,
            current.size_bytes,
            (),
            (),
            facts,
        ),
    )


def _source_identity_key(source: _Source, fingerprint: FileIdentity | None) -> tuple[object, ...]:
    if fingerprint is not None:
        return "file", fingerprint.device, fingerprint.inode
    if source.upload_id is not None:
        return "upload", source.upload_id
    return "path", str(source.path.absolute()).casefold()


def _source_configuration(summary: dict[str, object]) -> tuple[object, ...]:
    capture = summary.get("capture_fields")
    capture = capture if isinstance(capture, dict) else {}
    return (
        summary.get("frame_type"),
        summary.get("role"),
        summary.get("camera_id"),
        summary.get("primary_optics_id"),
        summary.get("equipment_setup_id"),
        summary.get("filter_id"),
        *(
            capture.get(key)
            for key in (
                "target",
                "exposure_s",
                "gain",
                "offset",
                "iso",
                "temperature_c",
                "bin",
                "focal_length_mm",
                "f_number",
            )
        ),
    )


def _asset_configuration(asset: Asset) -> tuple[object, ...]:
    return _source_configuration(
        {
            "frame_type": asset.frame_type,
            "role": asset.role,
            "is_calibrated": asset.is_calibrated,
            "camera_id": asset.camera_id,
            "primary_optics_id": asset.primary_optics_id,
            "equipment_setup_id": asset.equipment_setup_id,
            "filter_id": asset.filter_id,
            "capture_fields": {
                "target": asset.target,
                "captured_at": asset.captured_at_utc,
                "exposure_s": asset.exposure_s,
                "gain": asset.gain,
                "offset": asset.offset,
                "iso": asset.iso,
                "temperature_c": asset.temperature_c,
                "bin": asset.bin,
                "focal_length_mm": asset.focal_length_mm,
                "f_number": asset.f_number,
            },
        }
    )


def _common_initial_values(summaries: list[dict[str, object]]) -> ImportDefaults | None:
    if not summaries:
        return None
    values: dict[str, object] = {}
    for field in ("frame_type", "role", "is_calibrated", "notes", "camera_id", "primary_optics_id", "equipment_setup_id", "filter_id"):
        candidates = [item.get(field) for item in summaries]
        if candidates[0] is not None and all(value == candidates[0] for value in candidates):
            values[field] = candidates[0]
    if values.get("role") == "master":
        del values["role"]
    capture_fields: dict[str, object] = {}
    capture_keys = (
        "target",
        "captured_at",
        "exposure_s",
        "gain",
        "offset",
        "iso",
        "temperature_c",
        "bin",
        "focal_length_mm",
        "f_number",
    )
    captures = [item.get("capture_fields") if isinstance(item.get("capture_fields"), dict) else {} for item in summaries]
    for field in capture_keys:
        if field == "captured_at" and any(item.get("media_type") == "sequence" for item in summaries):
            continue
        candidates = [capture.get(field) for capture in captures]
        if candidates[0] is not None and all(value == candidates[0] for value in candidates):
            capture_fields[field] = candidates[0]
    if capture_fields:
        values["capture_fields"] = CaptureFieldsOutput(**capture_fields)
    return ImportDefaults(**values) if values else None


def _prefill_sources(sources: list[_Source]) -> tuple[ImportPrefillSource, ...]:
    unique: dict[int, int] = {}
    for source in sources:
        if source.source_asset_id is not None and source.source_row_version is not None:
            unique[source.source_asset_id] = source.source_row_version
    return tuple(ImportPrefillSource(asset_id=asset_id, row_version=row_version) for asset_id, row_version in sorted(unique.items()))


def _natural_key(name: str) -> tuple[object, ...]:
    return tuple(int(part) if part.isdigit() else part.casefold() for part in re.split(r"(\d+)", name))


def _is_known_nonmedia(name: str) -> bool:
    suffix = Path(name).suffix.casefold()
    if suffix in _EXPLICIT_NONMEDIA_SUFFIXES:
        return True
    guessed, _encoding = mimetypes.guess_type(name)
    return guessed is not None and not guessed.startswith(("image/", "video/"))


def _capture_value(capture: CaptureFieldsInput | None, field: str):
    if capture is None:
        return None
    value = getattr(capture, field)
    return None if value is MISSING else value
