"""HTTP routes for local Asset management actions."""

from functools import partial

from ...schemas.assets import (
    AssetDeletionImpactRecord,
    AssetDeletionInput,
    AssetDeletionReceiptRecord,
    FrameDeletionImpactRecord,
    FrameDeletionReceiptRecord,
    OpenFolderResult,
)
from ...schemas.media import (
    AcceptedMediaOperation,
    AssetExportReceiptRecord,
    AssetExportRequestInput,
    AssetRepairInput,
    AssetRepairPreviewRecord,
    ExportDestinationInput,
    ExportDestinationRecord,
    ExportVerificationRequestInput,
    OperationCancellationReceipt,
)
from ...schemas.schema_models import EmptyInputModel, IdentifierPathInput
from ...services.media.access import open_asset_folder
from ...services.media.deletion import delete_managed_asset, read_asset_deletion_impact
from ...services.media.exports.export import create_export_destination, schedule_asset_export
from ...services.media.exports.verification import verify_export_operation
from ...services.media.frame_deletion import delete_managed_frame, read_frame_deletion_impact
from ...services.media.operations import cancel_media_operation
from ...services.media.receipts import read_export_receipt
from ...services.media.repair import restore_managed_media_file
from ..dependencies import RequestStorageScope, resolve_library_services
from ..middleware.security import BrowserTargetKind, RequestAccessPolicy
from ..router import JsonHttpRouteDefinition
from .assets import AssetFilePathInput
from .media import WORKBENCH_CALLER_SCOPE

media_route_factory = partial(
    JsonHttpRouteDefinition,
    request_access_policy=RequestAccessPolicy.LIBRARY,
    browser_target_kind=BrowserTargetKind.STORAGE,
    storage_request_scope=RequestStorageScope.STORAGE,
)


def build_open_folder_routes() -> list[JsonHttpRouteDefinition]:
    """Build the HTTP route opening the registered Asset folder."""
    asset_collection_path = "/assets/{id}"
    return [
        media_route_factory(
            http_method_name="POST",
            route_path_template=asset_collection_path + "/open-folder",
            path_input_model=IdentifierPathInput,
            body_input_model=EmptyInputModel,
            is_body_required=True,
            response_output_model=OpenFolderResult,
            route_action_callback=lambda http_request_context, validated_http_input: open_asset_folder(
                resolve_library_services(http_request_context).library_media_runtime,
                validated_http_input.validated_path_input.path_resource_identifier,
            ),
        )
    ]


def build_frame_delete_routes() -> list[JsonHttpRouteDefinition]:
    """Build HTTP routes inspecting and deleting one managed Asset frame."""
    asset_frame_path = "/assets/{id}/files/{file_id}"
    return [
        media_route_factory(
            http_method_name="GET",
            route_path_template=asset_frame_path + "/deletion-impact",
            maximum_body_byte_count=0,
            path_input_model=AssetFilePathInput,
            response_output_model=FrameDeletionImpactRecord,
            route_action_callback=lambda http_request_context, validated_http_input: read_frame_deletion_impact(
                resolve_library_services(http_request_context).library_media_runtime,
                validated_http_input.validated_path_input.target_asset_identifier,
                validated_http_input.validated_path_input.managed_file_identifier,
            ),
        ),
        media_route_factory(
            http_method_name="DELETE",
            route_path_template=asset_frame_path,
            path_input_model=AssetFilePathInput,
            body_input_model=AssetDeletionInput,
            is_body_required=True,
            response_output_model=FrameDeletionReceiptRecord,
            route_action_callback=lambda http_request_context, validated_http_input: delete_managed_frame(
                resolve_library_services(http_request_context).library_media_runtime,
                validated_http_input.validated_path_input.target_asset_identifier,
                validated_http_input.validated_path_input.managed_file_identifier,
                validated_http_input.validated_body_input,
            ),
        ),
    ]


def build_asset_delete_routes() -> list[JsonHttpRouteDefinition]:
    """Build HTTP routes inspecting and deleting one registered Asset."""
    asset_collection_path = "/assets/{id}"
    return [
        media_route_factory(
            http_method_name="GET",
            route_path_template=asset_collection_path + "/deletion-impact",
            maximum_body_byte_count=0,
            path_input_model=IdentifierPathInput,
            response_output_model=AssetDeletionImpactRecord,
            route_action_callback=lambda http_request_context, validated_http_input: read_asset_deletion_impact(
                resolve_library_services(http_request_context).library_media_runtime,
                validated_http_input.validated_path_input.path_resource_identifier,
            ),
        ),
        media_route_factory(
            http_method_name="DELETE",
            route_path_template=asset_collection_path,
            path_input_model=IdentifierPathInput,
            body_input_model=AssetDeletionInput,
            is_body_required=True,
            response_output_model=AssetDeletionReceiptRecord,
            route_action_callback=lambda http_request_context, validated_http_input: delete_managed_asset(
                resolve_library_services(http_request_context).library_media_runtime,
                validated_http_input.validated_path_input.path_resource_identifier,
                validated_http_input.validated_body_input,
            ),
        ),
    ]


