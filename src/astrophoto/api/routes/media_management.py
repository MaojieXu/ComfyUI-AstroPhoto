"""HTTP routes for local Asset management actions."""

from functools import partial

from ...schemas.assets import (
    AssetDeletionImpact,
    DeleteInput,
    DeleteReceipt,
    FrameDeleteReceipt,
    FrameDeletionImpact,
    OpenFolderResult,
)
from ...schemas.schema_models import Empty, IdPath
from ...schemas.media import (
    AcceptedOperation,
    CancelReceipt,
    ExportDestination,
    ExportDestinationInput,
    ExportInput,
    ExportReceipt,
    ExportVerifyInput,
    RepairInput,
    RepairPreview,
)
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
            path_input_model=IdPath,
            body_input_model=Empty,
            is_body_required=True,
            response_output_model=OpenFolderResult,
            route_action_callback=lambda http_request_context, validated_http_input: open_asset_folder(
                resolve_library_services(http_request_context).library_media_runtime,
                validated_http_input.validated_path_input.id,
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
            response_output_model=FrameDeletionImpact,
            route_action_callback=lambda http_request_context, validated_http_input: read_frame_deletion_impact(
                resolve_library_services(http_request_context).library_media_runtime,
                validated_http_input.validated_path_input.id,
                validated_http_input.validated_path_input.file_id,
            ),
        ),
        media_route_factory(
            http_method_name="DELETE",
            route_path_template=asset_frame_path,
            path_input_model=AssetFilePathInput,
            body_input_model=DeleteInput,
            is_body_required=True,
            response_output_model=FrameDeleteReceipt,
            route_action_callback=lambda http_request_context, validated_http_input: delete_managed_frame(
                resolve_library_services(http_request_context).library_media_runtime,
                validated_http_input.validated_path_input.id,
                validated_http_input.validated_path_input.file_id,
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
            path_input_model=IdPath,
            response_output_model=AssetDeletionImpact,
            route_action_callback=lambda http_request_context, validated_http_input: read_asset_deletion_impact(
                resolve_library_services(http_request_context).library_media_runtime,
                validated_http_input.validated_path_input.id,
            ),
        ),
        media_route_factory(
            http_method_name="DELETE",
            route_path_template=asset_collection_path,
            path_input_model=IdPath,
            body_input_model=DeleteInput,
            is_body_required=True,
            response_output_model=DeleteReceipt,
            route_action_callback=lambda http_request_context, validated_http_input: delete_managed_asset(
                resolve_library_services(http_request_context).library_media_runtime,
                validated_http_input.validated_path_input.id,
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
            body_input_model=RepairInput,
            is_body_required=True,
            response_output_model=RepairPreview | AcceptedOperation,
            success_status_code=lambda route_result_mapping: 202 if "operation_id" in route_result_mapping else 200,
            route_action_callback=lambda http_request_context, validated_http_input: restore_managed_media_file(
                resolve_library_services(http_request_context).library_media_runtime,
                validated_http_input.validated_path_input.id,
                validated_http_input.validated_path_input.file_id,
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
            response_output_model=ExportDestination,
            route_action_callback=lambda http_request_context, validated_http_input: create_export_destination(
                resolve_library_services(http_request_context).library_media_runtime,
                validated_http_input.validated_body_input,
            ),
        ),
        media_route_factory(
            http_method_name="POST",
            route_path_template="/assets/{id}/exports",
            path_input_model=IdPath,
            body_input_model=ExportInput,
            is_body_required=True,
            response_output_model=AcceptedOperation,
            success_status_code=202,
            route_action_callback=lambda http_request_context, validated_http_input: schedule_asset_export(
                resolve_library_services(http_request_context).library_media_runtime,
                validated_http_input.validated_path_input.id,
                validated_http_input.validated_body_input,
            ),
        ),
        media_route_factory(
            http_method_name="GET",
            route_path_template="/asset-exports/{id}",
            path_input_model=IdPath,
            maximum_body_byte_count=0,
            response_output_model=ExportReceipt,
            route_action_callback=lambda http_request_context, validated_http_input: read_export_receipt(
                resolve_library_services(http_request_context).library_media_runtime,
                validated_http_input.validated_path_input.id,
            ),
        ),
        media_route_factory(
            http_method_name="POST",
            route_path_template="/asset-exports/{id}/verify",
            path_input_model=IdPath,
            body_input_model=ExportVerifyInput,
            is_body_required=True,
            response_output_model=AcceptedOperation,
            success_status_code=202,
            route_action_callback=lambda http_request_context, validated_http_input: verify_export_operation(
                resolve_library_services(http_request_context).library_media_runtime,
                validated_http_input.validated_path_input.id,
                validated_http_input.validated_body_input,
            ),
        ),
        media_route_factory(
            http_method_name="POST",
            route_path_template="/asset-exports/{id}/cancel",
            path_input_model=IdPath,
            body_input_model=Empty,
            is_body_required=True,
            response_output_model=CancelReceipt,
            success_status_code=202,
            route_action_callback=lambda http_request_context, validated_http_input: cancel_media_operation(
                resolve_library_services(http_request_context).library_media_runtime,
                validated_http_input.validated_path_input.id,
                operation_caller_scope="workbench",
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
