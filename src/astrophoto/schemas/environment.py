"""Environment configuration requests and public diagnostics models."""

from typing import Literal

from pydantic import Field, field_serializer

from ..core.config.preferences import RuntimePreferenceSettings
from .schema_models import ProtocolInputModel, ProtocolOutputModel


class EnvironmentPreferencePatch(ProtocolInputModel):
    """Apply environment preference changes against one revision."""

    expected_preference_revision: int = Field(ge=0, alias="expected_revision")
    preference_field_changes: dict[str, int | str | bool | None] = Field(min_length=1, alias="changes")


class EnvironmentPreferencesResponse(ProtocolOutputModel):
    """Return effective environment preferences and validation metadata."""

    preference_document_revision: int = Field(alias="revision")
    resolved_preference_values: RuntimePreferenceSettings = Field(alias="values")
    default_preference_values: RuntimePreferenceSettings = Field(alias="defaults")
    allowed_values_by_field_name: dict[str, list[int]] = Field(alias="choices")
    effective_preference_values: RuntimePreferenceSettings = Field(alias="effective")
    preference_sources_by_field_name: dict[str, str] = Field(alias="sources")
    restart_required_field_names: list[str] = Field(alias="restart_required")
    decoded_pixel_limit_bytes: int = Field(alias="pixel_limit")

    @field_serializer("resolved_preference_values", "default_preference_values", "effective_preference_values")
    def serialize_complete_preferences(
        self,
        preference_settings_value: RuntimePreferenceSettings,
    ) -> dict[str, object]:
        """Include defaults even when the HTTP envelope omits unset fields.

        Args:
            preference_settings_value: Preference projection being serialized.
        """
        return preference_settings_value.model_dump(by_alias=True)


class RuntimeDependencyStatus(ProtocolOutputModel):
    """Public package status without install paths or exceptions."""

    dependency_package_name: str = Field(alias="name")
    installed_package_version: str | None = Field(default=None, alias="version")
    dependency_health_status: Literal["ready", "missing", "incompatible", "broken"] = Field(alias="status")


class LibraryStorageDiagnosticsRecord(ProtocolOutputModel):
    """Separate current database health from pending backend availability."""

    database_engine_name: Literal["PostgreSQL"] = Field(alias="database")
    is_database_available: bool = Field(alias="available")
    postgres_server_version: str | None = Field(default=None, alias="version")
    database_size_bytes: int | None = Field(default=None, alias="database_bytes")
    managed_media_directory_path: str | None = Field(default=None, alias="media_path")
    is_postgres_connected: bool = Field(alias="postgres_connected")
    is_zarr_connected: Literal[False] = Field(alias="zarr_connected")
    runtime_dependency_statuses: list[RuntimeDependencyStatus] = Field(alias="dependencies")


class EnvironmentDiagnosticResponse(EnvironmentPreferencesResponse):
    """Read-only environment details returned only on the local GET route."""

    library_storage_totals: dict[str, int | bool | None] = Field(alias="storage")
    storage_dependency_report: LibraryStorageDiagnosticsRecord = Field(alias="diagnostics")
    preference_schema_by_field_name: dict[str, dict] = Field(alias="preference_schema")