def build_repair_routes() -> list[JsonHttpRouteDefinition]:
    """Build the HTTP route restoring one missing managed Asset file."""
    return [
        media_route_factory(
            http_method_name="POST",
            route_path_template="/assets/{id}/files/{file_id}/repairs",
            path_input_model=AssetFilePathInput,
            body_input_model=AssetRepairInput,
            is_body_required=True,
            response_output_model=AssetRepairPreviewRecord | AcceptedMediaOperation,
            success_status_code=lambda route_result_mapping: 202 if "operation_id" in route_result_mapping else 200,
            route_action_callback=lambda http_request_context, validated_http_input: restore_managed_media_file(
                resolve_library_services(http_request_context).library_media_runtime,
                validated_http_input.validated_path_input.target_asset_identifier,
                validated_http_input.validated_path_input.managed_file_identifier,
                validated_http_input.validated_body_input,
            ),
        )
    ]


def build_export_routes() -> list[JsonHttpRouteDefinition]:
    """Build HTTP routes creating, scheduling, verifying, and reading exports."""
    return [
        media_route_factory(
            http_method_name="POST",
            route_path_template="/asset-export-destinations",
            body_input_model=ExportDestinationInput,
            is_body_required=True,
            response_output_model=ExportDestinationRecord,
            route_action_callback=lambda http_request_context, validated_http_input: create_export_destination(
                resolve_library_services(http_request_context).library_media_runtime,
                validated_http_input.validated_body_input,
            ),
        ),
        media_route_factory(
            http_method_name="POST",
            route_path_template="/assets/{id}/exports",
            path_input_model=IdentifierPathInput,
            body_input_model=AssetExportRequestInput,
            is_body_required=True,
            response_output_model=AcceptedMediaOperation,
            success_status_code=202,
            route_action_callback=lambda http_request_context, validated_http_input: schedule_asset_export(
                resolve_library_services(http_request_context).library_media_runtime,
                validated_http_input.validated_path_input.path_resource_identifier,
                validated_http_input.validated_body_input,
            ),
        ),
        media_route_factory(
            http_method_name="GET",
            route_path_template="/asset-exports/{id}",
            path_input_model=IdentifierPathInput,
            maximum_body_byte_count=0,
            response_output_model=AssetExportReceiptRecord,
            route_action_callback=lambda http_request_context, validated_http_input: read_export_receipt(
                resolve_library_services(http_request_context).library_media_runtime,
                validated_http_input.validated_path_input.path_resource_identifier,
            ),
        ),
        media_route_factory(
            http_method_name="POST",
            route_path_template="/asset-exports/{id}/verify",
            path_input_model=IdentifierPathInput,
            body_input_model=ExportVerificationRequestInput,
            is_body_required=True,
            response_output_model=AcceptedMediaOperation,
            success_status_code=202,
            route_action_callback=lambda http_request_context, validated_http_input: verify_export_operation(
                resolve_library_services(http_request_context).library_media_runtime,
                validated_http_input.validated_path_input.path_resource_identifier,
                validated_http_input.validated_body_input,
            ),
        ),
        media_route_factory(
            http_method_name="POST",
            route_path_template="/asset-exports/{id}/cancel",
            path_input_model=IdentifierPathInput,
            body_input_model=EmptyInputModel,
            is_body_required=True,
            response_output_model=OperationCancellationReceipt,
            success_status_code=202,
            route_action_callback=lambda http_request_context, validated_http_input: cancel_media_operation(
                resolve_library_services(http_request_context).library_media_runtime,
                validated_http_input.validated_path_input.path_resource_identifier,
                operation_caller_scope=WORKBENCH_CALLER_SCOPE,
                media_operation_kind="export",
            ),
        ),
    ]


def build_media_management_routes() -> list[JsonHttpRouteDefinition]:
    """Build every local Asset management HTTP route."""
    return [
        *build_open_folder_routes(),
        *build_frame_delete_routes(),
        *build_asset_delete_routes(),
        *build_repair_routes(),
        *build_export_routes(),
    ]
