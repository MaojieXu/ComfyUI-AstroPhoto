"""Read and update the settings owned by the data directory.

``_StorageSettings`` is the only description of the settings file. Every
reader and writer validates the whole document through it, so a new key
cannot be added by one caller and silently rejected by another.
"""

import math
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from ..core.config import CANVAS_PREVIEW_MAX, CANVAS_PREVIEW_MIN, DEFAULT_CANVAS_PREVIEW, read_json, write_json_atomically
from ..core.errors import FailureEvidence, StorageError
from .paths import checked_path

MAXIMUM_BYTES = 2**53 - 1


def validate_limit(value) -> float:
    if type(value) not in (int, float) or not 0 < value <= 100000 or not math.isfinite(value):
        raise StorageError("INVALID_CACHE_LIMIT",
                           diagnostic=FailureEvidence("validate_cache_limit", "validate_input"))
    return value


def _canonical_id(value: str) -> str:
    if str(UUID(value)) != value:
        raise ValueError("Identifier must be canonical")
    return value


WorkspaceId = Annotated[str, Field(min_length=36, max_length=36)]


class _WorkspaceSettings(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    default_workspace_id: str
    write_policy: Literal["default"]

    @field_validator("default_workspace_id")
    @classmethod
    def validate_identity(cls, value: str) -> str:
        if str(UUID(value)) != value:
            raise ValueError("Default workspace ID must be canonical")
        return value


class _CacheSettings(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    path: str
    max_size_gb: int | float
    former_paths: list[str] = []

    @field_validator("path")
    @classmethod
    def validate_path(cls, value: str) -> str:
        if not Path(value).is_absolute():
            raise ValueError("Cache path must be absolute")
        return value


class _CanvasSettings(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    width: Annotated[int, Field(ge=CANVAS_PREVIEW_MIN, le=CANVAS_PREVIEW_MAX)]
    max_height: Annotated[int, Field(ge=CANVAS_PREVIEW_MIN, le=CANVAS_PREVIEW_MAX)]


class _PreviewSettings(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    canvas: _CanvasSettings = Field(default_factory=lambda: _CanvasSettings(**DEFAULT_CANVAS_PREVIEW))
    default_factor: Literal[1, 2, 4, 8, 16] = 2


class _SoftwareSettings(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    enabled: bool


class _StorageSettings(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    schema_version: Annotated[int, Field(ge=1, le=1)]
    revision: Annotated[int, Field(ge=0)]
    workspace: _WorkspaceSettings
    cache: _CacheSettings
    software: dict[str, _SoftwareSettings] = Field(default_factory=dict)
    preview: _PreviewSettings = Field(default_factory=_PreviewSettings)
    volume_quotas: dict[str, Annotated[int, Field(ge=0, le=MAXIMUM_BYTES)]] = {}
    location_quotas: dict[str, Annotated[int, Field(ge=0, le=MAXIMUM_BYTES)]] = {}
    workspace_order: list[WorkspaceId] | None = None
    settings_restore_event_id: Annotated[UUID, Field(strict=False)] | None = None


def _validated(settings: dict) -> dict:
    parsed = _StorageSettings.model_validate(settings)
    validate_limit(parsed.cache.max_size_gb)
    return settings


def load_storage_settings(root: Path) -> dict:
    path = checked_path(root / "config/settings.json")
    try:
        if not path.is_file() or path.stat().st_nlink != 1:
            raise ValueError("Missing or unsafe storage settings")
        return _validated(read_json(path))
    except (OSError, ValueError, KeyError, TypeError, AttributeError, StorageError) as exc:
        raise StorageError("RECOVERY_REQUIRED", "Invalid or missing storage settings",
                           details={"path": str(path)},
                           diagnostic=FailureEvidence("read_storage_settings", "read_failed")) from exc


def write_storage_settings(root: Path, settings: dict, expected_revision: int) -> dict:
    """Caller holds the configuration lock across validation and write."""
    if type(expected_revision) is not int or load_storage_settings(root)["revision"] != expected_revision:
        raise StorageError("REVISION_CONFLICT",
                           diagnostic=FailureEvidence("write_storage_settings", "revision_mismatch"))
    settings["revision"] = expected_revision + 1
    _validated(settings)
    write_json_atomically(checked_path(root / "config/settings.json"), settings)
    return settings
