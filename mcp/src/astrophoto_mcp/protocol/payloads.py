"""Request payload helpers for explicit and patched fields."""

from .annotations import UNSET


def compact(**fields):
    return {name: value for name, value in fields.items() if value is not None}


def patch(**fields):
    return {name: value for name, value in fields.items() if value is not UNSET}


def capture_fields(capture):
    return capture.model_dump(exclude_unset=True) if capture else {}


def resource(kind):
    return 'image_result' if kind == 'master_frame' else kind
