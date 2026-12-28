"""Execute Core resource declarations using session references and the asset importer."""

import json
from collections.abc import Callable
from concurrent.futures import Future
from contextlib import ExitStack
from dataclasses import dataclass, replace
from errno import ENOSPC
from functools import partial
from pathlib import Path
from typing import Any, cast

import numpy
from sqlalchemy.orm import Session

from ...core.errors.catalog import ApplicationErrorCode
from ...core.errors.exceptions import AstroPhotoError
from ...core.filesystem.paths import validate_storage_filename
from ...core.resource_budget import ExecutionResourceRequest
from ...core.resource_lifecycle import register_image_batch
from ...database.models.assets import ManagedFileRecord, MediaAssetRecord
from ...database.repositories.assets.files import build_file_identity_statement, get_node_source_asset, load_node_file_members
from ...nodes import ImageSourceContext, NodeRegistrationRecord
from ...schemas.media import HostPathsSource, MediaImportInput
from ...storage.matrices import inspect_image_array
from ...storage.media import MediaFileIdentity
from ...storage.media.identity import read_media_file_identity
from ...storage.nodes.matrices import (
    NODE_IMAGE_SUFFIX,
    measure_matrix_bytes,
    open_node_image_matrix,
    read_node_image_header,
    write_node_image_from_zarr,
    write_node_image_matrix,
)
from ..media.decoding import MediaProbeFactsRecord, MediaProbeResult
from ..media.imports.commit import commit_import_plan
from ..media.imports.models import _ImportSourceSnapshot
from ..media.imports.preview import build_import_preview, cancel_import_plan
from ..media.receipts import lookup_operation_receipt
from ..media.runtime import MediaLibraryService
from .cache import CanvasCacheSnapshotRecord, CanvasResultCache, CanvasResultScope
from .execution import PublishedNodeExecutionResult
from .preview.frames import open_working_image_pixels
from .results import (
    AuthorizedSourceFile,
    NodeCacheCapacityError,
    NodePublicationKind,
    NodeResultStore,
    PublishedNodeReference,
    PublishedResultMetadata,
)
from .worker import run_node_compute_request

_ASSET_LOCATOR_PREFIX = "asset:"
_EXTRACT_IMAGE_SUFFIXES = frozenset({NODE_IMAGE_SUFFIX, ".fit", ".fits", ".fts"})


@dataclass(frozen=True)
class NodeSourceMemberRecord[TSourceReference: AuthorizedSourceFile | PublishedNodeReference]:
    """One selectable source member bound to a node input reference."""

    member_display_filename: str
    node_result_reference: TSourceReference
    pixel_source_identity: tuple[int, int] | None = None


type PublishedSourceMemberAlias = NodeSourceMemberRecord[PublishedNodeReference]


@dataclass(frozen=True)
class AssetNodeSourceRecord:
    """Resolved library source node type, visible title, and input locator."""

    registered_node_type: str
    source_display_title: str
    source_input_locator: str


def resolve_asset_node_source(
    media_runtime_service: MediaLibraryService,
    target_asset_identifier: int,
    managed_file_identifier: int | None,
) -> AssetNodeSourceRecord:
    """Bind a library selection as the sidebar does without opening file pixels.

    Args:
        media_runtime_service: Managed media runtime supplying database and file operations.
        target_asset_identifier: Library asset identifier to resolve.
        managed_file_identifier: Optional selected file member identifier.

    Returns:
        Resolved source node type, display title, and locator.
    """
    library_instance_identifier = media_runtime_service.database_transaction_manager.library_instance_id
    source_input_locator = f"{_ASSET_LOCATOR_PREFIX}{library_instance_identifier}:{target_asset_identifier}"
    with media_runtime_service.database_transaction_manager.open_read_session() as database_read_session:
        if managed_file_identifier is None:
            library_asset_record = get_node_source_asset(database_read_session, target_asset_identifier)
            if library_asset_record is None:
                raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
            source_display_title = library_asset_record.media_asset_name
            if library_asset_record.asset_media_type == "image":
                _resolve_matrix_member(media_runtime_service, database_read_session, library_asset_record)
                return AssetNodeSourceRecord("AstroPhotoFileSource", source_display_title, source_input_locator)
            if library_asset_record.asset_media_type != "sequence":
                raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        else:
            matched_file_row = load_node_file_members(database_read_session, {target_asset_identifier}, {managed_file_identifier}).get(
                managed_file_identifier
            )
            if matched_file_row is None or matched_file_row[0].asset_media_type != "sequence" or matched_file_row[1].is_file_excluded:
                raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
            source_display_title = matched_file_row[1].managed_file_original_filename
            return AssetNodeSourceRecord("AstroPhotoFileSource", source_display_title, f"{source_input_locator}:{managed_file_identifier}")

    return AssetNodeSourceRecord(
        "AstroPhotoFolderSource",
        source_display_title,
        source_input_locator,
    )


def _build_managed_source(
    media_runtime_service: MediaLibraryService,
    library_asset_record: MediaAssetRecord,
    stored_file_name: str,
    registered_file_fingerprint: dict[str, object],
) -> AuthorizedSourceFile:
    """Bind a checked library path to its registered identity for verification when leased.

    Args:
        media_runtime_service: Library providing managed storage paths.
        library_asset_record: Asset owning the file in the caller's read snapshot.
        stored_file_name: Filename within that asset's directory.
        registered_file_fingerprint: Stored identity from the same file row.
    """
    managed_media_paths = media_runtime_service.managed_media_paths.bind_storage_location(library_asset_record.storage_location_id)
    relative_storage_key = managed_media_paths.build_asset_relative_key(
        library_asset_record.asset_media_type, library_asset_record.media_asset_name, stored_file_name
    )
    return AuthorizedSourceFile(
        managed_media_paths.resolve_managed_file_path(relative_storage_key),
        MediaFileIdentity.decode_file_identity(cast(dict[str, int], registered_file_fingerprint)),
        is_managed_source=True,
    )


