"""Check JSON response encoding, safe error mapping, and native streaming."""

import asyncio
import json
from contextlib import closing, contextmanager
from uuid import UUID, uuid4

import pytest
from aiohttp import ClientPayloadError, ClientSession, TraceConfig, web
from pydantic import Field, field_validator
from pydantic_core import PydanticCustomError
from tests.support.http import AggregateCountResponse, create_route_test_client
from tests.support.logging import read_session_snapshot

from astrophoto.api.dependencies import RequestStorageScope
from astrophoto.api.middleware.security import RequestAccessPolicy
from astrophoto.api.router import (
    HTTP_API_BASE_PATH,
    JsonHttpRouteDefinition,
    NativeHttpRouteDefinition,
)
from astrophoto.core.config import RuntimeAppSettings
from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError, OperationFailureEvidence, WriteUnconfirmedError
from astrophoto.core.logging import configure_runtime_logging
from astrophoto.core.receipts import CommittedWriteReceipt
from astrophoto.runtime import ApplicationRuntimeContext
from astrophoto.schemas.schema_models import ProtocolInputModel, ProtocolOutputModel, ProtocolQueryModel
from astrophoto.storage.library.runtime import LibraryServiceBinding


class PublicResultOutput(ProtocolOutputModel):
    """Declare one aliased public result with an optional detail field."""

    public_result_name: str = Field(serialization_alias="display_name")
    optional_result_detail: str | None = None


def test_native_http_error_keeps_status_but_not_private_text():
    """Keep an HTTP client status while removing private native error text."""

    async def report_client_http_error(
        incoming_http_request,
        http_request_context,
        native_http_response,
    ):
        """Raise a client HTTP error carrying private diagnostic text."""
        raise web.HTTPBadRequest(text="internal path")

    async def verify_native_error_filtering():
        """Submit one native failing route and inspect its safe response."""
        raw_error_route = NativeHttpRouteDefinition(
            http_method_name="POST",
            route_path_template="/raw",
            request_access_policy=RequestAccessPolicy.LOCAL,
            route_action_callback=report_client_http_error,
        )
        async with create_route_test_client(raw_error_route) as http_test_client:
            error_http_response = await http_test_client.post(HTTP_API_BASE_PATH + "/raw")
            assert error_http_response.status == 400
            assert error_http_response.headers["X-AstroPhoto-Error-Code"] == "INVALID_REQUEST"
            assert "internal path" not in await error_http_response.text()

    asyncio.run(verify_native_error_filtering())


def test_success_models_status_and_request_id():
    """Revalidate success models, select status codes, and append request IDs."""

    def create_public_result(http_request_context, validated_http_input):
        """Return extra and forged fields to verify output model filtering."""
        return {
            "public_result_name": "M31",
            "secret": "internal",
            "request_id": "forged",
        }

    async def verify_success_model_encoding():
        """Exercise 201 JSON, dynamic 202 status, and 204 empty responses."""
        http_route_definitions = [
            JsonHttpRouteDefinition(
                http_method_name="POST",
                route_path_template="/create",
                route_action_callback=create_public_result,
                success_status_code=201,
                request_access_policy=RequestAccessPolicy.LOCAL,
                response_output_model=PublicResultOutput,
            ),
            JsonHttpRouteDefinition(
                http_method_name="POST",
                route_path_template="/start",
                route_action_callback=lambda *_: AggregateCountResponse(count=1),
                success_status_code=lambda route_result_mapping: 202 if route_result_mapping["count"] else 200,
                request_access_policy=RequestAccessPolicy.LOCAL,
                response_output_model=AggregateCountResponse,
            ),
            JsonHttpRouteDefinition(
                http_method_name="DELETE",
                route_path_template="/delete",
                route_action_callback=lambda *_: None,
                success_status_code=204,
                request_access_policy=RequestAccessPolicy.LOCAL,
                response_output_model=None,
            ),
        ]
        async with create_route_test_client(*http_route_definitions) as http_test_client:
            created_http_response = await http_test_client.post(HTTP_API_BASE_PATH + "/create")
            assert created_http_response.status == 201 and created_http_response.content_type == "application/json"
            created_request_identifier = created_http_response.headers["X-Request-ID"]
            assert UUID(created_request_identifier)
            assert created_http_response.headers["Cache-Control"] == "no-store"
            assert await created_http_response.json() == {
                "display_name": "M31",
                "request_id": created_request_identifier,
            }
            start_http_response = await http_test_client.post(HTTP_API_BASE_PATH + "/start")
            assert start_http_response.status == 202
            deleted_http_response = await http_test_client.delete(HTTP_API_BASE_PATH + "/delete")
            assert deleted_http_response.status == 204
            assert await deleted_http_response.read() == b""
            assert deleted_http_response.headers["X-Request-ID"] != created_request_identifier

    asyncio.run(verify_success_model_encoding())


