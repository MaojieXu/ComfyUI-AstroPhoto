"""Own one application's validated settings and preference revision."""

import logging
import os
import threading
from collections.abc import Callable
from pathlib import Path
from types import MappingProxyType
from typing import Annotated, Self

from pydantic import AfterValidator, Field, ValidationError, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from ..constants import DEFAULT_MCP_HOST, DEFAULT_MCP_PATH, DEFAULT_MCP_PORT, MAX_MCP_PORT_NUMBER
from ..errors.catalog import ApplicationErrorCode
from ..errors.exceptions import AstroPhotoError, OperationFailureEvidence, StartupConfigurationError
from .preferences import (
    RuntimePreferenceFile,
    RuntimePreferenceSettings,
    RuntimeSoftwarePreferences,
    resolve_runtime_home_path,
    validate_runtime_home_path,
)
from .system import RuntimeMediaSettings, RuntimeSettingsBase, RuntimeSystemSettings
from .toml import (
    RUNTIME_PREFERENCES_FILENAME,
    complete_runtime_document_files,
    load_runtime_file_settings,
    save_preference_document,
)

# Expose a rejected process override without treating it as a port to bind or save.
_INVALID_MCP_PORT_OVERRIDE = 0


class _RuntimeEnvironmentSettings(BaseSettings):
    """Resolve the configuration root independently of the selected library."""

    model_config = SettingsConfigDict(env_prefix="ASTROPHOTO_", env_ignore_empty=True, frozen=True)
    data_home: Path = Field(default_factory=resolve_runtime_home_path)


class RuntimeAppSettings(RuntimeSettingsBase):
    """Carry the bootstrap root in data_home until the manager selects the active library."""

    runtime_system_settings: RuntimeSystemSettings = Field(default_factory=RuntimeSystemSettings)
    runtime_preference_document: RuntimePreferenceFile = Field(default_factory=RuntimePreferenceFile)
    data_home: Annotated[Path, AfterValidator(validate_runtime_home_path)] = Field(default_factory=resolve_runtime_home_path)

    @property
    def effective_media_settings(self) -> RuntimeMediaSettings:
        """Resolve system limits with the current saved media preferences."""
        return self.runtime_preference_document.media.resolve_media_settings(self.runtime_system_settings.media)


def _build_settings_validation_error(
    validation_failure_stage: str,
    settings_validation_error: ValidationError,
) -> StartupConfigurationError:
    """Expose only field names and codes, never the input or exception context.

    Args:
        validation_failure_stage: Operation label retained in diagnostic evidence.
        settings_validation_error: Pydantic failure whose public fields are summarized.
    """
    validation_error_codes_by_field_name = {
        str(field_validation_issue["loc"][0]): field_validation_issue["type"]
        for field_validation_issue in settings_validation_error.errors(include_input=False, include_context=False, include_url=False)
        if field_validation_issue["loc"]
    }
    return StartupConfigurationError(
        details={"fields": validation_error_codes_by_field_name},
        diagnostic=OperationFailureEvidence(validation_failure_stage, "invalid_settings"),
    )


def load_runtime_settings(configuration_root_directory: Path | None = None) -> RuntimeAppSettings:
    """Read both TOML files from the bootstrap root without creating storage.

    Args:
        configuration_root_directory: Optional explicit settings root for startup.
    """
    try:
        settings_root_directory = validate_runtime_home_path(
            configuration_root_directory if configuration_root_directory is not None else _RuntimeEnvironmentSettings().data_home
        )
        runtime_system_settings, runtime_preference_document = load_runtime_file_settings(settings_root_directory)
        # All three values have already passed their boundary validators.
        return RuntimeAppSettings.model_construct(
            data_home=settings_root_directory,
            runtime_system_settings=runtime_system_settings,
            runtime_preference_document=runtime_preference_document,
        )
    except ValidationError as settings_validation_error:
        raise _build_settings_validation_error("load_config", settings_validation_error) from settings_validation_error
    except (ValueError, OSError, RuntimeError) as settings_resolution_error:
        raise StartupConfigurationError(
            details={"fields": {"data_home": "invalid_path"}},
            diagnostic=OperationFailureEvidence("resolve_data_home", "home_unavailable"),
        ) from settings_resolution_error


