"""Choose the catalog directory for a managed file."""

from ...core.errors import StorageError
from ...storage.import_planner import validate_import_filename


def managed_relative_key(name, attributes, material_name):
    """Keep the source filename under its named catalog directory."""
    try:
        validate_import_filename(name)
        validate_import_filename(material_name)
    except StorageError as exc:
        if exc.code != "INVALID_REQUEST":
            raise
        raise StorageError("INVALID_MANAGED_NAME") from exc
    role = attributes.get("role")
    if attributes.get("file_kind") == "video":
        category = "videos"
    elif role in {"master_frame", "calibration_master"}:
        category = "masters"
    elif role == "raw":
        category = "subframes"
    else:
        category = "images"
    return f"objects/{category}/{material_name}/{name}"
