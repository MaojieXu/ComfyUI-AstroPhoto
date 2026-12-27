"""Complete documented TOML files under the same lock used by preference edits."""

import tomllib
from pathlib import Path

from filelock import FileLock, Timeout
from tomlkit import dumps, parse, table
from tomlkit.exceptions import TOMLKitError
from tomlkit.items import InlineTable

from ..errors.catalog import ApplicationErrorCode
from ..errors.exceptions import AstroPhotoError, OperationFailureEvidence, StartupConfigurationError
from ..filesystem import operations as local_filesystem_operations
from ..filesystem.paths import resolve_checked_path
from .preferences import RuntimeMcpPreferences, RuntimePreferenceFile, RuntimeSoftwarePreferences, validate_library_root_relationship
from .system import RuntimeSettingsBase, RuntimeSystemSettings

RUNTIME_SYSTEM_FILENAME = "system.toml"
RUNTIME_PREFERENCES_FILENAME = "preferences.toml"
_RUNTIME_DOCUMENT_MAXIMUM_BYTES = 65_536
_PREFERENCE_DOCUMENT_LOCK_TIMEOUT_SECONDS = 2


def _read_runtime_document(runtime_document_path: Path) -> bytes | None:
    """Read one bounded settings document, distinguishing empty from missing.

    Args:
        runtime_document_path: TOML document path to read within the byte limit.
    """
    try:
        with resolve_checked_path(runtime_document_path).open("rb") as document_binary_stream:
            encoded_document_bytes = document_binary_stream.read(_RUNTIME_DOCUMENT_MAXIMUM_BYTES + 1)
    except FileNotFoundError:
        return None
    if len(encoded_document_bytes) > _RUNTIME_DOCUMENT_MAXIMUM_BYTES:
        raise ValueError("Settings file too large")
    return encoded_document_bytes


def _parse_runtime_document(encoded_document_bytes: bytes | None) -> dict:
    """Parse TOML bytes independently of the formatting-preserving editor."""
    return tomllib.loads((encoded_document_bytes or b"").decode("utf-8-sig"))


def read_preferred_mcp_port(configuration_root_directory: Path) -> int:
    """Read just the listener preference needed before launching a development host.

    Args:
        configuration_root_directory: Development root holding preferences.toml.
    """
    preference_document_bytes = _read_runtime_document(configuration_root_directory / RUNTIME_PREFERENCES_FILENAME)
    saved_preference_sections = _parse_runtime_document(preference_document_bytes)
    return RuntimeMcpPreferences.model_validate(saved_preference_sections.get("mcp", {})).mcp_listener_port


def load_runtime_file_settings(
    configuration_root_directory: Path,
) -> tuple[RuntimeSystemSettings, RuntimePreferenceFile]:
    """Validate both documents before creating files or opening a library.

    Args:
        configuration_root_directory: Directory containing system and preference documents.
    """
    current_document_filename = RUNTIME_SYSTEM_FILENAME
    try:
        validated_system_settings = RuntimeSystemSettings.model_validate(
            _parse_runtime_document(_read_runtime_document(configuration_root_directory / current_document_filename))
        )
        current_document_filename = RUNTIME_PREFERENCES_FILENAME
        validated_preference_document = RuntimePreferenceFile.model_validate(
            _parse_runtime_document(_read_runtime_document(configuration_root_directory / current_document_filename))
        ).complete_preference_document(configuration_root_directory, {})
        validate_library_root_relationship(
            configuration_root_directory, Path(validated_preference_document.runtime_application_preferences.library_root_path)
        )
        return validated_system_settings, validated_preference_document
    except (ValueError, OSError, RecursionError) as configuration_validation_error:
        raise StartupConfigurationError(
            failure_diagnostic_evidence=OperationFailureEvidence("load_config", f"invalid_{Path(current_document_filename).stem}")
        ) from configuration_validation_error


