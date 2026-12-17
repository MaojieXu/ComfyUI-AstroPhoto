import json
from datetime import UTC, datetime
from uuid import uuid4

import pytest

from astrophoto_new.core.error_catalog import ErrorCode
from astrophoto_new.core.errors import AstroPhotoError, FailureEvidence
from astrophoto_new.core.logging.processors import render_event


def render(**fields: object) -> bytes | None:
    return render_event("WARNING", {"event": "asset.failed", **fields}, str(uuid4()))


def test_event_time_and_safe_failure_facts():
    error = AstroPhotoError(
        ErrorCode.INVALID_REQUEST,
        details={"password": "private"},
        diagnostic=FailureEvidence("copy_asset", "write_failed", {"path": "private"}),
    )
    line = render(error=error, file_count=3, duration_ms=2.5)
    assert b"private" not in line
    event = json.loads(line)
    assert set(event) == {"timestamp", "severity_text", "source", "event_name", "body", "attributes"}
    stamp = datetime.fromisoformat(event["timestamp"])
    assert stamp.tzinfo == UTC
    assert event["timestamp"] == stamp.isoformat(timespec="milliseconds").replace("+00:00", "Z")
    assert event["severity_text"] == "WARN"
    attrs = event["attributes"]
    assert attrs["error_code"] == "INVALID_REQUEST"
    assert (attrs["stage"], attrs["reason_code"]) == ("copy_asset", "write_failed")
    assert (attrs["file_count"], attrs["duration_ms"]) == (3, 2.5)


def test_mcp_never_exports_raw_arguments_bodies_or_nested_credentials():
    secret = "private-value"
    line = render(
        event="mcp.tool",
        source="mcp",
        tool_name="library_import",
        token=secret,
        arguments_json=secret,
        arguments={"nested": {"authorization": secret}},
        body=secret,
        request_body=secret,
        workflow_json=secret,
        operation_id={"password": secret},
        stage="C:/private-value",
        error=RuntimeError(secret),
        exc_info=True,
    )
    assert secret.encode() not in line
    event = json.loads(line)
    assert event["source"] == "mcp"
    assert event["attributes"]["tool_name"] == "library_import"
    assert event["attributes"]["error_code"] == ErrorCode.INTERNAL_ERROR.value


def test_large_or_nonfinite_values_are_omitted_without_losing_the_event():
    line = render(trace_id="a" * 129, duration_ms=float("inf"), file_count=-1, payload="x" * 100_000)
    assert set(json.loads(line)["attributes"]) == {"runtime_id"}
    assert len(line) < 4096


@pytest.mark.parametrize("name", ["invalid\nline", "C:/sensitive", "a" * 97])
def test_invalid_event_names_cannot_inject_text(name, capsys):
    assert render(event=name) is None
    warning = capsys.readouterr().err
    assert "stage=render_event event=invalid exception=ValueError" in warning
    assert name not in warning
