from typing import Literal

from pydantic import Field, field_serializer

from ..core.config.preferences import RuntimePreferenceSettings
from .common import InputModel, OutputModel


class EnvironmentPatch(InputModel):
    expected_revision: int = Field(ge=0)
    changes: dict[str, int | str | bool | None] = Field(min_length=1)


class EnvironmentResult(OutputModel):
    revision: int
    values: RuntimePreferenceSettings
    defaults: RuntimePreferenceSettings
    choices: dict[str, list[int]]
    effective: RuntimePreferenceSettings
    sources: dict[str, str]
    restart_required: list[str]
    pixel_limit: int

    @field_serializer("values", "defaults", "effective")
    def complete_preferences(self, prefs: RuntimePreferenceSettings) -> dict[str, object]:
        """Include defaults even when the HTTP envelope omits unset fields."""
        return prefs.model_dump()


class DependencyCheck(OutputModel):
    """Public package status without install paths or exceptions."""

    name: str
    version: str | None = None
    status: Literal["ready", "missing", "incompatible", "broken"]


class StorageDiagnostics(OutputModel):
    """Separate current database health from pending backend availability."""

    database: Literal["PostgreSQL"]
    available: bool
    version: str | None = None
    database_bytes: int | None = None
    media_path: str | None = None
    postgres_connected: bool
    zarr_connected: Literal[False]
    dependencies: list[DependencyCheck]


class EnvironmentDetails(EnvironmentResult):
    """Read-only environment details returned only on the local GET route."""

    storage: dict[str, int | bool | None]
    diagnostics: StorageDiagnostics
    preference_schema: dict[str, dict]
