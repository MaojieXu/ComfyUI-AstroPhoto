"""Expose local storage settings to the verified workbench only."""

import errno
from functools import partial
from pathlib import Path

from pydantic import RootModel

from ...core.errors.catalog import ApplicationErrorCode
from ...core.errors.exceptions import AstroPhotoError
from ...core.i18n import translate_public_message
from ...host.source_dialog import select_host_source_path
from ...schemas.archives import ArchiveSettingsRequest, ArchiveStatusResponse
from ...schemas.backups import (
    BackupConfirmationRequest,
    BackupHistoryResponse,
    BackupImpactRequest,
    BackupImpactResponse,
    BackupRemovalResponse,
    BackupSettingsRequest,
    BackupSubmissionRequest,
)
from ...schemas.media import AcceptedMediaOperation, MediaOperationDetailRecord, OperationCancellationReceipt
from ...schemas.schema_models import EmptyInputModel, IdentifierPathInput
from ...schemas.storage_actions import (
    CacheClearRequest,
    CacheUsageResponse,
    StorageImpactRequest,
    StorageImpactResponse,
    StorageRetirementRequest,
    StorageTransferRequest,
)
from ...schemas.storage_management import (
    StorageCatalogResponse,
    StorageDirectoryRequest,
    StorageDirectoryResponse,
    StorageLocationCreationRequest,
    StorageLocationPatch,
    StoragePolicyPatch,
    StoragePolicyPath,
    StorageReconnectRequest,
)
from ...services.nodes.maintenance import inspect_cache_usage
from ...services.storage.archival_policy import read_storage_archive_status, update_archive_settings
from ...services.storage.archive import submit_image_archive
from ...services.storage.backup import delete_backup_version, submit_backup_operation
from ...services.storage.backup_plan import build_backup_impact
from ...services.storage.collections import read_backup_history, update_backup_settings
from ...services.storage.impact import build_storage_impact, remove_storage_location
from ...services.storage.jobs import cancel_storage_operation, reconcile_storage_operation
from ...services.storage.migration import submit_asset_migration
from ...services.storage.service import StorageManagementService
from ..dependencies import resolve_library_services
from ..middleware.security import CallerAccessKind
from ..router import JsonHttpRouteDefinition, library_media_route_factory


def _select_storage_directory(
    storage_management_service: StorageManagementService,
    directory_selection_request: StorageDirectoryRequest,
) -> StorageDirectoryResponse:
    """Sign a desktop selection only for its current library and specific purpose.

    Args:
        storage_management_service: Verified library storage scope.
        directory_selection_request: Requested purpose and dialog language.
    """
    directory_dialog_response = select_host_source_path(
        "folder", translate_public_message("dialogs.select_source", directory_selection_request.dialog_language_code)
    )
    selected_directory_path = directory_dialog_response["path"]
    if not isinstance(selected_directory_path, str):
        return StorageDirectoryResponse(status=directory_dialog_response["status"])
    return storage_management_service.create_storage_directory_grant(
        Path(selected_directory_path), directory_selection_request.directory_selection_purpose
    )


def _build_storage_handler(storage_action_callback):
    """Keep file failures isolated from the protocol and pass only typed arguments.

    Args:
        storage_action_callback: Synchronous action dispatched off the event loop.
    """

    def dispatch_storage_request(http_request_context, validated_http_input):
        """Resolve the active library inside the request lease.

        Args:
            http_request_context: Protected workbench request.
            validated_http_input: Validated path and JSON inputs.
        """
        storage_management_service = resolve_library_services(http_request_context).storage_management_service
        storage_action_arguments = []
        if isinstance(validated_http_input.validated_path_input, IdentifierPathInput):
            storage_action_arguments.append(validated_http_input.validated_path_input.path_resource_identifier)
        elif isinstance(validated_http_input.validated_path_input, StoragePolicyPath):
            storage_action_arguments.append(validated_http_input.validated_path_input.storage_location_purpose)
        if validated_http_input.validated_body_input is not None:
            storage_action_arguments.append(validated_http_input.validated_body_input)
        try:
            return storage_action_callback(storage_management_service, *storage_action_arguments)
        except (OSError, ValueError) as directory_access_error:
            if isinstance(directory_access_error, OSError) and (
                directory_access_error.errno == errno.ENOSPC or getattr(directory_access_error, "winerror", 0) in (39, 112)
            ):
                raise AstroPhotoError(ApplicationErrorCode.INSUFFICIENT_DISK_SPACE) from directory_access_error
            raise AstroPhotoError(ApplicationErrorCode.STORAGE_LOCATION_UNAVAILABLE) from directory_access_error

    return dispatch_storage_request


