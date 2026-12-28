"""HTTP adapters for media import, uploads, and operation status."""

from __future__ import annotations

from functools import partial
from pathlib import Path

from aiohttp import web
from pydantic import Field, TypeAdapter, ValidationError

from ...core.concurrency import run_blocking_work
from ...core.constants import MAX_MEDIA_PLAN_ITEMS
from ...core.errors.details import build_validation_failure
from ...core.i18n import translate_public_message
from ...core.logging import write_fallback_message
from ...domain.operations import OperationCallerScope
from ...host.source_dialog import select_host_source_path
from ...schemas.media import (
    AcceptedMediaOperation,
    AssetImportPlanRecord,
    AssetImportReceiptRecord,
    ImportCommitInput,
    ImportPickerRequest,
    ImportPickerResponse,
    ImportPreviewId,
    ImportResumeRequest,
    MediaConversionCapabilityCatalog,
    MediaImportInput,
    MediaOperationDetailRecord,
    MediaOperationPageResponse,
    OperationCancellationReceipt,
    OperationLookupInput,
    RetryImportInput,
    SequenceAppendReceiptRecord,
    TemporaryUploadId,
    TemporaryUploadReceipt,
)
from ...schemas.schema_models import EmptyInputModel, IdentifierPathInput, ProtocolInputModel
from ...services.media.access import list_media_capabilities
from ...services.media.imports.commit import commit_import_plan
from ...services.media.imports.pause import submit_paused_import
from ...services.media.imports.preview import (
    build_import_preview,
    cancel_import_plan,
    read_import_plan,
)
from ...services.media.imports.retry import retry_import_operation
from ...services.media.imports.uploads import (
    begin_media_upload,
    finish_media_upload,
    release_unclaimed_uploads,
)
from ...services.media.operations import cancel_media_operation
from ...services.media.receipts import (
    list_operation_receipts,
    lookup_operation_receipt,
    read_import_receipt,
    read_operation_detail,
)
from ..dependencies import (
    HttpRequestContext,
    RequestStorageScope,
    resolve_library_services,
)
from ..middleware.security import BrowserTargetKind, CallerAccessKind, RequestAccessPolicy
from ..request import HttpRequestData, build_invalid_request_error
from ..response import build_json_response, encode_json_result
from ..router import (
    JsonHttpRouteDefinition,
    NativeHttpResponse,
    NativeHttpRouteDefinition,
    library_media_route_factory,
)
from .media_queries import MediaPageQueryModel, OperationListQueryModel

MEDIA_MANIFEST_JSON_LIMIT_BYTES = 4 * 1024**2
WORKBENCH_CALLER_SCOPE: OperationCallerScope = "workbench"
_UPLOAD_CHUNK_BYTES = 1024 * 1024
_upload_receipt_adapter = TypeAdapter(TemporaryUploadReceipt)


class UploadPathInput(ProtocolInputModel):
    """Validate the upload identifier supplied in the request path."""

    browser_upload_identifier: TemporaryUploadId = Field(alias="id")


class PreviewPathInput(ProtocolInputModel):
    """Validate the import-preview identifier supplied in the request path."""

    import_preview_identifier: ImportPreviewId = Field(alias="id")


class UploadReleaseInput(ProtocolInputModel):
    """Declare upload identifiers eligible for explicit unclaimed release."""

    browser_upload_identifiers: list[TemporaryUploadId] = Field(
        min_length=1,
        max_length=MAX_MEDIA_PLAN_ITEMS,
        alias="upload_ids",
    )


def _select_import_sources(http_request_context: HttpRequestContext, import_selection_request: ImportPickerRequest) -> ImportPickerResponse:
    """Build a browser-owned manifest without returning absolute filesystem paths.

    Args:
        http_request_context: Library binding authorized for the local browser.
        import_selection_request: Localized file or folder picker and intended media type.
    """
    native_picker_response = select_host_source_path(
        import_selection_request.selection_source_kind,
        translate_public_message("dialogs.select_source", import_selection_request.dialog_language_code),
    )
    selected_source_paths = native_picker_response["path"]
    if not selected_source_paths:
        return ImportPickerResponse(status=native_picker_response["status"])
    if isinstance(selected_source_paths, str):
        source_request_fields = {"kind": "host_directory", "directory": selected_source_paths}
        source_display_label = Path(selected_source_paths).name
    else:
        source_request_fields = {"kind": "host_paths", "paths": list(selected_source_paths)}
        source_display_label = Path(selected_source_paths[0]).name
    try:
        media_import_request = MediaImportInput.model_validate(
            {
                "source": source_request_fields,
                "media_type": import_selection_request.imported_media_type,
                "order": "explicit",
                "append_to": import_selection_request.append_target_sequence,
            }
        )
    except ValidationError as source_validation_error:
        raise build_validation_failure(
            MediaImportInput, source_validation_error, validation_field_location="body"
        ) from source_validation_error
    import_selection_plan = build_import_preview(
        resolve_library_services(http_request_context).library_media_runtime,
        media_import_request,
        should_defer_probe=True,
        base_import_preview_id=import_selection_request.base_import_preview_id,
        should_start_new_sequence=import_selection_request.should_start_new_sequence,
    )
    return ImportPickerResponse(status="selected", label=source_display_label, plan=import_selection_plan)