def list_source_file_members(
    media_runtime_service: MediaLibraryService,
    source_selector_value: str,
    is_folder_source: bool,
) -> tuple[NodeSourceMemberRecord[AuthorizedSourceFile], ...]:
    """Resolve a library locator into ordered source file members.

    Args:
        media_runtime_service: Managed media runtime supplying database and file operations.
        source_selector_value: Library asset locator.
        is_folder_source: Whether the selected source is a folder sequence.

    Returns:
        Ordered source file member records.
    """
    if not source_selector_value.startswith(_ASSET_LOCATOR_PREFIX):
        raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST)
    (
        library_instance_identifier,
        _,
        asset_member_locator,
    ) = source_selector_value.removeprefix(_ASSET_LOCATOR_PREFIX).partition(":")
    (
        asset_identifier_text,
        member_separator_text,
        managed_file_id_text,
    ) = asset_member_locator.partition(":")
    if (
        library_instance_identifier != media_runtime_service.database_transaction_manager.library_instance_id
        or not asset_identifier_text.isascii()
        or not asset_identifier_text.isdecimal()
        or (member_separator_text and (is_folder_source or not managed_file_id_text.isascii() or not managed_file_id_text.isdecimal()))
    ):
        raise AstroPhotoError(
            ApplicationErrorCode.RESOURCE_NOT_FOUND,
            public_error_details={"reason": "reselect_source"},
        )
    database_asset_identifier = int(asset_identifier_text)
    with media_runtime_service.database_transaction_manager.open_read_session() as database_read_session:
        library_asset_record = get_node_source_asset(database_read_session, database_asset_identifier)
        accepted_media_types = ("sequence",) if is_folder_source or member_separator_text else ("image",)
        if library_asset_record is None or library_asset_record.asset_media_type not in accepted_media_types:
            raise AstroPhotoError(
                ApplicationErrorCode.RESOURCE_NOT_FOUND,
                public_error_details={"reason": "reselect_source"},
            )
        managed_file_query = (
            build_file_identity_statement(database_asset_identifier, int(managed_file_id_text) if member_separator_text else None)
            .where(ManagedFileRecord.is_file_excluded.is_(False))
            .add_columns(ManagedFileRecord.pixel_content_generation)
        )
        source_member_records = tuple(
            NodeSourceMemberRecord(
                stored_file_name,
                _build_managed_source(media_runtime_service, library_asset_record, stored_file_name, registered_file_fingerprint),
                (managed_file_id, pixel_content_generation),
            )
            for managed_file_id, _, stored_file_name, registered_file_fingerprint, pixel_content_generation in database_read_session.execute(
                managed_file_query
            )
        )
        if member_separator_text and not source_member_records:
            raise AstroPhotoError(
                ApplicationErrorCode.RESOURCE_NOT_FOUND,
                public_error_details={"reason": "reselect_source"},
            )
        return source_member_records


def _resolve_matrix_member(
    media_runtime_service: MediaLibraryService,
    database_read_session: Session,
    library_asset_record: MediaAssetRecord,
) -> tuple[int, AuthorizedSourceFile]:
    """Resolve an image's sole, included Zarr member in the owner's read snapshot.

    Args:
        media_runtime_service: Library providing managed storage paths.
        database_read_session: Read session that loaded the asset.
        library_asset_record: Asset selected for a native IMAGE node.

    Returns:
        File ID and authorized source with its registered identity.
    """
    if library_asset_record.asset_media_type != "image":
        raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
    matrix_member_query = build_file_identity_statement(library_asset_record.media_asset_id).add_columns(
        ManagedFileRecord.managed_file_format, ManagedFileRecord.is_file_excluded
    )
    matrix_member_row = database_read_session.execute(matrix_member_query).one_or_none()
    if matrix_member_row is None:
        raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST)
    managed_file_id, _, stored_file_name, registered_file_fingerprint, managed_file_format, is_file_excluded = matrix_member_row
    if managed_file_format != "zarr" or is_file_excluded:
        raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST)
    return managed_file_id, _build_managed_source(
        media_runtime_service, library_asset_record, stored_file_name, registered_file_fingerprint
    )


def resolve_matrix_source_record(
    media_runtime_service: MediaLibraryService, source_selector_value: str
) -> tuple[int, int, AuthorizedSourceFile]:
    """Resolve an image or sequence frame locator into its version, file identifier, and source.

    Args:
        media_runtime_service: Managed media runtime supplying database and file operations.
        source_selector_value: Library locator naming one Zarr image.

    Returns:
        Asset row version, managed file identifier, and authorized source file.
    """
    asset_prefix_text = f"{_ASSET_LOCATOR_PREFIX}{media_runtime_service.database_transaction_manager.library_instance_id}:"
    asset_identifier_text, frame_separator_text, frame_identifier_text = source_selector_value.removeprefix(asset_prefix_text).partition(
        ":"
    )
    if (
        not source_selector_value.startswith(asset_prefix_text)
        or not asset_identifier_text.isascii()
        or not asset_identifier_text.isdecimal()
        or (frame_separator_text and (not frame_identifier_text.isascii() or not frame_identifier_text.isdecimal()))
    ):
        raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST)
    with media_runtime_service.database_transaction_manager.open_read_session() as database_read_session:
        asset_source_id = int(asset_identifier_text)
        if frame_separator_text:
            frame_source_id = int(frame_identifier_text)
            matched_file_row = load_node_file_members(database_read_session, {asset_source_id}, {frame_source_id}).get(frame_source_id)
            if matched_file_row is None:
                raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
            library_asset_record, frame_file_record = matched_file_row
            if (
                library_asset_record.asset_media_type != "sequence"
                or frame_file_record.is_file_excluded
                or frame_file_record.managed_file_format != "zarr"
            ):
                raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
            return (
                library_asset_record.asset_row_version,
                frame_source_id,
                _build_managed_source(
                    media_runtime_service,
                    library_asset_record,
                    frame_file_record.managed_file_stored_filename,
                    frame_file_record.managed_file_registered_fingerprint,
                ),
            )
        library_asset_record = get_node_source_asset(database_read_session, asset_source_id)
        if library_asset_record is None:
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        managed_file_id, authorized_source_file = _resolve_matrix_member(media_runtime_service, database_read_session, library_asset_record)
        return library_asset_record.asset_row_version, managed_file_id, authorized_source_file


