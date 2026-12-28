"""User preference tables and the flat HTTP projection."""

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import ClassVar, Self

from pydantic import Field, SerializerFunctionWrapHandler, ValidationInfo, field_serializer, field_validator, model_validator

from ..constants import DEFAULT_MCP_PORT, MAX_MCP_PORT_NUMBER
from .system import RuntimeMediaSettings, RuntimeSettingsBase, RuntimeSystemSettings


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
    try:
        candidate_home_path = candidate_home_path.expanduser()
    except RuntimeError as home_resolution_error:
        raise ValueError("Cannot expand the data directory") from home_resolution_error
    if not candidate_home_path.is_absolute() or "\x00" in str(candidate_home_path) or ".." in candidate_home_path.parts:
        raise ValueError("Expected an absolute data directory")
    return candidate_home_path


def validate_library_root_relationship(configuration_root_directory: Path, library_root_path: Path) -> None:
    """Allow a shared root or independent roots, but never nested directories.

    Args:
        configuration_root_directory: Bootstrap directory containing the TOML files.
        library_root_path: Library selected for the next startup.
    """
    if library_root_path in configuration_root_directory.parents or configuration_root_directory in library_root_path.parents:
        raise ValueError("Nested configuration directory")


_RUNTIME_PREFERENCE_MIB_IN_BYTES = 1024**2
_RUNTIME_DEFAULT_MEDIA_SETTINGS = RuntimeMediaSettings()
_RUNTIME_DEFAULT_PREVIEW_SETTINGS = RuntimePreviewSettings()