def test_invalid_producer_output_and_confirmed_write_have_distinct_errors():
    """Map invalid plain results to 500 while invalid confirmed receipts return 409."""
    save_attempt_identifiers = []

    def save_invalid_producer_result(http_request_context, validated_http_input):
        """Record one attempt and return an invalid confirmed receipt result.

        Args:
            http_request_context: Request context carrying the correlation ID.
            validated_http_input: Unused validated request input.

        Returns:
            Confirmed receipt whose invalid result tests serialization failure.
        """
        save_attempt_identifiers.append(http_request_context.request_correlation_id)
        return CommittedWriteReceipt(
            {"count": "private-producer-value"},
            {"operation_id": "op-1", "secret": "private"},
        )

    async def verify_producer_error_classification():
        """Compare serialization failures for confirmed and unconfirmed results."""
        http_route_definitions = [
            JsonHttpRouteDefinition(
                http_method_name="POST",
                route_path_template="/save",
                route_action_callback=save_invalid_producer_result,
                request_access_policy=RequestAccessPolicy.LOCAL,
                response_output_model=AggregateCountResponse,
            ),
            JsonHttpRouteDefinition(
                http_method_name="GET",
                route_path_template="/read",
                route_action_callback=lambda *_: {"count": "private-producer-value"},
                request_access_policy=RequestAccessPolicy.LOCAL,
                response_output_model=AggregateCountResponse,
            ),
        ]
        async with create_route_test_client(*http_route_definitions) as http_test_client:
            for (
                http_method_name,
                route_request_path,
                expected_status_code,
                expected_error_code,
            ) in [
                ("POST", "/save", 409, "WRITE_UNCONFIRMED"),
                ("GET", "/read", 500, "INTERNAL_ERROR"),
            ]:
                serialization_http_response = await http_test_client.request(
                    http_method_name,
                    HTTP_API_BASE_PATH + route_request_path,
                )
                error_response_payload = await serialization_http_response.json()
                assert (
                    serialization_http_response.status == expected_status_code
                    and error_response_payload["error"]["code"] == expected_error_code
                )
                assert error_response_payload["request_id"] == serialization_http_response.headers["X-Request-ID"]
                assert "private" not in str(error_response_payload["error"])
                if http_method_name == "POST":
                    assert (
                        error_response_payload["error"]["stage"],
                        error_response_payload["error"]["reason_code"],
                    ) == ("serialize_response", "receipt_invalid")
                    assert save_attempt_identifiers == [error_response_payload["request_id"]]
                    assert error_response_payload["error"]["details"] == {"operation_id": "op-1"}

    asyncio.run(verify_producer_error_classification())


