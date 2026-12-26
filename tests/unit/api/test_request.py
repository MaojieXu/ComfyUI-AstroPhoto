"""Check detached HTTP request parsing and bounded JSON body decoding."""

import pytest

from astrophoto.api.request import HttpRequestData, decode_json_body
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.schemas.schema_models import IdentifierPathInput, ProtocolInputModel, ProtocolQueryModel


class SampleRequestInput(ProtocolInputModel):
    """Declare one test JSON body field with a strict integer type."""

    sample_integer_value: int


class SampleQueryModel(ProtocolQueryModel):
    """Declare one test query field with a strict integer type."""

    query_page_count: int


@pytest.mark.parametrize(
    ("encoded_json_payload", "expected_validation_reason"),
    [(b"[1]", "object_required"), (b'{"a":1e999}', "invalid_json"), (b"\xff", "invalid_json")],
)
def test_invalid_json_payload_reports_safe_reason(encoded_json_payload, expected_validation_reason):
    """Map malformed JSON bodies to safe public validation reasons."""
    with pytest.raises(AstroPhotoError) as validation_failure_error:
        decode_json_body(encoded_json_payload, is_body_required=True)
    assert validation_failure_error.value.public_error_details == {
        "location": "body",
        "validation_type": expected_validation_reason,
    }


def test_optional_empty_body_and_explicit_empty_object_decode_to_empty_mapping():
    """Decode both forms to an empty mapping and reject a blank required body."""
    assert decode_json_body(b"", is_body_required=False) == decode_json_body(b"{}", is_body_required=True) == {}
    with pytest.raises(AstroPhotoError):
        decode_json_body(b" ", is_body_required=True)


def test_path_and_query_conversion_do_not_relax_json_types():
    """Keep strict JSON types after converting path and query text to integers."""
    path_resource_id_text = "12"
    raw_http_request_data = HttpRequestData(
        {"id": path_resource_id_text},
        (("query_page_count", "3"),),
        b'{"sample_integer_value":2}',
    )
    validated_http_input = raw_http_request_data.parse_request_input(
        path_input_model=IdentifierPathInput,
        query_input_model=SampleQueryModel,
        body_input_model=SampleRequestInput,
        is_body_required=True,
    )
    assert (
        validated_http_input.validated_path_input.path_resource_identifier,
        validated_http_input.validated_query_input.query_page_count,
        validated_http_input.validated_body_input.sample_integer_value,
    ) == (12, 3, 2)
    with pytest.raises(AstroPhotoError) as validation_failure_error:
        HttpRequestData(
            raw_http_request_data.raw_path_values,
            raw_http_request_data.raw_query_parameters,
            b'{"sample_integer_value":true}',
        ).parse_request_input(
            path_input_model=IdentifierPathInput,
            query_input_model=SampleQueryModel,
            body_input_model=SampleRequestInput,
            is_body_required=True,
        )
    assert validation_failure_error.value.public_error_details["field"] == "sample_integer_value"


@pytest.mark.parametrize(
    "expected_location_name,raw_http_request_data",
    [
        (
            "query",
            HttpRequestData(
                {},
                (("query_page_count", "1"), ("query_page_count", "2")),
                b"{}",
            ),
        ),
        ("path", HttpRequestData({"id": "not-an-id"}, (), b"{}")),
        (
            "body",
            HttpRequestData(
                {},
                (),
                b'{"sample_integer_value":1,"secret_key":0}',
            ),
        ),
    ],
)
def test_invalid_fields_exclude_user_input(expected_location_name, raw_http_request_data):
    """Report only public validation locations and field names, never raw inputs."""
    with pytest.raises(AstroPhotoError) as validation_failure_error:
        raw_http_request_data.parse_request_input(
            path_input_model=(IdentifierPathInput if raw_http_request_data.raw_path_values else None),
            query_input_model=(SampleQueryModel if raw_http_request_data.raw_query_parameters else None),
            body_input_model=SampleRequestInput,
            is_body_required=True,
        )
    assert validation_failure_error.value.public_error_details["location"] == expected_location_name
    assert "secret_key" not in str(validation_failure_error.value.public_error_details)