def _complete_runtime_document_fields(
    runtime_document_table,
    declared_field_values: dict,
    settings_model_type: type[RuntimeSettingsBase] | None,
    software_descriptions_by_identifier: dict[str, dict[str, str]] | None = None,
    software_bundle_identifier: str | None = None,
) -> None:
    """Retain user formatting and comments while completing every declared field.

    Args:
        runtime_document_table: Editable TOML document or nested table.
        declared_field_values: Complete validated values keyed by their declared TOML names.
        settings_model_type: Model declaring field descriptions, or None for software tables.
        software_descriptions_by_identifier: Declared descriptions for installed software.
        software_bundle_identifier: Bundle owning the current software table.
    """
    model_fields_by_document_name = {}
    if settings_model_type is not None:
        for declared_field_name, model_field_definition in settings_model_type.model_fields.items():
            document_field_name = settings_model_type.resolve_settings_wire_name(declared_field_name)
            model_fields_by_document_name[document_field_name] = model_field_definition
    for document_field_name, document_field_value in declared_field_values.items():
        if isinstance(document_field_value, dict):
            if document_field_name not in runtime_document_table:
                runtime_document_table[document_field_name] = table()
            if settings_model_type is None:
                nested_model_type = RuntimeSoftwarePreferences
            else:
                nested_model_definition = model_fields_by_document_name.get(document_field_name)
                if nested_model_definition is None:
                    raise ValueError(f"Unknown setting field: {document_field_name}")
                nested_model_type = nested_model_definition.annotation
            _complete_runtime_document_fields(
                runtime_document_table[document_field_name],
                document_field_value,
                None if document_field_name == "software" and settings_model_type is RuntimePreferenceFile else nested_model_type,
                software_descriptions_by_identifier,
                document_field_name if settings_model_type is None else None,
            )
            continue
        if runtime_document_table.get(document_field_name) != document_field_value:
            runtime_document_table[document_field_name] = document_field_value
        document_field_item = (
            runtime_document_table if isinstance(runtime_document_table, InlineTable) else runtime_document_table.item(document_field_name)
        )
        previous_field_comment = document_field_item.trivia.comment
        model_field_definition = model_fields_by_document_name.get(document_field_name)
        field_description_text = model_field_definition.description if model_field_definition is not None else None
        if software_bundle_identifier and not field_description_text:
            field_description_text = (
                (software_descriptions_by_identifier or {}).get(software_bundle_identifier, {}).get(document_field_name)
            )
            if not field_description_text:
                # Leave configuration from an uninstalled bundle untouched.
                continue
        if settings_model_type is None or not field_description_text:
            raise ValueError(f"Missing setting description: {document_field_name}")
        if field_description_text not in previous_field_comment:
            document_field_item.comment(
                f"{previous_field_comment} | {field_description_text}" if previous_field_comment else field_description_text
            )


def _publish_runtime_document(
    runtime_document_path: Path,
    original_document_bytes: bytes | None,
    declared_field_values: dict,
    settings_model_type: type[RuntimeSettingsBase],
    software_descriptions_by_identifier: dict[str, dict[str, str]] | None = None,
) -> None:
    """Skip unchanged files and reject edits made while preparing the replacement.

    Args:
        runtime_document_path: Destination TOML document path.
        original_document_bytes: Bytes observed before editing, or None when absent.
        declared_field_values: Complete validated values to publish.
        settings_model_type: Model used to preserve field descriptions and comments.
        software_descriptions_by_identifier: English hints supplied by registered bundles.
    """
    editable_document_table = parse((original_document_bytes or b"").decode("utf-8-sig"))
    _complete_runtime_document_fields(
        editable_document_table, declared_field_values, settings_model_type, software_descriptions_by_identifier
    )
    serialized_document_bytes = dumps(editable_document_table).encode("utf-8")
    if serialized_document_bytes == original_document_bytes:
        return
    if (
        len(serialized_document_bytes) > _RUNTIME_DOCUMENT_MAXIMUM_BYTES
        or _parse_runtime_document(serialized_document_bytes) != declared_field_values
    ):
        raise ValueError("Invalid settings document")
    if _read_runtime_document(runtime_document_path) != original_document_bytes:
        raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
    local_filesystem_operations.write_atomic_bytes(
        resolve_checked_path(runtime_document_path),
        serialized_document_bytes,
        should_replace_destination=original_document_bytes is not None,
    )


def _create_preference_lock(configuration_root_directory: Path) -> FileLock:
    """Create the settings directory and return a lock acquired by the caller's context manager.

    Args:
        configuration_root_directory: Directory holding the preference document lock.
    """
    resolve_checked_path(configuration_root_directory).mkdir(parents=True, exist_ok=True)
    preference_lock_path = resolve_checked_path(
        configuration_root_directory.with_name(configuration_root_directory.name + ".preferences.lock")
    )
    return FileLock(preference_lock_path, timeout=_PREFERENCE_DOCUMENT_LOCK_TIMEOUT_SECONDS)