def test_native_binary_stream_and_websocket_headers():
    """Attach correlation headers to native byte streams and WebSockets."""

    async def stream_binary_payload(
        incoming_http_request,
        http_request_context,
        native_http_response,
    ):
        """Prepare and send one small binary stream response.

        Args:
            incoming_http_request: Incoming aiohttp request receiving bytes.
            http_request_context: Authorized request context for the route.
            native_http_response: Native response context applying headers.

        Returns:
            Fully written stream response.
        """
        binary_stream_response = web.StreamResponse()
        await native_http_response.prepare_stream_response(incoming_http_request, binary_stream_response)
        await binary_stream_response.write(b"\x00\xff")
        await binary_stream_response.write_eof()
        return binary_stream_response

    async def open_canvas_socket(
        incoming_http_request,
        http_request_context,
        native_http_response,
    ):
        """Prepare a WebSocket, send the request identifier, and close it.

        Args:
            incoming_http_request: Incoming aiohttp request upgraded to WebSocket.
            http_request_context: Authorized context supplying the request ID.
            native_http_response: Native response context applying headers.

        Returns:
            Closed WebSocket response returned by the native action.
        """
        active_websocket_response = web.WebSocketResponse()
        await native_http_response.prepare_stream_response(incoming_http_request, active_websocket_response)
        await active_websocket_response.send_str(http_request_context.request_correlation_id)
        await active_websocket_response.close()
        return active_websocket_response

    async def report_database_busy_failure(
        incoming_http_request,
        http_request_context,
        native_http_response,
    ):
        """Raise a database-busy application failure for native mapping checks."""
        raise AstroPhotoError(
            ApplicationErrorCode.DATABASE_BUSY,
            failure_diagnostic_evidence=OperationFailureEvidence("query", "locked"),
        )

    async def verify_native_stream_and_socket_headers():
        """Read file, WebSocket handshake, and native error correlation headers."""
        http_route_definitions = [
            NativeHttpRouteDefinition(
                http_method_name="GET",
                route_path_template="/file",
                route_action_callback=stream_binary_payload,
                request_access_policy=RequestAccessPolicy.LOCAL,
            ),
            NativeHttpRouteDefinition(
                http_method_name="GET",
                route_path_template="/socket",
                route_action_callback=open_canvas_socket,
                request_access_policy=RequestAccessPolicy.CANVAS_SOCKET,
            ),
            NativeHttpRouteDefinition(
                http_method_name="GET",
                route_path_template="/fail",
                route_action_callback=report_database_busy_failure,
                request_access_policy=RequestAccessPolicy.LOCAL,
            ),
        ]
        async with create_route_test_client(*http_route_definitions) as http_test_client:
            streamed_http_response = await http_test_client.get(HTTP_API_BASE_PATH + "/file")
            assert UUID(streamed_http_response.headers["X-Request-ID"])
            assert await streamed_http_response.read() == b"\x00\xff"
            denied_socket_response = await http_test_client.get(HTTP_API_BASE_PATH + "/socket")
            assert denied_socket_response.status == 403
            websocket_handshake_records = []
            client_trace_config = TraceConfig()

            async def capture_handshake_result(
                trace_client_session,
                trace_capture_context,
                request_trace_parameters,
            ):
                """Record the WebSocket handshake response status and request ID."""
                websocket_handshake_records.append(
                    (
                        request_trace_parameters.response.status,
                        request_trace_parameters.response.headers["X-Request-ID"],
                    )
                )

            client_trace_config.on_request_end.append(capture_handshake_result)
            async with ClientSession(trace_configs=[client_trace_config]) as websocket_client_session:
                async with websocket_client_session.ws_connect(
                    http_test_client.make_url(HTTP_API_BASE_PATH + "/socket"),
                    origin=str(http_test_client.make_url("/").origin()),
                ) as active_websocket_connection:
                    received_websocket_message = await active_websocket_connection.receive_str()
                    assert UUID(received_websocket_message)
                    assert websocket_handshake_records == [(101, received_websocket_message)]
            native_error_http_response = await http_test_client.get(HTTP_API_BASE_PATH + "/fail")
            assert native_error_http_response.status == 423
            assert native_error_http_response.headers["X-AstroPhoto-Error-Code"] == "DATABASE_BUSY"
            assert native_error_http_response.headers["X-AstroPhoto-Failure-Stage"] == "query"
            assert native_error_http_response.headers["X-AstroPhoto-Failure-Reason"] == "locked"
            assert (await native_error_http_response.json())["request_id"] == native_error_http_response.headers["X-Request-ID"]

    asyncio.run(verify_native_stream_and_socket_headers())


