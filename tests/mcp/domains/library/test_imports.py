"""Import, append and task-status tools over the injected host services."""

import asyncio

import httpx
import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError

from astrophoto.core.errors import StorageError, WriteUnconfirmed
from astrophoto.mcp.api.errors import ImportOutcomeUnknown, ImportSchedulingError
from astrophoto.mcp.api.library import models
from astrophoto.mcp.operations.library import imports
from astrophoto.mcp.server import create_server
from tests.mcp.support import HOST_INSTANCE, HostServicesDouble, ImportCalls

INSTANCE = HOST_INSTANCE
OPERATION = "12345678-1234-4123-8123-123456789abc"
OTHER_OPERATION = "87654321-1234-4123-8123-123456789abc"
CREDENTIAL = f"v1.{INSTANCE}.{OPERATION}"
PRIVATE = "untrusted message with spaces"


def status_payload(**receipt):
    return {"operation_id": OPERATION, "kind": "import", "phase": "importing", "status": "running",
            "workspace_id": OTHER_OPERATION, "receipt": receipt, "cancel_requested": False, "error": None}


def services_with(status):
    return HostServicesDouble(imports=ImportCalls({"status": status}))


def test_import_tools_submit_once_and_status_reads_the_credential_task():
    imports_stub = ImportCalls({
        "submit": lambda instance, operation, *_: {"operation_id": operation, "task": imports.task_number(operation)},
        "append": lambda instance, operation, *_: {"operation_id": operation, "task": imports.task_number(operation)},
        "status": lambda source, operation: {**status_payload(total=1, processed=1, copied=1, skipped=0, failed=0,
                                                              errors=[]),
                                            "operation_id": operation, "phase": "completed", "status": "completed"},
    })
    services = HostServicesDouble(imports=imports_stub)
    requests = []

    def deny(request):
        requests.append(str(request.url))
        raise AssertionError("the migrated tools must not send HTTP requests")

    async def exercise():
        server = create_server("http://127.0.0.1:8188", services=services, transport=httpx.MockTransport(deny))
        async with Client(server, mode="legacy") as agent:
            started = (await agent.call_tool("library_import", {
                "asset_type": "video", "name": "Clip", "source_paths": ["/data/clip.mp4"]})).data
            assert started["task"].startswith(f"v1.{INSTANCE}.")
            assert started["task_number"] == "IMP-" + started["operation_id"].replace("-", "")[:8].upper()
            assert started["status"] == "queued"
            added = (await agent.call_tool("library_add_subframes", {
                "collection_name": "Lights", "source_paths": ["/data/lights"]})).data
            assert added["collection_name"] == "Lights" and added["task"].startswith(f"v1.{INSTANCE}.")
            finished = (await agent.call_tool("library_import_status", {"task": added["task"]})).data
            assert finished["status"] == "completed" and finished["imported"] == 1
            assert finished["task"] == added["task"]

    asyncio.run(exercise())
    assert requests == []
    submitted, appended, queried = imports_stub.calls
    assert submitted[0] == "submit" and submitted[1] == INSTANCE
    assert submitted[4] == {"kind": "video", "name": "Clip"}
    assert appended[0] == "append" and appended[3] == "Lights"
    assert queried == ("status", INSTANCE, appended[2])


def test_import_forwards_the_project_target_and_reports_it():
    imports_stub = ImportCalls({
        "submit": lambda instance, operation, *_: {"operation_id": operation, "task": imports.task_number(operation)},
    })
    services = HostServicesDouble(imports=imports_stub)

    async def exercise():
        await imports.import_asset(services, asset_type="master_frame", name="Dark", source_paths=["/data/dark.fit"],
                                   notes=None, equipment=None, frame_type=None, calibration_state=None,
                                   master_type="dark", capture=None, project_name="M31", project_folder="/Raw")
    asyncio.run(exercise())
    _, _, _, _, _, project = imports_stub.calls[0]
    assert project == {"project_name": "M31", "parent_path": "/Raw"}
    assert models.ImportReceipt.model_validate(
        {"project_error": {"code": "PROJECT_NOT_FOUND"}}).project_error.code == "PROJECT_NOT_FOUND"
    with pytest.raises(Exception):
        models.ImportReceipt.model_validate({"project_reference": "invalid"})


