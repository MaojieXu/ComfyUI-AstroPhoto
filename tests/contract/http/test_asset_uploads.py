"""Exercise bounded browser uploads through the real HTTP route."""

import asyncio
from contextlib import asynccontextmanager
from uuid import uuid4

import pytest
from aiohttp import ClientConnectionError, ClientError
from tests.support.application import (
    INSTANCE_IDENTIFIER_HEADER,
    LOCAL_AUTHENTICATION_HEADERS,
    RUNTIME_IDENTIFIER_HEADER,
    open_test_application,
)
from tests.support.http import create_route_test_client, open_validation_http_client

from astrophoto.api.registry import build_http_routes
from astrophoto.api.router import HTTP_API_BASE_PATH
from astrophoto.api.routes import media as media_route_module


def _build_upload_headers(bound_application_instance) -> dict[str, str]:
    """Build storage-authorized loopback headers for one upload request.

    Args:
        bound_application_instance: Active application supplying runtime and storage identity.

    Returns:
        Authorized loopback headers with the binary upload content type.
    """
    return {
        **LOCAL_AUTHENTICATION_HEADERS,
        "Sec-Fetch-Site": "same-origin",
        RUNTIME_IDENTIFIER_HEADER: bound_application_instance.application_runtime_context.application_runtime_identifier,
        INSTANCE_IDENTIFIER_HEADER: bound_application_instance.library_storage_manager.library_instance_identifier,
        "Content-Type": "application/octet-stream",
    }


@asynccontextmanager
async def _open_upload_http_client(temporary_home_path, maximum_upload_byte_count=None):
    """Open one isolated application and authorized upload HTTP client.

    Args:
        temporary_home_path: Isolated temporary root for the application data home.
        maximum_upload_byte_count: Optional per-upload byte budget override.

    Yields:
        Active application, HTTP test client, and authorized upload headers.
    """
    async with open_test_application(temporary_home_path / "data") as bound_application_instance:
        if maximum_upload_byte_count is not None:
            with bound_application_instance.library_storage_manager.acquire_library_service_binding() as active_storage_binding:
                media_runtime_service = active_storage_binding.active_library_services.library_media_runtime
                media_runtime_service.apply_media_settings(
                    media_runtime_service.media_runtime_settings.model_copy(update={"max_upload_bytes": maximum_upload_byte_count})
                )
        async with create_route_test_client(
            *build_http_routes(bound_application_instance),
            application_runtime_context=bound_application_instance.application_runtime_context,
        ) as http_test_client:
            yield (
                bound_application_instance,
                http_test_client,
                _build_upload_headers(bound_application_instance),
            )


def test_asset_upload_invalid_path_uuid_returns_validation_error():
    """Reject a non-UUID path segment as a public path validation failure."""

    async def verify_invalid_upload_path():
        """Send one invalid upload path through the registered HTTP route."""
        async with open_validation_http_client() as (http_test_client, authorized_upload_headers):
            upload_http_response = await http_test_client.put(
                f"{HTTP_API_BASE_PATH}/asset-uploads/not-a-uuid",
                headers={**authorized_upload_headers, "Content-Type": "application/octet-stream"},
                data=b"pixel",
            )
            error_response_payload = await upload_http_response.json()
            assert upload_http_response.status == 422
            assert error_response_payload["error"]["code"] == "INVALID_REQUEST"
            assert error_response_payload["error"]["details"]["location"] == "path"
            assert error_response_payload["error"]["details"]["field"] == "id"
            assert error_response_payload["request_id"] == upload_http_response.headers["X-Request-ID"]

    asyncio.run(verify_invalid_upload_path())


def test_asset_upload_success_returns_revalidated_json_and_request_id(tmp_path):
    """Serialize the 201 upload receipt through the shared response encoder."""

    async def verify_upload_success_response():
        """Upload bytes and inspect the public receipt fields."""
        browser_upload_identifier = str(uuid4())
        async with _open_upload_http_client(tmp_path) as (
            _,
            http_test_client,
            authorized_upload_headers,
        ):
            upload_http_response = await http_test_client.put(
                f"{HTTP_API_BASE_PATH}/asset-uploads/{browser_upload_identifier}",
                headers=authorized_upload_headers,
                data=b"pixel-data",
            )
            upload_receipt_payload = await upload_http_response.json()
            assert upload_http_response.status == 201
            assert upload_http_response.content_type == "application/json"
            assert upload_receipt_payload["upload_id"] == browser_upload_identifier
            assert upload_receipt_payload["size_bytes"] == len(b"pixel-data")
            assert upload_receipt_payload["expires_at_utc"]
            assert upload_receipt_payload["request_id"] == upload_http_response.headers["X-Request-ID"]

    asyncio.run(verify_upload_success_response())


