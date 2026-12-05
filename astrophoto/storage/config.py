"""Read and update the settings owned by the data directory."""

import math
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from ..core.config import canvas_preview, read_json, write_json_atomically
from ..core.errors import StorageError
from .paths import checked_path


def validate_limit(value) -> float:
    if type(value) not in (int, float) or not 0 < value <= 100000 or not math.isfinite(value):
        raise StorageError("INVALID_CACHE_LIMIT")
    return value


class _WorkspaceSettings(BaseModel):
    model_config = ConfigDict(strict=True)

    default_workspace_id: str
    write_policy: Literal["default"]

    @field_validator("default_workspace_id")
    @classmethod
    def validate_identity(cls, value: str) -> str:
        if str(UUID(value)) != value:
            raise ValueError("Default workspace ID must be canonical")
        return value


class _CacheSettings(BaseModel):
    model_config = ConfigDict(strict=True)

    path: str
    max_size_gb: int | float

    @field_validator("path")
    @classmethod
    def validate_path(cls, value: str) -> str:
        if not Path(value).is_absolute():
            raise ValueError("Cache path must be absolute")
        return value


class _StorageSettings(BaseModel):
    model_config = ConfigDict(strict=True)

    schema_version: Annotated[int, Field(ge=1, le=1)]
    revision: Annotated[int, Field(ge=0)]
    workspace: _WorkspaceSettings
    cache: _CacheSettings
    settings_restore_event_id: Annotated[UUID, Field(strict=False)] | None = None


def load_storage_settings(root: Path) -> dict:
    try:
        path = checked_path(root / "config/settings.json")
        if not path.is_file() or path.stat().st_nlink != 1:
            raise ValueError("Missing or unsafe storage settings")
        settings = read_json(path)
        parsed = _StorageSettings.model_validate(settings)
        validate_limit(parsed.cache.max_size_gb)
        canvas_preview(settings)
        return settings
    except (OSError, ValueError, KeyError, TypeError, AttributeError, StorageError) as exc:
        raise StorageError("RECOVERY_REQUIRED", "Invalid or missing storage settings",
                           details={"path": str(root / "config/settings.json")}) from exc


def write_storage_settings(root: Path, settings: dict, expected_revision: int) -> dict:
    """Caller holds the configuration lock across validation and write."""
    if type(expected_revision) is not int or load_storage_settings(root)["revision"] != expected_revision:
        raise StorageError("REVISION_CONFLICT")
    settings["revision"] = expected_revision + 1
    write_json_atomically(checked_path(root / "config/settings.json"), settings)
    return settings
