"""Queue asset library imports submitted by workflow nodes."""

from pydantic import BaseModel, ConfigDict, ValidationError

from ..assets.imports.schemas import ImportCatalog, ProjectTarget
from ..core.errors import FailureEvidence, StorageError
from ..workflow.execution.inputs import resolve_import_source


class _Settings(BaseModel):
    """Import settings a node keeps in its catalog widget."""

    model_config = ConfigDict(extra="forbid")
    catalog: ImportCatalog
    project: ProjectTarget | None = None


_FIELD_LABELS = {"name": "name", "kind": "type", "asset_type": "asset type", "master_type": "master type"}


def _chosen_branch(exc: ValidationError):
    """Pick the catalog variant the user aimed at: the one with the fewest complaints."""
    groups: dict[str, list] = {}
    for error in exc.errors():
        location = [str(part) for part in error["loc"]]
        if len(location) < 2 or location[0] != "catalog":
            continue
        groups.setdefault(location[1], []).append((location, error))
    if not groups:
        return None
    return groups[min(groups, key=lambda name: len(groups[name]))]


def _missing_fields(exc: ValidationError):
    """Name the settings the user still has to fill in."""
    branch = _chosen_branch(exc) or []
    fields = []
    for location, error in branch:
        if error["type"] in {"string_too_short", "missing"} and location[-1] not in fields:
            fields.append(location[-1])
    return fields


def _settings_message(exc: ValidationError):
    fields = _missing_fields(exc)
    if fields:
        return "Fill in the import settings: " + ", ".join(_FIELD_LABELS.get(field, field) for field in fields)
    branch = _chosen_branch(exc) or []
    errors = exc.errors()
    first = branch[0][1] if branch else errors[0]
    location = ".".join(str(part) for part in first["loc"] if part != "catalog")
    return f"Fill in the import settings: {location or 'catalog'} ({first['msg']})"


def _settings_details(exc: ValidationError):
    fields = _missing_fields(exc)
    if fields:
        return {"fields": fields}
    branch = _chosen_branch(exc) or []
    return {"errors": [{"loc": ".".join(str(part) for part in error["loc"]), "type": error["type"]}
                       for _, error in (branch or [(None, error) for error in exc.errors()[:5]])[:5]]}


def import_source(storage, source, settings, *, expected):
    """Queue the connected file or folder and return the import operation id."""
    if not isinstance(source, str) or not source:
        raise StorageError("INVALID_STORAGE_PATH", "Connect a file path",
                           diagnostic=FailureEvidence("validate_source", "source_path_invalid"))
    path = resolve_import_source(storage, source)
    try:
        values = _Settings.model_validate_json(settings if isinstance(settings, str) and settings else "{}")
    except ValidationError as exc:
        raise StorageError("INVALID_REQUEST", _settings_message(exc), details=_settings_details(exc),
                           diagnostic=FailureEvidence("validate_catalog", "invalid_import_settings")) from exc
    collection = values.catalog.kind == "subframe_collection"
    if collection != (expected == "folder") or values.catalog.kind == "video":
        raise StorageError("INVALID_REQUEST", f"Cannot import {values.catalog.kind} from {expected} node")
    if collection and not path.is_dir():
        raise StorageError("INVALID_REQUEST", "Choose a folder for a subframe collection",
                           diagnostic=FailureEvidence("validate_catalog", "catalog_kind_unsupported",
                                                      {"catalog_kind": values.catalog.kind}))
    if not collection and not path.is_file():
        raise StorageError("INVALID_REQUEST", "Choose a master frame or image result file",
                           diagnostic=FailureEvidence("validate_catalog", "catalog_kind_unsupported",
                                                      {"catalog_kind": values.catalog.kind}))
    project = values.project.model_dump(exclude_unset=True) if values.project is not None else None
    try:
        operation = storage.imports.import_node_result(path, values.catalog, project=project)
    except StorageError as exc:
        if exc.details and exc.details.get("field"):
            raise StorageError(exc.code, f"Import settings: {exc.details['field']} is required",
                               details=exc.details, diagnostic=exc.diagnostic) from exc
        raise
    return operation["operation_id"], {"catalog_kind": values.catalog.kind}