def build_import_routes() -> list[JsonHttpRouteDefinition | NativeHttpRouteDefinition]:
    """Build HTTP route definitions for media uploads and import operations."""

    async def save_uploaded_media(
        incoming_http_request: web.Request,
        http_request_context: HttpRequestContext,
        native_http_response: NativeHttpResponse,
    ) -> web.Response:
        """Validate, stream, clean up, and serialize one browser upload.

        Args:
            incoming_http_request: Incoming aiohttp request carrying raw file bytes.
            http_request_context: Authorized request context with live library services.
            native_http_response: Native response context reserved for streamed routes.

        Returns:
            JSON response containing the revalidated upload receipt and request ID.
        """
        validated_http_input = HttpRequestData(
            dict(incoming_http_request.match_info),
            tuple(incoming_http_request.query.items()),
            b"",
        ).parse_request_input(
            path_input_model=UploadPathInput,
            query_input_model=None,
            body_input_model=None,
            is_body_required=False,
        )
        browser_upload_identifier = validated_http_input.validated_path_input.browser_upload_identifier
        active_library_services = resolve_library_services(http_request_context)
        if incoming_http_request.content_type != "application/octet-stream":
            raise web.HTTPUnsupportedMediaType()
        media_runtime_service = active_library_services.library_media_runtime
        maximum_upload_bytes = media_runtime_service.media_runtime_settings.max_upload_bytes
        declared_upload_size_bytes = incoming_http_request.content_length
        if declared_upload_size_bytes is not None:
            if declared_upload_size_bytes > maximum_upload_bytes:
                raise web.HTTPRequestEntityTooLarge(
                    max_size=maximum_upload_bytes,
                    actual_size=declared_upload_size_bytes,
                )
            if declared_upload_size_bytes == 0:
                raise build_invalid_request_error("body", "missing")
        try:
            upload_file_writer = await run_blocking_work(
                partial(
                    begin_media_upload,
                    media_runtime_service,
                    browser_upload_identifier,
                ),
                worker_event_source="http",
            )
        except FileExistsError:
            raise web.HTTPConflict() from None
        written_upload_byte_count = 0
        try:
            async for upload_chunk_bytes in incoming_http_request.content.iter_chunked(_UPLOAD_CHUNK_BYTES):
                received_upload_byte_count = written_upload_byte_count + len(upload_chunk_bytes)
                if received_upload_byte_count > maximum_upload_bytes:
                    raise web.HTTPRequestEntityTooLarge(
                        max_size=maximum_upload_bytes,
                        actual_size=received_upload_byte_count,
                    )
                await run_blocking_work(
                    partial(upload_file_writer.write_upload_chunk, upload_chunk_bytes),
                    worker_event_source="http",
                )
                written_upload_byte_count = received_upload_byte_count
            if written_upload_byte_count == 0:
                raise build_invalid_request_error("body", "missing")
            upload_receipt_record = await run_blocking_work(
                partial(
                    finish_media_upload,
                    media_runtime_service,
                    upload_file_writer,
                    operation_caller_scope=WORKBENCH_CALLER_SCOPE,
                ),
                worker_event_source="http",
            )
        except BaseException as upload_request_failure:
            try:
                await run_blocking_work(
                    upload_file_writer.cancel_upload_write,
                    worker_event_source="http",
                )
            except BaseException as upload_cleanup_failure:
                write_fallback_message(
                    "stage=cancel_upload_write "
                    f"request_id={http_request_context.request_correlation_id} "
                    f"exception={type(upload_cleanup_failure).__name__}"
                )
                upload_request_failure.add_note(f"Upload cleanup failed: {type(upload_cleanup_failure).__name__}")
            raise
        encoded_json_response = await run_blocking_work(
            partial(
                encode_json_result,
                upload_receipt_record,
                _upload_receipt_adapter,
                201,
                http_request_context.request_correlation_id,
            ),
            worker_event_source="http",
        )
        return build_json_response(*encoded_json_response)

    return [
        library_media_route_factory(
            http_method_name="GET",
            route_path_template="/media/capabilities",
            maximum_body_byte_count=0,
            response_output_model=MediaConversionCapabilityCatalog,
            route_action_callback=lambda _http_request_context, _validated_http_input: list_media_capabilities(),
        ),
        NativeHttpRouteDefinition(
            http_method_name="PUT",
            route_path_template="/asset-uploads/{id}",
            route_action_callback=save_uploaded_media,
            request_access_policy=RequestAccessPolicy.LIBRARY,
            browser_target_kind=BrowserTargetKind.STORAGE,
            storage_request_scope=RequestStorageScope.STORAGE,
            path_input_model=UploadPathInput,
        ),
        library_media_route_factory(
            http_method_name="POST",
            route_path_template="/asset-uploads/release",
            body_input_model=UploadReleaseInput,
            maximum_body_byte_count=MEDIA_MANIFEST_JSON_LIMIT_BYTES,
            is_body_required=True,
            response_output_model=None,
            success_status_code=204,
            route_action_callback=lambda http_request_context, validated_http_input: release_unclaimed_uploads(
                resolve_library_services(http_request_context).library_media_runtime,
                set(validated_http_input.validated_body_input.browser_upload_identifiers),
                operation_caller_scope=WORKBENCH_CALLER_SCOPE,
            ),
        ),
        library_media_route_factory(
            http_method_name="POST",
            route_path_template="/asset-imports/select",
            caller_access_kind=CallerAccessKind.BROWSER,
            body_input_model=ImportPickerRequest,
            is_body_required=True,
            response_output_model=ImportPickerResponse,
            route_action_callback=lambda http_request_context, validated_http_input: _select_import_sources(
                http_request_context, validated_http_input.validated_body_input
            ),
        ),
        library_media_route_factory(
            http_method_name="POST",
            route_path_template="/asset-imports/preview",
            body_input_model=MediaImportInput,
            maximum_body_byte_count=MEDIA_MANIFEST_JSON_LIMIT_BYTES,
            is_body_required=True,
            response_output_model=AssetImportPlanRecord,
            success_status_code=200,
            route_action_callback=lambda http_request_context, validated_http_input: build_import_preview(
                resolve_library_services(http_request_context).library_media_runtime,
                validated_http_input.validated_body_input,
                operation_caller_scope=WORKBENCH_CALLER_SCOPE,
            ),
        ),
        library_media_route_factory(
            http_method_name="GET",
            route_path_template="/asset-imports/preview/{id}",
            path_input_model=PreviewPathInput,
            query_input_model=MediaPageQueryModel,
            maximum_body_byte_count=0,
            response_output_model=AssetImportPlanRecord,
            route_action_callback=lambda http_request_context, validated_http_input: read_import_plan(
                resolve_library_services(http_request_context).library_media_runtime,
                validated_http_input.validated_path_input.import_preview_identifier,
                operation_page_cursor=validated_http_input.validated_query_input.after_page_cursor,
                maximum_page_import_item_count=validated_http_input.validated_query_input.maximum_item_count,
                operation_caller_scope=WORKBENCH_CALLER_SCOPE,
            ),
        ),
        library_media_route_factory(
            http_method_name="DELETE",
            route_path_template="/asset-imports/preview/{id}",
            path_input_model=PreviewPathInput,
            maximum_body_byte_count=0,
            response_output_model=None,
            success_status_code=204,
            route_action_callback=lambda http_request_context, validated_http_input: cancel_import_plan(
                resolve_library_services(http_request_context).library_media_runtime,
                validated_http_input.validated_path_input.import_preview_identifier,
                operation_caller_scope=WORKBENCH_CALLER_SCOPE,
            ),
        ),
        library_media_route_factory(
            http_method_name="POST",
            route_path_template="/asset-imports",
            body_input_model=ImportCommitInput,
            maximum_body_byte_count=MEDIA_MANIFEST_JSON_LIMIT_BYTES,
            is_body_required=True,
            response_output_model=AcceptedMediaOperation,
            success_status_code=202,
            route_action_callback=lambda http_request_context, validated_http_input: commit_import_plan(
                resolve_library_services(http_request_context).library_media_runtime,
                validated_http_input.validated_body_input.import_preview_identifier,
                validated_http_input.validated_body_input.operation_idempotency_key,
                confirmed_import_request=validated_http_input.validated_body_input.confirmed_import_request,
                confirmed_location_targets=validated_http_input.validated_body_input.confirmed_location_targets,
                operation_caller_scope=WORKBENCH_CALLER_SCOPE,
            ),
        ),
        library_media_route_factory(
            http_method_name="GET",
            route_path_template="/asset-imports/{id}",
            path_input_model=IdentifierPathInput,
            query_input_model=MediaPageQueryModel,
            maximum_body_byte_count=0,
            response_output_model=AssetImportReceiptRecord | SequenceAppendReceiptRecord,
            route_action_callback=lambda http_request_context, validated_http_input: read_import_receipt(
                resolve_library_services(http_request_context).library_media_runtime,
                validated_http_input.validated_path_input.path_resource_identifier,
                after_page_cursor=validated_http_input.validated_query_input.after_page_cursor,
                maximum_item_count=validated_http_input.validated_query_input.maximum_item_count,
                operation_caller_scope=WORKBENCH_CALLER_SCOPE,
            ),
        ),
        library_media_route_factory(
            http_method_name="POST",
            route_path_template="/asset-imports/{id}/resume",
            caller_access_kind=CallerAccessKind.BROWSER,
            path_input_model=IdentifierPathInput,body_input_model=ImportResumeRequest,
            is_body_required=True,response_output_model=AcceptedMediaOperation,success_status_code=202,
            route_action_callback=lambda http_request_context, validated_http_input: submit_paused_import(
                resolve_library_services(http_request_context).library_media_runtime,
                validated_http_input.validated_path_input.path_resource_identifier,
                validated_http_input.validated_body_input,
            ),
        ),
        library_media_route_factory(
            http_method_name="POST",
            route_path_template="/asset-imports/{id}/retry",
            path_input_model=IdentifierPathInput,
            body_input_model=RetryImportInput,
            maximum_body_byte_count=MEDIA_MANIFEST_JSON_LIMIT_BYTES,
            is_body_required=True,
            response_output_model=AcceptedMediaOperation,
            success_status_code=202,
            route_action_callback=lambda http_request_context, validated_http_input: retry_import_operation(
                resolve_library_services(http_request_context).library_media_runtime,
                validated_http_input.validated_path_input.path_resource_identifier,
                validated_http_input.validated_body_input,
                operation_caller_scope=WORKBENCH_CALLER_SCOPE,
            ),
        ),
        library_media_route_factory(
            http_method_name="POST",
            route_path_template="/asset-imports/{id}/cancel",
            path_input_model=IdentifierPathInput,
            body_input_model=EmptyInputModel,
            is_body_required=True,
            response_output_model=OperationCancellationReceipt,
            success_status_code=202,
            route_action_callback=lambda http_request_context, validated_http_input: cancel_media_operation(
                resolve_library_services(http_request_context).library_media_runtime,
                validated_http_input.validated_path_input.path_resource_identifier,
                operation_caller_scope=WORKBENCH_CALLER_SCOPE,
                media_operation_kind="import",
            ),
        ),
    ]