def _validate_source_references(raw_source_values: object, target_canvas_identifier: int) -> tuple[PublishedNodeReference, ...]:
    """Validate connected references all target the current canvas.

    Args:
        raw_source_values: Single connected value or ordered tuple of values.
        target_canvas_identifier: Canvas identifier required for every reference.

    Returns:
        Validated tuple of published node references.
    """
    source_reference_values = raw_source_values if isinstance(raw_source_values, tuple) else (raw_source_values,)
    if any(
        not isinstance(source_reference_value, PublishedNodeReference)
        or source_reference_value.target_canvas_identifier != target_canvas_identifier
        for source_reference_value in source_reference_values
    ):
        raise ValueError("Connect an available AstroPhoto source in this canvas")
    return source_reference_values


def _build_source_members(
    node_result_store: NodeResultStore,
    ordered_source_references: tuple[PublishedNodeReference, ...],
    is_formal_required: bool,
) -> tuple[PublishedSourceMemberAlias, ...]:
    """Build ordered member filenames and validate formal publication requirements.

    Args:
        node_result_store: Store owning the published references.
        ordered_source_references: Ordered published references to describe.
        is_formal_required: Whether every reference must be a formal publication.

    Returns:
        Ordered node source member records.
    """
    source_member_records = []
    for node_result_reference in ordered_source_references:
        published_result_metadata = node_result_store.read_result_metadata(node_result_reference, is_formal_required=is_formal_required)
        source_member_records.append(
            NodeSourceMemberRecord(
                published_result_metadata.display_file_name or node_result_reference.output_port_identifier + ".fits",
                node_result_reference,
            )
        )
    return tuple(source_member_records)


def _normalize_member_names(source_member_records: tuple[PublishedSourceMemberAlias, ...]) -> tuple[PublishedSourceMemberAlias, ...]:
    """Resolve duplicate output filenames with deterministic numeric suffixes.

    Args:
        source_member_records: Ordered source member records to rename.

    Returns:
        Member records with unique valid storage filenames.
    """
    reserved_filename_keys = {source_member_record.member_display_filename.casefold() for source_member_record in source_member_records}
    assigned_filename_keys: set[str] = set()
    deduplicated_member_records = []
    for source_member_record in source_member_records:
        candidate_display_filename = source_member_record.member_display_filename
        candidate_filename_key = candidate_display_filename.casefold()
        if candidate_filename_key in assigned_filename_keys:
            member_filename_path = Path(candidate_display_filename)
            duplicate_suffix_number = 2
            while True:
                candidate_display_filename = f"{member_filename_path.stem}_{duplicate_suffix_number}{member_filename_path.suffix}"
                candidate_filename_key = candidate_display_filename.casefold()
                if candidate_filename_key not in reserved_filename_keys and candidate_filename_key not in assigned_filename_keys:
                    break
                duplicate_suffix_number += 1
            source_member_record = replace(source_member_record, member_display_filename=candidate_display_filename)
        validate_storage_filename(candidate_display_filename)
        assigned_filename_keys.add(candidate_filename_key)
        deduplicated_member_records.append(source_member_record)
    return tuple(deduplicated_member_records)


def _select_named_members(
    source_member_records: tuple[PublishedSourceMemberAlias, ...],
    requested_selection_payload: str,
    is_multi_selection: bool,
) -> tuple[PublishedSourceMemberAlias, ...]:
    """Select source files by exact validated display filename.

    Args:
        source_member_records: Available ordered source member records.
        requested_selection_payload: JSON array for multi-selection or one raw filename.
        is_multi_selection: Whether the payload is a JSON array of filenames.

    Returns:
        Selected source members in requested order.
    """
    selected_filename_values = json.loads(requested_selection_payload) if is_multi_selection else [requested_selection_payload]
    if (
        not isinstance(selected_filename_values, list)
        or not selected_filename_values
        or any(
            not isinstance(requested_member_filename, str) or not requested_member_filename
            for requested_member_filename in selected_filename_values
        )
    ):
        raise ValueError("Select at least one file from the input folder")
    if len(set(selected_filename_values)) != len(selected_filename_values):
        raise ValueError("Selection repeats a file")
    available_members_by_filename = {
        source_member_record.member_display_filename: source_member_record for source_member_record in source_member_records
    }
    try:
        return tuple(
            available_members_by_filename[validate_storage_filename(requested_member_filename)]
            for requested_member_filename in selected_filename_values
        )
    except KeyError as member_selection_error:
        raise FileNotFoundError("Selected file is no longer in the input folder") from member_selection_error