class RuntimeListenerPort(BaseSettings):
    """Validate process-level listener overrides."""

    model_config = SettingsConfigDict(env_prefix="ASTROPHOTO_MCP_", env_ignore_empty=True, frozen=True, hide_input_in_errors=True)

    port: int = Field(default=DEFAULT_MCP_PORT, ge=1, le=MAX_MCP_PORT_NUMBER)

    @field_validator("port", mode="before")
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


class RuntimeMcpSettings(RuntimeListenerPort):
    """Keep listener lifetime independent of the main application."""

    graceful_shutdown_seconds: int = Field(default=5, gt=0)

    @property
    def mcp_listener_authority(self) -> str:
        """Return the local MCP listener host and port."""
        return f"{DEFAULT_MCP_HOST}:{self.port}"

    @property
    def mcp_listener_origin(self) -> str:
        """Return the HTTP origin of the local MCP listener."""
        return f"http://{self.mcp_listener_authority}"

    @property
    def mcp_listener_url(self) -> str:
        """Return the complete URL of the local MCP endpoint."""
        return f"{self.mcp_listener_origin}{DEFAULT_MCP_PATH}"


def load_mcp_settings(listener_port_number: int | None = None) -> RuntimeMcpSettings:
    """Load independently so an invalid listener does not prevent application startup.

    Args:
        listener_port_number: Optional process override for the MCP listener port.
    """
    try:
        return RuntimeMcpSettings() if listener_port_number is None else RuntimeMcpSettings(port=listener_port_number)
    except ValidationError as listener_validation_error:
        raise _build_settings_validation_error("load_mcp_config", listener_validation_error) from listener_validation_error


