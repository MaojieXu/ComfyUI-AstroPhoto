"""Recovery of an import whose receipt never reached the client."""

import asyncio

import pytest
from fastmcp.exceptions import ToolError

from astrophoto.core.errors import StorageError, WriteUnconfirmed
from astrophoto.mcp.api.errors import ImportOutcomeUnknown
from astrophoto.mcp.operations.library import imports
from tests.mcp.support import HOST_INSTANCE, HostServicesDouble, ImportCalls

INSTANCE = HOST_INSTANCE
OTHER_INSTANCE = "22222222-2222-4222-8222-222222222222"
OPERATION = "12345678-1234-4123-8123-123456789abc"


def completed(**receipt):
    return {"operation_id": OPERATION, "kind": "import", "phase": "completed", "status": "completed",
            "receipt": {"total": 1, "processed": 1, "copied": 1, "skipped": 0, "failed": 0, "errors": [], **receipt},
            "cancel_requested": False, "error": None}

def test_a_lost_receipt_keeps_one_credential_and_never_resubmits():
    imports_stub = ImportCalls({"status": lambda source, operation: {
        **completed(), "operation_id": operation}}, failures={
        "submit": WriteUnconfirmed("IMPORT_OUTCOME_UNKNOWN", details={"operation_id": OPERATION})})
    services = HostServicesDouble(imports=imports_stub)

    async def exercise():
        with pytest.raises(ImportOutcomeUnknown, match="IMPORT_OUTCOME_UNKNOWN") as error:
            await imports.import_asset(services, asset_type="video", name="Clip", source_paths=["/data/clip.mp4"],
                                       notes=None, equipment=None, frame_type=None, calibration_state=None,
                                       master_type=None, capture=None, project_name=None, project_folder="/")
        submitted = imports_stub.calls[0][2]
        task = imports.encode_task(INSTANCE, submitted)
        status = await imports.import_status(services, task=task)
        with pytest.raises(ToolError, match="INVALID_TASK"):
            await imports.import_status(services, task=imports.task_number(submitted))
        return str(error.value), task, status

    message, task, status = asyncio.run(exercise())
    assert f"task='{task}'" in message and "before retrying" in message
    assert status["task"] == task and status["status"] == "completed"
    assert [call[0] for call in imports_stub.calls] == ["submit", "status"]


def test_a_foreign_credential_is_refused_without_querying_that_task():
    calls = []

    class Bound(ImportCalls):
        async def status(self, source_instance_id, operation_id):
            calls.append((source_instance_id, operation_id))
            raise StorageError("TARGET_INSTANCE_MISMATCH")

    services = HostServicesDouble(imports=Bound())

    async def exercise():
        with pytest.raises(ToolError, match="TARGET_INSTANCE_MISMATCH"):
            await imports.import_status(services, task=f"v1.{OTHER_INSTANCE}.{OPERATION}")

    asyncio.run(exercise())
    assert calls == [(OTHER_INSTANCE, OPERATION)]
    assert OTHER_INSTANCE != services.instance_id


def test_a_status_query_does_not_run_against_an_unavailable_library():
    imports_stub = ImportCalls({"status": completed()})

    async def exercise(services):
        with pytest.raises(ToolError, match="INSTANCE_UNAVAILABLE"):
            await imports.import_status(services, task=f"v1.{INSTANCE}.{OPERATION}")

    asyncio.run(exercise(HostServicesDouble(imports=imports_stub, phase="waiting_user")))
    assert imports_stub.calls == []