def _inspect_storage_impact(http_request_context, validated_http_input):
    """Compute the reviewed scope and issue a runtime-bound confirmation.

    Args:
        http_request_context: Protected library context.
        validated_http_input: Proposed operation and its selection.
    """
    active_library_services = resolve_library_services(http_request_context)
    storage_impact_request = validated_http_input.validated_body_input.root
    if isinstance(storage_impact_request, BackupImpactRequest):
        try:
            return build_backup_impact(active_library_services.library_media_runtime, storage_impact_request)[1]
        except (ValueError, OSError) as backup_access_error:
            raise AstroPhotoError(ApplicationErrorCode.STORAGE_LOCATION_UNAVAILABLE) from backup_access_error
    if storage_impact_request.storage_action_kind != "cache_clear":
        return build_storage_impact(active_library_services, storage_impact_request).storage_impact_response
    return inspect_cache_usage(
        active_library_services.canvas_result_cache,
        active_library_services.asset_record_service.asset_token_manager,
        storage_impact_request.storage_location_id,
        should_confirm_cleanup=True,
    )


def _clear_reviewed_cache(http_request_context, validated_http_input):
    """Recheck a cleanup grant and retire only previously reviewed idle files.

    Args:
        http_request_context: Protected library context.
        validated_http_input: Signed selection and eligible generations.
    """
    active_library_services = resolve_library_services(http_request_context)
    cache_clear_request = validated_http_input.validated_body_input
    return inspect_cache_usage(
        active_library_services.canvas_result_cache,
        active_library_services.asset_record_service.asset_token_manager,
        cache_clear_request.storage_location_id,
        cache_clear_request=cache_clear_request,
    )


