"""Contract checks for uncertain writes and sanitized internal tool failures."""

import asyncio

import pytest
from fastmcp import Client
from pydantic import field_serializer
from tests.support.mcp import build_sample_operation, verify_tool_failure_response
from tests.support.probe import ProbeRecordOutput

from astrophoto.core.errors.exceptions import OperationFailureEvidence, WriteUnconfirmedError
from astrophoto.core.receipts import CommittedWriteReceipt
from astrophoto.mcp import server
from astrophoto.mcp.discovery import PublicOperationCatalog, PublicOperationDefinition
from astrophoto.mcp.recovery import format_tool_error
from astrophoto.schemas.schema_models import EmptyInputModel


@pytest.mark.parametrize(
    "public_operation_name, expected_lookup_instruction",
    [
        ("equipment_update", "Use equipment_get with resource_id as id"),
        ("equipment_setup_update", "Use equipment_setup_get with resource_id as id"),
        ("asset_update", "Verify using available references"),
    ],
)
def test_uncertain_write_names_the_correct_read_operation(public_operation_name, expected_lookup_instruction):
    uncertain_write_error = WriteUnconfirmedError(
        public_error_details={"resource_id": 7},
        failure_diagnostic_evidence=OperationFailureEvidence("commit_database", "commit_outcome_unknown"),
    )
    public_error_payload = format_tool_error(uncertain_write_error, frozenset(), public_operation_name)
    assert public_error_payload["details"] == {"resource_id": 7}
    assert expected_lookup_instruction in public_error_payload["message"]
    assert "Do not replay" in public_error_payload["message"]


def test_uncertain_commit_and_internal_failure_are_not_replayed(caplog, capsys):
    execution_call_records = []

    def dispatch_uncertain_commit(ignored_operation_input):
        """Raise an uncertain write failure after recording the execution.

        Args:
            ignored_operation_input: Validated input unused by this synthetic action.
        """
        execution_call_records.append("write")
        raise WriteUnconfirmedError(
            public_error_details={"record_id": 7, "operation_id": "op-1", "resource_id": "C:/private-value", "secret": "private-value"},
            failure_diagnostic_evidence=OperationFailureEvidence("commit_database", "commit_outcome_unknown"),
        )

    def dispatch_unexpected_failure(ignored_operation_input):
        """Raise an unexpected runtime failure after recording the execution.

        Args:
            ignored_operation_input: Validated input unused by this synthetic action.
        """
        execution_call_records.append("broken")
        raise RuntimeError("private-value")

    async def verify_sanitized_tool_failures():
        """Check sanitized public failures for uncertain writes and internal errors."""
        declared_operation_definitions = [
            build_sample_operation(
                public_tool_name,
                operation_execution_callback=operation_execution_callback,
                is_read_only=False,
            )
            for public_tool_name, operation_execution_callback in (
                ("write", dispatch_uncertain_commit),
                ("broken", dispatch_unexpected_failure),
            )
        ]
        async with Client(
            server.create_mcp_server(PublicOperationCatalog({"example": "Failures"}, declared_operation_definitions))
        ) as mcp_protocol_client:
            public_error_payload = await verify_tool_failure_response(
                mcp_protocol_client,
                "call_tool",
                {"name": "write"},
                "WRITE_UNCONFIRMED",
            )
            assert public_error_payload["details"] == {"record_id": 7, "operation_id": "op-1"}
            assert public_error_payload["stage"] == "commit_database"
            assert public_error_payload["reason_code"] == "commit_outcome_unknown"
            assert "Outcome unknown" in public_error_payload["message"]
            assert "Do not replay" in public_error_payload["message"]
            internal_error_payload = await verify_tool_failure_response(
                mcp_protocol_client,
                "call_tool",
                {"name": "broken"},
                "INTERNAL_ERROR",
            )
            assert internal_error_payload["stage"] == "execute_tool"
            assert internal_error_payload["reason_code"] == "unexpected_exception"

    asyncio.run(verify_sanitized_tool_failures())
    assert execution_call_records == ["write", "broken"]
    assert "private-value" not in caplog.text + capsys.readouterr().err


@pytest.mark.parametrize(
    "synthetic_failure_mode",
    ["validation", "serialization", "read", "success"],
)
def test_output_failure_after_acknowledged_write(synthetic_failure_mode):
    execution_call_records = []

    class AcknowledgedReceiptRecord(ProbeRecordOutput):
        """Record a successful write with a configurable serialization failure."""

        @field_serializer("current_probe_text")
        def serialize_receipt_value(self, stored_receipt_value: str) -> str:
            """Raise during serialization only in the configured failure mode.

            Args:
                stored_receipt_value: Stored receipt value being serialized.

            Returns:
                Unchanged receipt value in successful modes.
            """
            if synthetic_failure_mode == "serialization":
                raise ValueError("private-value")
            return stored_receipt_value

    def dispatch_projection_case(ignored_operation_input):
        """Return the result shape selected by the synthetic failure mode.

        Args:
            ignored_operation_input: Validated operation input unused by this synthetic action.

        Returns:
            Empty or receipt record, optionally wrapped as a committed write.
        """
        execution_call_records.append(1)
        if synthetic_failure_mode == "read":
            return EmptyInputModel()
        operation_projection_result = (
            EmptyInputModel() if synthetic_failure_mode == "validation" else AcknowledgedReceiptRecord(value="stored", row_version=2)
        )
        return CommittedWriteReceipt(
            operation_projection_result,
            {"record_id": 7, "secret": "private-value"},
        )

    async def verify_projection_failures():
        """Check projection failures after an acknowledged write."""
        projection_operation_definition = PublicOperationDefinition(
            public_operation_name="action",
            operation_category_name="example",
            operation_description_text="Project a result.",
            operation_input_model=EmptyInputModel,
            operation_output_model=AcknowledgedReceiptRecord,
            operation_execution_callback=dispatch_projection_case,
            is_read_only=synthetic_failure_mode == "read",
            operation_visibility_predicate=lambda: True,
            operation_allowed_predicate=lambda: True,
        )
        public_operation_catalog = PublicOperationCatalog(
            {"example": "Example"},
            [projection_operation_definition],
        )
        async with Client(server.create_mcp_server(public_operation_catalog)) as mcp_protocol_client:
            if synthetic_failure_mode == "success":
                successful_tool_result = await mcp_protocol_client.call_tool(
                    "call_tool",
                    {"name": "action"},
                )
                assert successful_tool_result.structured_content == {
                    "value": "stored",
                    "row_version": 2,
                }
            elif synthetic_failure_mode == "read":
                await verify_tool_failure_response(
                    mcp_protocol_client,
                    "call_tool",
                    {"name": "action"},
                    "INTERNAL_ERROR",
                )
            else:
                public_error_payload = await verify_tool_failure_response(
                    mcp_protocol_client,
                    "call_tool",
                    {"name": "action"},
                    "WRITE_UNCONFIRMED",
                )
                assert public_error_payload["details"] == {"record_id": 7}
                assert (
                    public_error_payload["stage"],
                    public_error_payload["reason_code"],
                ) == ("serialize_response", "receipt_invalid")
                assert "committed" in public_error_payload["message"]
                assert "Do not replay" in public_error_payload["message"]

    asyncio.run(verify_projection_failures())
    assert execution_call_records == [1]
