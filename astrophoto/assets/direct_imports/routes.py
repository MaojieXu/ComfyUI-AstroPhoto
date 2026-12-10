"""Native HTTP endpoints for manifest-based uploads."""

import asyncio
from time import monotonic

from ...api.contract import Empty, IdPath, RouteSpec
from ...core.errors import FailureEvidence, StorageError
from .schemas import FileReceipt, JobResponse, PreviewRequest, PreviewResponse, StartRequest, UploadPath, UploadQuery

BODY_IDLE_TIMEOUT = 60
BASE = "/library/direct-imports"


def preview(service, call):
    return service.direct_imports.preview(call.body)


def start(service, call):
    return service.direct_imports.start(call.body.preview_id, call.body.idempotency_key)


def status(service, call):
    return service.direct_imports.status(call.path.id)


def cancel(service, call):
    return service.direct_imports.cancel(call.path.id)


async def put_file(service, call, request):
    loop = asyncio.get_running_loop()
    entry_id = call.path.entry_id

    def read(size):
        # The worker owns the workspace lease. Only the stream reader runs on the aiohttp loop.
        future = asyncio.run_coroutine_threadsafe(request.content.read(size), loop)
        deadline = monotonic() + BODY_IDLE_TIMEOUT
        while not service.closing.is_set() and not service.direct_imports.transfer_cancelled(entry_id):
            remaining = deadline - monotonic()
            if remaining <= 0:
                future.cancel()
                raise StorageError("SOURCE_UNREADABLE",
                                   diagnostic=FailureEvidence("receive_import_file", "source_unreadable"))
            try:
                return future.result(timeout=min(1, remaining))
            except TimeoutError:
                if future.done():
                    return future.result()
        future.cancel()
        raise StorageError("STORAGE_BUSY" if service.closing.is_set() else "OPERATION_CANCELLED",
                           diagnostic=FailureEvidence("receive_import_file", "state_conflict"))

    return await asyncio.to_thread(service.direct_imports.put, call.path.id, entry_id,
                                   request.content_length, read, call.query.workspace_id)


def routes():
    options = {"group": "direct-import", "auth": "direct"}
    return [
        RouteSpec("POST", BASE + "/preview", preview, quiet=True, **options, body_model=PreviewRequest,
                  response_model=PreviewResponse, json_limit=16 * 1024**2),
        RouteSpec("POST", BASE, start, 201, business_result_logged=True, **options, body_model=StartRequest, response_model=JobResponse),
        RouteSpec("GET", BASE + "/{id}", status, **options, path_model=IdPath, response_model=JobResponse),
        RouteSpec("DELETE", BASE + "/{id}", cancel, business_result_logged=True, **options, path_model=IdPath, body_model=Empty,
                  response_model=JobResponse),
        RouteSpec("PUT", BASE + "/{id}/files/{entry_id}", put_file, business_result_logged=True, **options, path_model=UploadPath,
                  query_model=UploadQuery, raw=True, response_model=FileReceipt),
    ]
