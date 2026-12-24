import asyncio

import pytest
from fastmcp import Client
from pydantic import field_serializer
from tests.support.mcp import failure, sample_operation
from tests.support.probe import Record

from astrophoto.core.errors.exceptions import OperationFailureEvidence, WriteUnconfirmedError
from astrophoto.core.receipts import CommittedWriteReceipt
from astrophoto.mcp import server
from astrophoto.mcp.discovery import Catalog, Operation
from astrophoto.schemas.common import Empty


def test_uncertain_commit_and_internal_failure_are_not_replayed(caplog, capsys):
    calls = []

    def write(_):
        calls.append("write")
        raise WriteUnconfirmedError(
            details={"record_id": 7, "operation_id": "op-1", "resource_id": "C:/private-value", "secret": "private-value"},
            diagnostic=OperationFailureEvidence("commit_database", "commit_outcome_unknown"),
        )

    def broken(_):
        calls.append("broken")
        raise RuntimeError("private-value")

    async def exercise():
        entries = [sample_operation(name, execute=action, read_only=False) for name, action in (("write", write), ("broken", broken))]
        async with Client(server.create_server(Catalog({"example": "Failures"}, entries))) as client:
            error = await failure(client, "call_tool", {"name": "write"}, "WRITE_UNCONFIRMED")
            assert error["details"] == {"record_id": 7, "operation_id": "op-1"}
            assert error["stage"] == "commit_database" and error["reason_code"] == "commit_outcome_unknown"
            assert "Outcome unknown" in error["message"] and "Do not replay" in error["message"]
            await failure(client, "call_tool", {"name": "broken"}, "INTERNAL_ERROR")

    asyncio.run(exercise())
    assert calls == ["write", "broken"]
    assert "private-value" not in caplog.text + capsys.readouterr().err


@pytest.mark.parametrize("failure_mode", ["validation", "serialization", "read", "success"])
def test_output_failure_after_acknowledged_write(failure_mode):
    calls = []

    class Receipt(Record):
        @field_serializer("value")
        def serialize_value(self, value: str) -> str:
            if failure_mode == "serialization":
                raise ValueError("private-value")
            return value

    def execute(params):
        calls.append(1)
        if failure_mode == "read":
            return Empty()
        result = Empty() if failure_mode == "validation" else Receipt(value="stored", row_version=2)
        return CommittedWriteReceipt(result, {"record_id": 7, "secret": "private-value"})

    async def exercise():
        operation = Operation(
            name="action",
            category="example",
            description="Project a result.",
            parameters=Empty,
            output=Receipt,
            execute=execute,
            read_only=failure_mode == "read",
            visible=lambda: True,
            allowed=lambda: True,
        )
        catalog = Catalog({"example": "Example"}, [operation])
        async with Client(server.create_server(catalog)) as client:
            if failure_mode == "success":
                result = await client.call_tool("call_tool", {"name": "action"})
                assert result.structured_content == {"value": "stored", "row_version": 2}
            elif failure_mode == "read":
                await failure(client, "call_tool", {"name": "action"}, "INTERNAL_ERROR")
            else:
                error = await failure(client, "call_tool", {"name": "action"}, "WRITE_UNCONFIRMED")
                assert error["details"] == {"record_id": 7}
                assert (error["stage"], error["reason_code"]) == ("serialize_response", "receipt_invalid")
                assert "committed" in error["message"] and "Do not replay" in error["message"]

    asyncio.run(exercise())
    assert calls == [1]
