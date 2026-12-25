"""User preference tables and the flat HTTP projection."""

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import ClassVar, Self

from pydantic import Field, SerializerFunctionWrapHandler, ValidationInfo, field_serializer, field_validator

from ..constants import DEFAULT_MCP_PORT, MAX_MCP_PORT_NUMBER
from .system import RuntimeMediaLimits, RuntimeMediaSettings, RuntimeSettingsBase


@dataclass(frozen=True, slots=True)
class RuntimePreviewSettings:
    """Display budgets with fixed stretch policy."""

    preview_edge_limit_pixels: int = 512
    preview_cache_capacity_bytes: int = 32 * 1024 * 1024
    preview_intensity_percentiles: tuple[float, float] = (0.5, 99.8)
    preview_asinh_stretch_factor: float = 15.0


def resolve_runtime_home_path() -> Path:
    """Resolve the default library for the current user."""
    return Path.home() / ".astrophoto"


def validate_runtime_home_path(candidate_home_path: Path) -> Path:
    """Require an absolute storage directory before any disk access.

    Args:
        candidate_home_path: Library directory to validate before access.
    """
    candidate_home_path = candidate_home_path.expanduser()
    if not candidate_home_path.is_absolute() or "\x00" in str(candidate_home_path):
        raise ValueError("Expected an absolute data directory")
    return candidate_home_path


_RUNTIME_PREFERENCE_MIB_IN_BYTES = 1024**2
_RUNTIME_DEFAULT_MEDIA_SETTINGS = RuntimeMediaSettings()
_RUNTIME_DEFAULT_PREVIEW_SETTINGS = RuntimePreviewSettings()


class RuntimeChoicePreferences(RuntimeSettingsBase):
    """Share the exact same option sets between TOML sections and HTTP fields."""

    allowed_preference_field_values: ClassVar[dict[str, list[int]]] = {
        "conversion_workers": list(range(1, 9)),
        "conversion_memory_bytes": [memory_budget_gib_count * 1024**3 for memory_budget_gib_count in (1, 2, 4, 8, 16)],
        "max_decoded_bytes": [
            decoded_limit_mib_count * _RUNTIME_PREFERENCE_MIB_IN_BYTES for decoded_limit_mib_count in (256, 512, 1024, 2048)
        ],
        "hover_delay_ms": [0, 120, 300, 500],
        "max_edge": [256, 512, 1024, 2048, 4096, 8192, 0],
        "cache_bytes": [cache_capacity_mib_count * _RUNTIME_PREFERENCE_MIB_IN_BYTES for cache_capacity_mib_count in (32, 64, 128, 256)],
    }

    @field_validator("*")
    @classmethod
    def validate_preference_option_choices(cls, candidate_field_value: object, validation_field_info: ValidationInfo) -> object:
        """Reject unsupported choices after strict scalar validation.

        Args:
            candidate_field_value: Typed field value to compare with the choices.
            validation_field_info: Pydantic context identifying the field.
        """
        allowed_field_values = cls.allowed_preference_field_values.get(validation_field_info.field_name)
        if allowed_field_values is not None and candidate_field_value not in allowed_field_values:
            raise ValueError(validation_field_info.field_name)
        return candidate_field_value


class RuntimePreviewPreferences(RuntimeChoicePreferences):
    """User-adjustable display and preview settings."""

    hover_enabled: bool = Field(default=True, description="Show previews when hovering over library items.")
    node_auto_preview: bool = Field(default=True, description="Automatically run node previews after parameter edits.")
    hover_delay_ms: int = Field(default=120, description="Hover delay in milliseconds (0, 120, 300 or 500).")
    max_edge: int = Field(
        default=_RUNTIME_DEFAULT_PREVIEW_SETTINGS.preview_edge_limit_pixels,
        description="Preview edge in pixels (0, 256, 512, 1024, 2048, 4096 or 8192).",
    )
    cache_bytes: int = Field(
        default=_RUNTIME_DEFAULT_PREVIEW_SETTINGS.preview_cache_capacity_bytes,
        description="Preview cache in bytes (32, 64, 128 or 256 MiB).",
    )

    def project_preview_settings(self) -> RuntimePreviewSettings:
        """Project active display budgets for the preview service."""
        return RuntimePreviewSettings(
            preview_edge_limit_pixels=self.max_edge,
            preview_cache_capacity_bytes=self.cache_bytes,
        )


