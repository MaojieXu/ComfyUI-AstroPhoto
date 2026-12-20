"""Check execution diagnostics through a registered V3 node."""

import json
from contextlib import nullcontext
from threading import Event
from types import SimpleNamespace
from uuid import uuid4

import pytest

from astrophoto.core.errors import StorageError
from astrophoto.system.runlog import RunLog
from astrophoto.system.startup_log import StartupLog
from astrophoto.workflow import NodeDefinition, SoftwareBundle


@pytest.fixture
def execution(extension, tmp_path):
    log = StartupLog(tmp_path / "logs", str(uuid4()))
    writer = RunLog()
    writer.start(log)
    storage = SimpleNamespace(closing=Event())
    lifecycle = SimpleNamespace(storage_request=lambda: nullcontext(storage))

    def run(backend, **options):
        definition = NodeDefinition(node_id="DiagnosticProbe", backend=backend, **options)
        node, = SoftwareBundle("probe", (definition,)).node_types()
        node.hidden = SimpleNamespace(unique_id="42")
        node.runtime = SimpleNamespace(storage=storage, trusted_local=True, lifecycle=lifecycle, runlog=writer)
        return node.execute()

    def finished():
        events = [json.loads(line) for line in log.snapshot()[1].splitlines()]
        started, ended = [event["attributes"] for event in events if event["event_name"] == "node.execute"]
        assert started["phase"] == "started" and ended["phase"] == "finished"
        assert started["node_id"] == ended["node_id"] == "42"
        return ended

    yield run, finished
    writer.close()


def test_node_error_reports_stage_and_limits_host_message(execution):
    run, finished = execution

    def fail(ctx):
        raise StorageError("FILE_COPY_FAILED", "x" * 500, details={"run_id": "a" * 32})

    with pytest.raises(StorageError) as error:
        run(fail)
    assert str(error.value).startswith("AstroPhoto/FILE_COPY_FAILED: [failure:execute_backend/")
    assert len(str(error.value)) == 200
    assert error.value.__cause__.details == {"run_id": "a" * 32}
    event = finished()
    assert event["outcome"] == "failed" and event["error_code"] == "FILE_COPY_FAILED"


def test_host_interruption_is_logged_and_propagated(execution):
    run, finished = execution

    class InterruptProcessingException(BaseException):
        pass

    interruption = InterruptProcessingException()

    def cancel(ctx):
        raise interruption

    with pytest.raises(InterruptProcessingException) as error:
        run(cancel)
    assert error.value is interruption
    assert finished()["outcome"] == "cancelled"


@pytest.mark.parametrize("valid", [True, False])
def test_submission_receipt_and_private_attributes(execution, valid):
    run, finished = execution
    operation = str(uuid4()) if valid else "invalid"
    output = run(lambda ctx: (operation, {}), is_output_node=True, receipt_key="astrophoto_import_task")
    assert output.ui == {"astrophoto_import_task": [operation]}
    event = finished()
    if valid:
        assert event["outcome"] == "accepted" and event["operation_id"] == operation
    else:
        assert event["outcome"] == "unconfirmed" and event["error_code"] == "INVALID_RESPONSE"
