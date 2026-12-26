"""Exercise HTTP dispatch, cancellation and request budgets with a local host."""

import asyncio
import errno
from contextlib import contextmanager, nullcontext
from threading import get_ident
from unittest.mock import Mock

import pytest
from aiohttp import StreamReader, web
from aiohttp.test_utils import TestClient, TestServer, make_mocked_request
from sqlalchemy import text
from tests.support.http import AggregateCountResponse, create_route_test_client

from astrophoto.api.dependencies import RequestStorageScope
from astrophoto.api.middleware.security import (
    CallerAccessKind,
    RequestAccessPolicy,
)
from astrophoto.api.request import HTTP_BODY_CHUNK_BYTES, read_json_body
from astrophoto.api.router import (
    HTTP_API_BASE_PATH,
    JsonHttpRouteDefinition,
    NativeHttpRouteDefinition,
    register_http_routes,
)
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.core.receipts import CommittedWriteReceipt
from astrophoto.database import DatabaseChangeScope, DatabaseTransactionManager
from astrophoto.runtime import ApplicationRuntimeContext
from astrophoto.schemas.schema_models import ProtocolInputModel
from astrophoto.storage.library.runtime import LibraryServiceBinding


class SampleValueInput(ProtocolInputModel):
    """Declare one strict integer body field for dispatch tests."""

    sample_value_count: int


@pytest.mark.parametrize(
    (
        "host_maximum_bytes",
        "route_maximum_bytes",
        "expected_status_code",
    ),
    [
        (23, 23, 413),
        (23, 100, 413),
        (24, 24, 200),
        (0, 24, 200),
        (100, 23, 422),
        (0, 23, 422),
    ],
)
def test_smaller_json_budget_applies_to_fixed_and_chunked_body(
    host_maximum_bytes,
    route_maximum_bytes,
    expected_status_code,
):
    """Apply the stricter host or route JSON byte budget to both body forms."""
    saved_sample_counts = []

    def save_json_value(http_request_context, validated_http_input):
        """Record one validated JSON value and return a count response.

        Args:
            http_request_context: Request context for the JSON action.
            validated_http_input: Validated JSON body containing the sample count.

        Returns:
            Aggregate count response acknowledging the action once.
        """
        saved_sample_counts.append(validated_http_input.validated_body_input.sample_value_count)
        return AggregateCountResponse(count=1)

    async def generate_json_chunks():
        """Yield one JSON object split across two chunked writes."""
        yield b'{"sample_value_count":'
        yield b"1}"

    async def verify_smaller_json_budget():
        """Submit fixed and chunked bodies under the effective byte budget."""
        json_route_definition = JsonHttpRouteDefinition(
            http_method_name="POST",
            route_path_template="/json",
            route_action_callback=save_json_value,
            request_access_policy=RequestAccessPolicy.LOCAL,
            response_output_model=AggregateCountResponse,
            body_input_model=SampleValueInput,
            maximum_body_byte_count=route_maximum_bytes,
        )
        async with create_route_test_client(
            json_route_definition,
            maximum_request_body_bytes=host_maximum_bytes,
        ) as http_test_client:
            for request_body_value in (
                b'{"sample_value_count":1}',
                generate_json_chunks(),
            ):
                budget_http_response = await http_test_client.post(
                    HTTP_API_BASE_PATH + "/json",
                    headers={"Content-Type": "application/json"},
                    data=request_body_value,
                )
                assert budget_http_response.status == expected_status_code
            assert saved_sample_counts == ([1, 1] if expected_status_code == 200 else [])

    asyncio.run(verify_smaller_json_budget())