def _read_matching_preference_document(
    preference_document_path: Path,
    previous_preference_document: RuntimePreferenceFile,
) -> bytes | None:
    """Check the actual saved sections before filling new bundle defaults.

    Args:
        preference_document_path: On-disk preference document path.
        previous_preference_document: Snapshot expected before this operation.
    """
    original_document_bytes = _read_runtime_document(preference_document_path)
    current_preference_document = RuntimePreferenceFile.model_validate(
        _parse_runtime_document(original_document_bytes)
    ).complete_preference_document(preference_document_path.parent, {})
    if current_preference_document != previous_preference_document:
        raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
    return original_document_bytes


def complete_runtime_document_files(
    configuration_root_directory: Path,
    validated_system_settings: RuntimeSystemSettings,
    previous_preference_document: RuntimePreferenceFile,
    software_bundle_preferences_by_identifier: dict[str, RuntimeSoftwarePreferences],
    software_descriptions_by_identifier: dict[str, dict[str, str]] | None = None,
) -> RuntimePreferenceFile:
    """Complete both validated startup files without advancing the user revision.

    Args:
        configuration_root_directory: Directory containing both startup documents.
        validated_system_settings: Validated system settings expected on disk.
        previous_preference_document: Saved preferences expected on disk.
        software_bundle_preferences_by_identifier: Installed defaults keyed by bundle identifier.
        software_descriptions_by_identifier: Descriptions keyed by software and setting.
    """
    try:
        with _create_preference_lock(configuration_root_directory):
            original_system_document_bytes = _read_runtime_document(configuration_root_directory / RUNTIME_SYSTEM_FILENAME)
            if RuntimeSystemSettings.model_validate(_parse_runtime_document(original_system_document_bytes)) != validated_system_settings:
                raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
            original_preference_document_bytes = _read_matching_preference_document(
                configuration_root_directory / RUNTIME_PREFERENCES_FILENAME, previous_preference_document
            )
            validated_preference_document = previous_preference_document.complete_preference_document(
                configuration_root_directory, software_bundle_preferences_by_identifier
            )
            _publish_runtime_document(
                configuration_root_directory / RUNTIME_SYSTEM_FILENAME,
                original_system_document_bytes,
                validated_system_settings.model_dump(by_alias=True),
                RuntimeSystemSettings,
            )
            _publish_runtime_document(
                configuration_root_directory / RUNTIME_PREFERENCES_FILENAME,
                original_preference_document_bytes,
                validated_preference_document.model_dump(by_alias=True, exclude_none=True),
                RuntimePreferenceFile,
                software_descriptions_by_identifier,
            )
            return validated_preference_document
    except (ValueError, OSError, RecursionError, TOMLKitError) as runtime_document_error:
        raise StartupConfigurationError(
            failure_diagnostic_evidence=OperationFailureEvidence("environment", "create_failed")
        ) from runtime_document_error


def save_preference_document(
    preference_document_path: Path,
    previous_preference_document: RuntimePreferenceFile,
    updated_preference_document: RuntimePreferenceFile,
    software_descriptions_by_identifier: dict[str, dict[str, str]] | None = None,
) -> None:
    """Publish the latest preferences without changing the system document.

    Args:
        preference_document_path: Destination preference document path.
        previous_preference_document: Snapshot expected before this operation.
        updated_preference_document: Validated preference document to publish.
        software_descriptions_by_identifier: Installed bundle descriptions for new fields.
    """
    try:
        with _create_preference_lock(preference_document_path.parent):
            original_document_bytes = _read_matching_preference_document(preference_document_path, previous_preference_document)
            _publish_runtime_document(
                preference_document_path,
                original_document_bytes,
                updated_preference_document.model_dump(by_alias=True, exclude_none=True),
                RuntimePreferenceFile,
                software_descriptions_by_identifier,
            )
    except (RecursionError, TOMLKitError) as document_serialization_error:
        raise ValueError("Invalid preference document") from document_serialization_error
    except Timeout as preference_document_lock_error:
        raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT) from preference_document_lock_error