class RuntimeMediaPreferences(RuntimeChoicePreferences):
    """Conversion budgets adjustable from the workbench."""

    conversion_workers: int = Field(
        default=_RUNTIME_DEFAULT_MEDIA_SETTINGS.conversion_workers, description="Parallel image conversions (1 to 8)."
    )
    conversion_memory_bytes: int = Field(
        default=_RUNTIME_DEFAULT_MEDIA_SETTINGS.conversion_memory_bytes,
        description="Conversion memory budget in bytes (1, 2, 4, 8 or 16 GiB).",
    )
    max_decoded_bytes: int = Field(
        default=_RUNTIME_DEFAULT_MEDIA_SETTINGS.max_decoded_bytes,
        description="Decoded image limit in bytes (256, 512, 1024 or 2048 MiB).",
    )

    def resolve_media_settings(self, operator_media_limits: RuntimeMediaLimits) -> RuntimeMediaSettings:
        """Resolve effective media settings from operator limits and user preferences.

        Args:
            operator_media_limits: Startup-only operator limits included in the effective settings.

        Returns:
            Effective media settings with derived pixel budgets available.
        """
        resolved_media_field_values = operator_media_limits.model_dump() | self.model_dump(
            include=set(RuntimeMediaPreferences.model_fields)
        )
        return _RUNTIME_DEFAULT_MEDIA_SETTINGS.model_copy(update=resolved_media_field_values)


class RuntimeApplicationPreferences(RuntimeSettingsBase):
    """Library selection independent of the settings directory."""

    data_home: str = Field(
        default_factory=lambda: str(resolve_runtime_home_path()),
        description="Absolute library path after restart. Does not relocate settings.",
    )

    @field_validator("data_home")
    @classmethod
    def validate_library_directory_path(cls, library_directory_path: str) -> str:
        """Check the saved path without resolving it relative to the host.

        Args:
            library_directory_path: Directory stored as TOML text.
        """
        validate_runtime_home_path(Path(library_directory_path))
        return library_directory_path


class RuntimeMcpPreferences(RuntimeSettingsBase):
    """User-selected listener port."""

    port: int = Field(
        default=DEFAULT_MCP_PORT, ge=1, le=MAX_MCP_PORT_NUMBER, description="Local MCP port after restart (1 to 65535, distinct from HTTP)."
    )


class RuntimeSoftwarePreferences(RuntimeSettingsBase):
    """Optional overrides per installed software identifier."""

    enabled: bool | None = Field(default=None, description="Enable this software bundle.")
    path: str | None = Field(default=None, description="Absolute executable path. Leave empty for automatic detection.")


class RuntimePreferenceSettings(RuntimePreviewPreferences, RuntimeMediaPreferences, RuntimeApplicationPreferences):
    """Validate the fields exposed through the environment endpoint."""

    mcp_port: int = Field(
        default=DEFAULT_MCP_PORT,
        ge=1,
        le=MAX_MCP_PORT_NUMBER,
        description=RuntimeMcpPreferences.model_fields["port"].description,
    )