def test_import_rejects_a_project_folder_without_a_project():
    imports_stub = ImportCalls()

    async def exercise():
        with pytest.raises(ToolError, match="INVALID_ARGUMENT: project_folder requires project_name"):
            await imports.import_asset(HostServicesDouble(imports=imports_stub), asset_type="video", name="Clip",
                                       source_paths=["/data/clip.mp4"], notes=None, equipment=None, frame_type=None,
                                       calibration_state=None, master_type=None, capture=None, project_name=None,
                                       project_folder="/Raw")

    asyncio.run(exercise())
    assert imports_stub.calls == []


def test_import_accepts_the_project_root_without_a_project():
    imports_stub = ImportCalls({
        "submit": lambda instance, operation, *_: {"operation_id": operation, "task": imports.task_number(operation)},
    })

    async def exercise():
        return await imports.import_asset(HostServicesDouble(imports=imports_stub), asset_type="video", name="Clip",
                                          source_paths=["/data/clip.mp4"], notes=None, equipment=None,
                                          frame_type=None, calibration_state=None, master_type=None, capture=None,
                                          project_name=None, project_folder="/")

    assert asyncio.run(exercise())["status"] == "queued"
    assert imports_stub.calls[0][-1] is None


@pytest.mark.parametrize("receipt", [
    {"operation_id": OTHER_OPERATION, "task": "IMP-87654321"},
    {"operation_id": OPERATION, "task": "IMP-87654321"},
    {"operation_id": OTHER_OPERATION, "task": "IMP-12345678"},
])
def test_import_rejects_a_receipt_that_names_another_task(receipt):
    services = HostServicesDouble(imports=ImportCalls({"submit": receipt}))

    async def exercise():
        with pytest.raises(ImportOutcomeUnknown) as error:
            await imports.import_asset(services, asset_type="video", name="Clip", source_paths=["/data/clip.mp4"],
                                       notes=None, equipment=None, frame_type=None, calibration_state=None,
                                       master_type=None, capture=None, project_name=None, project_folder="/")
        return str(error.value)

    message = asyncio.run(exercise())
    assert f"v1.{INSTANCE}." in message and "before retrying" in message


def test_rejected_submission_keeps_the_original_code():
    failure = StorageError("INVALID_SOURCES", diagnostic=None)
    services = HostServicesDouble(imports=ImportCalls(failures={"submit": failure}))

    async def exercise():
        with pytest.raises(ToolError, match="INVALID_SOURCES") as error:
            await imports.import_asset(services, asset_type="video", name="Clip", source_paths=["/data/clip.mp4"],
                                       notes=None, equipment=None, frame_type=None, calibration_state=None,
                                       master_type=None, capture=None, project_name=None, project_folder="/")
        return str(error.value)

    assert "v1." not in asyncio.run(exercise())


def test_scheduling_failure_keeps_the_task_credential_and_safe_fields():
    operation = OTHER_OPERATION
    failure = WriteUnconfirmed("IMPORT_SCHEDULING_FAILED", details={
        "operation_id": operation, "task": imports.task_number(operation), "other": PRIVATE})

    class Bound(ImportCalls):
        async def submit(self, instance_id, operation_id, sources, catalog, project):
            self.calls.append(("submit", instance_id, operation_id))
            raise _renamed(failure, operation_id)

    services = HostServicesDouble(imports=Bound())
    recorded = {}

    async def exercise():
        with pytest.raises(ToolError) as error:
            await imports.import_asset(services, asset_type="video", name="Clip", source_paths=["/data/clip.mp4"],
                                       notes=None, equipment=None, frame_type=None, calibration_state=None,
                                       master_type=None, capture=None, project_name=None, project_folder="/")
        recorded["error"] = error.value
        recorded["operation"] = services.imports.calls[0][2]
        return str(error.value)

    message = asyncio.run(exercise())
    assert isinstance(recorded["error"], ImportSchedulingError)
    assert recorded["error"].operation_id == recorded["operation"]
    assert recorded["error"].task == f"v1.{INSTANCE}.{recorded['operation']}"
    assert recorded["operation"] in message and imports.task_number(recorded["operation"]) in message
    assert PRIVATE not in message and "do not submit it again" in message


def test_scheduling_failure_does_not_trust_mismatched_identifiers():
    error = imports.submission_failure(StorageError("IMPORT_SCHEDULING_FAILED", details={
        "operation_id": OTHER_OPERATION, "task": "IMP-87654321"}), CREDENTIAL, OPERATION)
    assert isinstance(error, ImportOutcomeUnknown)
    assert CREDENTIAL in str(error) and OTHER_OPERATION not in str(error) and "IMP-87654321" not in str(error)
    mismatched = imports.submission_failure(StorageError("IMPORT_SCHEDULING_FAILED", details={
        "operation_id": OPERATION, "task": "IMP-87654321"}), CREDENTIAL, OPERATION)
    assert isinstance(mismatched, ImportSchedulingError)
    assert "IMP-12345678" in str(mismatched) and "IMP-87654321" not in str(mismatched)


