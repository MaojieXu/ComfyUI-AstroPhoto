"""Own one application's validated settings and preference revision."""

import logging
import os
import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Annotated, Self

from pydantic import AfterValidator, Field, ValidationError, field_validator
from pydantic_settings import BaseSettings

from ..constants import DEFAULT_MCP_HOST, DEFAULT_MCP_PATH, DEFAULT_MCP_PORT, MAX_MCP_PORT_NUMBER
from ..errors.catalog import ApplicationErrorCode
from ..errors.exceptions import AstroPhotoError, OperationFailureEvidence, StartupConfigurationError
from .preferences import (
    RuntimePreferenceFile,
    RuntimePreferenceSettings,
    RuntimeResourcePreferences,
    RuntimeSoftwarePreferences,
    resolve_preference_field_name,
    resolve_runtime_home_path,
    validate_library_root_relationship,
    validate_runtime_home_path,
)
from .system import RuntimeMediaSettings, RuntimeSettingsBase, RuntimeSystemSettings
from .toml import (
    RUNTIME_PREFERENCES_FILENAME,
    complete_runtime_document_files,
    load_runtime_file_settings,
    read_preferred_mcp_port,
    save_preference_document,
)

# Expose a rejected process override without treating it as a port to bind or save.
_INVALID_MCP_PORT_OVERRIDE = 0
_PUBLIC_SETTINGS_FIELD_NAMES_BY_INPUT_NAME = {
    "configuration_root_path": "data_home",
    "ASTROPHOTO_DATA_HOME": "data_home",
    "mcp_listener_port": "port",
    "ASTROPHOTO_MCP_PORT": "port",
}


class _RuntimeEnvironmentSettings(
    BaseSettings,
    env_ignore_empty=True,
    frozen=True,
    validate_by_name=False,
):
    """Resolve the configuration root independently of the selected library."""

    configuration_root_path: Path = Field(
        default_factory=resolve_runtime_home_path,
        validation_alias="ASTROPHOTO_DATA_HOME",
    )


def is_resource_tracing_enabled() -> bool:
    """Read the explicit development launch flag, never infer it from user settings."""
    return os.getenv("ASTROPHOTO_RESOURCE_TRACE") == "1"


class RuntimeAppSettings(RuntimeSettingsBase):
    """Carry the bootstrap library root until the manager selects the active library."""

    runtime_system_settings: RuntimeSystemSettings = Field(default_factory=RuntimeSystemSettings)
    runtime_preference_document: RuntimePreferenceFile = Field(default_factory=RuntimePreferenceFile)
    library_root_path: Annotated[Path, AfterValidator(validate_runtime_home_path)] = Field(default_factory=resolve_runtime_home_path)

    @property
    def effective_media_settings(self) -> RuntimeMediaSettings:
        """Resolve system limits with the current saved media preferences."""
        return self.runtime_preference_document.runtime_media_preferences.resolve_media_settings(self.runtime_system_settings)


def _build_settings_validation_error(
    validation_failure_stage: str,
    settings_validation_error: ValidationError,
) -> StartupConfigurationError:
    """Expose only field names and codes, never the input or exception context.

    Args:
        validation_failure_stage: Operation label retained in diagnostic evidence.
        settings_validation_error: Pydantic failure whose public fields are summarized.
    """
    public_validation_error_codes_by_field_name = {}
    for field_validation_issue in settings_validation_error.errors(include_input=False, include_context=False, include_url=False):
        if not field_validation_issue["loc"]:
            continue
        input_field_name = str(field_validation_issue["loc"][0])
        public_field_name = _PUBLIC_SETTINGS_FIELD_NAMES_BY_INPUT_NAME.get(input_field_name, input_field_name)
        public_validation_error_codes_by_field_name[public_field_name] = field_validation_issue["type"]
    return StartupConfigurationError(
        public_error_details={"fields": public_validation_error_codes_by_field_name},
        failure_diagnostic_evidence=OperationFailureEvidence(validation_failure_stage, "invalid_settings"),
    )