def test_database_commit_unknown_and_rejected_have_distinct_receipts():
    """Expose distinct receipts for unknown and rejected database commits."""
    commit_attempt_identifiers = []

    def save_with_commit_outcome(http_request_context, validated_http_input):
        """Inject one unknown commit then one rejected database commit.

        Args:
            http_request_context: Request context carrying the correlation ID.
            validated_http_input: Unused validated request input.
        """
        commit_attempt_identifiers.append(http_request_context.request_correlation_id)
        if len(commit_attempt_identifiers) == 1:
            raise WriteUnconfirmedError(
                public_error_details={"record_id": 7, "secret": "private"},
                failure_diagnostic_evidence=OperationFailureEvidence("commit_database", "commit_outcome_unknown"),
            )
        raise AstroPhotoError(
            ApplicationErrorCode.DATABASE_BUSY,
            failure_diagnostic_evidence=OperationFailureEvidence("commit_database", "postgres_error"),
        )

    async def verify_commit_error_receipts():
        """Check the HTTP receipts for rejected and ambiguous commits."""
        commit_route_definition = JsonHttpRouteDefinition(
            http_method_name="POST",
            route_path_template="/save",
            route_action_callback=save_with_commit_outcome,
            request_access_policy=RequestAccessPolicy.LOCAL,
            response_output_model=AggregateCountResponse,
        )
        async with create_route_test_client(commit_route_definition) as http_test_client:
            for (
                expected_status_code,
                expected_error_code,
                expected_reason_code,
            ) in [
                (409, "WRITE_UNCONFIRMED", "commit_outcome_unknown"),
                (423, "DATABASE_BUSY", "postgres_error"),
            ]:
                commit_http_response = await http_test_client.post(HTTP_API_BASE_PATH + "/save")
                receipt_response_payload = await commit_http_response.json()
                assert (
                    commit_http_response.status == expected_status_code
                    and receipt_response_payload["request_id"]
                    == commit_http_response.headers["X-Request-ID"]
                    == commit_attempt_identifiers[-1]
                )
                receipt_error_payload = receipt_response_payload["error"]
                assert (
                    receipt_error_payload["code"],
                    receipt_error_payload["stage"],
                    receipt_error_payload["reason_code"],
                ) == (
                    expected_error_code,
                    "commit_database",
                    expected_reason_code,
                )
                assert receipt_error_payload.get("details") == ({"record_id": 7} if expected_status_code == 409 else None)
            assert len(commit_attempt_identifiers) == 2

    asyncio.run(verify_commit_error_receipts())


def test_wire_validation_field_errors_and_conflicts_are_distinct():
    """Project declared validation fields while keeping business conflicts separate."""

    class EquipmentFormInput(ProtocolInputModel):
        """Declare two strict fields for JSON body validation checks."""

        equipment_profile_name: str
        sensor_gain_value: int

    class EquipmentFilterQueryModel(ProtocolQueryModel):
        """Declare one page-size query field used to detect query-schema leaks."""

        maximum_page_item_count: int = 5

    saved_equipment_names = []

    def save_equipment_form(http_request_context, validated_http_input):
        """Store one submitted equipment name and raise mapped domain failures.

        Args:
            http_request_context: Authorized request context for the form action.
            validated_http_input: Validated equipment form body to inspect.
        """
        equipment_profile_name = validated_http_input.validated_body_input.equipment_profile_name
        saved_equipment_names.append(equipment_profile_name)
        if equipment_profile_name == "copy":
            raise AstroPhotoError(
                ApplicationErrorCode.REVISION_CONFLICT,
                public_error_details={
                    "reason": "save_as_required",
                    "input": "private",
                },
            )
        raise AstroPhotoError(
            ApplicationErrorCode.EQUIPMENT_VALIDATION_FAILED,
            public_error_details={
                "fields": {
                    "equipment_profile_name": "duplicate",
                    "token": "required",
                    "sensor_gain_value": "private",
                }
            },
        )

    async def verify_wire_validation_and_conflict_projection():
        """Verify body errors, filtered service details, and conflict reasons."""
        equipment_form_route_definition = JsonHttpRouteDefinition(
            http_method_name="POST",
            route_path_template="/equipment",
            route_action_callback=save_equipment_form,
            request_access_policy=RequestAccessPolicy.EQUIPMENT,
            body_input_model=EquipmentFormInput,
            query_input_model=EquipmentFilterQueryModel,
            response_output_model=AggregateCountResponse,
        )
        async with create_route_test_client(equipment_form_route_definition) as http_test_client:
            equipment_request_path = HTTP_API_BASE_PATH + "/equipment"
            for (
                request_query_suffix,
                request_body_bytes,
            ) in [
                ("", b"{"),
                ("?maximum_page_item_count=1&maximum_page_item_count=2", b"{}"),
                ("?unknown=1", b"{}"),
            ]:
                validation_http_response = await http_test_client.post(
                    equipment_request_path + request_query_suffix,
                    headers={"Content-Type": "application/json"},
                    data=request_body_bytes,
                )
                validation_error_payload = (await validation_http_response.json())["error"]
                assert validation_http_response.status == 422 and validation_error_payload["code"] == "INVALID_REQUEST"
                assert "field" not in validation_error_payload["details"]
            service_validation_http_response = await http_test_client.post(
                equipment_request_path,
                json={
                    "equipment_profile_name": "used",
                    "sensor_gain_value": 1,
                },
            )
            service_validation_error = (await service_validation_http_response.json())["error"]
            assert service_validation_http_response.status == 422 and service_validation_error["code"] == "EQUIPMENT_VALIDATION_FAILED"
            assert service_validation_error["details"] == {"fields": {"equipment_profile_name": "duplicate"}}
            conflict_http_response = await http_test_client.post(
                equipment_request_path,
                json={
                    "equipment_profile_name": "copy",
                    "sensor_gain_value": 2,
                },
            )
            conflict_error_payload = (await conflict_http_response.json())["error"]
            assert conflict_http_response.status == 409 and conflict_error_payload["code"] == "REVISION_CONFLICT"
            assert conflict_error_payload["details"] == {"reason": "save_as_required"}
            assert saved_equipment_names == ["used", "copy"]

    asyncio.run(verify_wire_validation_and_conflict_projection())