class RuntimePreferenceFile(RuntimeSettingsBase):
    """On-disk preferences grouped by responsibility."""

    revision: int = Field(default=0, ge=0, description="Managed preference revision for conflict detection. Do not edit.")
    application: RuntimeApplicationPreferences = Field(default_factory=RuntimeApplicationPreferences)
    preview: RuntimePreviewPreferences = RuntimePreviewPreferences()
    media: RuntimeMediaPreferences = RuntimeMediaPreferences()
    mcp: RuntimeMcpPreferences = RuntimeMcpPreferences()
    software: Mapping[str, RuntimeSoftwarePreferences] = Field(default_factory=dict)

    @field_validator("software")
    @classmethod
    def wrap_software_preferences(
        cls, software_preferences_by_identifier: dict[str, RuntimeSoftwarePreferences]
    ) -> Mapping[str, RuntimeSoftwarePreferences]:
        """Freeze the freshly validated mapping as well as its frozen entries."""
        return MappingProxyType(software_preferences_by_identifier)

    @field_serializer("software", mode="wrap")
    def serialize_software_preferences(
        self,
        software_preferences_by_identifier: Mapping[str, RuntimeSoftwarePreferences],
        serialize_mapping_fields: SerializerFunctionWrapHandler,
    ) -> dict:
        """Serialize a read-only map using the caller's normal exclusion rules."""
        return serialize_mapping_fields(dict(software_preferences_by_identifier))

    @property
    def saved_preference_values(self) -> RuntimePreferenceSettings:
        """Flatten saved sections for startup overrides and the environment API without applying overrides."""
        return RuntimePreferenceSettings.model_construct(
            **self.application.model_dump(), **self.preview.model_dump(), **self.media.model_dump(), mcp_port=self.mcp.port
        )

    def is_software_enabled(self, software_bundle_identifier: str, is_default_software_enabled: bool) -> bool:
        """Fall back to the bundle default when no switch was saved.

        Args:
            software_bundle_identifier: Software registration to inspect.
            is_default_software_enabled: Default when there is no saved switch.
        """
        software_bundle_preferences = self.software.get(software_bundle_identifier)
        if software_bundle_preferences is None or software_bundle_preferences.enabled is None:
            return is_default_software_enabled
        return software_bundle_preferences.enabled

    def complete_preference_document(
        self,
        configuration_root_directory: Path,
        software_bundle_preferences_by_identifier: dict[str, RuntimeSoftwarePreferences],
    ) -> "RuntimePreferenceFile":
        """Fill the selected library and installed bundle defaults without running detection.

        Args:
            configuration_root_directory: Default library only when the document omits data_home.
            software_bundle_preferences_by_identifier: Installed defaults keyed by bundle identifier.
        """
        completed_application_preferences = self.application
        if "data_home" not in completed_application_preferences.model_fields_set:
            completed_application_preferences = RuntimeApplicationPreferences(data_home=str(configuration_root_directory))
        if not software_bundle_preferences_by_identifier:
            if completed_application_preferences is self.application:
                return self
            return self.model_copy(update={"application": completed_application_preferences})
        completed_software_preferences = dict(self.software)
        for (
            software_bundle_identifier,
            default_software_preferences,
        ) in software_bundle_preferences_by_identifier.items():
            saved_software_preferences = self.software.get(software_bundle_identifier)
            completed_software_preferences[software_bundle_identifier] = (
                default_software_preferences.model_copy(update=saved_software_preferences.model_dump(exclude_none=True))
                if saved_software_preferences
                else default_software_preferences
            )
        if completed_application_preferences is self.application and completed_software_preferences == self.software:
            return self
        return self.model_copy(
            update={"application": completed_application_preferences, "software": MappingProxyType(completed_software_preferences)}
        )

    def apply_preference_changes(self, preference_changes_by_name: dict[str, object]) -> Self:
        """Validate only affected sections of a known, non-null environment patch.

        Args:
            preference_changes_by_name: Editable fields with resets resolved to their defaults.
        """
        updated_sections_by_name = {}
        for preference_section_name in ("application", "preview", "media"):
            saved_preference_section = getattr(self, preference_section_name)
            preference_section_type = type(saved_preference_section)
            updated_field_names = preference_section_type.model_fields.keys() & preference_changes_by_name.keys()
            if updated_field_names:
                updated_sections_by_name[preference_section_name] = preference_section_type.model_validate(
                    saved_preference_section.model_dump()
                    | {
                        preference_field_name: preference_changes_by_name[preference_field_name]
                        for preference_field_name in updated_field_names
                    }
                )
        if "mcp_port" in preference_changes_by_name:
            updated_sections_by_name["mcp"] = RuntimeMcpPreferences.model_validate({"port": preference_changes_by_name["mcp_port"]})
        return self.model_copy(update=updated_sections_by_name)
