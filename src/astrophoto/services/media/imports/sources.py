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
from ....database.models.assets import ManagedFileRecord, MediaAssetRecord
from ....database.repositories.assets import get_asset_record
from ....domain.assets import AssetMediaType
from ....schemas.assets import CaptureFieldsInput, CaptureFieldsOutput
from ....schemas.media import HostDirectorySource, HostPathsSource, ImportDefaults, ImportPrefillSource, MediaImportInput
from ....storage.media import ManagedMediaPaths, MediaFileIdentity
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
        if path.is_relative_to(runtime.files.library_storage_root):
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
    with runtime.database.open_read_session() as session:
        asset = get_asset_record(session, data.append_to.asset_id)
        if asset is None:
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        if asset.asset_media_type != "sequence":
            raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, details={"reason": "sequence_target_required"})
        if asset.asset_row_version != data.append_to.expected_version:
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
        files = list(
            session.scalars(
                select(ManagedFileRecord)
                .where(ManagedFileRecord.media_asset_id == asset.media_asset_id)
                .order_by(ManagedFileRecord.managed_file_position, ManagedFileRecord.managed_file_id)
            )
        )
        expected_manifest = {row.managed_file_stored_filename: _file_identity(row.managed_file_registered_fingerprint) for row in files}
        actual_manifest = dict(media_reading.list_asset_entries(runtime.files, asset.asset_media_type, asset.media_asset_name))
        if actual_manifest != expected_manifest:
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, details={"reason": "managed_files_changed"})
        return {
            "asset_id": asset.media_asset_id,
            "asset_name": asset.media_asset_name,
            "row_version": asset.asset_row_version,
            "structures": {(row.image_width_pixels, row.image_height_pixels, row.image_channel_count) for row in files},
            "is_calibrated": asset.is_asset_calibrated,
            "configuration": _asset_configuration(asset),
            "manifest": actual_manifest,
            "before_count": len(files),
        }


def _occupied_names(runtime: MediaRuntime, media_type: AssetMediaType) -> set[str]:
    with runtime.database.open_read_session() as session:
        return set(session.scalars(select(MediaAssetRecord.asset_name_key).where(MediaAssetRecord.asset_media_type == media_type)))


def _library_checks(runtime: MediaRuntime, entries: tuple[_Entry, ...]) -> dict[int, tuple[str, dict]]:
    """Read one checkpoint's source records without holding a transaction during file I/O."""
    ids = {entry.source_file_id for entry in entries if entry.source_asset_id is not None}
    if not ids:
        return {}
    statement = (
        select(
            ManagedFileRecord.managed_file_id,
            ManagedFileRecord.media_asset_id,
            MediaAssetRecord.asset_row_version,
            MediaAssetRecord.asset_media_type,
            MediaAssetRecord.media_asset_name,
            ManagedFileRecord.managed_file_stored_filename,
            ManagedFileRecord.managed_file_registered_fingerprint,
        )
        .join(MediaAssetRecord, MediaAssetRecord.media_asset_id == ManagedFileRecord.media_asset_id)
        .where(ManagedFileRecord.managed_file_id.in_(ids))
    )
    with runtime.database.open_read_session() as session:
        rows = {row.managed_file_id: row for row in session.execute(statement)}
    checks = {}
    for entry in entries:
        if entry.source_asset_id is None:
            continue
        row = rows.get(entry.source_file_id)
        if row is None or row.media_asset_id != entry.source_asset_id or row.asset_row_version != entry.source_row_version:
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
        relative = runtime.files.build_asset_relative_key(row.asset_media_type, row.media_asset_name, row.managed_file_stored_filename)
        checks[entry.item_index] = (relative, row.managed_file_registered_fingerprint)
    return checks


def _verify_library_source(runtime: MediaRuntime, entry: _Entry, checks: dict[int, tuple[str, dict]]) -> None:
    relative, expected = checks[entry.item_index]
    current = media_reading.read_managed_file_identity(runtime.files, relative)
    if current != entry.fingerprint or current.encode_file_identity() != expected:
        raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, details={"reason": "managed_file_changed"})