@pytest.mark.parametrize(
    "operating_system_errno,windows_error_number,expected_status_code",
    [
        (errno.ENOSPC, None, 507),
        (errno.EIO, 112, 507),
        (errno.EIO, None, 500),
    ],
)
def test_file_error_mapping_preserves_lease_and_never_retries(
    operating_system_errno,
    windows_error_number,
    expected_status_code,
):
    """Map file failures safely while releasing the storage lease once."""
    lifecycle_event_names = []

    @contextmanager
    def open_storage_lease():
        """Yield one storage binding and record its release."""
        try:
            yield LibraryServiceBinding("instance", object())
        finally:
            lifecycle_event_names.append("released")

    def save_failing_file(http_request_context, validated_http_input):
        """Record one write attempt and raise the configured OS error.

        Args:
            http_request_context: Request context for the failing write.
            validated_http_input: Unused validated request input.
        """
        lifecycle_event_names.append("write")
        file_write_error = OSError(operating_system_errno, "private-file-path")
        if windows_error_number:
            file_write_error.winerror = windows_error_number
        raise file_write_error

    async def verify_file_error_mapping():
        """Send one failing write and inspect the safe HTTP error mapping."""
        file_error_route_definition = JsonHttpRouteDefinition(
            http_method_name="POST",
            route_path_template="/write",
            route_action_callback=save_failing_file,
            request_access_policy=RequestAccessPolicy.LOCAL,
            response_output_model=AggregateCountResponse,
        )
        application_runtime_context = ApplicationRuntimeContext(
            "runtime",
            True,
            storage_binding_request_callback=open_storage_lease,
        )
        async with create_route_test_client(
            file_error_route_definition,
            application_runtime_context=application_runtime_context,
        ) as http_test_client:
            file_error_http_response = await http_test_client.post(HTTP_API_BASE_PATH + "/write")
            parsed_error_body = await file_error_http_response.json()
            assert file_error_http_response.status == expected_status_code and "private-file-path" not in str(parsed_error_body)
            assert parsed_error_body["error"]["code"] == ("INSUFFICIENT_DISK_SPACE" if expected_status_code == 507 else "INTERNAL_ERROR")
            assert lifecycle_event_names == ["write", "released"]

    asyncio.run(verify_file_error_mapping())


def test_sync_wrapper_cannot_report_success_for_an_unawaited_delete():
    """Reject a synchronous handler that returns an un-awaited coroutine."""
    delete_action_events = []

    async def remove_async_value(http_request_context, validated_http_input):
        """Record one asynchronous delete action."""
        delete_action_events.append("removed")

    async def verify_unawaited_delete_rejection():
        """Compare wrapped and direct asynchronous delete handlers."""
        http_route_definitions = [
            JsonHttpRouteDefinition(
                http_method_name="DELETE",
                route_path_template="/" + route_name_text,
                route_action_callback=route_action_callback,
                request_access_policy=RequestAccessPolicy.LOCAL,
                response_output_model=None,
                success_status_code=204,
            )
            for route_name_text, route_action_callback in [
                (
                    "wrapped",
                    lambda http_request_context, validated_http_input: remove_async_value(http_request_context, validated_http_input),
                ),
                ("async", remove_async_value),
            ]
        ]
        async with create_route_test_client(*http_route_definitions) as http_test_client:
            assert (await http_test_client.delete(HTTP_API_BASE_PATH + "/wrapped")).status == 500
            assert not delete_action_events
            assert (await http_test_client.delete(HTTP_API_BASE_PATH + "/async")).status == 204
            assert delete_action_events == ["removed"]

    asyncio.run(verify_unawaited_delete_rejection())


