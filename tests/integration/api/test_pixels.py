"""Exercise native pixel streaming through real aiohttp test servers."""

import asyncio
import json
from contextlib import closing, contextmanager
from uuid import uuid4

import pytest
from aiohttp import ClientPayloadError, web
from aiohttp.test_utils import TestClient, TestServer

from astrophoto.api.dependencies import RequestStorageScope
from astrophoto.api.middleware.security import RequestAccessPolicy
from astrophoto.api.pixels import write_pixel_response
from astrophoto.api.router import (
    HTTP_API_BASE_PATH,
    NativeHttpRouteDefinition,
    register_http_routes,
)
from astrophoto.core.config import RuntimeAppSettings
from astrophoto.core.logging import configure_runtime_logging
from astrophoto.runtime import ApplicationRuntimeContext
from astrophoto.services.media.pixels import PixelFrameBuffer
from astrophoto.storage.library.runtime import LibraryServiceBinding


def _open_pixel_test_client(application_runtime_context, *http_route_definitions):
    """Create a real aiohttp test client for one runtime and route batch.

    Args:
        application_runtime_context: Runtime context owning admitted operations.
        *http_route_definitions: Complete route definitions to register and exercise.

    Returns:
        Unstarted aiohttp test client serving the provided route batch.
    """
    pixel_test_application = web.Application()
    host_route_table = web.RouteTableDef()
    register_http_routes(
        host_route_table,
        application_runtime_context,
        http_route_definitions,
    )
    pixel_test_application.add_routes(host_route_table)
    return TestClient(TestServer(pixel_test_application))


def _read_log_bytes(runtime_log_handler) -> bytes:
    """Read the active runtime session log without leaving a file handle open.

    Args:
        runtime_log_handler: Active handler owning the session log file.

    Returns:
        Complete encoded bytes currently written to the session log.
    """
    with runtime_log_handler.lock:
        return runtime_log_handler.session_log_path.read_bytes()


def test_pixel_stream_keeps_operation_lease_and_log_until_eof(tmp_path, monkeypatch):
    """Hold runtime admission, storage binding, and request logging until body completion."""
    write_started_event = asyncio.Event()
    release_write_event = asyncio.Event()
    operation_context_events = []
    storage_lease_events = []
    original_stream_write = web.StreamResponse.write

    @contextmanager
    def record_storage_lease():
        """Record one storage lease entry and release."""
        storage_lease_events.append("entered")
        try:
            yield LibraryServiceBinding("instance", object())
        finally:
            storage_lease_events.append("exited")

    @contextmanager
    def record_runtime_operation():
        """Record one runtime operation admission and completion."""
        operation_context_events.append("entered")
        try:
            yield True
        finally:
            operation_context_events.append("exited")

    async def stream_first_pixel_write(
        http_stream_response,
        response_body_bytes=b"",
    ):
        """Pause the real stream on its first body write until released.

        Args:
            http_stream_response: Real aiohttp stream response receiving bytes.
            response_body_bytes: Body bytes requested by the pixel stream writer.

        Returns:
            The underlying aiohttp write result after release.
        """
        if not write_started_event.is_set():
            write_started_event.set()
            await release_write_event.wait()
        return await original_stream_write(
            http_stream_response,
            response_body_bytes,
        )

    monkeypatch.setattr(web.StreamResponse, "write", stream_first_pixel_write)
    packed_pixel_frame = PixelFrameBuffer(2, 2, 1, b"\x00\x01\x02\x03")

    async def download_pixel_stream(
        incoming_http_request,
        http_request_context,
        native_http_response,
    ):
        """Send one packed pixel frame from a native route action."""
        return await write_pixel_response(
            incoming_http_request,
            native_http_response,
            packed_pixel_frame,
        )

    async def verify_pixel_stream_lifecycle():
        """Keep request and storage contexts active while body bytes are pending."""
        application_runtime_context = ApplicationRuntimeContext(
            "pixel-runtime",
            True,
            storage_binding_request_callback=record_storage_lease,
            operation_admission_callback=record_runtime_operation,
        )
        http_route_definition = NativeHttpRouteDefinition(
            http_method_name="GET",
            route_path_template="/pixels",
            route_action_callback=download_pixel_stream,
            request_access_policy=RequestAccessPolicy.PUBLIC,
            storage_request_scope=RequestStorageScope.STORAGE,
        )
        async with _open_pixel_test_client(application_runtime_context, http_route_definition) as http_test_client:
            pending_http_response_task = asyncio.create_task(http_test_client.get(HTTP_API_BASE_PATH + "/pixels"))
            await asyncio.wait_for(write_started_event.wait(), 3)
            stream_http_response = await asyncio.wait_for(pending_http_response_task, 3)
            assert stream_http_response.status == 200 and stream_http_response.content_type == "application/octet-stream"
            assert storage_lease_events == ["entered"] and operation_context_events == ["entered"]
            assert b'"event_name":"http.request"' not in _read_log_bytes(runtime_log_handler)
            release_write_event.set()
            assert await asyncio.wait_for(stream_http_response.read(), 3) == packed_pixel_frame.packed_pixel_bytes
            for _ in range(100):
                if (
                    storage_lease_events[-1:] == ["exited"]
                    and operation_context_events[-1:] == ["exited"]
                    and b'"event_name":"http.request"' in _read_log_bytes(runtime_log_handler)
                ):
                    break
                await asyncio.sleep(0.01)
            assert storage_lease_events == ["entered", "exited"]
            assert operation_context_events == ["entered", "exited"]

    runtime_application_settings = RuntimeAppSettings(library_root_path=tmp_path)
    with closing(configure_runtime_logging(runtime_application_settings, str(uuid4()))) as runtime_log_handler:
        asyncio.run(verify_pixel_stream_lifecycle())
        raw_session_log = _read_log_bytes(runtime_log_handler)
    parsed_log_attributes = [json.loads(encoded_log_line)["attributes"] for encoded_log_line in raw_session_log.splitlines()]
    assert [
        log_entry_attributes["outcome"]
        for log_entry_attributes in parsed_log_attributes
        if log_entry_attributes.get("action") == "get_pixels"
    ] == ["succeeded"]


