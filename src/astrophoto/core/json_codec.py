"""Strict UTF-8 JSON objects shared by file and HTTP boundaries."""

import json
import math


class JsonObjectRequiredError(ValueError):
    """Valid JSON with the wrong root shape."""


def _parse_finite_number(json_token_text: str) -> float:
    """Convert a JSON numeric token while rejecting non-finite values.

    Args:
        json_token_text: Numeric token passed to the JSON parser.
    """
    parsed_json_number = float(json_token_text)
    if not math.isfinite(parsed_json_number):
        raise ValueError("Non-finite JSON number")
    return parsed_json_number


def decode_json_object(input_json_bytes: bytes) -> dict[str, object]:
    """Decode UTF-8 JSON object bytes while rejecting non-finite numbers.

    Args:
        input_json_bytes: UTF-8 encoded JSON document expected to have an object at its root.

    Raises:
        JsonObjectRequiredError: The JSON is valid but the root is not an object.
        ValueError: Invalid UTF-8, malformed JSON, excessive nesting or a non-finite number.
    """
    # parse_constant alone does not catch a finite literal overflowing to infinity.
    try:
        decoded_json_value = json.loads(
            input_json_bytes.decode("utf-8"), parse_float=_parse_finite_number, parse_constant=_parse_finite_number
        )
    except RecursionError as json_nesting_error:
        raise ValueError("JSON nesting too deep") from json_nesting_error
    if not isinstance(decoded_json_value, dict):
        raise JsonObjectRequiredError("Expected a JSON object")
    return decoded_json_value