def sync_canvas_sources(
    canvas_result_cache: CanvasResultCache,
    media_runtime_service: MediaLibraryService,
    canvas_cache_snapshot: CanvasCacheSnapshotRecord,
) -> CanvasResultScope:
    """Capture selected frames after releasing the canvas lifecycle lock.

    Args:
        canvas_result_cache: Active cache owner.
        media_runtime_service: Current library.
        canvas_cache_snapshot: Current graph and optional source selections.
    """
    canvas_result_scope = canvas_result_cache.sync_canvas_cache(canvas_cache_snapshot)
    source_failure_reasons_by_node: dict[str, str] = {}
    if canvas_result_scope.scope_canvas_identifier is not None:
        for cache_node_record in canvas_cache_snapshot.cache_node_records or ():
            if cache_node_record.source_input_locator and cache_node_record.cache_node_registered_type in (
                "AstroPhotoFileSource",
                "AstroPhotoFolderSource",
            ):
                try:
                    cache_library_source(
                        canvas_result_cache.node_result_store,
                        media_runtime_service,
                        canvas_result_scope.scope_canvas_identifier,
                        cache_node_record.cache_node_identifier,
                        cache_node_record.cache_node_registered_type,
                        cache_node_record.source_input_locator,
                        cache_node_record.cache_node_registered_type == "AstroPhotoFolderSource",
                    )
                except AstroPhotoError as source_preparation_error:
                    source_failure_reasons_by_node[cache_node_record.cache_node_identifier] = (
                        "disk_full"
                        if source_preparation_error.application_error_code == ApplicationErrorCode.INSUFFICIENT_DISK_SPACE
                        else "unavailable"
                    )
                except NodeCacheCapacityError as source_capacity_error:
                    source_failure_reasons_by_node[cache_node_record.cache_node_identifier]=source_capacity_error.capacity_failure_kind
                    canvas_result_scope.source_capacity_by_node[cache_node_record.cache_node_identifier]={
                        "required":source_capacity_error.required_byte_count,"available":source_capacity_error.available_byte_count}
                except OSError as source_preparation_error:
                    source_failure_reasons_by_node[cache_node_record.cache_node_identifier] = (
                        "disk_full" if source_preparation_error.errno == ENOSPC else "unavailable"
                    )
                except ValueError:
                    source_failure_reasons_by_node[cache_node_record.cache_node_identifier] = "unavailable"
                    continue
    return canvas_result_scope.model_copy(update={"source_failure_reasons_by_node": source_failure_reasons_by_node})


def cache_library_source(
    node_result_store: NodeResultStore,
    media_runtime_service: MediaLibraryService,
    target_canvas_identifier: int,
    canvas_node_identifier: str,
    registered_node_type: str,
    source_selector_value: str,
    is_folder_source: bool,
    copy_checkpoint_callback: Callable[[], None] | None = None,
) -> PublishedNodeExecutionResult:
    """Snapshot a library selection once for the lifetime of its canvas publication.

    Args:
        node_result_store: Canvas publication owner.
        media_runtime_service: Active library.
        target_canvas_identifier: Owning canvas.
        canvas_node_identifier: Source node.
        registered_node_type: Source declaration identifier.
        source_selector_value: Library locator.
        is_folder_source: Whether to publish an ordered sequence.
        copy_checkpoint_callback: Optional host interruption check between frames.
    """
    source_locator_parts = source_selector_value.split(":", 3)
    if len(source_locator_parts) < 3 or not source_locator_parts[2].isdecimal():
        raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST)
    source_asset_id = int(source_locator_parts[2])
    with media_runtime_service.managed_media_paths.acquire_asset_files(source_asset_id):
        return _cache_selected_pixels(
            node_result_store,
            media_runtime_service,
            target_canvas_identifier,
            canvas_node_identifier,
            registered_node_type,
            source_selector_value,
            is_folder_source,
            copy_checkpoint_callback,
        )