def test_authorization_precedes_json_and_chunked_budget_precedes_action():
    """Authorize before JSON parsing and reject oversized bodies before action."""

    async def verify_authorization_and_body_budget_order():
        """Exercise denied, oversized, invalid, and valid JSON requests."""
        save_action_records = []

        def record_worker_sample_count(http_request_context, validated_http_input):
            """Record the worker thread and value for one valid JSON action.

            Args:
                http_request_context: Request context for the JSON action.
                validated_http_input: Validated JSON body containing the sample count.

            Returns:
                Public mapping consumed by the declared count response model.
            """
            sample_value_count = validated_http_input.validated_body_input.sample_value_count
            save_action_records.append((get_ident(), sample_value_count))
            return {"count": sample_value_count}

        async def generate_json_chunks():
            """Yield one JSON object split across two chunked writes."""
            yield b'{"sample_value_count":'
            yield b"  1}"

        protected_json_route = JsonHttpRouteDefinition(
            http_method_name="POST",
            route_path_template="/save",
            route_action_callback=record_worker_sample_count,
            request_access_policy=RequestAccessPolicy.LIBRARY,
            caller_access_kind=CallerAccessKind.AGENT,
            response_output_model=AggregateCountResponse,
            body_input_model=SampleValueInput,
            is_body_required=True,
            maximum_body_byte_count=24,
        )
        agent_request_headers = {
            "X-AstroPhoto-Agent": "1",
            "Content-Type": "application/json",
        }
        async with create_route_test_client(protected_json_route) as http_test_client:
            protected_request_path = HTTP_API_BASE_PATH + "/save"
            denied_http_response = await http_test_client.post(protected_request_path, data=b"not json")
            assert denied_http_response.status == 403
            for request_body_value in (
                generate_json_chunks(),
                b'{"sample_value_count": 1}',
            ):
                budget_http_response = await http_test_client.post(
                    protected_request_path,
                    headers=agent_request_headers,
                    data=request_body_value,
                )
                assert budget_http_response.status == 422
                assert (await budget_http_response.json())["error"]["details"]["validation_type"] == "body_too_large"
            for (
                request_body_value,
                request_header_values,
            ) in [
                (b"", agent_request_headers),
                (
                    b'{"sample_value_count":0}',
                    {"X-AstroPhoto-Agent": "1"},
                ),
                (b"\xff", agent_request_headers),
            ]:
                validation_http_response = await http_test_client.post(
                    protected_request_path,
                    headers=request_header_values,
                    data=request_body_value,
                )
                assert validation_http_response.status == 422
            valid_http_response = await http_test_client.post(
                protected_request_path,
                headers=agent_request_headers,
                data=b'{"sample_value_count":1}',
            )
            assert (await valid_http_response.json())["count"] == 1
            assert len(save_action_records) == 1 and save_action_records[0][0] != get_ident()

    asyncio.run(verify_authorization_and_body_budget_order())


def test_http_write_is_not_replayed_after_committed_receipt_fails(application_database_endpoint, create_sample_table):
    """Never replay a committed database write when response serialization fails."""
    create_sample_table("samples", "value INTEGER", ("SELECT", "INSERT"))
    published_change_scopes = []

    def save_committed_sample(http_request_context, validated_http_input):
        """Insert one sample and return an invalid receipt result for encoding.

        Args:
            http_request_context: Request context carrying the storage binding.
            validated_http_input: Validated JSON body containing the sample count.

        Returns:
            Confirmed write receipt whose invalid result tests serialization handling.
        """
        sample_value_count = validated_http_input.validated_body_input.sample_value_count
        with http_request_context.active_storage_binding.active_library_services.open_write_transaction() as database_write_transaction:
            database_write_transaction.database_write_session.execute(
                text("INSERT INTO samples(value) VALUES (:v)"),
                {"v": sample_value_count},
            )
            database_write_transaction.register_change_scope(DatabaseChangeScope.LIBRARY)
        return CommittedWriteReceipt(
            {"count": "invalid"},
            {"record_id": sample_value_count},
        )

    async def verify_committed_write_response(database_transaction_manager):
        """Verify invalid input is rejected and committed writes are not replayed.

        Args:
            database_transaction_manager: Isolated database manager owning the sample row.
        """
        application_runtime_context = ApplicationRuntimeContext(
            "runtime",
            True,
            storage_binding_request_callback=lambda: nullcontext(
                LibraryServiceBinding("instance", database_transaction_manager)
            ),
        )
        sample_write_route_definition = JsonHttpRouteDefinition(
            http_method_name="POST",
            route_path_template="/samples",
            route_action_callback=save_committed_sample,
            request_access_policy=RequestAccessPolicy.EQUIPMENT,
            body_input_model=SampleValueInput,
            response_output_model=AggregateCountResponse,
        )
        async with create_route_test_client(
            sample_write_route_definition,
            application_runtime_context=application_runtime_context,
        ) as http_test_client:
            sample_write_request_url = HTTP_API_BASE_PATH + "/samples"
            invalid_http_response = await http_test_client.post(
                sample_write_request_url,
                json={"sample_value_count": True},
            )
            assert invalid_http_response.status == 422
            invalid_error_payload = (await invalid_http_response.json())["error"]
            assert invalid_error_payload["code"] == "INVALID_REQUEST"
            assert invalid_error_payload["details"] == {
                "field": "sample_value_count",
                "location": "body",
                "validation_type": "int_type",
            }
            committed_http_response = await http_test_client.post(
                sample_write_request_url,
                json={"sample_value_count": 7},
            )
            assert committed_http_response.status == 409
            committed_error_payload = (await committed_http_response.json())["error"]
            assert committed_error_payload["code"] == "WRITE_UNCONFIRMED"
            assert committed_error_payload["details"] == {"record_id": 7}

    with DatabaseTransactionManager(
        application_database_endpoint,
        library_instance_id="first",
        database_change_listener=published_change_scopes.append,
    ) as database_transaction_manager:
        asyncio.run(verify_committed_write_response(database_transaction_manager))
        with database_transaction_manager.open_read_session() as database_read_session:
            assert database_read_session.scalars(text("SELECT value FROM samples")).all() == [7]
    assert published_change_scopes == [DatabaseChangeScope.LIBRARY]


