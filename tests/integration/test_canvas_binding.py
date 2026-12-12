"""Check the listener identity, command IDs and failure evidence without opening storage."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from fastmcp.exceptions import ToolError

from astrophoto.core.errors import FailureEvidence, StorageError
from astrophoto.host.services import HostServices
from astrophoto.mcp.api.canvas import dispatch
from astrophoto.mcp.server import create_server
from astrophoto.workflow.canvas.routes import canvas_routes

URL = "http://127.0.0.1:8188"


@pytest.fixture
def bound():
    runtime = SimpleNamespace(runtime_instance_id=str(uuid4()), trusted_local=True,
                              routes_registered=True, node_registered=lambda: True, storage=None)
    services = HostServices(runtime, URL)
    canvas_routes(runtime)
    return runtime, services


def test_listener_refuses_another_hosts_canvas(bound):
    runtime, services = bound
    with pytest.raises(ValueError, match="TARGET_INSTANCE_MISMATCH"):
        create_server(URL, services=services, host_instance_id=str(uuid4()))
    assert not runtime.canvas.commands


@pytest.mark.parametrize("field,value,code", [
    ("runtime_instance_id", "different", "TARGET_INSTANCE_MISMATCH"),
    ("trusted_local", False, "HOST_NOT_BOUND"),
    ("routes_registered", False, "HOST_NOT_BOUND"),
    ("node_registered", lambda: False, "HOST_NOT_BOUND"),
])
def test_canvas_binding_rechecked_before_each_operation(bound, field, value, code):
    runtime, services = bound
    assert asyncio.run(services.canvas.sessions()) == {"sessions": []}
    setattr(runtime, field, value)
    for operation, arguments in (
        ("sessions", ()), ("receipt", (uuid4(),)), ("compare", ({},)), ("output", (uuid4(),)),
        ("dispatch", (uuid4(), {"action": "apply"}, uuid4())),
    ):
        with pytest.raises(StorageError, match=code):
            asyncio.run(getattr(services.canvas, operation)(*arguments))
    assert not runtime.canvas.commands


@pytest.mark.parametrize("action", ["apply", "canvas_open_subgraph", "workflow_run"])
@pytest.mark.parametrize("missing", [None, ""])
def test_missing_command_never_gets_a_fresh_write_id(bound, action, missing):
    runtime, services = bound
    session = str(uuid4())
    runtime.canvas.dispatch = AsyncMock()
    with pytest.raises(StorageError, match="INVALID_CANVAS_REQUEST"):
        asyncio.run(services.canvas.dispatch(session, {"action": action}, missing))
    with pytest.raises(ToolError, match="INVALID"):
        asyncio.run(dispatch(services.canvas, session, {"action": action}, missing))
    runtime.canvas.dispatch.assert_not_awaited()


@pytest.mark.parametrize("specific", [False, True])
def test_compare_preserves_domain_evidence_or_uses_comparison_stage(bound, specific):
    runtime, services = bound
    detail = FailureEvidence("read_fits_views", "source_changed") if specific else None
    runtime.node_tuning.compare = AsyncMock(side_effect=StorageError("SOURCE_CHANGED", diagnostic=detail))
    body = dict(session_id=str(uuid4()), target_id=str(uuid4()), node_id=1, input_ref=str(uuid4()))
    with pytest.raises(StorageError, match="SOURCE_CHANGED") as error:
        asyncio.run(services.canvas.compare(body))
    assert error.value.diagnostic == (detail or FailureEvidence("compare_canvas_inputs", "canvas_comparison_rejected"))


def test_output_distinguishes_missing_storage_from_missing_file(bound):
    runtime, services = bound
    with pytest.raises(StorageError, match="STORAGE_UNAVAILABLE") as missing:
        asyncio.run(services.canvas.output(uuid4()))
    assert missing.value.diagnostic == FailureEvidence("resolve_canvas_output", "storage_not_open")

    def absent(output_id):
        raise StorageError("OUTPUT_UNAVAILABLE")

    runtime.storage = SimpleNamespace(library=SimpleNamespace(resolve_output=absent))
    with pytest.raises(StorageError, match="OUTPUT_UNAVAILABLE") as unavailable:
        asyncio.run(services.canvas.output(uuid4()))
    assert unavailable.value.diagnostic == FailureEvidence("resolve_canvas_output", "lookup_missing")