def _cache_selected_pixels(
    node_result_store: NodeResultStore,
    media_runtime_service: MediaLibraryService,
    target_canvas_identifier: int,
    canvas_node_identifier: str,
    registered_node_type: str,
    source_selector_value: str,
    is_folder_source: bool,
    copy_checkpoint_callback: Callable[[], None] | None,
) -> PublishedNodeExecutionResult:
    """Create the independent source only for a changed set of pixel versions.

    Args:
        node_result_store: Cache for the current library.
        media_runtime_service: Owner of the registered source files.
        target_canvas_identifier: Canvas instance requesting the source.
        canvas_node_identifier: Stable source node ID.
        registered_node_type: Expected SDK source type.
        source_selector_value: User-selected library locator.
        is_folder_source: Whether to materialize a sequence.
        copy_checkpoint_callback: Optional cancellation between frames.
    """
    source_member_records = list_source_file_members(media_runtime_service, source_selector_value, is_folder_source)
    if not source_member_records:
        raise ValueError("No included frames")
    source_cache_key = (
        "source",
        source_selector_value,
        tuple(
            (source_member_record.member_display_filename, source_member_record.pixel_source_identity)
            for source_member_record in source_member_records
        ),
    )
    cached_source_result = node_result_store.lookup_published_results(
        target_canvas_identifier,
        canvas_node_identifier,
        source_cache_key,
        registered_node_type=registered_node_type,
        is_formal_only_lookup=True,
    )
    if cached_source_result:
        return PublishedNodeExecutionResult(*cached_source_result)
    total_stage_bytes = 0
    source_frame_layouts = []
    for source_member_record in source_member_records:
        authorized_source_file = source_member_record.node_result_reference
        source_image_array = inspect_image_array(
            authorized_source_file.source_filesystem_path, authorized_source_file.tracked_file_identity
        )
        current_matrix_bytes = measure_matrix_bytes(source_image_array.shape, source_image_array.dtype)
        source_frame_layouts.append((source_image_array.shape,source_image_array.dtype.itemsize,current_matrix_bytes))
        total_stage_bytes += current_matrix_bytes
    with (
        node_result_store.open_node_computation(
            target_canvas_identifier,
            canvas_node_identifier,
            0, requested_cpu_slots=0,
            is_preview_execution=False,
            execution_interrupt_callback=copy_checkpoint_callback,
        ) as check_source_cancellation,
        node_result_store.begin_result_stage(
            target_canvas_identifier,
            canvas_node_identifier,
            "output",
            source_cache_key,
            total_stage_bytes,
            registered_node_type=registered_node_type,
        ) as result_execution_session,
    ):
        for source_member_index, source_member_record in enumerate(source_member_records):
            if copy_checkpoint_callback:
                copy_checkpoint_callback()
            if result_execution_session.node_cancellation_event.is_set():
                raise RuntimeError("Node removed")
            authorized_source_file = source_member_record.node_result_reference
            cached_member_filename = str(Path(source_member_record.member_display_filename).with_suffix(NODE_IMAGE_SUFFIX))
            output_port_id = f"folder_path.{source_member_index}" if is_folder_source else "file_path"
            target_output_path = result_execution_session.staged_result_store.allocate_output_file_path(
                output_port_id,
                cached_member_filename,
            )
            source_frame_shape,sample_width_bytes,source_frame_bytes = source_frame_layouts[source_member_index]
            if node_result_store.runtime_resource_manager:
                run_node_compute_request(node_result_store.runtime_resource_manager,ExecutionResourceRequest(
                    f"node:{target_canvas_identifier}:{canvas_node_identifier}","node",source_frame_bytes*3),
                    {"action":"decode_source","source":str(authorized_source_file.source_filesystem_path),
                     "fingerprint":authorized_source_file.tracked_file_identity.encode_file_identity(),
                     "destination":str(target_output_path)},check_source_cancellation)
            else:
                write_node_image_from_zarr(target_output_path,authorized_source_file.source_filesystem_path,
                                           authorized_source_file.tracked_file_identity)
            result_execution_session.result_metadata_by_port[output_port_id] = PublishedResultMetadata(
                original_pixel_dimensions=(source_frame_shape[1],source_frame_shape[0]),
                image_channel_count=source_frame_shape[2],
                sample_width_bytes=sample_width_bytes,
                member_frame_count=len(source_member_records),
                display_file_name=cached_member_filename,
                source_origin_reference_or_path=authorized_source_file.source_filesystem_path,
                is_unscaled_source=True,
            )
        published_source_result = PublishedNodeExecutionResult(
            "output",
            tuple(
                result_execution_session.create_node_reference(output_port_id)
                for output_port_id in result_execution_session.result_metadata_by_port
            ),
        )
    from ...database.models.base import generate_record_timestamp_utc

    with media_runtime_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
        source_asset_id = int(source_selector_value.split(":", 3)[2])
        source_asset_record = database_write_transaction.database_write_session.get_one(MediaAssetRecord, source_asset_id)
        source_asset_record.asset_last_used_at_utc = generate_record_timestamp_utc()
    return published_source_result


def build_comfy_image_batch(source_image_pixels: numpy.ndarray) -> numpy.ndarray:
    """Fill the final owned Float32 RGB batch directly from borrowed HWC samples.

    Args:
        source_image_pixels: Unscaled native samples or normalized working pixels.
    """
    image_height_pixels, image_width_pixels, image_channel_count = source_image_pixels.shape
    comfy_image_batch = numpy.empty((1, image_height_pixels, image_width_pixels, 3), dtype=numpy.float32)
    register_image_batch(comfy_image_batch.nbytes)
    output_channel_count = 1 if image_channel_count < 3 else 3
    output_image_pixels = comfy_image_batch[0]
    numpy.copyto(output_image_pixels, source_image_pixels[..., :output_channel_count], casting="unsafe")
    if source_image_pixels.dtype.kind in "ui":
        integer_dtype_limits = numpy.iinfo(source_image_pixels.dtype)
        output_image_pixels -= float(integer_dtype_limits.min)
        output_image_pixels /= float(integer_dtype_limits.max - integer_dtype_limits.min)
    return comfy_image_batch


def run_resource_operation(
    registered_node_entry: NodeRegistrationRecord,
    node_result_store: NodeResultStore,
    media_runtime_service: MediaLibraryService,
    target_canvas_identifier: int,
    canvas_node_identifier: str,
    supplied_parameter_values: dict[str, Any],
    is_trial_execution: bool,
    execution_checkpoint_callback: Callable[[], None],
    host_prompt_identifier: str | None,
) -> PublishedNodeExecutionResult | int | numpy.ndarray:
    """Execute one registered Core resource operation in the current canvas.

    Args:
        registered_node_entry: Registered resource node entry.
        node_result_store: Store owning publication leases and metadata.
        media_runtime_service: Managed media runtime for source and import actions.
        target_canvas_identifier: Canvas identifier that owns the node.
        canvas_node_identifier: Node identifier within that canvas.
        supplied_parameter_values: Parameter and input values supplied by the host.
        is_trial_execution: Whether preview rather than formal execution was requested.
        execution_checkpoint_callback: Callback checking cancellation between steps.
        host_prompt_identifier: Active host prompt identifier when importing.

    Returns:
        Published references, an import task identifier or pixels for the native writer.
    """
    execution_checkpoint_callback()
    declared_node_definition = registered_node_entry.declared_node_definition
    resource_operation_callback = declared_node_definition.resource_execution_callback
    if resource_operation_callback is None:
        raise ValueError("Resource node requires an execution callback")
    if declared_node_definition.resource_action_kind in ("file", "folder"):
        resource_execution_context = ImageSourceContext(
            partial(
                cache_library_source,
                node_result_store,
                media_runtime_service,
                target_canvas_identifier,
                canvas_node_identifier,
                declared_node_definition.node_type_identifier,
                is_folder_source=declared_node_definition.resource_action_kind == "folder",
                copy_checkpoint_callback=execution_checkpoint_callback,
            )
        )
    else:
        resource_execution_context = CanvasResourceExecutionContext(
            registered_node_entry,
            node_result_store,
            media_runtime_service,
            target_canvas_identifier,
            canvas_node_identifier,
            is_trial_execution,
            execution_checkpoint_callback,
            host_prompt_identifier,
        )
    resource_execution_result = resource_operation_callback(resource_execution_context, supplied_parameter_values)
    if declared_node_definition.resource_action_kind == "collect":
        if type(resource_execution_result) is not int:
            raise TypeError("Expected an import task identifier")
    elif declared_node_definition.resource_action_kind == "to_image":
        if not isinstance(resource_execution_result, numpy.ndarray):
            raise TypeError("Expected decoded frame pixels")
    elif not isinstance(resource_execution_result, PublishedNodeExecutionResult):
        raise TypeError("Expected a published canvas result")
    return resource_execution_result