def test_asset_upload_known_length_over_budget_returns_too_large(tmp_path):
    """Reject a declared oversized upload before opening a staging file."""

    async def verify_known_length_budget():
        """Send an oversized fixed-length upload against a four-byte limit."""
        async with _open_upload_http_client(tmp_path, maximum_upload_byte_count=4) as (_, http_test_client, authorized_upload_headers):
            upload_http_response = await http_test_client.put(
                f"{HTTP_API_BASE_PATH}/asset-uploads/{uuid4()}",
                headers=authorized_upload_headers,
                data=b"12345",
            )
            assert upload_http_response.status == 413
            assert (await upload_http_response.json())["request_id"] == upload_http_response.headers["X-Request-ID"]
            assert not list(tmp_path.rglob("*.upload"))

    asyncio.run(verify_known_length_budget())


def test_asset_upload_chunked_over_budget_returns_too_large_and_removes_partial(tmp_path):
    """Enforce the byte budget for chunked uploads and clean the partial file."""

    async def verify_chunked_upload_budget():
        """Send an oversized chunked upload that crosses the configured limit."""

        async def generate_upload_chunks():
            """Produce two body chunks totalling five bytes."""
            yield b"123"
            yield b"45"

        async with _open_upload_http_client(tmp_path, maximum_upload_byte_count=4) as (_, http_test_client, authorized_upload_headers):
            upload_http_response = await http_test_client.put(
                f"{HTTP_API_BASE_PATH}/asset-uploads/{uuid4()}",
                headers=authorized_upload_headers,
                data=generate_upload_chunks(),
            )
            assert upload_http_response.status == 413
            assert (await upload_http_response.json())["request_id"] == upload_http_response.headers["X-Request-ID"]
            assert not list(tmp_path.rglob("*.upload"))

    asyncio.run(verify_chunked_upload_budget())


def test_asset_upload_empty_known_and_chunked_requests_return_validation_error(tmp_path):
    """Reject both declared-empty and chunked-empty uploads with 422."""

    async def verify_empty_upload_validation():
        """Submit empty uploads through fixed-length and chunked transports."""

        async def generate_empty_upload_chunks():
            """Produce an empty chunked request body."""
            if False:
                yield b""

        async with _open_upload_http_client(tmp_path) as (
            _,
            http_test_client,
            authorized_upload_headers,
        ):
            for upload_body_payload in (b"", generate_empty_upload_chunks()):
                upload_http_response = await http_test_client.put(
                    f"{HTTP_API_BASE_PATH}/asset-uploads/{uuid4()}",
                    headers=authorized_upload_headers,
                    data=upload_body_payload,
                )
                upload_error_payload = await upload_http_response.json()
                assert upload_http_response.status == 422
                assert upload_error_payload["error"]["code"] == "INVALID_REQUEST"
                assert upload_error_payload["error"]["details"]["location"] == "body"
                assert upload_error_payload["error"]["details"]["validation_type"] == "missing"
            assert not list(tmp_path.rglob("*.upload"))

    asyncio.run(verify_empty_upload_validation())


def test_asset_upload_duplicate_identifier_returns_conflict_and_preserves_file(tmp_path):
    """Reject a second write for an active upload without modifying stored bytes."""

    async def verify_duplicate_upload_conflict():
        """Upload one identifier twice and release the original file afterward."""
        browser_upload_identifier = str(uuid4())
        async with _open_upload_http_client(tmp_path) as (
            _,
            http_test_client,
            authorized_upload_headers,
        ):
            first_upload_response = await http_test_client.put(
                f"{HTTP_API_BASE_PATH}/asset-uploads/{browser_upload_identifier}",
                headers=authorized_upload_headers,
                data=b"first",
            )
            assert first_upload_response.status == 201
            await first_upload_response.read()
            conflict_upload_response = await http_test_client.put(
                f"{HTTP_API_BASE_PATH}/asset-uploads/{browser_upload_identifier}",
                headers=authorized_upload_headers,
                data=b"second",
            )
            conflict_upload_payload = await conflict_upload_response.json()
            assert conflict_upload_response.status == 409
            assert conflict_upload_payload["error"]["code"] == "INVALID_REQUEST"
            assert [staged_upload_path.read_bytes() for staged_upload_path in tmp_path.rglob("*.upload")] == [b"first"]
            application_json_headers = dict(authorized_upload_headers)
            application_json_headers.pop("Content-Type")
            release_upload_response = await http_test_client.post(
                f"{HTTP_API_BASE_PATH}/asset-uploads/release",
                headers=application_json_headers,
                json={"upload_ids": [browser_upload_identifier]},
            )
            assert release_upload_response.status == 204
            assert not list(tmp_path.rglob("*.upload"))

    asyncio.run(verify_duplicate_upload_conflict())