def test_field_reasons_survive_custom_validators_and_service_rejections():
    """Keep custom validator and service field reasons inside the public whitelist."""

    class EquipmentSelectionInput(ProtocolInputModel):
        """Declare fields exercising custom validators and service validation."""

        equipment_profile_name: str
        selected_member_names: list[str]
        camera_equipment_id: str | None = None
        camera_equipment_name: str | None = None

        @field_validator("equipment_profile_name")
        @classmethod
        def validate_non_blank_name(cls, submitted_profile_name):
            """Reject a blank equipment profile name with a required reason.

            Args:
                submitted_profile_name: Profile name supplied in the request body.

            Returns:
                Original non-blank profile name accepted by validation.
            """
            if not submitted_profile_name.strip():
                raise PydanticCustomError("required", "private input")
            return submitted_profile_name

        @field_validator("selected_member_names")
        @classmethod
        def validate_unique_member_names(cls, submitted_member_names):
            """Reject duplicate member names with a duplicate reason.

            Args:
                submitted_member_names: Member names supplied in the request body.

            Returns:
                Original unique member names accepted by validation.
            """
            if len(set(submitted_member_names)) != len(submitted_member_names):
                raise PydanticCustomError("duplicate", "private input")
            return submitted_member_names

    def resolve_equipment_selection(http_request_context, validated_http_input):
        """Raise one filtered service validation reason for the camera name.

        Args:
            http_request_context: Authorized request context for the selection.
            validated_http_input: Validated selection body choosing the reason.
        """
        validation_reason_code = (
            "duplicate_selector" if validated_http_input.validated_body_input.camera_equipment_id else "missing_equipment"
        )
        raise AstroPhotoError(
            ApplicationErrorCode.EQUIPMENT_VALIDATION_FAILED,
            public_error_details={"fields": {"camera_equipment_name": validation_reason_code}},
        )

    async def verify_custom_validator_reason_projection():
        """Compare custom validator reasons with filtered service field reasons."""
        selection_route_definition = JsonHttpRouteDefinition(
            http_method_name="POST",
            route_path_template="/selection",
            route_action_callback=resolve_equipment_selection,
            request_access_policy=RequestAccessPolicy.EQUIPMENT,
            body_input_model=EquipmentSelectionInput,
            response_output_model=AggregateCountResponse,
        )
        async with create_route_test_client(selection_route_definition) as http_test_client:
            for (
                submitted_selection_payload,
                invalid_field_name,
                expected_reason_code,
            ) in [
                (
                    {
                        "equipment_profile_name": " ",
                        "selected_member_names": [],
                    },
                    "equipment_profile_name",
                    "required",
                ),
                (
                    {
                        "equipment_profile_name": "A",
                        "selected_member_names": ["a", "a"],
                    },
                    "selected_member_names",
                    "duplicate",
                ),
            ]:
                validation_http_response = await http_test_client.post(
                    HTTP_API_BASE_PATH + "/selection",
                    json=submitted_selection_payload,
                )
                validation_error_payload = (await validation_http_response.json())["error"]
                assert validation_http_response.status == 422 and validation_error_payload["code"] == "INVALID_REQUEST"
                assert validation_error_payload["details"] == {
                    "location": "body",
                    "field": invalid_field_name,
                    "validation_type": expected_reason_code,
                }
                assert "private input" not in str(validation_error_payload)
            for (
                submitted_selection_payload,
                expected_field_errors,
            ) in [
                (
                    {
                        "equipment_profile_name": "A",
                        "selected_member_names": [],
                        "camera_equipment_name": "B",
                        "camera_equipment_id": "1",
                    },
                    {"camera_equipment_name": "duplicate_selector"},
                ),
                (
                    {
                        "equipment_profile_name": "A",
                        "selected_member_names": [],
                        "camera_equipment_name": "B",
                    },
                    {"camera_equipment_name": "missing_equipment"},
                ),
            ]:
                service_error_http_response = await http_test_client.post(
                    HTTP_API_BASE_PATH + "/selection",
                    json=submitted_selection_payload,
                )
                service_error_payload = await service_error_http_response.json()
                assert service_error_http_response.status == 422
                assert service_error_payload["error"]["details"] == {"fields": expected_field_errors}
                assert "private input" not in str(service_error_payload)

    asyncio.run(verify_custom_validator_reason_projection())