def test_async_json_runs_on_loop_and_upload_reads_the_original_stream():
    """Run asynchronous JSON actions on the loop while upload streams remain raw."""

    async def verify_async_dispatch_and_stream():
        """Exercise an asynchronous JSON action and one raw native upload."""
        running_event_loop = asyncio.get_running_loop()

        async def validate_preview_json_value(http_request_context, validated_http_input):
            """Assert loop affinity and return the validated JSON count.

            Args:
                http_request_context: Request context for the asynchronous action.
                validated_http_input: Validated JSON body containing the sample count.

            Returns:
                Aggregate count response with the validated sample value.
            """
            assert asyncio.get_running_loop() is running_event_loop
            return AggregateCountResponse(
                count=validated_http_input.validated_body_input.sample_value_count
            )

        async def read_upload_stream(
            incoming_http_request,
            http_request_context,
            native_http_response,
        ):
            """Read the original upload stream in bounded chunks.

            Args:
                incoming_http_request: Incoming request carrying the raw upload stream.
                http_request_context: Authorized context for the native route action.
                native_http_response: Native response context reserved for streaming routes.

            Returns:
                Response containing the complete bytes read from the upload stream.
            """
            received_upload_bytes = bytearray()
            async for upload_chunk_bytes in incoming_http_request.content.iter_chunked(3):
                received_upload_bytes.extend(upload_chunk_bytes)
            return web.Response(body=received_upload_bytes)

        authorized_request_headers = {
            "Sec-Fetch-Site": "same-origin",
            "X-AstroPhoto-Local": "1",
        }
        http_route_definitions = [
            JsonHttpRouteDefinition(
                http_method_name="POST",
                route_path_template="/preview",
                request_access_policy=RequestAccessPolicy.STORAGE,
                route_action_callback=validate_preview_json_value,
                body_input_model=SampleValueInput,
                response_output_model=AggregateCountResponse,
            ),
            NativeHttpRouteDefinition(
                http_method_name="PUT",
                route_path_template="/file",
                request_access_policy=RequestAccessPolicy.DIRECT,
                route_action_callback=read_upload_stream,
            ),
        ]
        async with create_route_test_client(*http_route_definitions) as http_test_client:
            preview_http_response = await http_test_client.post(
                HTTP_API_BASE_PATH + "/preview",
                json={"sample_value_count": 3},
                headers=authorized_request_headers,
            )
            assert (await preview_http_response.json())["count"] == 3
            denied_upload_response = await http_test_client.put(
                HTTP_API_BASE_PATH + "/file",
                data=b"abc",
                headers={
                    **authorized_request_headers,
                    "Authorization": "private",
                },
            )
            assert denied_upload_response.status == 403
            upload_http_response = await http_test_client.put(
                HTTP_API_BASE_PATH + "/file",
                data=b"\x00\xffabcdef",
                headers=authorized_request_headers,
            )
            assert await upload_http_response.read() == b"\x00\xffabcdef"

    asyncio.run(verify_async_dispatch_and_stream())


