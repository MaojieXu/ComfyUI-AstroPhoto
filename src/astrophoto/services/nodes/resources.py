"""Execute Core resource declarations using session references and the asset importer."""

import json
from collections.abc import Callable
from concurrent.futures import Future
from contextlib import ExitStack
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, cast

from sqlalchemy.orm import Session

from ...core.errors.catalog import ApplicationErrorCode
from ...core.errors.exceptions import AstroPhotoError
from ...core.filesystem.paths import validate_storage_filename
from ...database.models.assets import ManagedFileRecord, MediaAssetRecord
from ...database.repositories.assets.files import build_file_identity_statement, get_node_source_asset, load_node_file_members
from ...nodes import NodeRegistrationRecord
from ...schemas.media import HostPathsSource, MediaImportInput
from ...storage.matrices import ZARR_IMAGE_SUFFIX
from ...storage.media import MediaFileIdentity
from ...storage.media.identity import MEDIA_COPY_CHUNK_BYTES
from ...storage.media.reading import read_authorized_source_identity
from ..media.imports.commit import commit_import_plan
from ..media.imports.models import _ImportSourceSnapshot
from ..media.imports.preview import build_import_preview, cancel_import_plan
from ..media.imports.sources import validate_external_source_path
from ..media.receipts import lookup_operation_receipt
from ..media.runtime import MediaLibraryService
from .execution import PublishedNodeExecutionResult
from .results import (
    AuthorizedSourceFile,
    NodePublicationKind,
    NodeResultStore,
    PublishedNodeReference,
    PublishedResultMetadata,
)

_ASSET_LOCATOR_PREFIX = "asset:"
_EXTRACT_IMAGE_SUFFIXES = frozenset({".fit", ".fits", ".fts", ZARR_IMAGE_SUFFIX})