def test_partial_stream_failure_closes_transport_without_second_response(tmp_path):
    """Close a prepared partial stream without replacing its bytes with JSON."""
    storage_release_records = []
    first_chunk_read_event = asyncio.Event()

    @contextmanager
    def open_storage_lease():
        """Yield one storage binding and record its release."""
        try:
            yield LibraryServiceBinding("instance", object())
        finally:
            storage_release_records.append(True)

    async def stream_failing_payload(
        incoming_http_request,
        http_request_context,
        native_http_response,
    ):
        """Send one partial chunk, wait for client read, and fail the stream.

        Args:
            incoming_http_request: Incoming aiohttp request receiving bytes.
            http_request_context: Authorized request context for the stream.
            native_http_response: Native response context recording the stream.
        """
        partial_stream_response = web.StreamResponse()
        partial_stream_response.content_length = 100
        await native_http_response.prepare_stream_response(incoming_http_request, partial_stream_response)
        await partial_stream_response.write(b"first")
        await asyncio.wait_for(first_chunk_read_event.wait(), 3)
        raise OSError("private-filename.fit")

    async def verify_partial_stream_failure_cleanup():
        """Read one partial chunk, trigger the failure, and capture request identity."""
        partial_stream_route_definition = NativeHttpRouteDefinition(
            http_method_name="GET",
            route_path_template="/file",
            route_action_callback=stream_failing_payload,
            request_access_policy=RequestAccessPolicy.LOCAL,
            storage_request_scope=RequestStorageScope.STORAGE,
        )
        application_runtime_context = ApplicationRuntimeContext(
            "id",
            True,
            storage_binding_request_callback=open_storage_lease,
        )
        async with create_route_test_client(
            partial_stream_route_definition,
            application_runtime_context=application_runtime_context,
        ) as http_test_client:
            partial_http_response = await http_test_client.get(HTTP_API_BASE_PATH + "/file")
            assert partial_http_response.status == 200
            assert await asyncio.wait_for(partial_http_response.content.readexactly(5), 3) == b"first"
            first_chunk_read_event.set()
            with pytest.raises(ClientPayloadError):
                await asyncio.wait_for(partial_http_response.read(), 3)
            return partial_http_response.headers["X-Request-ID"]

    runtime_application_settings = RuntimeAppSettings(library_root_path=tmp_path)
    with closing(configure_runtime_logging(runtime_application_settings, str(uuid4()))) as runtime_log_handler:
        failed_request_identifier = asyncio.run(verify_partial_stream_failure_cleanup())
        raw_session_log = read_session_snapshot(runtime_log_handler)[1]
    assert storage_release_records == [True]
    assert b"private-filename" not in raw_session_log
    failed_log_attributes = json.loads(raw_session_log)["attributes"]
    assert (
        failed_log_attributes["request_id"],
        failed_log_attributes["outcome"],
        failed_log_attributes["error_code"],
    ) == (
        failed_request_identifier,
        "failed",
        "INTERNAL_ERROR",
    )