def build_task_routes() -> list[JsonHttpRouteDefinition]:
    """Build HTTP route definitions for durable media operation queries."""
    return [
        library_media_route_factory(
            http_method_name="GET",
            route_path_template="/storage/operations",
            query_input_model=OperationListQueryModel,
            maximum_body_byte_count=0,
            response_output_model=MediaOperationPageResponse,
            route_action_callback=lambda http_request_context, validated_http_input: list_operation_receipts(
                resolve_library_services(http_request_context).library_media_runtime,
                validated_http_input.validated_query_input,
                operation_caller_scope=WORKBENCH_CALLER_SCOPE,
            ),
        ),
        library_media_route_factory(
            http_method_name="GET",
            route_path_template="/storage/operations/{id}",
            path_input_model=IdentifierPathInput,
            maximum_body_byte_count=0,
            response_output_model=MediaOperationDetailRecord,
            route_action_callback=lambda http_request_context, validated_http_input: read_operation_detail(
                resolve_library_services(http_request_context).library_media_runtime,
                validated_http_input.validated_path_input.path_resource_identifier,
                operation_caller_scope=WORKBENCH_CALLER_SCOPE,
            ),
        ),
        library_media_route_factory(
            http_method_name="POST",
            route_path_template="/storage/operations/lookup",
            body_input_model=OperationLookupInput,
            is_body_required=True,
            response_output_model=MediaOperationDetailRecord,
            route_action_callback=lambda http_request_context, validated_http_input: lookup_operation_receipt(
                resolve_library_services(http_request_context).library_media_runtime,
                validated_http_input.validated_body_input.media_operation_kind,
                validated_http_input.validated_body_input.operation_idempotency_key,
                operation_caller_scope=WORKBENCH_CALLER_SCOPE,
                original_operation_id=validated_http_input.validated_body_input.original_operation_id,
            ),
        ),
    ]