@dataclass(frozen=True)
class CanvasResourceExecutionContext:
    """Bind resource services and publication ownership to one node execution."""

    registered_node_entry: NodeRegistrationRecord
    node_result_store: NodeResultStore
    media_runtime_service: MediaLibraryService
    target_canvas_identifier: int
    canvas_node_identifier: str
    is_trial_execution: bool
    execution_checkpoint_callback: Callable[[], None]
    host_prompt_identifier: str | None

    @property
    def registered_node_type(self) -> str:
        """Return the type owning this cache slot."""
        return self.registered_node_entry.declared_node_definition.node_type_identifier

    @property
    def result_publication_kind(self) -> NodePublicationKind:
        """Keep temporary previews separate from formal outputs."""
        return "preview" if self.is_trial_execution else "output"

    def convert_to_comfy_image(self, source_image_reference: object) -> numpy.ndarray:
        """Decode one leased frame and prepare the native writer's RGB batch.

        Args:
            source_image_reference: Image published on this canvas.
        """
        (validated_frame_reference,) = _validate_source_references(source_image_reference, self.target_canvas_identifier)
        with (
            self.node_result_store.open_node_computation(
                self.target_canvas_identifier,
                self.canvas_node_identifier,
                self.node_result_store.estimate_execution_peak_bytes(validated_frame_reference, is_display_request=False),
                is_preview_execution=self.is_trial_execution,
                execution_interrupt_callback=self.execution_checkpoint_callback,
            ),
            self.node_result_store.acquire_result_path(
                validated_frame_reference,
                is_formal_lease=not self.is_trial_execution,
            ) as leased_frame_path,
        ):
            if leased_frame_path.suffix.lower() in (".fit", ".fits", ".fts"):
                with open_working_image_pixels(leased_frame_path) as working_image_pixels:
                    return build_comfy_image_batch(working_image_pixels)
            with open_node_image_matrix(leased_frame_path) as mapped_image_pixels:
                return build_comfy_image_batch(mapped_image_pixels)

    def cache_image_tensor(self, input_image_tensor: object) -> PublishedNodeExecutionResult:
        """Publish one native image as a float32 canvas frame.

        Args:
            input_image_tensor: Host tensor with a single batch member.
        """
        import torch

        if (
            not isinstance(input_image_tensor, torch.Tensor)
            or not input_image_tensor.is_floating_point()
            or input_image_tensor.ndim != 4
            or input_image_tensor.shape[0] != 1
            or input_image_tensor.shape[-1] not in (1, 3)
            or not input_image_tensor.numel()
        ):
            raise ValueError("Expected one floating point grayscale or RGB IMAGE")
        output_port_identifier = self.registered_node_entry.registered_output_ports[0].node_port_identifier
        with (
            self.node_result_store.open_node_computation(
                self.target_canvas_identifier,
                self.canvas_node_identifier,
                input_image_tensor.numel() * 4,
                is_preview_execution=self.is_trial_execution,
                execution_interrupt_callback=self.execution_checkpoint_callback,
            ),
            self.node_result_store.begin_result_stage(
                self.target_canvas_identifier,
                self.canvas_node_identifier,
                self.result_publication_kind,
                self.host_prompt_identifier,
                measure_matrix_bytes(tuple(input_image_tensor.shape[1:]), numpy.dtype("float32")),
                registered_node_type=self.registered_node_type,
            ) as result_execution_session,
        ):
            target_output_path = result_execution_session.staged_result_store.allocate_output_file_path(output_port_identifier, "image.npy")
            frame_pixel_matrix = input_image_tensor.detach().to(device="cpu", dtype=torch.float32).numpy()[0]
            write_node_image_matrix(target_output_path, frame_pixel_matrix)
            del frame_pixel_matrix
            self.execution_checkpoint_callback()
            result_execution_session.result_metadata_by_port[output_port_identifier] = PublishedResultMetadata(
                (input_image_tensor.shape[2], input_image_tensor.shape[1]),
                (0.0, 1.0),
                display_file_name="image.npy",
            )
            return PublishedNodeExecutionResult(
                self.result_publication_kind,
                (result_execution_session.create_node_reference(output_port_identifier),),
            )

    def save_library_asset(self, source_reference_values: object, catalog_settings_text: str) -> int:
        """Submit formal results while retaining their leases until the task ends.

        Args:
            source_reference_values: Selected single image or sequence.
            catalog_settings_text: Serialized library metadata.
        """
        if self.is_trial_execution:
            raise ValueError("Import nodes require a formal run")
        if not self.host_prompt_identifier:
            raise ValueError("Import requires a host prompt")
        source_member_records = _build_source_members(
            self.node_result_store,
            _validate_source_references(source_reference_values, self.target_canvas_identifier),
            True,
        )
        return _import_source_members(
            self.media_runtime_service,
            self.node_result_store,
            source_member_records,
            catalog_settings_text,
            isinstance(source_reference_values, tuple),
            self.host_prompt_identifier,
            self.canvas_node_identifier,
        )

    def merge_sequence_members(
        self,
        image_input_group: dict[str, object],
        sequence_input_group: dict[str, object],
    ) -> PublishedNodeExecutionResult:
        """Resolve dynamic slots in numeric order and retain the first occurrence of each source.

        Args:
            image_input_group: Connected image slots.
            sequence_input_group: Connected sequence slots.
        """
        connected_source_references: list[PublishedNodeReference] = []
        for dynamic_input_group, dynamic_input_values in zip(
            self.registered_node_entry.registered_input_ports,
            (image_input_group, sequence_input_group),
            strict=True,
        ):
            for dynamic_input_key in sorted(
                dynamic_input_values,
                key=lambda dynamic_input_identifier: int(
                    dynamic_input_identifier.removeprefix(dynamic_input_group.dynamic_port_prefix or "")
                ),
            ):
                connected_source_references.extend(
                    _validate_source_references(dynamic_input_values[dynamic_input_key], self.target_canvas_identifier)
                )
        unique_members_by_origin: dict[Path | PublishedNodeReference, PublishedSourceMemberAlias] = {}
        for source_member_record in _build_source_members(
            self.node_result_store,
            tuple(connected_source_references),
            not self.is_trial_execution,
        ):
            source_origin_reference = self.node_result_store.resolve_source_origin(source_member_record.node_result_reference)
            unique_members_by_origin.setdefault(source_origin_reference, source_member_record)
        return self._publish_selected_members(_normalize_member_names(tuple(unique_members_by_origin.values())))

    def select_sequence_members(
        self,
        sequence_reference_values: object,
        selected_frame_names: str,
        *,
        is_multi_selection: bool,
    ) -> PublishedNodeExecutionResult:
        """Select by display name while preserving the requested order.

        Args:
            sequence_reference_values: Published sequence references.
            selected_frame_names: One name or a JSON array.
            is_multi_selection: Whether to return an ordered sequence.
        """
        selected_source_members = _build_source_members(
            self.node_result_store,
            _validate_source_references(sequence_reference_values, self.target_canvas_identifier),
            not self.is_trial_execution,
        )
        source_member_records = _select_named_members(selected_source_members, selected_frame_names, is_multi_selection)
        if not is_multi_selection and Path(source_member_records[0].member_display_filename).suffix.lower() not in _EXTRACT_IMAGE_SUFFIXES:
            raise ValueError("Select an image")
        return self._publish_selected_members(source_member_records)

    def _publish_selected_members(
        self,
        source_member_records: tuple[PublishedSourceMemberAlias, ...],
    ) -> PublishedNodeExecutionResult:
        """Publish ordered references with display metadata, without copying pixels.

        Args:
            source_member_records: Existing canvas members selected for this output.
        """
        if not source_member_records:
            raise ValueError("The source contains no available files")
        declared_output_port = self.registered_node_entry.registered_output_ports[0]
        source_references_by_port: dict[str, AuthorizedSourceFile | PublishedNodeReference] = {}
        reference_metadata_by_port = {}
        for source_member_index, source_member_record in enumerate(source_member_records):
            output_port_id = (
                f"{declared_output_port.node_port_identifier}.{source_member_index}"
                if declared_output_port.port_media_kind == "folder"
                else declared_output_port.node_port_identifier
            )
            source_references_by_port[output_port_id] = source_member_record.node_result_reference
            reference_metadata_by_port[output_port_id] = PublishedResultMetadata(
                member_frame_count=len(source_member_records),
                display_file_name=source_member_record.member_display_filename,
            )
        effective_publication_kind, published_node_references = self.node_result_store.publish_node_references(
            self.target_canvas_identifier,
            self.canvas_node_identifier,
            self.result_publication_kind,
            source_references_by_port,
            reference_metadata_by_port,
            registered_node_type=self.registered_node_type,
        )
        return PublishedNodeExecutionResult(effective_publication_kind, published_node_references)