def _resolve_process_overrides(
    settings_root_directory: Path,
) -> dict[str, str | int]:
    """Resolve only supported process overrides, leaving listener errors isolated.

    Args:
        settings_root_directory: Bootstrap directory that also selects the library when the process overrides data_home.
    """
    process_setting_overrides: dict[str, str | int] = {}
    if os.getenv("ASTROPHOTO_DATA_HOME"):
        process_setting_overrides["data_home"] = str(settings_root_directory)
    if os.getenv("ASTROPHOTO_MCP_PORT"):
        try:
            process_setting_overrides["mcp_port"] = RuntimeListenerPort().port
        except ValidationError:
            process_setting_overrides["mcp_port"] = _INVALID_MCP_PORT_OVERRIDE
    return process_setting_overrides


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
            runtime_app_settings: Validated documents with data_home still pointing to their bootstrap directory.
            http_listener_port: Local HTTP listener port that MCP must not reuse.
            replacement_home_validator: Validator for replacement library roots before persistence.
        """
        self._replacement_home_validator = replacement_home_validator
        self._media_settings_listeners: list[Callable[[RuntimeMediaSettings], None]] = []
        self.preference_document_path = runtime_app_settings.data_home / RUNTIME_PREFERENCES_FILENAME
        self._preference_state_lock = threading.Lock()
        self.http_listener_port = http_listener_port
        self.default_preference_values = RuntimePreferenceSettings(data_home=str(self.preference_document_path.parent))
        self.software_bundle_preferences_by_identifier: dict[str, RuntimeSoftwarePreferences] = {}
        self.external_process_overrides = MappingProxyType(_resolve_process_overrides(runtime_app_settings.data_home))
        self.startup_preference_values = runtime_app_settings.runtime_preference_document.saved_preference_values.model_copy(
            update=dict(self.external_process_overrides)
        )
        self._current_settings_state = runtime_app_settings.model_copy(update={"data_home": Path(self.startup_preference_values.data_home)})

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
            )
            self._current_settings_state = self._current_settings_state.model_copy(
                update={"runtime_preference_document": validated_preference_document}
            )

    def build_preferences_schema(self) -> dict[str, dict]:
        """Describe only the preferences available to the environment page."""
        preference_schema_fields = RuntimePreferenceSettings.model_json_schema()["properties"]
        for preference_field_name, preference_field_schema in preference_schema_fields.items():
            preference_field_schema.update(
                default=getattr(self.default_preference_values, preference_field_name),
                readOnly=preference_field_name in self.external_process_overrides,
                restart=preference_field_name in self.restart_required_field_names,
            )
            if preference_field_name in RuntimePreferenceSettings.allowed_preference_field_values:
                preference_field_schema["enum"] = list(RuntimePreferenceSettings.allowed_preference_field_values[preference_field_name])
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
            preference_field_changes: Requested environment values keyed by field name.
        """
        if (
            not preference_field_changes
            or preference_field_changes.keys() - RuntimePreferenceSettings.model_fields.keys()
            or preference_field_changes.keys() & self.external_process_overrides.keys()
        ):
            raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST)
        current_runtime_settings = self._current_settings_state
        preference_changes_by_name = {
            preference_field_name: (
                getattr(self.default_preference_values, preference_field_name) if requested_field_value is None else requested_field_value
            )
            for preference_field_name, requested_field_value in preference_field_changes.items()
        }
        try:
            candidate_preference_document = current_runtime_settings.runtime_preference_document.apply_preference_changes(
                preference_changes_by_name
            )
            if "mcp_port" in preference_field_changes and candidate_preference_document.mcp.port == self.http_listener_port:
                raise ValueError("HTTP port conflict")
            if "data_home" in preference_field_changes:
                target_data_home_path = Path(candidate_preference_document.application.data_home)
                preference_root_directory = self.preference_document_path.parent
                if target_data_home_path in preference_root_directory.parents or preference_root_directory in target_data_home_path.parents:
                    raise ValueError("Nested configuration directory")
                self._replacement_home_validator(current_runtime_settings.data_home, target_data_home_path)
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
            preference_field_changes: Requested environment values keyed by field name.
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
        if expected_saved_revision != self.current_saved_environment.revision:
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
                self._update_software_preferences(software_bundle_identifier, enabled=is_software_enabled)
            return self.current_saved_environment

    def set_software_executable_path(
        self,
        software_bundle_identifier: str,
        software_executable_path: str | None,
        expected_saved_revision: int,
    ) -> RuntimePreferenceFile:
        """Persist a validated executable path or clear the override with None.

        Args:
            software_bundle_identifier: Installed software bundle key.
            software_executable_path: Absolute executable path, or None to clear it.
            expected_saved_revision: Preference revision required for the commit.
        """
        with self._preference_state_lock:
            self._validate_preference_revision(expected_saved_revision)
            software_bundle_preferences = self.current_saved_environment.software.get(software_bundle_identifier)
            current_executable_path = software_bundle_preferences.path if software_bundle_preferences else None
            if (current_executable_path or None) != software_executable_path:
                self._update_software_preferences(software_bundle_identifier, path=software_executable_path or "")
            return self.current_saved_environment

    def _update_software_preferences(self, software_bundle_identifier: str, **software_field_changes: object) -> None:
        """Replace one entry without losing unloaded bundles or the other software field.

        Args:
            software_bundle_identifier: Software registration to edit.
            software_field_changes: New switch or executable path for that bundle.
        """
        current_preference_document = self.current_saved_environment
        updated_software_preferences = dict(current_preference_document.software)
        saved_software_preferences = updated_software_preferences.get(software_bundle_identifier, RuntimeSoftwarePreferences())
        updated_software_preferences[software_bundle_identifier] = RuntimeSoftwarePreferences.model_validate(
            saved_software_preferences.model_dump() | software_field_changes
        )
        self._commit_preference_snapshot(
            current_preference_document.model_copy(update={"software": MappingProxyType(updated_software_preferences)})
        )

    def _commit_preference_snapshot(self, candidate_preference_document: RuntimePreferenceFile) -> None:
        """Publish after disk success and isolate listener failures from the committed revision.

        Args:
            candidate_preference_document: Validated edits before the next revision is assigned.
        """
        current_runtime_settings = self._current_settings_state
        previous_preference_document = current_runtime_settings.runtime_preference_document
        next_preference_document = candidate_preference_document.model_copy(update={"revision": previous_preference_document.revision + 1})
        next_runtime_settings = current_runtime_settings.model_copy(update={"runtime_preference_document": next_preference_document})
        try:
            save_preference_document(
                self.preference_document_path,
                previous_preference_document,
                next_preference_document,
            )
        except (ValueError, OSError) as preference_write_error:
            raise StartupConfigurationError(diagnostic=OperationFailureEvidence("environment", "write_failed")) from preference_write_error
        self._current_settings_state = next_runtime_settings
        if previous_preference_document.media != next_preference_document.media:
            for media_settings_listener in self._media_settings_listeners:
                try:
                    media_settings_listener(next_runtime_settings.effective_media_settings)
                except Exception:
                    logging.getLogger(__name__).error(
                        "Media settings notification failed at revision %s",
                        next_preference_document.revision,
                    )
