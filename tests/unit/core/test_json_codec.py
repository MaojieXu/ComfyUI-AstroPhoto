"""Verify strict UTF-8 JSON object decoding and finite number boundaries."""

import json

import pytest
from hypothesis import given, settings
from hypothesis import strategies as hypothesis_strategies_module

from astrophoto.core.json_codec import JsonObjectRequiredError, decode_json_object


@settings(derandomize=True, max_examples=40)
@given(
    hypothesis_strategies_module.lists(
        hypothesis_strategies_module.floats(allow_nan=False, allow_infinity=False),
        max_size=16,
    )
)
def test_nested_finite_samples_survive_json_transport(generated_float_samples):
    nested_sample_mapping = {"frames": [{"samples": generated_float_samples}]}
    encoded_json_payload = json.dumps(nested_sample_mapping, allow_nan=False).encode()

    assert decode_json_object(encoded_json_payload) == nested_sample_mapping


@settings(derandomize=True, max_examples=24)
@given(
    hypothesis_strategies_module.integers(1, 16),
    hypothesis_strategies_module.sampled_from([b"1e999", b"-1e999", b"NaN", b"Infinity"]),
)
def test_nonfinite_samples_are_rejected_at_any_generated_depth(generated_nesting_depth, invalid_number_token):
    encoded_nonfinite_payload = b'{"v":' + b"[" * generated_nesting_depth + invalid_number_token + b"]" * generated_nesting_depth + b"}"

    with pytest.raises(ValueError):
        decode_json_object(encoded_nonfinite_payload)


@pytest.mark.parametrize(
    "encoded_invalid_payload",
    [
        b"{",
        b"\xff",
        b"\xef\xbb\xbf{}",
        b'{"v":NaN}',
        b'{"v":Infinity}',
        b'{"v":-Infinity}',
        b'{"v":[1e999]}',
        b'{"v":[-1e999]}',
        b'{"v":1.0e309}',
    ],
)
def test_invalid_or_nonfinite_json_is_rejected(encoded_invalid_payload):
    with pytest.raises(ValueError):
        decode_json_object(encoded_invalid_payload)


@pytest.mark.parametrize("encoded_root_payload", [b"[]", b"null", b"123", b"true", b'"text"'])
def test_wrong_root_is_distinct_from_malformed_json(encoded_root_payload):
    with pytest.raises(JsonObjectRequiredError):
        decode_json_object(encoded_root_payload)


def test_excessive_nesting_is_rejected_as_value_error():
    excessively_nested_payload = b'{"value":' + b"[" * 10_000 + b"0" + b"]" * 10_000 + b"}"

    with pytest.raises(ValueError):
        decode_json_object(excessively_nested_payload)


def test_utf8_object_content_round_trips_without_reencoding_errors():
    utf8_object_payload = b'{"label":"caf\xc3\xa9","symbol":"\xe2\x98\xbe"}'

    assert decode_json_object(utf8_object_payload) == {
        "label": "caf\u00e9",
        "symbol": "\u263e",
    }