def _parse_import_catalog(raw_catalog_payload: str, *, is_folder_import: bool) -> dict[str, object]:
    """Parse and validate editable import catalog settings.

    Args:
        raw_catalog_payload: JSON settings supplied by the node parameters.
        is_folder_import: Whether the source imports as a sequence folder.

    Returns:
        Accepted catalog fields with the resolved asset role.
    """
    try:
        parsed_import_settings = json.loads(raw_catalog_payload or "{}")
    except json.JSONDecodeError as catalog_parse_error:
        raise ValueError("Edit import settings") from catalog_parse_error
    if not isinstance(parsed_import_settings, dict):
        raise ValueError("Edit import settings")
    provided_catalog_values = parsed_import_settings.get("catalog")
    if not isinstance(provided_catalog_values, dict) or {
        "asset_type",
        "kind",
        "master_type",
    }.intersection(provided_catalog_values):
        raise ValueError("Edit import settings")
    allowed_catalog_roles = ("intermediate", "result") if is_folder_import else ("result", "intermediate", "master")
    selected_catalog_role = provided_catalog_values.get("role", allowed_catalog_roles[0])
    if selected_catalog_role not in allowed_catalog_roles:
        raise ValueError("Edit import settings")
    accepted_catalog_values_by_field = {
        catalog_field_name: catalog_field_value
        for catalog_field_name, catalog_field_value in provided_catalog_values.items()
        if catalog_field_name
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
    requested_asset_name = accepted_catalog_values_by_field.get("name")
    if not isinstance(requested_asset_name, str) or not requested_asset_name.strip():
        raise ValueError("Enter the asset name in import settings")
    accepted_catalog_values_by_field["role"] = selected_catalog_role
    return accepted_catalog_values_by_field


def _build_workflow_snapshot(source_file_path: Path, source_file_name: str) -> _ImportSourceSnapshot:
    """Describe a leased canvas matrix without reading its pixel payload.

    Args:
        source_file_path: Output under the active cache lease.
        source_file_name: Logical filename in the connected sequence.
    """
    if source_file_path.suffix.lower() != NODE_IMAGE_SUFFIX:
        return _ImportSourceSnapshot(source_file_path, source_file_name, None, is_path_admitted=True)
    source_file_identity = read_media_file_identity(source_file_path, is_single_link_required=True)
    with source_file_path.open("rb") as source_image_stream:
        image_array_shape, image_sample_dtype, _ = read_node_image_header(source_image_stream)
    image_height_pixels, image_width_pixels, image_channel_count = image_array_shape
    media_probe_facts = MediaProbeFactsRecord(
        "npy",
        source_file_identity.media_size_bytes,
        image_width_pixels,
        image_height_pixels,
        image_channel_count,
        "mono" if image_channel_count == 1 else "rgb" if image_channel_count == 3 else "unknown",
        image_sample_dtype.itemsize * 8,
        image_sample_dtype.name,
        {"array_shape": [image_height_pixels, image_width_pixels, image_channel_count]},
    )
    media_probe_result = MediaProbeResult(
        "to_zarr",
        "npy",
        "zarr",
        media_probe_facts.pixel_value_representation,
        media_probe_facts.sample_bit_depth,
        "unknown",
        media_probe_facts.media_format_properties,
        media_probe_facts.estimated_decoded_bytes,
        (),
        (),
        media_probe_facts,
    )
    return _ImportSourceSnapshot(
        source_file_path,
        source_file_name,
        None,
        source_file_fingerprint=source_file_identity,
        media_probe_result=media_probe_result,
        is_path_admitted=True,
    )


def _import_source_members(
    media_runtime_service: MediaLibraryService,
    node_result_store: NodeResultStore,
    source_member_records: tuple[PublishedSourceMemberAlias, ...],
    raw_catalog_payload: str,
    is_folder_import: bool,
    host_prompt_identifier: str,
    canvas_node_identifier: str,
) -> int:
    """Import selected source members as an idempotent library operation.

    Args:
        media_runtime_service: Managed media runtime owning import plans and commits.
        node_result_store: Store owning source publication leases.
        source_member_records: Ordered source members to import.
        raw_catalog_payload: JSON catalog settings for the imported asset.
        is_folder_import: Whether the imported asset is a sequence folder.
        host_prompt_identifier: Active host prompt identifier.
        canvas_node_identifier: Node identifier used in the idempotency key.

    Returns:
        Identifier of the accepted or previously recorded operation, independent of worker completion.
    """
    import_operation_key = f"workflow-{host_prompt_identifier}-{canvas_node_identifier.replace('.', '_')}"

    def lookup_workflow_import_id() -> int:
        """Read the durable operation for this prompt and node without submitting again."""
        return lookup_operation_receipt(
            media_runtime_service,
            "import",
            import_operation_key,
            operation_caller_scope="workbench",
        ).media_operation_identifier

    try:
        return lookup_workflow_import_id()
    except AstroPhotoError as operation_lookup_error:
        if operation_lookup_error.application_error_code != ApplicationErrorCode.RESOURCE_NOT_FOUND:
            raise
    validated_catalog_fields = _parse_import_catalog(raw_catalog_payload, is_folder_import=is_folder_import)
    lease_context_stack = ExitStack()
    unsubmitted_preview_id: str | None = None

    def retain_import_leases(scheduled_import_job: Future[None]) -> None:
        """Keep publication leases alive until the scheduled import job finishes.

        Args:
            scheduled_import_job: Scheduled import job whose completion releases the leases.
        """
        held_workflow_leases = lease_context_stack.pop_all()
        scheduled_import_job.add_done_callback(lambda completed_import_job: held_workflow_leases.close())

    try:
        import_workflow_sources = [
            _build_workflow_snapshot(
                lease_context_stack.enter_context(node_result_store.acquire_result_path(source_member_record.node_result_reference)),
                source_member_record.member_display_filename,
            )
            for source_member_record in source_member_records
        ]
        validated_import_input = MediaImportInput.model_validate(
            {
                **validated_catalog_fields,
                "media_type": "sequence" if is_folder_import else "image",
                "order": "explicit",
                "source": HostPathsSource(
                    kind="host_paths",
                    paths=[str(import_workflow_source.source_file_path) for import_workflow_source in import_workflow_sources],
                ),
            }
        )
        preview_import_plan = build_import_preview(
            media_runtime_service, validated_import_input, workflow_import_sources=import_workflow_sources
        )
        unsubmitted_preview_id = preview_import_plan.import_preview_identifier
        accepted_import_result = commit_import_plan(
            media_runtime_service,
            unsubmitted_preview_id,
            import_operation_key,
            operation_scheduled_callback=retain_import_leases,
        )
        unsubmitted_preview_id = None
        return accepted_import_result.media_operation_identifier
    except AstroPhotoError as import_operation_error:
        if import_operation_error.application_error_code == ApplicationErrorCode.WRITE_UNCONFIRMED:
            unsubmitted_preview_id = None
            return lookup_workflow_import_id()
        raise
    finally:
        lease_context_stack.close()
        if unsubmitted_preview_id:
            cancel_import_plan(
                media_runtime_service,
                unsubmitted_preview_id,
                operation_caller_scope="workbench",
            )