def test_unconfirmed_submission_keeps_the_credential_for_one_query():
    imports_stub = ImportCalls(failures={"submit": WriteUnconfirmed(
        "IMPORT_OUTCOME_UNKNOWN", details={"operation_id": OPERATION})})
    services = HostServicesDouble(imports=imports_stub)

    async def exercise():
        with pytest.raises(ImportOutcomeUnknown) as error:
            await imports.import_asset(services, asset_type="video", name="Clip", source_paths=["/data/clip.mp4"],
                                       notes=None, equipment=None, frame_type=None, calibration_state=None,
                                       master_type=None, capture=None, project_name=None, project_folder="/")
        return str(error.value)

    message = asyncio.run(exercise())
    submitted = imports_stub.calls[0][2]
    assert f"task='v1.{INSTANCE}.{submitted}'" in message and "before retrying" in message
    assert len(imports_stub.calls) == 1


@pytest.mark.parametrize("task", [
    "IMP-12345678", OPERATION, f"v2.{INSTANCE}.{OPERATION}", f"v1.{INSTANCE}", f"v1.{INSTANCE}.{OPERATION}.{OPERATION}",
    f"v1.{INSTANCE}.{'0' * 36}", f"v1.{OTHER_OPERATION}.{OPERATION} ", f"v1..{OPERATION}", 12, None,
])
def test_import_status_requires_the_complete_credential(task):
    imports_stub = ImportCalls()
    services = HostServicesDouble(imports=imports_stub)

    async def exercise():
        with pytest.raises(ToolError, match="INVALID_TASK"):
            await imports.import_status(services, task=task)

    asyncio.run(exercise())
    assert imports_stub.calls == []


def test_import_status_projects_counts_errors_and_asset_summary():
    payload = status_payload(total=2, processed=2, copied=1, skipped=1, failed=0, errors=[],
                             binding_error={"code": "MASTER_NOT_FOUND", "details": {"private": PRIVATE}},
                             catalog_id=OTHER_OPERATION, catalog_name="Lights", asset_type="subframe_collection")
    payload.update(phase="completed", status="partial")
    services = HostServicesDouble(imports=ImportCalls({"status": payload}))

    async def exercise():
        return await imports.import_status(services, task=CREDENTIAL)

    result = asyncio.run(exercise())
    assert result["task"] == CREDENTIAL and result["task_number"] == "IMP-12345678"
    assert result["operation_id"] == OPERATION and result["asset"] == {
        "name": "Lights", "asset_type": "subframe_collection"}
    assert result["binding_error"] == {"code": "MASTER_NOT_FOUND"}
    assert (result["total"], result["imported"], result["skipped"]) == (2, 1, 1)
    assert PRIVATE not in str(result)


def test_import_status_exposes_error_code_without_untrusted_details():
    payload = status_payload(total=1, errors=[{"entry": 1, "code": "SOURCE_UNREADABLE", "details": PRIVATE}])
    payload.update(phase="failed", status="failed", error={"code": "SOURCE_UNREADABLE", "details": PRIVATE})
    services = services_with(payload)

    async def exercise():
        return await imports.import_status(services, task=CREDENTIAL)

    result = asyncio.run(exercise())
    assert result["error"] == {"code": "SOURCE_UNREADABLE"}
    assert result["errors"] == [{"entry": 1, "code": "SOURCE_UNREADABLE"}]


@pytest.mark.parametrize("failed", [0, 1])
def test_completed_task_without_verified_compaction_requires_errors(failed):
    payload = status_payload(total=1, processed=1, copied=1-failed, skipped=0, failed=failed)
    payload.update(phase="completed", status="partial" if failed else "completed")
    with pytest.raises(ToolError, match="INVALID_RESPONSE"):
        asyncio.run(imports.import_status(services_with(payload), task=CREDENTIAL))


def test_import_status_keeps_a_compacted_summary_without_inventing_details():
    payload = status_payload(total=1, processed=1, copied=1, skipped=0, failed=0)
    payload.update(phase="completed", status="completed", compacted=True)
    services = services_with(payload)

    async def exercise():
        return await imports.import_status(services, task=CREDENTIAL)

    result = asyncio.run(exercise())
    assert "errors" not in result and "asset" not in result
    assert (result["status"], result["imported"]) == ("completed", 1)