def load_runtime_settings(configuration_root_directory: Path | None = None) -> RuntimeAppSettings:
    """Read both TOML files from the bootstrap root without creating storage.

    Args:
        configuration_root_directory: Optional explicit settings root for startup.
    """
    try:
        settings_root_directory = validate_runtime_home_path(
            configuration_root_directory
            if configuration_root_directory is not None
            else _RuntimeEnvironmentSettings().configuration_root_path
        )
        runtime_system_settings, runtime_preference_document = load_runtime_file_settings(settings_root_directory)
        # All three values have already passed their boundary validators.
        return RuntimeAppSettings.model_construct(
            library_root_path=settings_root_directory,
            runtime_system_settings=runtime_system_settings,
            runtime_preference_document=runtime_preference_document,
        )
    except ValidationError as settings_validation_error:
        raise _build_settings_validation_error("load_config", settings_validation_error) from settings_validation_error
    except (ValueError, OSError, RuntimeError) as settings_resolution_error:
        raise StartupConfigurationError(
            public_error_details={"fields": {"data_home": "invalid_path"}},
            failure_diagnostic_evidence=OperationFailureEvidence("resolve_data_home", "home_unavailable"),
        ) from settings_resolution_error


class RuntimeListenerPort(
    BaseSettings,
    env_ignore_empty=True,
    frozen=True,
    hide_input_in_errors=True,
    validate_by_name=False,
):
    """Validate process-level listener overrides."""

    mcp_listener_port: int = Field(
        default=DEFAULT_MCP_PORT,
        ge=1,
        le=MAX_MCP_PORT_NUMBER,
        validation_alias="ASTROPHOTO_MCP_PORT",
    )

    @field_validator("mcp_listener_port", mode="before")
    @classmethod
    def validate_listener_port_number(cls, candidate_port_value: object) -> object:
        """Accept only integers or ASCII decimal environment values.

        Args:
            candidate_port_value: Environment value proposed for the listener port.
        """
        if isinstance(candidate_port_value, str) and candidate_port_value.isascii() and candidate_port_value.isdecimal():
            return int(candidate_port_value)
        if type(candidate_port_value) is not int:
            raise ValueError("Expected a decimal port number")
        return candidate_port_value


class RuntimeMcpSettings(RuntimeListenerPort, env_prefix="ASTROPHOTO_MCP_"):
    """Keep listener lifetime independent of the main application."""

    graceful_shutdown_seconds: int = Field(default=5, gt=0)

    @property
    def mcp_listener_authority(self) -> str:
        """Return the local MCP listener host and port."""
        return f"{DEFAULT_MCP_HOST}:{self.mcp_listener_port}"

    @property
    def mcp_listener_origin(self) -> str:
        """Return the HTTP origin of the local MCP listener."""
        return f"http://{self.mcp_listener_authority}"

    @property
    def mcp_listener_url(self) -> str:
        """Return the complete URL of the local MCP endpoint."""
        return f"{self.mcp_listener_origin}{DEFAULT_MCP_PATH}"


def resolve_startup_mcp_port(configuration_root_directory: Path) -> int:
    """Resolve the cold-start port without loading unrelated host or listener settings.

    Args:
        configuration_root_directory: Development root selected by the launcher.
    """
    try:
        if os.getenv("ASTROPHOTO_MCP_PORT"):
            return RuntimeListenerPort().mcp_listener_port
        return read_preferred_mcp_port(configuration_root_directory)
    except (ValueError, OSError, RecursionError):
        raise StartupConfigurationError(
            failure_diagnostic_evidence=OperationFailureEvidence("load_mcp_config", "invalid_settings")
        ) from None


def load_mcp_settings(listener_port_number: int | str | None = None) -> RuntimeMcpSettings:
    """Load independently so an invalid listener does not prevent application startup.

    Args:
        listener_port_number: Optional process override for the MCP listener port.
    """
    try:
        return (
            RuntimeMcpSettings()
            if listener_port_number is None
            else RuntimeMcpSettings.model_validate({"ASTROPHOTO_MCP_PORT": listener_port_number})
        )
    except ValidationError as listener_validation_error:
        raise _build_settings_validation_error("load_mcp_config", listener_validation_error) from listener_validation_error


@dataclass(frozen=True, slots=True)
class McpStartupConfiguration:
    """Keep the listener settings or rejected field names without retaining raw inputs."""

    mcp_runtime_settings: RuntimeMcpSettings | None
    invalid_field_names: frozenset[str] = frozenset()

    @classmethod
    def load_startup_configuration(cls, listener_port_number: int | str | None = None) -> Self:
        """Read the process settings once for the host or an independent listener.

        Args:
            listener_port_number: Saved port or process override selected by the host.
        """
        try:
            return cls(load_mcp_settings(listener_port_number))
        except StartupConfigurationError as listener_configuration_error:
            rejected_config_fields = (listener_configuration_error.public_error_details or {}).get("fields", {})
            return cls(None, frozenset(rejected_config_fields))

    def process_port_override(self, external_port_text: str) -> int:
        """Return the external port even when only the shutdown timeout was invalid.

        Args:
            external_port_text: The same process value submitted for startup validation.
        """
        if self.mcp_runtime_settings is not None:
            return self.mcp_runtime_settings.mcp_listener_port
        if "port" in self.invalid_field_names:
            return _INVALID_MCP_PORT_OVERRIDE
        # Only the timeout failed. The port passed validation, but the model was not built.
        return int(external_port_text)


