"""HTTP adapters for media import and operation status."""

from __future__ import annotations

from functools import partial
from typing import TYPE_CHECKING

from aiohttp import web
from pydantic import Field, TypeAdapter

from ...core.concurrency import run_blocking_work
from ...core.constants import MAX_MEDIA_PLAN_ITEMS
from ...domain.operations import OperationCallerScope
from ...schemas.common import Empty, IdPath, InputModel
from ...schemas.media import (
    AcceptedOperation,
    AppendReceipt,
    CancelReceipt,
    ImportCommitInput,
    ImportPlan,
    ImportReceipt,
    MediaCapabilities,
    MediaImportInput,
    MediaPageQuery,
    OperationDetail,
    OperationListQuery,
    OperationLookupInput,
    OperationPage,
    PreviewId,
    RetryImportInput,
    UploadId,
)
from ...services.media.access import capabilities
from ...services.media.imports.commit import commit
from ...services.media.imports.preview import preview, read_plan, revoke_plan
from ...services.media.imports.retry import retry_import
from ...services.media.imports.uploads import begin_upload, finish_upload, release_uploads
from ...services.media.operations import cancel
from ...services.media.receipts import import_receipt, lookup_operation, operation_detail, operation_page
from ..dependencies import Scope, require_services
from ..middleware.security import AccessPolicy, BrowserTarget
from ..router import JsonRoute, NativeResponse, NativeRoute

if TYPE_CHECKING:
    from ..dependencies import RequestContext

MEDIA_MANIFEST_JSON_LIMIT = 4 * 1024**2
_route = partial(JsonRoute, policy=AccessPolicy.LIBRARY, target=BrowserTarget.STORAGE, scope=Scope.STORAGE)
_upload_id = TypeAdapter(UploadId)


class PreviewPath(InputModel):
    id: PreviewId


class UploadRelease(InputModel):
    upload_ids: list[UploadId] = Field(min_length=1, max_length=MAX_MEDIA_PLAN_ITEMS)