def test_asset_upload_disconnect_removes_partial_staging_file(tmp_path):
    """Cancel the staged writer when the client disconnects mid-upload."""

    async def verify_disconnect_upload_cleanup():
        """Abort one chunked upload after its staging file exists."""

        async def generate_aborted_upload():
            """Yield one chunk and abort after server-side staging begins."""
            yield b"partial"
            for _ in range(200):
                await asyncio.sleep(0.01)
                if list(tmp_path.rglob("*.upload")):
                    break
            raise ConnectionResetError("private-disconnect-marker")

        async with _open_upload_http_client(tmp_path) as (
            _,
            http_test_client,
            authorized_upload_headers,
        ):
            with pytest.raises((ClientError, ClientConnectionError, ConnectionError)):
                await http_test_client.put(
                    f"{HTTP_API_BASE_PATH}/asset-uploads/{uuid4()}",
                    headers=authorized_upload_headers,
                    data=generate_aborted_upload(),
                )
            for _ in range(200):
                if not list(tmp_path.rglob("*.upload")):
                    break
                await asyncio.sleep(0.01)
            assert not list(tmp_path.rglob("*.upload"))

    asyncio.run(verify_disconnect_upload_cleanup())


def test_asset_upload_cleanup_failure_returns_safe_fallback_without_masking_error(tmp_path, monkeypatch, capsys):
    """Report sanitized cleanup failure metadata while preserving the original rejection."""
    real_begin_upload = media_route_module.begin_media_upload

    class CancelFailingUploadWriter:
        """Delegate upload operations while failing the cleanup step."""

        def __init__(self, upload_writer_delegate):
            """Store the real writer used for chunk writes and file removal."""
            self._upload_writer_delegate = upload_writer_delegate

        def write_upload_chunk(self, upload_chunk_bytes):
            """Forward one upload chunk to the real bounded writer."""
            return self._upload_writer_delegate.write_upload_chunk(upload_chunk_bytes)

        def cancel_upload_write(self):
            """Remove the partial file and then raise a diagnostic secret."""
            self._upload_writer_delegate.cancel_upload_write()
            raise OSError("private-upload-cleanup-path")

    def create_cancel_failing_writer(media_runtime_service, browser_upload_id):
        """Wrap the real upload writer with a failing cleanup method."""
        return CancelFailingUploadWriter(real_begin_upload(media_runtime_service, browser_upload_id))

    monkeypatch.setattr(media_route_module, "begin_media_upload", create_cancel_failing_writer)

    async def verify_cleanup_failure_fallback():
        """Trigger cleanup failure through an over-budget HTTP upload."""

        async def generate_upload_chunks():
            """Produce chunked bytes that exceed the four-byte upload limit."""
            yield b"123"
            yield b"45"

        async with _open_upload_http_client(tmp_path, maximum_upload_byte_count=4) as (_, http_test_client, authorized_upload_headers):
            upload_http_response = await http_test_client.put(
                f"{HTTP_API_BASE_PATH}/asset-uploads/{uuid4()}",
                headers=authorized_upload_headers,
                data=generate_upload_chunks(),
            )
            http_request_identifier = upload_http_response.headers["X-Request-ID"]
            upload_error_payload = await upload_http_response.json()
            assert upload_http_response.status == 413
            assert upload_error_payload["request_id"] == http_request_identifier
            assert "private-upload-cleanup-path" not in str(upload_error_payload)
            return http_request_identifier

    http_request_identifier = asyncio.run(verify_cleanup_failure_fallback())
    fallback_error_output = capsys.readouterr().err
    assert f"stage=cancel_upload_write request_id={http_request_identifier} exception=OSError" in fallback_error_output
    assert "private-upload-cleanup-path" not in fallback_error_output
    assert not list(tmp_path.rglob("*.upload"))