@dataclass(frozen=True)
class NodeSourceMemberRecord[TSourceReference: AuthorizedSourceFile | PublishedNodeReference]:
    """One selectable source member bound to a node input reference."""

    member_display_filename: str
    node_result_reference: TSourceReference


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
                return AssetNodeSourceRecord("AstroPhotoImageSource", source_display_title, source_input_locator)
            is_folder_source = library_asset_record.asset_media_type == "sequence"
        else:
            matched_file_row = load_node_file_members(database_read_session, {target_asset_identifier}, {managed_file_identifier}).get(
                managed_file_identifier
            )
            if matched_file_row is None or matched_file_row[0].asset_media_type != "sequence" or matched_file_row[1].is_file_excluded:
                raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
            source_display_title = matched_file_row[1].managed_file_original_filename
            return AssetNodeSourceRecord("AstroPhotoImageSource", source_display_title, f"{source_input_locator}:{managed_file_identifier}")

    return AssetNodeSourceRecord(
        "AstroPhotoFolderSource" if is_folder_source else "AstroPhotoFileSource",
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
    managed_media_paths = media_runtime_service.managed_media_paths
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
    """Resolve a host path or library locator into ordered source file members.

    Args:
        media_runtime_service: Managed media runtime supplying database and file operations.
        source_selector_value: Host path or library asset locator.
        is_folder_source: Whether the selected source is a folder sequence.

    Returns:
        Ordered source file member records.
    """
    if not source_selector_value.startswith(_ASSET_LOCATOR_PREFIX):
        resolved_source_path = validate_external_source_path(media_runtime_service, source_selector_value)
        if not is_folder_source and resolved_source_path.is_file():
            return (
                NodeSourceMemberRecord(
                    resolved_source_path.name,
                    AuthorizedSourceFile(
                        resolved_source_path,
                        read_authorized_source_identity(resolved_source_path),
                    ),
                ),
            )
        if is_folder_source and resolved_source_path.is_dir():
            source_directory_entries = sorted(
                resolved_source_path.iterdir(),
                key=lambda source_directory_entry: (
                    source_directory_entry.name.casefold(),
                    source_directory_entry.name,
                ),
            )
            return tuple(
                NodeSourceMemberRecord(
                    source_directory_entry.name,
                    AuthorizedSourceFile(
                        source_directory_entry,
                        read_authorized_source_identity(source_directory_entry),
                    ),
                )
                for source_directory_entry in source_directory_entries
                if not source_directory_entry.is_symlink() and source_directory_entry.is_file()
            )
        raise FileNotFoundError("Selected source is unavailable")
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
        accepted_media_types = ("sequence",) if is_folder_source or member_separator_text else ("image", "video")
        if library_asset_record is None or library_asset_record.asset_media_type not in accepted_media_types:
            raise AstroPhotoError(
                ApplicationErrorCode.RESOURCE_NOT_FOUND,
                public_error_details={"reason": "reselect_source"},
            )
        managed_file_query = build_file_identity_statement(
            database_asset_identifier, int(managed_file_id_text) if member_separator_text else None
        ).where(ManagedFileRecord.is_file_excluded.is_(False))
        source_member_records = tuple(
            NodeSourceMemberRecord(
                stored_file_name,
                _build_managed_source(media_runtime_service, library_asset_record, stored_file_name, registered_file_fingerprint),
            )
            for _, _, stored_file_name, registered_file_fingerprint in database_read_session.execute(managed_file_query)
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


def _copy_source_members(
    registered_node_entry: NodeRegistrationRecord,
    node_result_store: NodeResultStore,
    target_canvas_identifier: int,
    canvas_node_identifier: str,
    output_port_identifier: str,
    source_member_records: tuple[PublishedSourceMemberAlias, ...],
    copy_checkpoint_callback: Callable[[], None],
) -> PublishedNodeExecutionResult:
    """Copy selected source members into a single staged output publication.

    Args:
        registered_node_entry: Registered resource node entry handling the copy.
        node_result_store: Store owning publication leases and staged output.
        target_canvas_identifier: Canvas identifier that owns the node.
        canvas_node_identifier: Node identifier within that canvas.
        output_port_identifier: Declared output port root name.
        source_member_records: Ordered source members to copy.
        copy_checkpoint_callback: Callback checking cancellation between copy blocks.

    Returns:
        Published formal result references for the copied files.
    """
    with ExitStack() as resource_lease_stack:
        leased_source_entries = [
            resource_lease_stack.enter_context(node_result_store.acquire_result_with_metadata(source_member_record.node_result_reference))
            for source_member_record in source_member_records
        ]
        total_stage_bytes = sum(source_filesystem_path.stat().st_size for source_filesystem_path, _, _ in leased_source_entries)
        with node_result_store.begin_result_stage(
            target_canvas_identifier,
            canvas_node_identifier,
            "output",
            source_member_records,
            total_stage_bytes,
            registered_node_type=registered_node_entry.declared_node_definition.node_type_identifier,
        ) as result_execution_session:
            for source_member_index, (
                source_member_record,
                (source_filesystem_path, _, upstream_result_metadata),
            ) in enumerate(zip(source_member_records, leased_source_entries, strict=True)):
                output_port_id = f"{output_port_identifier}.{source_member_index}"
                target_output_path = result_execution_session.staged_result_store.allocate_output_file_path(
                    output_port_id,
                    source_member_record.member_display_filename,
                )
                with source_filesystem_path.open("rb") as source_file_handle, target_output_path.open("xb") as destination_file_handle:
                    while source_chunk_bytes := source_file_handle.read(MEDIA_COPY_CHUNK_BYTES):
                        copy_checkpoint_callback()
                        if result_execution_session.node_cancellation_event.is_set():
                            raise RuntimeError("Node removed")
                        destination_file_handle.write(source_chunk_bytes)
                source_origin_reference = node_result_store.resolve_source_origin(source_member_record.node_result_reference)
                result_execution_session.result_metadata_by_port[output_port_id] = replace(
                    upstream_result_metadata,
                    member_frame_count=len(source_member_records),
                    display_file_name=source_member_record.member_display_filename,
                    source_origin_reference_or_path=source_origin_reference,
                )
        return PublishedNodeExecutionResult(
            "output",
            tuple(
                result_execution_session.create_node_reference(output_port_id)
                for output_port_id in result_execution_session.staged_result_store.relative_file_keys_by_port
            ),
        )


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
) -> PublishedNodeExecutionResult | int:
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
        Published result references or an imported operation identifier.
    """
    selected_resource_action = registered_node_entry.declared_node_definition.resource_action_kind
    result_publication_kind: NodePublicationKind = "preview" if is_trial_execution else "output"
    execution_checkpoint_callback()
    if selected_resource_action in ("file", "folder"):
        source_member_records = list_source_file_members(
            media_runtime_service,
            supplied_parameter_values["source"],
            selected_resource_action == "folder",
        )
    elif selected_resource_action in ("collect_image", "collect_folder"):
        if is_trial_execution:
            raise ValueError("Import nodes require a formal run")
        if not host_prompt_identifier:
            raise ValueError("Import requires a host prompt")
        source_member_records = _build_source_members(
            node_result_store,
            _validate_source_references(supplied_parameter_values["source"], target_canvas_identifier),
            True,
        )
        return _import_source_members(
            media_runtime_service,
            node_result_store,
            source_member_records,
            supplied_parameter_values["catalog"],
            selected_resource_action == "collect_folder",
            host_prompt_identifier,
            canvas_node_identifier,
        )
    elif selected_resource_action == "aggregate":
        connected_source_references: list[PublishedNodeReference] = []
        for dynamic_input_group in registered_node_entry.registered_input_ports:
            dynamic_input_values = supplied_parameter_values.get(
                dynamic_input_group.node_port_identifier,
                {},
            )
            for dynamic_input_key in sorted(
                dynamic_input_values,
                key=lambda dynamic_input_identifier: int(
                    dynamic_input_identifier.removeprefix(dynamic_input_group.dynamic_port_prefix or "")
                ),
            ):
                connected_source_references.extend(
                    _validate_source_references(
                        dynamic_input_values[dynamic_input_key],
                        target_canvas_identifier,
                    )
                )
        unique_members_by_origin: dict[Path | PublishedNodeReference, PublishedSourceMemberAlias] = {}
        for source_member_record in _build_source_members(
            node_result_store,
            tuple(connected_source_references),
            not is_trial_execution,
        ):
            source_origin_reference = node_result_store.resolve_source_origin(source_member_record.node_result_reference)
            unique_members_by_origin.setdefault(source_origin_reference, source_member_record)
        source_member_records = _normalize_member_names(tuple(unique_members_by_origin.values()))
    else:
        selected_source_members = _build_source_members(
            node_result_store,
            _validate_source_references(
                supplied_parameter_values["folder_path"],
                target_canvas_identifier,
            ),
            not is_trial_execution,
        )
        source_member_records = _select_named_members(
            selected_source_members,
            supplied_parameter_values.get("selection", ""),
            selected_resource_action == "select",
        )
        if (
            selected_resource_action == "extract"
            and Path(source_member_records[0].member_display_filename).suffix.lower() not in _EXTRACT_IMAGE_SUFFIXES
        ):
            raise ValueError("Select an image")
    if not source_member_records:
        raise ValueError("The source contains no available files")
    declared_output_port = registered_node_entry.registered_output_ports[0]
    if selected_resource_action in ("aggregate", "select"):
        if not is_trial_execution:
            return _copy_source_members(
                registered_node_entry,
                node_result_store,
                target_canvas_identifier,
                canvas_node_identifier,
                declared_output_port.node_port_identifier,
                source_member_records,
                execution_checkpoint_callback,
            )
        matched_formal_publication = node_result_store.lookup_published_results(
            target_canvas_identifier,
            canvas_node_identifier,
            source_member_records,
            registered_node_type=registered_node_entry.declared_node_definition.node_type_identifier,
            is_formal_only_lookup=True,
        )
        if matched_formal_publication:
            return PublishedNodeExecutionResult(*matched_formal_publication)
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
    effective_publication_kind, published_node_references = node_result_store.publish_node_references(
        target_canvas_identifier,
        canvas_node_identifier,
        result_publication_kind,
        source_references_by_port,
        reference_metadata_by_port,
        registered_node_type=registered_node_entry.declared_node_definition.node_type_identifier,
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
            _ImportSourceSnapshot(
                lease_context_stack.enter_context(node_result_store.acquire_result_path(source_member_record.node_result_reference)),
                source_member_record.member_display_filename,
                None,
                is_path_admitted=True,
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