def build_storage_routes() -> list[JsonHttpRouteDefinition]:
    """Register browser-only location grants, policy edits and current catalog reads."""
    storage_write_route = partial(
        library_media_route_factory,
        caller_access_kind=CallerAccessKind.BROWSER,
        is_body_required=True,
        response_output_model=StorageCatalogResponse,
    )
    return [
        library_media_route_factory(
            http_method_name="GET",
            route_path_template="/storage/archives",
            caller_access_kind=CallerAccessKind.BROWSER,
            maximum_body_byte_count=0,
            response_output_model=ArchiveStatusResponse,
            route_action_callback=lambda http_request_context, _validated_http_input: read_storage_archive_status(
                resolve_library_services(http_request_context).library_media_runtime
            ),
        ),
        storage_write_route(
            http_method_name="PATCH",
            route_path_template="/storage/archives/settings",
            body_input_model=ArchiveSettingsRequest,
            response_output_model=ArchiveStatusResponse,
            route_action_callback=lambda http_request_context, validated_http_input: update_archive_settings(
                resolve_library_services(http_request_context).library_media_runtime, validated_http_input.validated_body_input
            ),
        ),
        storage_write_route(
            http_method_name="POST",
            route_path_template="/storage/archives",
            body_input_model=StorageTransferRequest,
            response_output_model=AcceptedMediaOperation,
            success_status_code=202,
            route_action_callback=lambda http_request_context, validated_http_input: submit_image_archive(
                resolve_library_services(http_request_context), validated_http_input.validated_body_input
            ),
        ),
        storage_write_route(
            http_method_name="POST",
            route_path_template="/storage/operations/impact",
            body_input_model=RootModel[StorageImpactRequest | BackupImpactRequest],
            response_output_model=CacheUsageResponse | StorageImpactResponse | BackupImpactResponse,
            route_action_callback=_inspect_storage_impact,
        ),
        library_media_route_factory(
            http_method_name="GET",
            route_path_template="/storage/backups",
            caller_access_kind=CallerAccessKind.BROWSER,
            maximum_body_byte_count=0,
            response_output_model=BackupHistoryResponse,
            route_action_callback=_build_storage_handler(read_backup_history),
        ),
        storage_write_route(
            http_method_name="PATCH",
            route_path_template="/storage/backups/settings",
            body_input_model=BackupSettingsRequest,
            response_output_model=BackupHistoryResponse,
            route_action_callback=_build_storage_handler(update_backup_settings),
        ),
        storage_write_route(
            http_method_name="POST",
            route_path_template="/storage/backups",
            body_input_model=BackupSubmissionRequest,
            response_output_model=AcceptedMediaOperation,
            success_status_code=202,
            route_action_callback=lambda http_request_context, validated_http_input: submit_backup_operation(
                resolve_library_services(http_request_context).library_media_runtime, validated_http_input.validated_body_input
            ),
        ),
        storage_write_route(
            http_method_name="POST",
            route_path_template="/storage/backups/{id}/restore",
            path_input_model=IdentifierPathInput,
            body_input_model=BackupSubmissionRequest,
            response_output_model=AcceptedMediaOperation,
            success_status_code=202,
            route_action_callback=lambda http_request_context, validated_http_input: submit_backup_operation(
                resolve_library_services(http_request_context).library_media_runtime,
                validated_http_input.validated_body_input,
                validated_http_input.validated_path_input.path_resource_identifier,
            ),
        ),
        storage_write_route(
            http_method_name="DELETE",
            route_path_template="/storage/backups/{id}",
            path_input_model=IdentifierPathInput,
            body_input_model=BackupConfirmationRequest,
            response_output_model=BackupRemovalResponse,
            route_action_callback=lambda http_request_context, validated_http_input: delete_backup_version(
                resolve_library_services(http_request_context).library_media_runtime,
                validated_http_input.validated_path_input.path_resource_identifier,
                validated_http_input.validated_body_input,
            ),
        ),
        storage_write_route(
            http_method_name="POST",
            route_path_template="/storage/migrations",
            body_input_model=StorageTransferRequest,
            success_status_code=202,
            response_output_model=AcceptedMediaOperation,
            route_action_callback=lambda http_request_context, validated_http_input: submit_asset_migration(
                resolve_library_services(http_request_context), validated_http_input.validated_body_input
            ),
        ),
        storage_write_route(
            http_method_name="POST",
            route_path_template="/storage/operations/{id}/cancel",
            path_input_model=IdentifierPathInput,
            body_input_model=EmptyInputModel,
            response_output_model=OperationCancellationReceipt,
            success_status_code=202,
            route_action_callback=lambda http_request_context, validated_http_input: cancel_storage_operation(
                resolve_library_services(http_request_context).library_media_runtime,
                validated_http_input.validated_path_input.path_resource_identifier,
            ),
        ),
        storage_write_route(
            http_method_name="POST",
            route_path_template="/storage/operations/{id}/reconcile",
            path_input_model=IdentifierPathInput,
            body_input_model=EmptyInputModel,
            response_output_model=MediaOperationDetailRecord,
            route_action_callback=lambda http_request_context, validated_http_input: reconcile_storage_operation(
                resolve_library_services(http_request_context).library_media_runtime,
                validated_http_input.validated_path_input.path_resource_identifier,
            ),
        ),
        storage_write_route(
            http_method_name="DELETE",
            route_path_template="/storage/locations/{id}",
            path_input_model=IdentifierPathInput,
            body_input_model=StorageRetirementRequest,
            route_action_callback=lambda http_request_context, validated_http_input: remove_storage_location(
                resolve_library_services(http_request_context),
                validated_http_input.validated_path_input.path_resource_identifier,
                validated_http_input.validated_body_input,
                is_permanent_loss=False,
            ),
        ),
        storage_write_route(
            http_method_name="POST",
            route_path_template="/storage/locations/{id}/detach",
            path_input_model=IdentifierPathInput,
            body_input_model=StorageRetirementRequest,
            route_action_callback=lambda http_request_context, validated_http_input: remove_storage_location(
                resolve_library_services(http_request_context),
                validated_http_input.validated_path_input.path_resource_identifier,
                validated_http_input.validated_body_input,
                is_permanent_loss=True,
            ),
        ),
        storage_write_route(
            http_method_name="POST",
            route_path_template="/storage/cache/clear",
            body_input_model=CacheClearRequest,
            response_output_model=CacheUsageResponse,
            route_action_callback=_clear_reviewed_cache,
        ),
        library_media_route_factory(
            http_method_name="GET",
            route_path_template="/storage/locations",
            maximum_body_byte_count=0,
            caller_access_kind=CallerAccessKind.BROWSER,
            response_output_model=StorageCatalogResponse,
            route_action_callback=_build_storage_handler(StorageManagementService.read_storage_catalog),
        ),
        library_media_route_factory(
            http_method_name="POST",
            route_path_template="/storage/locations/select",
            caller_access_kind=CallerAccessKind.BROWSER,
            body_input_model=StorageDirectoryRequest,
            is_body_required=True,
            response_output_model=StorageDirectoryResponse,
            route_action_callback=_build_storage_handler(_select_storage_directory),
        ),
        storage_write_route(
            http_method_name="POST",
            route_path_template="/storage/locations",
            body_input_model=StorageLocationCreationRequest,
            route_action_callback=_build_storage_handler(StorageManagementService.register_storage_location),
        ),
        storage_write_route(
            http_method_name="PATCH",
            route_path_template="/storage/locations/{id}",
            path_input_model=IdentifierPathInput,
            body_input_model=StorageLocationPatch,
            route_action_callback=_build_storage_handler(StorageManagementService.update_storage_location),
        ),
        storage_write_route(
            http_method_name="PATCH",
            route_path_template="/storage/policies/{purpose}",
            path_input_model=StoragePolicyPath,
            body_input_model=StoragePolicyPatch,
            route_action_callback=_build_storage_handler(StorageManagementService.update_storage_policy),
        ),
        storage_write_route(
            http_method_name="POST",
            route_path_template="/storage/locations/{id}/reconnect",
            path_input_model=IdentifierPathInput,
            body_input_model=StorageReconnectRequest,
            route_action_callback=_build_storage_handler(StorageManagementService.update_storage_location_binding),
        ),
    ]
