"""Verify sanitized event rendering, identifier bounds, and context isolation."""

import json
from datetime import UTC, datetime

import pytest

from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError, OperationFailureEvidence
from astrophoto.core.logging.processors import bind_log_context, render_log_event


def render_warning_event(**warning_event_fields: object) -> bytes | None:
    """Render one warning with a fixed runtime and overridable fields."""
    return render_log_event("WARNING", {"event": "asset.failed", **warning_event_fields}, "runtime")


def test_warning_retains_utc_timestamp_and_safe_failure_fields():
    invalid_request_error = AstroPhotoError(
        ApplicationErrorCode.INVALID_REQUEST,
        public_error_details={"password": "private"},
        failure_diagnostic_evidence=OperationFailureEvidence("copy_asset", "write_failed", {"path": "private"}),
    )
    encoded_event_bytes = render_warning_event(
        error=invalid_request_error,
        operation_id=17,
        resource_id=9,
        file_count=3,
        duration_ms=2.5,
    )
    assert encoded_event_bytes is not None
    assert b"private" not in encoded_event_bytes
    decoded_event_record = json.loads(encoded_event_bytes)
    assert set(decoded_event_record) == {
        "timestamp",
        "severity_text",
        "source",
        "event_name",
        "body",
        "attributes",
    }
    parsed_event_timestamp = datetime.fromisoformat(decoded_event_record["timestamp"])
    assert parsed_event_timestamp.tzinfo == UTC
    assert decoded_event_record["timestamp"] == parsed_event_timestamp.isoformat(timespec="milliseconds").replace("+00:00", "Z")
    assert decoded_event_record["severity_text"] == "WARN"
    rendered_event_attributes = decoded_event_record["attributes"]
    assert rendered_event_attributes["runtime_id"] == "runtime"
    assert type(rendered_event_attributes["operation_id"]) is int and rendered_event_attributes["operation_id"] == 17
    assert type(rendered_event_attributes["resource_id"]) is int and rendered_event_attributes["resource_id"] == 9
    assert rendered_event_attributes["error_code"] == "INVALID_REQUEST"
    assert (
        rendered_event_attributes["stage"],
        rendered_event_attributes["reason_code"],
    ) == ("copy_asset", "write_failed")
    assert (
        rendered_event_attributes["file_count"],
        rendered_event_attributes["duration_ms"],
    ) == (3, 2.5)


def test_mcp_never_exports_raw_arguments_bodies_or_nested_credentials():
    private_secret_text = "private-value"
    encoded_event_bytes = render_warning_event(
        event="mcp.tool",
        source="mcp",
        tool_name="library_import",
        token=private_secret_text,
        arguments_json=private_secret_text,
        arguments={"nested": {"authorization": private_secret_text}},
        body=private_secret_text,
        request_body=private_secret_text,
        workflow_json=private_secret_text,
        operation_id={"password": private_secret_text},
        stage="C:/private-value",
        error=RuntimeError(private_secret_text),
        exc_info=True,
    )
    assert private_secret_text.encode() not in encoded_event_bytes
    decoded_event_record = json.loads(encoded_event_bytes)
    assert decoded_event_record["source"] == "mcp"
    rendered_event_attributes = decoded_event_record["attributes"]
    assert rendered_event_attributes["runtime_id"] == "runtime"
    assert rendered_event_attributes["tool_name"] == "library_import"
    assert rendered_event_attributes["error_code"] == ApplicationErrorCode.INTERNAL_ERROR.value
    assert set(rendered_event_attributes) == {"runtime_id", "tool_name", "error_code"}


@pytest.mark.parametrize("reference_field_name", ["operation_id", "resource_id"])
@pytest.mark.parametrize("candidate_reference_value", [1, 9_007_199_254_740_991])
def test_bounded_reference_ids_survive_rendering(reference_field_name, candidate_reference_value):
    rendered_event_attributes = json.loads(render_warning_event(**{reference_field_name: candidate_reference_value}))["attributes"]
    assert type(rendered_event_attributes[reference_field_name]) is int
    assert rendered_event_attributes[reference_field_name] == candidate_reference_value


@pytest.mark.parametrize("reference_field_name", ["operation_id", "resource_id"])
@pytest.mark.parametrize("candidate_reference_value", [True, False, 0, -1, 9_007_199_254_740_992, 1.0])
def test_reference_ids_exclude_booleans_floats_and_out_of_range_integers(reference_field_name, candidate_reference_value):
    rendered_event_attributes = json.loads(render_warning_event(**{reference_field_name: candidate_reference_value}))["attributes"]
    assert reference_field_name not in rendered_event_attributes
    assert rendered_event_attributes["runtime_id"] == "runtime"


def test_operation_id_accepts_safe_tokens_while_resource_id_requires_integer():
    rendered_event_attributes = json.loads(render_warning_event(operation_id="operation-7", resource_id="resource-7"))["attributes"]
    assert rendered_event_attributes["operation_id"] == "operation-7"
    assert "resource_id" not in rendered_event_attributes


def test_integer_operation_id_is_scoped_by_log_context():
    with bind_log_context(operation_id=37):
        scoped_context_attributes = json.loads(render_warning_event())["attributes"]
    unscoped_context_attributes = json.loads(render_warning_event())["attributes"]
    assert type(scoped_context_attributes["operation_id"]) is int and scoped_context_attributes["operation_id"] == 37
    assert "operation_id" not in unscoped_context_attributes


def test_invalid_metrics_and_oversized_fields_are_omitted_without_losing_the_event():
    encoded_event_bytes = render_warning_event(
        trace_id="a" * 129,
        duration_ms=float("inf"),
        file_count=-1,
        failed_count=float("nan"),
        size_bytes=9_007_199_254_740_992,
        occurrences=False,
        http_status=float("-inf"),
        payload="x" * 100_000,
    )
    assert set(json.loads(encoded_event_bytes)["attributes"]) == {"runtime_id"}
    assert len(encoded_event_bytes) < 4096


def test_metric_bounds_include_zero_and_largest_safe_integer():
    encoded_event_bytes = render_warning_event(duration_ms=0.0, size_bytes=9_007_199_254_740_991)
    assert json.loads(encoded_event_bytes)["attributes"] == {
        "runtime_id": "runtime",
        "duration_ms": 0.0,
        "size_bytes": 9_007_199_254_740_991,
    }


@pytest.mark.parametrize("invalid_event_name", ["invalid\nline", "C:/sensitive", "a" * 97])
def test_invalid_event_names_cannot_inject_text(invalid_event_name, capsys):
    assert render_warning_event(event=invalid_event_name) is None
    fallback_warning_text = capsys.readouterr().err
    assert "stage=render_event event=invalid exception=ValueError" in fallback_warning_text
    assert invalid_event_name not in fallback_warning_text