def import_routes() -> list[JsonRoute | NativeRoute]:
    async def upload(request: web.Request, context: RequestContext, response: NativeResponse) -> web.Response:
        services = require_services(context)
        upload_id = _upload_id.validate_python(request.match_info["id"])
        if request.content_type != "application/octet-stream":
            raise web.HTTPUnsupportedMediaType()
        if request.content_length is not None and request.content_length > services.media.settings.max_upload_bytes:
            raise web.HTTPRequestEntityTooLarge(
                max_size=services.media.settings.max_upload_bytes,
                actual_size=request.content_length,
            )

        scope = _scope(context)
        writer = await run_blocking_work(partial(begin_upload, services.media, upload_id, caller_scope=scope), worker_event_source="http")
        try:
            async for chunk in request.content.iter_chunked(1024 * 1024):
                if chunk:
                    await run_blocking_work(partial(writer.write_upload_chunk, chunk), worker_event_source="http")
            receipt = await run_blocking_work(
                partial(finish_upload, services.media, writer, caller_scope=scope), worker_event_source="http"
            )
        except BaseException:
            try:
                await run_blocking_work(writer.cancel_upload_write, worker_event_source="http")
            except Exception:
                pass
            raise
        return web.json_response(receipt.model_dump(mode="json", by_alias=True, exclude_unset=True), status=201)

    return [
        _route(
            method="GET",
            path="/media/capabilities",
            body_limit=0,
            response_model=MediaCapabilities,
            action=lambda ctx, data: capabilities(require_services(ctx).media),
        ),
        NativeRoute(
            method="PUT",
            path="/asset-uploads/{id}",
            action=upload,
            policy=AccessPolicy.LIBRARY,
            target=BrowserTarget.STORAGE,
            scope=Scope.STORAGE,
        ),
        _route(
            method="POST",
            path="/asset-uploads/release",
            body_model=UploadRelease,
            body_limit=MEDIA_MANIFEST_JSON_LIMIT,
            body_required=True,
            response_model=None,
            status=204,
            action=lambda ctx, data: release_uploads(require_services(ctx).media, set(data.body.upload_ids), caller_scope=_scope(ctx)),
        ),
        _route(
            method="POST",
            path="/asset-imports/preview",
            body_model=MediaImportInput,
            body_limit=MEDIA_MANIFEST_JSON_LIMIT,
            body_required=True,
            response_model=ImportPlan,
            status=200,
            action=lambda ctx, data: preview(require_services(ctx).media, data.body, caller_scope=_scope(ctx)),
        ),
        _route(
            method="GET",
            path="/asset-imports/preview/{id}",
            path_model=PreviewPath,
            query_model=MediaPageQuery,
            body_limit=0,
            response_model=ImportPlan,
            action=lambda ctx, data: read_plan(
                require_services(ctx).media, data.path.id, after=data.query.after, limit=data.query.limit, caller_scope=_scope(ctx)
            ),
        ),
        _route(
            method="DELETE",
            path="/asset-imports/preview/{id}",
            path_model=PreviewPath,
            body_limit=0,
            response_model=None,
            status=204,
            action=lambda ctx, data: revoke_plan(require_services(ctx).media, data.path.id, caller_scope=_scope(ctx)),
        ),
        _route(
            method="POST",
            path="/asset-imports",
            body_model=ImportCommitInput,
            body_required=True,
            response_model=AcceptedOperation,
            status=202,
            action=lambda ctx, data: commit(
                require_services(ctx).media, data.body.preview_id, data.body.idempotency_key, caller_scope=_scope(ctx)
            ),
        ),
        _route(
            method="GET",
            path="/asset-imports/{id}",
            path_model=IdPath,
            query_model=MediaPageQuery,
            body_limit=0,
            response_model=ImportReceipt | AppendReceipt,
            action=lambda ctx, data: import_receipt(
                require_services(ctx).media, data.path.id, after=data.query.after, limit=data.query.limit, caller_scope=_scope(ctx)
            ),
        ),
        _route(
            method="POST",
            path="/asset-imports/{id}/retry",
            path_model=IdPath,
            body_model=RetryImportInput,
            body_limit=MEDIA_MANIFEST_JSON_LIMIT,
            body_required=True,
            response_model=AcceptedOperation,
            status=202,
            action=lambda ctx, data: retry_import(require_services(ctx).media, data.path.id, data.body, caller_scope=_scope(ctx)),
        ),
        _route(
            method="POST",
            path="/asset-imports/{id}/cancel",
            path_model=IdPath,
            body_model=Empty,
            body_required=True,
            response_model=CancelReceipt,
            status=202,
            action=lambda ctx, data: cancel(require_services(ctx).media, data.path.id, caller_scope=_scope(ctx), kind="import"),
        ),
    ]


def task_routes() -> list[JsonRoute]:
    return [
        _route(
            method="GET",
            path="/storage/operations",
            query_model=OperationListQuery,
            body_limit=0,
            response_model=OperationPage,
            action=lambda ctx, data: operation_page(require_services(ctx).media, data.query, caller_scope=_scope(ctx)),
        ),
        _route(
            method="GET",
            path="/storage/operations/{id}",
            path_model=IdPath,
            body_limit=0,
            response_model=OperationDetail,
            action=lambda ctx, data: operation_detail(require_services(ctx).media, data.path.id, caller_scope=_scope(ctx)),
        ),
        _route(
            method="POST",
            path="/storage/operations/lookup",
            body_model=OperationLookupInput,
            body_required=True,
            response_model=OperationDetail,
            action=lambda ctx, data: lookup_operation(
                require_services(ctx).media,
                data.body.kind,
                data.body.idempotency_key,
                caller_scope=_scope(ctx),
                original_operation_id=data.body.original_operation_id,
            ),
        ),
    ]


def _scope(context: RequestContext) -> OperationCallerScope:
    return "agent" if context.caller.agent else "workbench"
