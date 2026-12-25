"""Project installed SDK registrations into the host's software settings."""

from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from threading import RLock

from ..core.config.preferences import RuntimePreferenceFile, RuntimeSoftwarePreferences
from ..core.errors.catalog import ApplicationErrorCode
from ..core.errors.exceptions import AstroPhotoError
from ..core.logging import get_module_logger
from ..nodes import ExternalProgramDefinition, NodeRegistrationRecord, SoftwareBundleDefinition
from ..schemas.software import (
    ExternalProgramInfo,
    SoftwareCatalogResponse,
    SoftwareEnablementChange,
    SoftwareNodeGroupRecord,
    SoftwarePackageRecord,
    SoftwareProgramPathSaveInput,
)
from .environment.service import EnvironmentSettingsService


def _read_program_identity(executable_file_path: Path) -> tuple[int, ...] | None:
    """Read the filesystem identity used to invalidate a replaced executable.

    Args:
        executable_file_path: Absolute path returned by software discovery or manual configuration.
    """
    try:
        program_file_status = executable_file_path.stat()
    except OSError:
        return None
    return program_file_status.st_dev, program_file_status.st_ino, program_file_status.st_size, program_file_status.st_mtime_ns


@dataclass(frozen=True)
class SoftwareProgramSnapshot:
    """Keep a validated executable and its identity together for later use."""

    executable_file_path: Path
    external_program_version: str
    executable_file_identity: tuple[int, ...]

    def is_program_current(self) -> bool:
        """Check whether the validated executable still occupies its original path."""
        return _read_program_identity(self.executable_file_path) == self.executable_file_identity