def _library_source(files: ManagedMediaPaths, asset: MediaAssetRecord, media_file: ManagedFileRecord) -> _Source:
    path = files.resolve_asset_directory(asset.asset_media_type, asset.media_asset_name) / media_file.managed_file_stored_filename
    current = media_reading.read_managed_file_identity(
        files, files.build_asset_relative_key(asset.asset_media_type, asset.media_asset_name, media_file.managed_file_stored_filename)
    )
    if current.encode_file_identity() != media_file.managed_file_registered_fingerprint:
        raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, details={"reason": "managed_file_changed"})
    source_summary: dict[str, object] = {
        "asset_id": asset.media_asset_id,
        "name": asset.media_asset_name,
        "media_type": asset.asset_media_type,
        "row_version": asset.asset_row_version,
        "file_id": media_file.managed_file_id,
        "original_filename": media_file.managed_file_original_filename,
        "stored_filename": media_file.managed_file_stored_filename,
        "file_format": media_file.managed_file_format,
        "size_bytes": media_file.managed_file_size_bytes,
        "registered_fingerprint": media_file.managed_file_registered_fingerprint,
        "frame_type": asset.asset_frame_type,
        "role": asset.media_asset_role,
        "is_calibrated": asset.is_asset_calibrated,
        "notes": asset.media_asset_notes,
        "camera_id": asset.media_asset_camera_id,
        "primary_optics_id": asset.primary_optics_id,
        "equipment_setup_id": asset.equipment_setup_id,
        "filter_id": asset.media_asset_filter_id,
        "capture_fields": {
            "target": asset.media_asset_target,
            "captured_at": asset.captured_at_utc,
            "exposure_s": asset.asset_exposure_seconds,
            "gain": asset.media_asset_gain,
            "offset": asset.media_asset_offset,
            "iso": asset.media_asset_iso,
            "temperature_c": asset.sensor_temperature_celsius,
            "bin": asset.sensor_binning_factor,
            "focal_length_mm": asset.focal_length_mm,
            "f_number": asset.lens_aperture_number,
        },
    }
    facts = MediaFacts(
        media_file.managed_file_format,
        media_file.managed_file_size_bytes,
        media_file.image_width_pixels,
        media_file.image_height_pixels,
        media_file.image_channel_count,
        media_file.managed_file_pixel_representation,
        media_file.managed_file_bit_depth,
        media_file.managed_file_sample_type,
        media_file.managed_file_media_properties,
    )
    return _Source(
        path=path,
        name=media_file.managed_file_original_filename,
        upload_id=None,
        source_asset_id=asset.media_asset_id,
        source_file_id=media_file.managed_file_id,
        source_row_version=asset.asset_row_version,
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
            current.media_size_bytes,
            (),
            (),
            facts,
        ),
    )


def _source_identity_key(source: _Source, fingerprint: MediaFileIdentity | None) -> tuple[object, ...]:
    if fingerprint is not None:
        return "file", fingerprint.storage_device_id, fingerprint.storage_file_number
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


def _asset_configuration(asset: MediaAssetRecord) -> tuple[object, ...]:
    return _source_configuration(
        {
            "frame_type": asset.asset_frame_type,
            "role": asset.media_asset_role,
            "is_calibrated": asset.is_asset_calibrated,
            "camera_id": asset.media_asset_camera_id,
            "primary_optics_id": asset.primary_optics_id,
            "equipment_setup_id": asset.equipment_setup_id,
            "filter_id": asset.media_asset_filter_id,
            "capture_fields": {
                "target": asset.media_asset_target,
                "captured_at": asset.captured_at_utc,
                "exposure_s": asset.asset_exposure_seconds,
                "gain": asset.media_asset_gain,
                "offset": asset.media_asset_offset,
                "iso": asset.media_asset_iso,
                "temperature_c": asset.sensor_temperature_celsius,
                "bin": asset.sensor_binning_factor,
                "focal_length_mm": asset.focal_length_mm,
                "f_number": asset.lens_aperture_number,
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
