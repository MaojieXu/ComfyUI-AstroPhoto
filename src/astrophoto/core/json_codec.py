"""Strict UTF-8 JSON objects shared by file and HTTP boundaries."""

import json
import math


class JsonObjectRequired(ValueError):
    """Valid JSON with the wrong root shape."""


def _finite(value: str) -> float:
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("Non-finite JSON number")
    return number


def decode_json_object(data: bytes) -> dict[str, object]:
    # parse_constant alone does not catch a finite literal overflowing to infinity.
    try:
        value = json.loads(data.decode("utf-8"), parse_float=_finite, parse_constant=_finite)
    except RecursionError as exc:
        raise ValueError("JSON nesting too deep") from exc
    if not isinstance(value, dict):
        raise JsonObjectRequired("Expected a JSON object")
    return value
