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
from ...schemas.common import Empty, IdPath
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
from ..dependencies import Scope, require_services
from ..middleware.security import AccessPolicy, BrowserTarget
from ..router import JsonRoute
from .assets import AssetFilePath

media_route = partial(JsonRoute, policy=AccessPolicy.LIBRARY, target=BrowserTarget.STORAGE, scope=Scope.STORAGE)


def open_folder_routes() -> list[JsonRoute]:
    base = "/assets/{id}"
    return [
        media_route(
            method="POST",
            path=base + "/open-folder",
            path_model=IdPath,
            body_model=Empty,
            body_required=True,
            response_model=OpenFolderResult,
            action=lambda ctx, data: open_asset_folder(require_services(ctx).library_media_runtime, data.path.id),
        )
    ]


def frame_delete_routes() -> list[JsonRoute]:
    base = "/assets/{id}/files/{file_id}"
    return [
        media_route(
            method="GET",
            path=base + "/deletion-impact",
            body_limit=0,
            path_model=AssetFilePath,
            response_model=FrameDeletionImpact,
            action=lambda ctx, data: read_frame_deletion_impact(
                require_services(ctx).library_media_runtime, data.path.id, data.path.file_id
            ),
        ),
        media_route(
            method="DELETE",
            path=base,
            path_model=AssetFilePath,
            body_model=DeleteInput,
            body_required=True,
            response_model=FrameDeleteReceipt,
            action=lambda ctx, data: delete_managed_frame(
                require_services(ctx).library_media_runtime, data.path.id, data.path.file_id, data.body
            ),
        ),
    ]


def asset_delete_routes() -> list[JsonRoute]:
    base = "/assets/{id}"
    return [
        media_route(
            method="GET",
            path=base + "/deletion-impact",
            body_limit=0,
            path_model=IdPath,
            response_model=AssetDeletionImpact,
            action=lambda ctx, data: read_asset_deletion_impact(require_services(ctx).library_media_runtime, data.path.id),
        ),
        media_route(
            method="DELETE",
            path=base,
            path_model=IdPath,
            body_model=DeleteInput,
            body_required=True,
            response_model=DeleteReceipt,
            action=lambda ctx, data: delete_managed_asset(require_services(ctx).library_media_runtime, data.path.id, data.body),
        ),
    ]


def repair_routes() -> list[JsonRoute]:
    return [
        media_route(
            method="POST",
            path="/assets/{id}/files/{file_id}/repairs",
            path_model=AssetFilePath,
            body_model=RepairInput,
            body_required=True,
            response_model=RepairPreview | AcceptedOperation,
            status=lambda result: 202 if "operation_id" in result else 200,
            action=lambda ctx, data: restore_managed_media_file(
                require_services(ctx).library_media_runtime, data.path.id, data.path.file_id, data.body
            ),
        )
    ]


def export_routes() -> list[JsonRoute]:
    return [
        media_route(
            method="POST",
            path="/asset-export-destinations",
            body_model=ExportDestinationInput,
            body_required=True,
            response_model=ExportDestination,
            action=lambda ctx, data: create_export_destination(require_services(ctx).library_media_runtime, data.body),
        ),
        media_route(
            method="POST",
            path="/assets/{id}/exports",
            path_model=IdPath,
            body_model=ExportInput,
            body_required=True,
            response_model=AcceptedOperation,
            status=202,
            action=lambda ctx, data: schedule_asset_export(require_services(ctx).library_media_runtime, data.path.id, data.body),
        ),
        media_route(
            method="GET",
            path="/asset-exports/{id}",
            path_model=IdPath,
            body_limit=0,
            response_model=ExportReceipt,
            action=lambda ctx, data: read_export_receipt(require_services(ctx).library_media_runtime, data.path.id),
        ),
        media_route(
            method="POST",
            path="/asset-exports/{id}/verify",
            path_model=IdPath,
            body_model=ExportVerifyInput,
            body_required=True,
            response_model=AcceptedOperation,
            status=202,
            action=lambda ctx, data: verify_export_operation(require_services(ctx).library_media_runtime, data.path.id, data.body),
        ),
        media_route(
            method="POST",
            path="/asset-exports/{id}/cancel",
            path_model=IdPath,
            body_model=Empty,
            body_required=True,
            response_model=CancelReceipt,
            status=202,
            action=lambda ctx, data: cancel_media_operation(
                require_services(ctx).library_media_runtime, data.path.id, operation_caller_scope="workbench", media_operation_kind="export"
            ),
        ),
    ]


def routes() -> list[JsonRoute]:
    return [*open_folder_routes(), *frame_delete_routes(), *asset_delete_routes(), *repair_routes(), *export_routes()]