class SoftwareRegistryService:
    """Bind installed software bundles to preferences and live program identities."""

    def __init__(self, environment_settings_service: EnvironmentSettingsService | None):
        """Prepare the program registry before host node registration.

        Args:
            environment_settings_service: Settings service or None for a host without persistent preferences.
        """
        self.environment_settings_service = environment_settings_service
        self.software_change_listener: Callable[[bool], None] | None = None
        self.software_items_by_id: dict[str, SoftwarePackageRecord] = {}
        self._external_programs_by_id: dict[str, ExternalProgramDefinition] = {}
        self._validated_programs_by_id: dict[str, SoftwareProgramSnapshot] = {}
        self._program_state_lock = RLock()

    def register_software_bundles(
        self,
        installed_software_bundles: tuple[SoftwareBundleDefinition, ...],
        registered_node_entries: tuple[NodeRegistrationRecord, ...],
    ) -> None:
        """Expose installed defaults to both the UI and the TOML writer.

        Args:
            installed_software_bundles: Discovered software definitions.
            registered_node_entries: Nodes accepted by the host registration pass.
        """
        for software_feature_bundle in installed_software_bundles:
            if self.environment_settings_service:
                self.environment_settings_service.runtime_settings_manager.software_bundle_preferences_by_identifier[
                    software_feature_bundle.registered_software_identifier
                ] = RuntimeSoftwarePreferences(
                    enabled=software_feature_bundle.is_enabled_by_default,
                    path="" if software_feature_bundle.external_program_definition else None,
                )
            node_counts_by_group = Counter(
                declared_software_node.category_label_text
                or software_feature_bundle.software_display_name
                for declared_software_node in software_feature_bundle.declared_node_definitions
            )
            registered_bundle_nodes = [
                node_registration_entry.declared_node_definition
                for node_registration_entry in registered_node_entries
                if node_registration_entry.software_bundle_definition is software_feature_bundle
            ]
            external_program_info = None
            if software_feature_bundle.external_program_definition:
                self._external_programs_by_id[
                    software_feature_bundle.registered_software_identifier
                ] = software_feature_bundle.external_program_definition
                software_bundle_preferences = (
                    self.environment_settings_service.runtime_settings_manager.current_saved_environment.software_preferences_by_identifier.get(
                        software_feature_bundle.registered_software_identifier
                    )
                    if self.environment_settings_service
                    else None
                )
                executable_file_path = (
                    software_bundle_preferences.executable_file_path or None
                ) if software_bundle_preferences else None
                external_program_info, validated_software_program = self._probe_software_program(
                    software_feature_bundle.registered_software_identifier,
                    executable_file_path,
                )
                if validated_software_program:
                    self._validated_programs_by_id[
                        software_feature_bundle.registered_software_identifier
                    ] = validated_software_program
            self.software_items_by_id[
                software_feature_bundle.registered_software_identifier
            ] = SoftwarePackageRecord(
                registered_software_identifier=software_feature_bundle.registered_software_identifier,
                software_display_name=software_feature_bundle.software_display_name,
                software_description_text=software_feature_bundle.software_description_text,
                is_software_enabled=software_feature_bundle.is_enabled_by_default,
                external_program_info=external_program_info,
                is_program_available=software_feature_bundle.is_enabled_by_default
                and (not external_program_info or external_program_info.program_availability_status == "ready"),
                registered_node_identifiers=[
                    declared_software_node.node_type_identifier
                    for declared_software_node in registered_bundle_nodes
                ],
                node_group_records=[
                    SoftwareNodeGroupRecord(
                        group_display_name=node_category_name,
                        grouped_node_count=category_node_count,
                        node_title_texts=[
                            registered_bundle_node.display_title_text
                            for registered_bundle_node in registered_bundle_nodes
                            if (
                                registered_bundle_node.category_label_text
                                or software_feature_bundle.software_display_name
                            )
                            == node_category_name
                        ],
                    )
                    for node_category_name, category_node_count in node_counts_by_group.items()
                ],
            )

    def _probe_software_program(
        self, software_bundle_id: str, executable_file_path: str | None
    ) -> tuple[ExternalProgramInfo, SoftwareProgramSnapshot | None]:
        """Resolve and validate one candidate without publishing it.

        Args:
            software_bundle_id: Registered bundle identifier.
            executable_file_path: Manual executable path or None for automatic detection.
        """
        external_program_spec = self._external_programs_by_id.get(software_bundle_id)
        if not external_program_spec:
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        if executable_file_path is not None and ("\x00" in executable_file_path or not Path(executable_file_path).is_absolute()):
            raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST)
        candidate_program_path = (
            Path(executable_file_path)
            if executable_file_path
            else external_program_spec.program_detection_callback()
        )
        program_probe_status, external_program_version = (
            external_program_spec.program_validation_callback(candidate_program_path)
            if candidate_program_path
            else ("not_found", None)
        )
        validated_software_program = None
        if candidate_program_path and program_probe_status == "ready" and external_program_version:
            probed_file_identity = _read_program_identity(candidate_program_path)
            if probed_file_identity:
                validated_software_program = SoftwareProgramSnapshot(candidate_program_path, external_program_version, probed_file_identity)
            else:
                program_probe_status = "not_found"
        external_program_info = ExternalProgramInfo.model_validate(
            dict(
                executable_file_path=str(candidate_program_path) if candidate_program_path else None,
                configuration_source_kind="manual" if executable_file_path else "automatic",
                program_version_text=external_program_version,
                program_availability_status=program_probe_status,
                download_location_url=external_program_spec.download_location_url,
            )
        )
        return external_program_info, validated_software_program

    def probe_software_program(self, software_bundle_id: str, executable_file_path: str | None) -> ExternalProgramInfo:
        """Return the public validation result without changing software settings."""
        return self._probe_software_program(software_bundle_id, executable_file_path)[0]

    def shutdown_software_programs(self) -> None:
        """Retire sessions held by installed adapters at host shutdown."""
        for external_program_spec in self._external_programs_by_id.values():
            if external_program_spec.program_shutdown_callback:
                external_program_spec.program_shutdown_callback()

    def save_software_program(
        self,
        software_bundle_id: str,
        software_preference_change: SoftwareProgramPathSaveInput,
    ) -> SoftwareCatalogResponse:
        """Validate and persist an executable before retiring the previous program.

        Args:
            software_bundle_id: Registered software bundle identifier.
            software_preference_change: Requested path and expected preference revision.
        """
        if not self.environment_settings_service:
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        external_program_info, validated_software_program = self._probe_software_program(
            software_bundle_id, software_preference_change.executable_file_path
        )
        if not validated_software_program:
            raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST)
        with self._program_state_lock:
            saved_preference_file = self.environment_settings_service.runtime_settings_manager.set_software_executable_path(
                software_bundle_id,
                software_preference_change.executable_file_path,
                software_preference_change.expected_preference_revision,
            )
            previous_program_snapshot = self._validated_programs_by_id.get(software_bundle_id)
            is_program_changed = previous_program_snapshot != validated_software_program
            self._validated_programs_by_id[software_bundle_id] = validated_software_program
            self.software_items_by_id[software_bundle_id].external_program_info = external_program_info
            committed_software_list = self.build_software_snapshot(saved_preference_file)
        program_shutdown_callback = self._external_programs_by_id[
            software_bundle_id
        ].program_shutdown_callback
        if (
            is_program_changed
            or saved_preference_file.preference_document_revision
            != software_preference_change.expected_preference_revision
        ):
            self._notify_software_change(is_program_changed)
        if previous_program_snapshot and is_program_changed and program_shutdown_callback:
            try:
                program_shutdown_callback()
            except Exception as program_shutdown_error:
                get_module_logger("astrophoto.session").error("software.program_shutdown_failed", error=program_shutdown_error)
        return committed_software_list

    def _notify_software_change(self, is_program_changed: bool) -> None:
        """Deliver an invalidation after commit without changing the persistence outcome.

        Args:
            is_program_changed: Whether previews must discard the previous executable.
        """
        if self.software_change_listener:
            try:
                self.software_change_listener(is_program_changed)
            except Exception as notification_delivery_error:
                get_module_logger("astrophoto.session").error("software.notification_failed", error=notification_delivery_error)

    def get_software_program(self, software_feature_bundle: SoftwareBundleDefinition) -> SoftwareProgramSnapshot | None:
        """Require a current executable for external bundles before execution.

        Args:
            software_feature_bundle: Software that owns the requested node.
        """
        if not software_feature_bundle.external_program_definition:
            return None
        validated_software_program = self._validated_programs_by_id.get(
            software_feature_bundle.registered_software_identifier
        )
        if not validated_software_program or not validated_software_program.is_program_current():
            raise RuntimeError(
                f"Check {software_feature_bundle.software_display_name.english_text_value} in Settings > Software"
            )
        return validated_software_program

    def is_software_enabled(self, software_feature_bundle: SoftwareBundleDefinition) -> bool:
        """Check executable identity and the saved software switch.

        Args:
            software_feature_bundle: Bundle whose nodes would execute.
        """
        if software_feature_bundle.external_program_definition:
            validated_software_program = self._validated_programs_by_id.get(
                software_feature_bundle.registered_software_identifier
            )
            if not validated_software_program or not validated_software_program.is_program_current():
                return False
        if (
            self.environment_settings_service
            and software_feature_bundle.registered_software_identifier in self.software_items_by_id
        ):
            return self.environment_settings_service.runtime_settings_manager.current_saved_environment.is_software_enabled(
                software_feature_bundle.registered_software_identifier,
                software_feature_bundle.is_enabled_by_default,
            )
        return software_feature_bundle.is_enabled_by_default

    def build_software_snapshot(self, saved_preference_file: RuntimePreferenceFile | None = None) -> SoftwareCatalogResponse:
        """Combine one saved revision with current executable availability.

        Args:
            saved_preference_file: Committed preference revision, or the most recent one if omitted.
        """
        with self._program_state_lock:
            saved_preference_file = saved_preference_file or (
                self.environment_settings_service.runtime_settings_manager.current_saved_environment
                if self.environment_settings_service
                else RuntimePreferenceFile()
            )
            software_list_entries = []
            for registered_software_item in self.software_items_by_id.values():
                is_bundle_enabled = saved_preference_file.is_software_enabled(
                    registered_software_item.registered_software_identifier,
                    registered_software_item.is_software_enabled,
                )
                external_program_info = registered_software_item.external_program_info
                if (
                    external_program_info
                    and external_program_info.program_availability_status == "ready"
                    and not self._validated_programs_by_id[
                        registered_software_item.registered_software_identifier
                    ].is_program_current()
                ):
                    external_program_info = external_program_info.model_copy(
                        update={"program_availability_status": "invalid", "program_version_text": None}
                    )
                is_program_available = is_bundle_enabled and (
                    not external_program_info or external_program_info.program_availability_status == "ready"
                )
                software_list_entries.append(
                    registered_software_item.model_copy(
                        update={
                            "is_software_enabled": is_bundle_enabled,
                            "is_program_available": is_program_available,
                            "external_program_info": external_program_info,
                        }
                    )
                )
            return SoftwareCatalogResponse(
                preference_document_revision=saved_preference_file.preference_document_revision,
                software_package_records=software_list_entries,
            )

    def set_software_enabled(
        self,
        software_bundle_id: str,
        software_preference_change: SoftwareEnablementChange,
    ) -> SoftwareCatalogResponse:
        """Persist one software switch and notify the host after a revision change.

        Args:
            software_bundle_id: Registered software bundle identifier.
            software_preference_change: Requested enabled state and expected preference revision.
        """
        if software_bundle_id not in self.software_items_by_id or not self.environment_settings_service:
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        saved_preference_file = self.environment_settings_service.runtime_settings_manager.set_software_enabled_state(
            software_bundle_id,
            software_preference_change.is_software_enabled,
            self.software_items_by_id[software_bundle_id].is_software_enabled,
            software_preference_change.expected_preference_revision,
        )
        if saved_preference_file.preference_document_revision != software_preference_change.expected_preference_revision:
            self._notify_software_change(False)
        return self.build_software_snapshot(saved_preference_file)