class RuntimeChoicePreferences(RuntimeSettingsBase):
    """Share the exact same option sets between TOML sections and HTTP fields."""

    allowed_preference_field_values: ClassVar[dict[str, list[int]]] = {
        "conversion_worker_count": list(range(1, 9)),
        "conversion_memory_bytes": [memory_budget_gib_count * 1024**3 for memory_budget_gib_count in (1, 2, 4, 8, 16)],
        "max_decoded_bytes": [
            decoded_limit_mib_count * _RUNTIME_PREFERENCE_MIB_IN_BYTES for decoded_limit_mib_count in (256, 512, 1024, 2048)
        ],
        "hover_delay_ms": [0, 120, 300, 500],
        "preview_edge_limit_pixels": [256, 512, 1024, 2048, 4096, 8192, 0],
        "preview_cache_capacity_bytes": [
            cache_capacity_mib_count * _RUNTIME_PREFERENCE_MIB_IN_BYTES for cache_capacity_mib_count in (32, 64, 128, 256)
        ],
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

    is_hover_preview_enabled: bool = Field(
        default=True, alias="hover_enabled", description="Show previews when hovering over library items."
    )
    is_node_auto_preview_enabled: bool = Field(
        default=True, alias="node_auto_preview", description="Automatically run node previews after parameter edits."
    )
    hover_delay_ms: int = Field(default=120, description="Hover delay in milliseconds (0, 120, 300 or 500).")
    preview_edge_limit_pixels: int = Field(
        default=_RUNTIME_DEFAULT_PREVIEW_SETTINGS.preview_edge_limit_pixels,
        alias="max_edge",
        description="Preview edge in pixels (0, 256, 512, 1024, 2048, 4096 or 8192).",
    )
    preview_cache_capacity_bytes: int = Field(
        default=_RUNTIME_DEFAULT_PREVIEW_SETTINGS.preview_cache_capacity_bytes,
        alias="cache_bytes",
        description="Preview cache in bytes (32, 64, 128 or 256 MiB).",
    )

    def project_preview_settings(self) -> RuntimePreviewSettings:
        """Project active display budgets for the preview service."""
        return RuntimePreviewSettings(
            preview_edge_limit_pixels=self.preview_edge_limit_pixels,
            preview_cache_capacity_bytes=self.preview_cache_capacity_bytes,
        )


class RuntimeMediaPreferences(RuntimeChoicePreferences):
    """Conversion budgets adjustable from the workbench."""

    conversion_worker_count: int = Field(
        default=_RUNTIME_DEFAULT_MEDIA_SETTINGS.conversion_worker_count,
        alias="conversion_workers",
        description="Parallel image conversions (1 to 8).",
    )
    conversion_memory_bytes: int = Field(
        default=_RUNTIME_DEFAULT_MEDIA_SETTINGS.conversion_memory_bytes,
        description="Conversion memory budget in bytes (1, 2, 4, 8 or 16 GiB).",
    )
    max_decoded_bytes: int = Field(
        default=_RUNTIME_DEFAULT_MEDIA_SETTINGS.max_decoded_bytes,
        description="Decoded image limit in bytes (256, 512, 1024 or 2048 MiB).",
    )

    def resolve_media_settings(self, runtime_system_settings: RuntimeSystemSettings) -> RuntimeMediaSettings:
        """Resolve effective media settings from operator limits and user preferences.

        Args:
            runtime_system_settings: Startup limits and image compression policy.

        Returns:
            Effective media settings with derived pixel budgets available.
        """
        resolved_media_field_values = runtime_system_settings.media_runtime_limits.model_dump() | self.model_dump(
            include=set(RuntimeMediaPreferences.model_fields)
        )
        resolved_media_field_values["runtime_zarr_settings"] = runtime_system_settings.runtime_zarr_settings
        return _RUNTIME_DEFAULT_MEDIA_SETTINGS.model_copy(update=resolved_media_field_values)


class RuntimeApplicationPreferences(RuntimeSettingsBase):
    """Library selection independent of the settings directory."""

    library_root_path: str = Field(
        default_factory=lambda: str(resolve_runtime_home_path()),
        alias="data_home",
        description="Absolute library path after restart. Does not relocate settings.",
    )

    @field_validator("library_root_path")
    @classmethod
    def validate_library_directory_path(cls, library_directory_path: str) -> str:
        """Check the saved path without resolving it relative to the host.

        Args:
            library_directory_path: Directory stored as TOML text.
        """
        return str(validate_runtime_home_path(Path(library_directory_path)))


class RuntimeMcpPreferences(RuntimeSettingsBase):
    """User-selected listener port."""

    mcp_listener_port: int = Field(
        default=DEFAULT_MCP_PORT,
        ge=1,
        le=MAX_MCP_PORT_NUMBER,
        alias="port",
        description="Local MCP port after restart (1 to 65535, distinct from HTTP).",
    )


class RuntimeSoftwarePreferences(RuntimeSettingsBase, extra="allow"):
    """Keep typed bundle values alongside path and enabled, including uninstalled bundles."""

    is_software_enabled: bool | None = Field(default=None, alias="enabled", description="Enable this software bundle.")
    executable_file_path: str | None = Field(
        default=None, alias="path", description="Absolute executable path. Leave empty for automatic detection."
    )

    @model_validator(mode="after")
    def validate_program_options(self) -> Self:
        """Limit dynamic TOML values to the scalar types supported by bundle controls."""
        if any(type(program_setting_value) not in (bool, int) for program_setting_value in (self.model_extra or {}).values()):
            raise ValueError("Expected boolean or integer program settings")
        return self


class RuntimeResourcePreferences(RuntimeSettingsBase):
    """Apply one shared compute budget to the entire AstroPhoto application."""

    managed_memory_limit_bytes: int = Field(default=8*1024**3,gt=0,le=2**53-1,alias="memory_limit_bytes",
                                           description="Shared memory limit for AstroPhoto operations and managed processes, in bytes.")
    minimum_system_free_bytes: int = Field(default=1024**3,ge=0,le=2**53-1,
                                           description="Keep at least this many physical and commit bytes free for other applications.")
    managed_cpu_limit_percent: int = Field(default=75,ge=1,le=100,alias="cpu_limit_percent",
                                           description="Maximum percentage of CPU time available to all managed processes.")
    is_automatic_reclamation_enabled: bool = Field(default=True,alias="automatic_reclamation",
                                                   description="Release idle memory and owned software sessions under pressure.")


class RuntimePreferenceSettings(RuntimePreviewPreferences, RuntimeMediaPreferences, RuntimeApplicationPreferences,RuntimeResourcePreferences):
    """Validate the fields exposed through the environment endpoint."""

    mcp_listener_port: int = Field(
        default=DEFAULT_MCP_PORT,
        ge=1,
        le=MAX_MCP_PORT_NUMBER,
        alias="mcp_port",
        description=RuntimeMcpPreferences.model_fields["mcp_listener_port"].description,
    )


class RuntimePreferenceFile(RuntimeSettingsBase):
    """On-disk preferences grouped by responsibility."""

    preference_document_revision: int = Field(
        default=0, ge=0, alias="revision", description="Managed preference revision for conflict detection. Do not edit."
    )
    runtime_application_preferences: RuntimeApplicationPreferences = Field(
        default_factory=RuntimeApplicationPreferences, alias="application"
    )
    runtime_preview_preferences: RuntimePreviewPreferences = Field(default=RuntimePreviewPreferences(), alias="preview")
    runtime_media_preferences: RuntimeMediaPreferences = Field(default=RuntimeMediaPreferences(), alias="media")
    runtime_resource_preferences: RuntimeResourcePreferences = Field(default=RuntimeResourcePreferences(),alias="resources")
    runtime_mcp_preferences: RuntimeMcpPreferences = Field(default=RuntimeMcpPreferences(), alias="mcp")
    software_preferences_by_identifier: Mapping[str, RuntimeSoftwarePreferences] = Field(default_factory=dict, alias="software")

    @field_validator("software_preferences_by_identifier")
    @classmethod
    def wrap_software_preferences(
        cls, software_preferences_by_identifier: dict[str, RuntimeSoftwarePreferences]
    ) -> Mapping[str, RuntimeSoftwarePreferences]:
        """Freeze the freshly validated mapping as well as its frozen entries."""
        return MappingProxyType(software_preferences_by_identifier)

    @field_serializer("software_preferences_by_identifier", mode="wrap")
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
            **self.runtime_application_preferences.model_dump(),
            **self.runtime_preview_preferences.model_dump(),
            **self.runtime_media_preferences.model_dump(),
            **self.runtime_resource_preferences.model_dump(),
            mcp_listener_port=self.runtime_mcp_preferences.mcp_listener_port,
        )

    def is_software_enabled(self, software_bundle_identifier: str, is_default_software_enabled: bool) -> bool:
        """Fall back to the bundle default when no switch was saved.

        Args:
            software_bundle_identifier: Software registration to inspect.
            is_default_software_enabled: Default when there is no saved switch.
        """
        software_bundle_preferences = self.software_preferences_by_identifier.get(software_bundle_identifier)
        if software_bundle_preferences is None or software_bundle_preferences.is_software_enabled is None:
            return is_default_software_enabled
        return software_bundle_preferences.is_software_enabled

    def complete_preference_document(
        self,
        configuration_root_directory: Path,
        software_bundle_preferences_by_identifier: dict[str, RuntimeSoftwarePreferences],
    ) -> "RuntimePreferenceFile":
        """Fill the selected library and installed bundle defaults without running detection.

        Args:
            configuration_root_directory: Default library only when the document omits the library root path.
            software_bundle_preferences_by_identifier: Installed defaults keyed by bundle identifier.
        """
        completed_application_preferences = self.runtime_application_preferences
        if "library_root_path" not in completed_application_preferences.model_fields_set:
            completed_application_preferences = RuntimeApplicationPreferences.model_validate(
                {"data_home": str(configuration_root_directory)}
            )
        if not software_bundle_preferences_by_identifier:
            if completed_application_preferences is self.runtime_application_preferences:
                return self
            return self.model_copy(update={"runtime_application_preferences": completed_application_preferences})
        completed_software_preferences = dict(self.software_preferences_by_identifier)
        for (
            software_bundle_identifier,
            default_software_preferences,
        ) in software_bundle_preferences_by_identifier.items():
            saved_software_preferences = self.software_preferences_by_identifier.get(software_bundle_identifier)
            completed_software_preferences[software_bundle_identifier] = (
                RuntimeSoftwarePreferences.model_validate(
                    default_software_preferences.model_dump(by_alias=True, exclude_none=True)
                    | saved_software_preferences.model_dump(by_alias=True, exclude_none=True)
                )
                if saved_software_preferences
                else default_software_preferences
            )
        if (
            completed_application_preferences is self.runtime_application_preferences
            and completed_software_preferences == self.software_preferences_by_identifier
        ):
            return self
        return self.model_copy(
            update={
                "runtime_application_preferences": completed_application_preferences,
                "software_preferences_by_identifier": MappingProxyType(completed_software_preferences),
            }
        )

    def apply_preference_changes(self, preference_changes_by_name: dict[str, object]) -> Self:
        """Validate only affected sections of a known, non-null environment patch.

        Args:
            preference_changes_by_name: Editable fields with resets resolved to their defaults.
        """
        updated_sections_by_name = {}
        for preference_section_name in (
            "runtime_application_preferences",
            "runtime_preview_preferences",
            "runtime_media_preferences",
            "runtime_resource_preferences",
        ):
            saved_preference_section = getattr(self, preference_section_name)
            preference_section_type = type(saved_preference_section)
            updated_field_names = preference_section_type.model_fields.keys() & preference_changes_by_name.keys()
            if updated_field_names:
                updated_section_values = saved_preference_section.model_dump(by_alias=True)
                for preference_field_name in updated_field_names:
                    document_field_name = preference_section_type.resolve_settings_wire_name(preference_field_name)
                    updated_section_values[document_field_name] = preference_changes_by_name[preference_field_name]
                updated_sections_by_name[preference_section_name] = preference_section_type.model_validate(updated_section_values)
        if "mcp_listener_port" in preference_changes_by_name:
            updated_sections_by_name["runtime_mcp_preferences"] = RuntimeMcpPreferences.model_validate(
                {"port": preference_changes_by_name["mcp_listener_port"]}
            )
        return self.model_copy(update=updated_sections_by_name)


_PREFERENCE_FIELDS_BY_WIRE_NAME = MappingProxyType(
    {
        RuntimePreferenceSettings.resolve_settings_wire_name(preference_field_name): preference_field_name
        for preference_field_name in RuntimePreferenceSettings.model_fields
    }
)


def resolve_preference_field_name(preference_wire_name: str) -> str | None:
    """Return the Python preference field for a flat HTTP preference name.

    Args:
        preference_wire_name: Preference name accepted by the environment endpoint.

    Returns:
        The matching Python preference field, or None when the name is undeclared.
    """
    return _PREFERENCE_FIELDS_BY_WIRE_NAME.get(preference_wire_name)