@pytest.mark.parametrize("field,value", [("total", "1"), ("copied", None), ("failed", -1), ("skipped", True)])
def test_import_status_rejects_invalid_counts(field, value):
    services = services_with(status_payload(**{field: value}))

    async def exercise():
        with pytest.raises(ToolError, match="INVALID_RESPONSE"):
            await imports.import_status(services, task=CREDENTIAL)

    asyncio.run(exercise())


@pytest.mark.parametrize("errors", [None, [{}], [{"entry": 0, "code": "SOURCE_CHANGED"}],
                                    [{"entry": 1, "code": ""}], [{"entry": 2, "code": "X"}]])
def test_import_status_rejects_invalid_error_entries(errors):
    services = services_with(status_payload(total=1, errors=errors))

    async def exercise():
        with pytest.raises(ToolError, match="INVALID_RESPONSE"):
            await imports.import_status(services, task=CREDENTIAL)

    asyncio.run(exercise())


@pytest.mark.parametrize("errors", ["failed", {}, {"code": ""}, {"code": 1}])
def test_import_status_rejects_invalid_error_reports(errors):
    payload = status_payload(total=1, processed=1, copied=1, skipped=0, failed=0, errors=[])
    payload.update(phase="failed", status="failed", error=errors)
    services = services_with(payload)

    async def exercise():
        with pytest.raises(ToolError, match="INVALID_RESPONSE"):
            await imports.import_status(services, task=CREDENTIAL)

    asyncio.run(exercise())


@pytest.mark.parametrize("summary", [
    {"catalog_name": "Light"},
    {"catalog_id": OPERATION, "catalog_name": "", "asset_type": "video"},
    {"catalog_id": "bad", "catalog_name": "Light", "asset_type": "video"},
    {"catalog_id": OPERATION, "catalog_name": "Light", "asset_type": "invalid"},
])
def test_import_status_rejects_incomplete_asset_summary(summary):
    services = services_with(status_payload(**summary))

    async def exercise():
        with pytest.raises(ToolError, match="INVALID_RESPONSE"):
            await imports.import_status(services, task=CREDENTIAL)

    asyncio.run(exercise())


@pytest.mark.parametrize("phase", [None, "unknown", [], {}])
def test_import_status_rejects_unsupported_phase(phase):
    payload = status_payload()
    payload["phase"] = phase
    services = services_with(payload)

    async def exercise():
        with pytest.raises(ToolError, match="INVALID_RESPONSE"):
            await imports.import_status(services, task=CREDENTIAL)

    asyncio.run(exercise())


@pytest.mark.parametrize("receipt", [
    {},
    {"total": 1, "processed": 1, "copied": True, "skipped": 0, "failed": 0},
    {"total": 2, "processed": 1, "copied": 1, "skipped": 0, "failed": 0},
    {"total": 1, "processed": 1, "copied": 0, "skipped": 0, "failed": 0},
])
def test_import_status_rejects_incomplete_completed_counts(receipt):
    payload = status_payload(**receipt)
    payload.update(phase="completed", status="completed")
    services = services_with(payload)

    async def exercise():
        with pytest.raises(ToolError, match="INVALID_RESPONSE"):
            await imports.import_status(services, task=CREDENTIAL)

    asyncio.run(exercise())


@pytest.mark.parametrize("errors", [[{"entry": 2, "code": "SOURCE_CHANGED"}], [{"entry": 1, "code": ""}]])
def test_import_status_rejects_inconsistent_completed_errors(errors):
    payload = status_payload(total=1, processed=1, copied=0, skipped=0, failed=1, errors=errors)
    payload.update(phase="completed", status="failed")
    services = services_with(payload)

    async def exercise():
        with pytest.raises(ToolError, match="INVALID_RESPONSE"):
            await imports.import_status(services, task=CREDENTIAL)

    asyncio.run(exercise())


def test_import_status_rejects_a_receipt_for_another_operation():
    payload = status_payload(total=1, processed=1, copied=1, skipped=0, failed=0, errors=[])
    payload["operation_id"] = OTHER_OPERATION
    payload.update(phase="completed", status="completed")
    services = services_with(payload)

    async def exercise():
        with pytest.raises(ToolError, match="INVALID_RESPONSE"):
            await imports.import_status(services, task=CREDENTIAL)

    asyncio.run(exercise())


def _renamed(error, operation_id):
    """Return the scheduling failure the storage reports for the operation this call created."""
    details = {**error.details, "operation_id": operation_id, "task": imports.task_number(operation_id)}
    return WriteUnconfirmed(error.code, details=details, diagnostic=error.diagnostic)