def test_cached_bodies_respect_route_budget_and_do_not_disappear():
    """Enforce route budgets when middleware caches the request body."""

    @web.middleware
    async def cache_request_body(incoming_http_request, **middleware_call_options):
        """Cache the request body before delegating to the registered handler.

        Args:
            incoming_http_request: Incoming request whose body is cached once.
            middleware_call_options: Keyword options supplied by aiohttp middleware dispatch.

        Returns:
            Downstream route response after the body has been cached.
        """
        await incoming_http_request.read()
        downstream_request_handler = middleware_call_options["handler"]
        return await downstream_request_handler(incoming_http_request)

    async def generate_json_chunks():
        """Yield one JSON body split across two chunks."""
        yield b'{"sample_value_count":'
        yield b"11}"

    async def verify_cached_body_budgets():
        """Submit cached bodies at zero and twenty-four byte route limits."""
        cached_http_application = web.Application(middlewares=[cache_request_body])
        saved_cached_sample_counts = []

        def save_cached_value(http_request_context, validated_http_input):
            """Record one cached body value and return the same count.

            Args:
                http_request_context: Request context for the JSON action.
                validated_http_input: Validated cached JSON body containing the count.

            Returns:
                Aggregate count response equal to the validated sample value.
            """
            sample_value_count = validated_http_input.validated_body_input.sample_value_count
            saved_cached_sample_counts.append(sample_value_count)
            return AggregateCountResponse(count=sample_value_count)

        http_route_definitions = [
            JsonHttpRouteDefinition(
                http_method_name="POST",
                route_path_template=f"/budget/{route_body_budget_bytes}",
                storage_request_scope=RequestStorageScope.RUNTIME,
                request_access_policy=RequestAccessPolicy.LOCAL,
                route_action_callback=save_cached_value,
                maximum_body_byte_count=route_body_budget_bytes,
                body_input_model=SampleValueInput,
                is_body_required=True,
                response_output_model=AggregateCountResponse,
            )
            for route_body_budget_bytes in (0, 24)
        ]
        host_route_table = web.RouteTableDef()
        register_http_routes(
            host_route_table,
            ApplicationRuntimeContext("test", True),
            http_route_definitions,
        )
        cached_http_application.add_routes(host_route_table)
        async with TestClient(TestServer(cached_http_application)) as http_test_client:
            for (
                route_body_budget_bytes,
                request_body_value,
            ) in [(0, b"{}"), (24, generate_json_chunks())]:
                budget_http_response = await http_test_client.post(
                    f"{HTTP_API_BASE_PATH}/budget/{route_body_budget_bytes}",
                    data=request_body_value,
                    headers={"Content-Type": "application/json"},
                )
                assert budget_http_response.status == 422
                assert (await budget_http_response.json())["error"]["details"]["validation_type"] == "body_too_large"
            accepted_http_response = await http_test_client.post(
                HTTP_API_BASE_PATH + "/budget/24",
                data=b'{"sample_value_count":1}',
                headers={"Content-Type": "application/json"},
            )
            assert accepted_http_response.status == 200 and saved_cached_sample_counts == [1]

    asyncio.run(verify_cached_body_budgets())


@pytest.mark.parametrize("has_declared_body_byte_count", [True, False])
def test_body_budget_stops_before_consuming_oversized_buffer(
    has_declared_body_byte_count,
):
    """Stop before consuming an oversized body with or without declared length."""

    async def verify_oversized_buffer_budget():
        """Feed a single oversized buffer with or without a declared length."""
        mock_transport_protocol = Mock()
        mock_transport_protocol._reading_paused = False
        request_payload_stream = StreamReader(mock_transport_protocol, limit=65536)
        oversized_body_bytes = b"x" * (1024 * 1024)
        request_payload_stream.feed_data(oversized_body_bytes)
        request_payload_stream.feed_eof()
        request_header_values = {"Content-Type": "application/json"}
        if has_declared_body_byte_count:
            request_header_values["Content-Length"] = str(len(oversized_body_bytes))
        mocked_http_request = make_mocked_request(
            "POST",
            "/test",
            headers=request_header_values,
            payload=request_payload_stream,
            client_max_size=2 * len(oversized_body_bytes),
        )
        maximum_body_byte_count = 1024
        with pytest.raises(AstroPhotoError) as budget_error_context:
            await read_json_body(mocked_http_request, maximum_body_byte_count)
        assert budget_error_context.value.public_error_details["validation_type"] == "body_too_large"
        consumed_byte_count = len(oversized_body_bytes) - len(await request_payload_stream.read())
        if has_declared_body_byte_count:
            assert consumed_byte_count == 0
        else:
            assert maximum_body_byte_count < consumed_byte_count <= maximum_body_byte_count + HTTP_BODY_CHUNK_BYTES

    asyncio.run(verify_oversized_buffer_budget())