class RuntimeSettingsManager:
    """Serialize local edits and publish one immutable application snapshot."""

    restart_required_field_names = ("data_home", "mcp_port")

    @classmethod
    def load_runtime_manager(
        cls,
        http_listener_port: int,
        *,
        configuration_root_directory: Path | None = None,
        replacement_home_validator: Callable[[Path, Path], None],
    ) -> Self:
        """Read the bootstrap documents and resolve active library preferences.

        Args:
            http_listener_port: Port reserved by the host.
            configuration_root_directory: Location of both TOML files, independent of the saved library.
            replacement_home_validator: Check a proposed library change before persistence.
        """
        return cls(
            load_runtime_settings(configuration_root_directory),
            http_listener_port,
            replacement_home_validator,
        )

    def __init__(
        self,
        runtime_app_settings: RuntimeAppSettings,
        http_listener_port: int,
        replacement_home_validator: Callable[[Path, Path], None],
    ):
        """Store startup settings while keeping process overrides out of persisted values.

        Args:
            runtime_app_settings: Validated documents with the bootstrap library root before preference overrides.
            http_listener_port: Local HTTP listener port that MCP must not reuse.
            replacement_home_validator: Validator for replacement library roots before persistence.
        """
        self._replacement_home_validator = replacement_home_validator
        self._media_settings_listeners: list[Callable[[RuntimeMediaSettings], None]] = []
        self.resource_settings_listener: Callable[[RuntimeResourcePreferences],None] | None = None
        self.preference_document_path = runtime_app_settings.library_root_path / RUNTIME_PREFERENCES_FILENAME
        self._preference_state_lock = threading.Lock()
        self.http_listener_port = http_listener_port
        self.default_preference_values = RuntimePreferenceSettings.model_validate({"data_home": str(self.preference_document_path.parent)})
        self.software_bundle_preferences_by_identifier: dict[str, RuntimeSoftwarePreferences] = {}
        self.software_descriptions_by_identifier: dict[str, dict[str, str]] = {}
        saved_preference_values = runtime_app_settings.runtime_preference_document.saved_preference_values
        external_port_text = os.getenv("ASTROPHOTO_MCP_PORT")
        self.mcp_startup_configuration = McpStartupConfiguration.load_startup_configuration(
            external_port_text or saved_preference_values.mcp_listener_port
        )
        process_setting_overrides: dict[str, str | int] = {}
        if os.getenv("ASTROPHOTO_DATA_HOME"):
            process_setting_overrides["data_home"] = str(runtime_app_settings.library_root_path)
        if external_port_text:
            process_setting_overrides["mcp_port"] = self.mcp_startup_configuration.process_port_override(external_port_text)
        self.external_process_overrides = MappingProxyType(process_setting_overrides)
        self.startup_preference_values = self.apply_process_overrides(saved_preference_values)
        self._current_settings_state = runtime_app_settings.model_copy(
            update={"library_root_path": Path(self.startup_preference_values.library_root_path)}
        )

    def apply_process_overrides(self, saved_preference_values: RuntimePreferenceSettings) -> RuntimePreferenceSettings:
        """Overlay process values without changing the persisted preferences.

        Args:
            saved_preference_values: Flat preferences at the requested revision.
        """
        process_overrides_by_field_name = {}
        for preference_wire_name, process_override_value in self.external_process_overrides.items():
            preference_field_name = resolve_preference_field_name(preference_wire_name)
            if preference_field_name is None:
                raise ValueError(f"Unknown process preference: {preference_wire_name}")
            process_overrides_by_field_name[preference_field_name] = process_override_value
        return saved_preference_values.model_copy(update=process_overrides_by_field_name)

    def get_runtime_settings(self) -> RuntimeAppSettings:
        """Return the active library and latest saved preferences, including pending restart changes."""
        return self._current_settings_state

    @property
    def current_saved_environment(self) -> RuntimePreferenceFile:
        """Return the saved document without applying process overrides."""
        return self._current_settings_state.runtime_preference_document

    def ensure_runtime_document_files(self) -> None:
        """Complete registered bundle defaults after successful storage startup."""
        with self._preference_state_lock:
            validated_preference_document = complete_runtime_document_files(
                self.preference_document_path.parent,
                self._current_settings_state.runtime_system_settings,
                self.current_saved_environment,
                self.software_bundle_preferences_by_identifier,
                self.software_descriptions_by_identifier,
            )
            self._current_settings_state = self._current_settings_state.model_copy(
                update={"runtime_preference_document": validated_preference_document}
            )

    def build_preferences_schema(self) -> dict[str, dict]:
        """Describe only the preferences available to the environment page."""
        preference_schema_fields = RuntimePreferenceSettings.model_json_schema(by_alias=True)["properties"]
        for preference_wire_name, preference_field_schema in preference_schema_fields.items():
            preference_field_name = resolve_preference_field_name(preference_wire_name)
            if preference_field_name is None:
                raise ValueError(f"Unknown preference field: {preference_wire_name}")
            preference_field_schema.update(
                default=getattr(self.default_preference_values, preference_field_name),
                readOnly=preference_wire_name in self.external_process_overrides,
                restart=preference_wire_name in self.restart_required_field_names,
            )
            allowed_preference_field_values = RuntimePreferenceSettings.allowed_preference_field_values.get(preference_field_name)
            if allowed_preference_field_values is not None:
                preference_field_schema["enum"] = list(allowed_preference_field_values)
        return preference_schema_fields

    def register_media_listener(
        self,
        media_settings_listener: Callable[[RuntimeMediaSettings], None],
    ) -> None:
        """Receive committed media budgets synchronously in registration order.

        Args:
            media_settings_listener: Runs under the preference lock and must not start another preference write.
        """
        self._media_settings_listeners.append(media_settings_listener)

    def validate_preference_changes(
        self,
        preference_field_changes: dict,
    ) -> RuntimePreferenceFile:
        """Validate an environment patch without persisting or notifying.

        Args:
            preference_field_changes: Requested environment values keyed by their existing public wire names.
        """
        current_runtime_settings = self._current_settings_state
        preference_changes_by_name = {}
        for preference_wire_name, requested_field_value in preference_field_changes.items():
            preference_field_name = resolve_preference_field_name(preference_wire_name)
            if preference_field_name is None or preference_wire_name in self.external_process_overrides:
                raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST)
            preference_changes_by_name[preference_field_name] = (
                getattr(self.default_preference_values, preference_field_name) if requested_field_value is None else requested_field_value
            )
        if not preference_changes_by_name:
            raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST)
        try:
            candidate_preference_document = current_runtime_settings.runtime_preference_document.apply_preference_changes(
                preference_changes_by_name
            )
            if (
                "mcp_port" in preference_field_changes
                and candidate_preference_document.runtime_mcp_preferences.mcp_listener_port == self.http_listener_port
            ):
                raise ValueError("HTTP port conflict")
            if "data_home" in preference_field_changes:
                target_library_root_path = Path(candidate_preference_document.runtime_application_preferences.library_root_path)
                validate_library_root_relationship(self.preference_document_path.parent, target_library_root_path)
                self._replacement_home_validator(current_runtime_settings.library_root_path, target_library_root_path)
            return candidate_preference_document
        except (ValueError, OSError) as preference_validation_error:
            raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST) from preference_validation_error

    def update_preference_changes(
        self,
        preference_field_changes: dict,
        expected_saved_revision: int,
    ) -> RuntimePreferenceFile:
        """Commit one validated patch before applying live media budgets.

        Args:
            preference_field_changes: Requested environment values keyed by their existing public wire names.
            expected_saved_revision: Preference revision required for the commit.
        """
        with self._preference_state_lock:
            self._validate_preference_revision(expected_saved_revision)
            self._commit_preference_snapshot(self.validate_preference_changes(preference_field_changes))
            return self.current_saved_environment

    def _validate_preference_revision(self, expected_saved_revision: int) -> None:
        """Reject stale changes before validation or file IO.

        Args:
            expected_saved_revision: Preference revision supplied by the caller.
        """
        if expected_saved_revision != self.current_saved_environment.preference_document_revision:
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)

    def set_software_enabled_state(
        self,
        software_bundle_identifier: str,
        is_software_enabled: bool,
        is_default_software_enabled: bool,
        expected_saved_revision: int,
    ) -> RuntimePreferenceFile:
        """Persist a switch only when the effective state differs at this revision.

        Args:
            software_bundle_identifier: Installed software bundle key.
            is_software_enabled: Requested bundle switch state.
            is_default_software_enabled: Bundle state used when no override exists.
            expected_saved_revision: Preference revision required for the commit.
        """
        with self._preference_state_lock:
            self._validate_preference_revision(expected_saved_revision)
            if (
                self.current_saved_environment.is_software_enabled(software_bundle_identifier, is_default_software_enabled)
                != is_software_enabled
            ):
                self._update_software_preferences(software_bundle_identifier, is_software_enabled=is_software_enabled)
            return self.current_saved_environment

    def set_software_executable_path(
        self,
        software_bundle_identifier: str,
        software_executable_path: str | None,
        expected_saved_revision: int,
        *,
        program_setting_values: dict[str, bool | int] | None = None,
    ) -> RuntimePreferenceFile:
        """Commit the executable and its declared runtime options in a single revision.

        Args:
            software_bundle_identifier: Installed software bundle key.
            software_executable_path: Absolute executable path, or None to clear it.
            expected_saved_revision: Preference revision required for the commit.
            program_setting_values: Validated changes to this bundle's operating preferences.
        """
        with self._preference_state_lock:
            self._validate_preference_revision(expected_saved_revision)
            software_bundle_preferences = self.current_saved_environment.software_preferences_by_identifier.get(software_bundle_identifier)
            current_executable_path = software_bundle_preferences.executable_file_path if software_bundle_preferences else None
            saved_program_options = (software_bundle_preferences.model_extra or {}) if software_bundle_preferences else {}
            changed_options_by_id = {
                program_setting_id: program_setting_value
                for program_setting_id, program_setting_value in (program_setting_values or {}).items()
                if saved_program_options.get(program_setting_id) != program_setting_value
            }
            if (current_executable_path or None) != software_executable_path or changed_options_by_id:
                self._update_software_preferences(
                    software_bundle_identifier,
                    executable_file_path=software_executable_path or "",
                    program_setting_values=changed_options_by_id,
                )
            return self.current_saved_environment

    def _update_software_preferences(
        self,
        software_bundle_identifier: str,
        *,
        program_setting_values: dict[str, bool | int] | None = None,
        **software_field_changes: object,
    ) -> None:
        """Replace one entry without losing unloaded bundles or unrelated preferences.

        Args:
            software_bundle_identifier: Software registration to edit.
            program_setting_values: Optional validated scalar overrides.
            software_field_changes: New switch or executable path for that bundle.
        """
        current_preference_document = self.current_saved_environment
        updated_software_preferences = dict(current_preference_document.software_preferences_by_identifier)
        saved_software_preferences = updated_software_preferences.get(software_bundle_identifier, RuntimeSoftwarePreferences())
        updated_software_values = saved_software_preferences.model_dump(by_alias=True)
        if program_setting_values:
            updated_software_values.update(program_setting_values)
        if "is_software_enabled" in software_field_changes:
            updated_software_values["enabled"] = software_field_changes["is_software_enabled"]
        if "executable_file_path" in software_field_changes:
            updated_software_values["path"] = software_field_changes["executable_file_path"]
        updated_software_preferences[software_bundle_identifier] = RuntimeSoftwarePreferences.model_validate(updated_software_values)
        self._commit_preference_snapshot(
            current_preference_document.model_copy(
                update={"software_preferences_by_identifier": MappingProxyType(updated_software_preferences)}
            )
        )

    def _commit_preference_snapshot(self, candidate_preference_document: RuntimePreferenceFile) -> None:
        """Publish after disk success and isolate listener failures from the committed revision.

        Args:
            candidate_preference_document: Validated edits before the next revision is assigned.
        """
        current_runtime_settings = self._current_settings_state
        previous_preference_document = current_runtime_settings.runtime_preference_document
        next_preference_document = candidate_preference_document.model_copy(
            update={"preference_document_revision": previous_preference_document.preference_document_revision + 1}
        )
        next_runtime_settings = current_runtime_settings.model_copy(update={"runtime_preference_document": next_preference_document})
        try:
            save_preference_document(
                self.preference_document_path,
                previous_preference_document,
                next_preference_document,
                self.software_descriptions_by_identifier,
            )
        except (ValueError, OSError) as preference_write_error:
            raise StartupConfigurationError(
                failure_diagnostic_evidence=OperationFailureEvidence("environment", "write_failed")
            ) from preference_write_error
        self._current_settings_state = next_runtime_settings
        if self.resource_settings_listener and previous_preference_document.runtime_resource_preferences!=next_preference_document.runtime_resource_preferences:
            self.resource_settings_listener(next_preference_document.runtime_resource_preferences)
        if previous_preference_document.runtime_media_preferences != next_preference_document.runtime_media_preferences:
            for media_settings_listener in self._media_settings_listeners:
                try:
                    media_settings_listener(next_runtime_settings.effective_media_settings)
                except Exception:
                    logging.getLogger(__name__).error(
                        "Media settings notification failed at revision %s",
                        next_preference_document.preference_document_revision,
                    )