def test_pixel_stream_write_error_closes_transport_and_releases_lease(tmp_path, monkeypatch):
    """Propagate a prepared-stream write failure through the router cleanup path."""
    operation_context_events = []
    storage_lease_events = []

    @contextmanager
    def record_storage_lease():
        """Record one storage lease entry and release."""
        storage_lease_events.append("entered")
        try:
            yield LibraryServiceBinding("instance", object())
        finally:
            storage_lease_events.append("exited")

    @contextmanager
    def record_runtime_operation():
        """Record one runtime operation admission and completion."""
        operation_context_events.append("entered")
        try:
            yield True
        finally:
            operation_context_events.append("exited")

    async def stream_failing_pixel_response(
        http_stream_response,
        response_body_bytes=b"",
        *,
        should_drain_output=True,
    ):
        """Fail after headers are prepared to emulate a disconnect during sends."""
        raise ConnectionResetError("private-pixel-write-marker")

    monkeypatch.setattr(web.StreamResponse, "write", stream_failing_pixel_response)
    packed_pixel_frame = PixelFrameBuffer(2, 2, 1, b"\x00\x01\x02\x03")

    async def download_pixel_stream(
        incoming_http_request,
        http_request_context,
        native_http_response,
    ):
        """Send one packed pixel frame from a native route action."""
        return await write_pixel_response(
            incoming_http_request,
            native_http_response,
            packed_pixel_frame,
        )

    async def verify_pixel_stream_failure():
        """Observe a truncated response and verify resources are released."""
        application_runtime_context = ApplicationRuntimeContext(
            "pixel-runtime",
            True,
            storage_binding_request_callback=record_storage_lease,
            operation_admission_callback=record_runtime_operation,
        )
        http_route_definition = NativeHttpRouteDefinition(
            http_method_name="GET",
            route_path_template="/pixels",
            route_action_callback=download_pixel_stream,
            request_access_policy=RequestAccessPolicy.PUBLIC,
            storage_request_scope=RequestStorageScope.STORAGE,
        )
        async with _open_pixel_test_client(application_runtime_context, http_route_definition) as http_test_client:
            stream_http_response = await http_test_client.get(HTTP_API_BASE_PATH + "/pixels")
            assert stream_http_response.status == 200 and stream_http_response.content_length == 4
            with pytest.raises(ClientPayloadError):
                await asyncio.wait_for(stream_http_response.read(), 3)
            for _ in range(100):
                if (
                    storage_lease_events[-1:] == ["exited"]
                    and operation_context_events[-1:] == ["exited"]
                    and b'"event_name":"http.request"' in _read_log_bytes(runtime_log_handler)
                ):
                    break
                await asyncio.sleep(0.01)
            assert storage_lease_events == ["entered", "exited"]
            assert operation_context_events == ["entered", "exited"]

    runtime_application_settings = RuntimeAppSettings(library_root_path=tmp_path)
    with closing(configure_runtime_logging(runtime_application_settings, str(uuid4()))) as runtime_log_handler:
        asyncio.run(verify_pixel_stream_failure())
        raw_session_log = _read_log_bytes(runtime_log_handler)
    assert b"private-pixel-write-marker" not in raw_session_log
    parsed_log_attributes = [json.loads(encoded_log_line)["attributes"] for encoded_log_line in raw_session_log.splitlines()]
    failed_request_rows = [
        log_entry_attributes for log_entry_attributes in parsed_log_attributes if log_entry_attributes.get("action") == "get_pixels"
    ]
    assert len(failed_request_rows) == 1
    assert failed_request_rows[0]["http_status"] == 200
    assert failed_request_rows[0]["outcome"] == "failed"
    assert failed_request_rows[0]["error_code"] == "INTERNAL_ERROR"
