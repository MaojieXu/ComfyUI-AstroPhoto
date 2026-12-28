"""Project installed SDK registrations into the host's software settings."""

from collections import Counter, defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from threading import RLock

from ..core.config.preferences import RuntimePreferenceFile, RuntimeSoftwarePreferences
from ..core.errors.catalog import ApplicationErrorCode
from ..core.errors.exceptions import AstroPhotoError, OperationFailureEvidence, StartupConfigurationError
from ..core.logging import get_module_logger
from ..core.resource_budget import ExecutionResourceRequest
from ..nodes import (
    ExternalProgramDefinition,
    LocalizedTextValue,
    NodeRegistrationRecord,
    SoftwareBundleDefinition,
    SoftwareSettingDefinition,
)
from ..schemas.software import (
    ExternalProgramInfo,
    SoftwareCatalogResponse,
    SoftwareEnablementChange,
    SoftwareNodeGroupRecord,
    SoftwarePackageRecord,
    SoftwareProductRequest,
    SoftwareProductResponse,
    SoftwareProgramSaveInput,
    SoftwareSettingRecord,
)
from .environment.service import EnvironmentSettingsService
from .resources.manager import RuntimeResourceManager


def _read_program_identity(executable_file_path: Path) -> tuple[int, int, int, int] | None:
    """Read the filesystem identity used to invalidate a replaced executable.

    Args:
        executable_file_path: Absolute path returned by software discovery or manual configuration.

    Returns:
        Device, file number, size in bytes and modification time in nanoseconds, or None if stat fails.
    """
    try:
        program_file_status = executable_file_path.stat()
    except OSError:
        return None
    return program_file_status.st_dev, program_file_status.st_ino, program_file_status.st_size, program_file_status.st_mtime_ns


def _is_program_available(is_bundle_enabled: bool, external_program_info: ExternalProgramInfo | None) -> bool:
    """Require a ready executable only for enabled bundles that use an external program."""
    return is_bundle_enabled and (external_program_info is None or external_program_info.program_availability_status == "ready")


def _resolve_program_settings(
    declared_program_settings: tuple[SoftwareSettingDefinition, ...],
    saved_software_preferences: RuntimeSoftwarePreferences | None,
    requested_setting_changes: dict[str, bool | int] | None = None,
) -> dict[str, bool | int]:
    """Combine declarations and preference edits before publishing any of them.

    Args:
        declared_program_settings: Bundle-owned controls and value constraints.
        saved_software_preferences: Last committed settings before this operation.
        requested_setting_changes: Optional partial update from the detail form.

    Returns:
        All effective runtime settings for the adapter.

    Raises:
        ValueError: An unknown setting or invalid value was supplied.
    """
    setting_values_by_id = {
        program_setting_spec.program_setting_id: program_setting_spec.default_setting_value
        for program_setting_spec in declared_program_settings
    }
    supplied_setting_values = dict(saved_software_preferences.model_extra or {}) if saved_software_preferences else {}
    supplied_setting_values.update(requested_setting_changes or {})
    if supplied_setting_values.keys() - setting_values_by_id.keys():
        raise ValueError("Unknown program setting")
    for program_setting_spec in declared_program_settings:
        program_setting_id = program_setting_spec.program_setting_id
        if program_setting_id in supplied_setting_values:
            program_setting_spec.validate_setting_value(supplied_setting_values[program_setting_id])
    return setting_values_by_id | supplied_setting_values


def _build_program_controls(
    external_program_spec: ExternalProgramDefinition, saved_software_preferences: RuntimeSoftwarePreferences | None
) -> list[SoftwareSettingRecord]:
    """Build the form from a single saved revision and the bundle control order.

    Args:
        external_program_spec: Source of the supported controls.
        saved_software_preferences: Saved overrides for this software identifier.

    Returns:
        Ordered controls with defaults and values for the current revision.
    """
    saved_setting_values = (saved_software_preferences.model_extra or {}) if saved_software_preferences else {}
    return [
        SoftwareSettingRecord(
            id=program_setting_spec.program_setting_id,
            control=program_setting_spec.setting_control_kind,
            title=program_setting_spec.setting_title_text,
            description=program_setting_spec.setting_description_text,
            default=program_setting_spec.default_setting_value,
            value=saved_setting_values.get(program_setting_spec.program_setting_id, program_setting_spec.default_setting_value),
            choices=list(program_setting_spec.choice_option_values),
            min=program_setting_spec.minimum_allowed_value,
            max=program_setting_spec.maximum_allowed_value,
            unit=program_setting_spec.setting_unit_name,
            advanced=program_setting_spec.is_advanced_setting,
        )
        for program_setting_spec in external_program_spec.runtime_setting_definitions
    ]


@dataclass(frozen=True)
class SoftwareProgramSnapshot:
    """Keep a validated executable and its identity together for later use."""

    executable_file_path: Path
    external_program_version: str
    executable_file_identity: tuple[int, int, int, int]

    def is_program_current(self) -> bool:
        """Check whether the validated executable still occupies its original path."""
        return _read_program_identity(self.executable_file_path) == self.executable_file_identity


class SoftwareRegistryService:
    """Bind installed software bundles to preferences and live program identities."""

    def __init__(self, environment_settings_service: EnvironmentSettingsService | None,runtime_resource_manager: RuntimeResourceManager|None=None):
        """Prepare the program registry before host node registration.

        Args:
            environment_settings_service: Settings service or None for a host without persistent preferences.
            runtime_resource_manager: Instance controlling validation and owned software sessions.
        """
        self.environment_settings_service = environment_settings_service
        self.runtime_resource_manager = runtime_resource_manager
        self.software_change_listener: Callable[[bool], None] | None = None
        self.software_items_by_id: dict[str, SoftwarePackageRecord] = {}
        self._external_programs_by_id: dict[str, ExternalProgramDefinition] = {}
        self._validated_programs_by_id: dict[str, SoftwareProgramSnapshot] = {}
        self._program_state_lock = RLock()
        self._product_progress_by_id: dict[str, SoftwareProductResponse] = {}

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
        runtime_settings_manager = self.environment_settings_service.runtime_settings_manager if self.environment_settings_service else None
        registrations_by_software: defaultdict[str, list[NodeRegistrationRecord]] = defaultdict(list)
        for node_registration_entry in registered_node_entries:
            registered_software_id = node_registration_entry.software_bundle_definition.registered_software_identifier
            registrations_by_software[registered_software_id].append(node_registration_entry)
        for software_feature_bundle in installed_software_bundles:
            software_bundle_id = software_feature_bundle.registered_software_identifier
            external_program_spec = software_feature_bundle.external_program_definition
            declared_program_settings = external_program_spec.runtime_setting_definitions if external_program_spec else ()
            software_bundle_preferences = (
                runtime_settings_manager.current_saved_environment.software_preferences_by_identifier.get(software_bundle_id)
                if runtime_settings_manager
                else None
            )
            try:
                effective_program_settings = _resolve_program_settings(declared_program_settings, software_bundle_preferences)
            except ValueError as invalid_program_setting:
                raise StartupConfigurationError(
                    failure_diagnostic_evidence=OperationFailureEvidence("load_config", "invalid_preferences")
                ) from invalid_program_setting
            if runtime_settings_manager:
                runtime_settings_manager.software_bundle_preferences_by_identifier[software_bundle_id] = RuntimeSoftwarePreferences(
                    enabled=software_feature_bundle.is_enabled_by_default,
                    path="" if external_program_spec else None,
                    **{
                        program_setting_spec.program_setting_id: program_setting_spec.default_setting_value
                        for program_setting_spec in declared_program_settings
                    },
                )
                runtime_settings_manager.software_descriptions_by_identifier[software_bundle_id] = {
                    program_setting_spec.program_setting_id: program_setting_spec.setting_description_text.english_text_value
                    for program_setting_spec in declared_program_settings
                }
            # Counts describe declarations. IDs and titles also include generated batch variants.
            declared_counts_by_category = Counter(
                declared_software_node.category_label_text or software_feature_bundle.software_display_name
                for declared_software_node in software_feature_bundle.declared_node_definitions
            )
            registered_node_ids: list[str] = []
            registered_titles_by_category: defaultdict[LocalizedTextValue, list[LocalizedTextValue]] = defaultdict(list)
            for node_registration_entry in registrations_by_software[software_bundle_id]:
                registered_bundle_node = node_registration_entry.declared_node_definition
                registered_node_ids.append(registered_bundle_node.node_type_identifier)
                registered_category_name = registered_bundle_node.category_label_text or software_feature_bundle.software_display_name
                registered_titles_by_category[registered_category_name].append(registered_bundle_node.display_title_text)
            external_program_info = None
            if external_program_spec:
                self._external_programs_by_id[software_bundle_id] = external_program_spec
                if self.runtime_resource_manager and external_program_spec.idle_session_provider:
                    self.runtime_resource_manager.register_idle_session(software_bundle_id,external_program_spec.idle_session_provider)
                configured_program_path = software_bundle_preferences.executable_file_path if software_bundle_preferences else None
                if external_program_spec.apply_settings_callback:
                    external_program_spec.apply_settings_callback(effective_program_settings)
                external_program_info, validated_software_program = self._probe_software_program(
                    software_bundle_id, configured_program_path or None
                )
                if validated_software_program:
                    self._validated_programs_by_id[software_bundle_id] = validated_software_program
            self.software_items_by_id[software_bundle_id] = SoftwarePackageRecord(
                registered_software_identifier=software_bundle_id,
                software_display_name=software_feature_bundle.software_display_name,
                software_description_text=software_feature_bundle.software_description_text,
                is_software_enabled=software_feature_bundle.is_enabled_by_default,
                external_program_info=external_program_info,
                is_program_available=_is_program_available(software_feature_bundle.is_enabled_by_default, external_program_info),
                registered_node_identifiers=registered_node_ids,
                node_group_records=[
                    SoftwareNodeGroupRecord(
                        group_display_name=node_category_name,
                        grouped_node_count=category_node_count,
                        node_title_texts=registered_titles_by_category[node_category_name],
                    )
                    for node_category_name, category_node_count in declared_counts_by_category.items()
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
        if executable_file_path is None:
            candidate_program_path = external_program_spec.program_detection_callback()
        else:
            candidate_program_path = Path(executable_file_path)
            if "\x00" in executable_file_path or not candidate_program_path.is_absolute():
                raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST)
        if candidate_program_path and external_program_spec.validation_memory_bytes and self.runtime_resource_manager:
            try:
                import time
                validation_deadline_seconds = time.monotonic() + 5
                def check_validation_deadline()->None:
                    """Return control to the user if a program probe cannot be admitted."""
                    if time.monotonic() >= validation_deadline_seconds:
                        raise AstroPhotoError(ApplicationErrorCode.RESOURCE_LIMIT_EXCEEDED)
                with self.runtime_resource_manager.open_execution_scope(ExecutionResourceRequest(
                    f"validation:{software_bundle_id}","validation",external_program_spec.validation_memory_bytes,is_process_required=True
                ),check_validation_deadline):
                    program_probe_status,external_program_version=external_program_spec.program_validation_callback(candidate_program_path)
            except AstroPhotoError:
                program_probe_status,external_program_version="invalid",None
        else:
            program_probe_status, external_program_version = (
                external_program_spec.program_validation_callback(candidate_program_path) if candidate_program_path else ("not_found", None)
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
                product_management_kind=external_program_spec.product_management_kind,
            )
        )
        return external_program_info, validated_software_program

    def probe_software_program(self, software_bundle_id: str, executable_file_path: str | None) -> ExternalProgramInfo:
        """Return the public validation result without changing software settings."""
        return self._probe_software_program(software_bundle_id, executable_file_path)[0]

    def run_product_action(self, software_bundle_id: str, product_action_request: SoftwareProductRequest) -> SoftwareProductResponse:
        """Run only the declared management handler against the saved executable.

        Args:
            software_bundle_id: Registered owner of the products.
            product_action_request: Fixed action and optional transient activation code.
        """
        external_program_spec = self._external_programs_by_id.get(software_bundle_id)
        validated_software_program = self._get_current_program(software_bundle_id)
        if not external_program_spec or not external_program_spec.product_management_callback or not validated_software_program:
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        product_action_name = product_action_request.product_action_name
        if product_action_name == "refresh" and external_program_spec.product_management_kind != "models":
            raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST)
        if product_action_name in ("activate", "download", "progress") and external_program_spec.product_management_kind != "licenses":
            raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST)
        if (product_action_name == "activate") != bool(product_action_request.activation_code_text):
            raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST)
        with self._program_state_lock:
            if product_action_name == "progress":
                return self._product_progress_by_id.get(software_bundle_id,SoftwareProductResponse())
            if software_bundle_id in self._product_progress_by_id or not self.runtime_resource_manager:
                raise AstroPhotoError(ApplicationErrorCode.RESOURCE_LIMIT_EXCEEDED)
            self._product_progress_by_id[software_bundle_id] = SoftwareProductResponse()

        def update_model_progress(download_event_record: dict) -> None:
            """Project only model transfer counts from private license events.

            Args:
                download_event_record: One official event.
            """
            if download_event_record.get("topic") == "modelDownload":
                with self._program_state_lock:
                    self._product_progress_by_id[software_bundle_id] = SoftwareProductResponse(
                        received=download_event_record.get("received"), total=download_event_record.get("total")
                    )

        try:
            with self.runtime_resource_manager.open_execution_scope(ExecutionResourceRequest(
                f"products:{software_bundle_id}", "validation",external_program_spec.validation_memory_bytes,
                is_process_required=bool(external_program_spec.validation_memory_bytes)
            )):
                if self._get_current_program(software_bundle_id) != validated_software_program:
                    raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST)
                product_status_record = external_program_spec.product_management_callback(
                    validated_software_program.executable_file_path,product_action_name,product_action_request.activation_code_text,update_model_progress
                )
                return SoftwareProductResponse.model_validate(product_status_record)
        except (OSError,RuntimeError,ValueError,KeyError):
            raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST) from None
        finally:
            with self._program_state_lock:
                self._product_progress_by_id.pop(software_bundle_id,None)

    def shutdown_software_programs(self) -> None:
        """Retire sessions held by installed adapters at host shutdown."""
        for software_bundle_id, external_program_spec in tuple(self._external_programs_by_id.items()):
            if external_program_spec.program_shutdown_callback:
                external_program_spec.program_shutdown_callback()
            del self._external_programs_by_id[software_bundle_id]

    def save_software_program(
        self,
        software_bundle_id: str,
        software_preference_change: SoftwareProgramSaveInput,
    ) -> SoftwareCatalogResponse:
        """Commit a program and its runtime settings before updating the adapter.

        Args:
            software_bundle_id: Registered software bundle identifier.
            software_preference_change: Requested program edits and expected preference revision.
        """
        external_program_spec = self._external_programs_by_id.get(software_bundle_id)
        if not self.environment_settings_service or external_program_spec is None:
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        runtime_settings_manager = self.environment_settings_service.runtime_settings_manager
        has_executable_change = "executable_file_path" in software_preference_change.model_fields_set
        if has_executable_change:
            external_program_info, validated_software_program = self._probe_software_program(
                software_bundle_id, software_preference_change.executable_file_path
            )
            if not validated_software_program:
                raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST)
        with self._program_state_lock:
            saved_software_preferences = runtime_settings_manager.current_saved_environment.software_preferences_by_identifier.get(
                software_bundle_id
            )
            try:
                effective_program_settings = _resolve_program_settings(
                    external_program_spec.runtime_setting_definitions,
                    saved_software_preferences,
                    software_preference_change.setting_changes_by_id,
                )
            except ValueError as invalid_program_setting:
                raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST) from invalid_program_setting
            saved_program_path = saved_software_preferences.executable_file_path if saved_software_preferences else None
            saved_preference_file = runtime_settings_manager.set_software_executable_path(
                software_bundle_id,
                software_preference_change.executable_file_path if has_executable_change else saved_program_path or None,
                software_preference_change.expected_preference_revision,
                program_setting_values=software_preference_change.setting_changes_by_id,
            )
            previous_program_snapshot = self._validated_programs_by_id.get(software_bundle_id)
            is_program_changed = False
            if has_executable_change:
                is_program_changed = previous_program_snapshot != validated_software_program
                self._validated_programs_by_id[software_bundle_id] = validated_software_program
                self.software_items_by_id[software_bundle_id].external_program_info = external_program_info
            if (
                external_program_spec.apply_settings_callback
                and software_preference_change.setting_changes_by_id
                and saved_preference_file.preference_document_revision != software_preference_change.expected_preference_revision
            ):
                external_program_spec.apply_settings_callback(effective_program_settings)
            committed_software_catalog = self.build_software_snapshot(saved_preference_file)
        program_shutdown_callback = external_program_spec.program_shutdown_callback
        if (
            is_program_changed
            or saved_preference_file.preference_document_revision != software_preference_change.expected_preference_revision
        ):
            self._notify_software_change(is_program_changed)
        if previous_program_snapshot and is_program_changed and program_shutdown_callback:
            try:
                program_shutdown_callback()
            except Exception as program_shutdown_error:
                get_module_logger("astrophoto.session").error("software.program_shutdown_failed", error=program_shutdown_error)
        return committed_software_catalog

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

    def _get_current_program(self, software_bundle_id: str) -> SoftwareProgramSnapshot | None:
        """Recheck the saved executable identity each time a node depends on it.

        Args:
            software_bundle_id: Registered software that owns the executable.

        Returns:
            The validated snapshot, or None when absent or stale.
        """
        validated_software_program = self._validated_programs_by_id.get(software_bundle_id)
        if validated_software_program and validated_software_program.is_program_current():
            return validated_software_program
        return None

    def get_software_program(self, software_feature_bundle: SoftwareBundleDefinition) -> SoftwareProgramSnapshot | None:
        """Require a current executable for external bundles before execution.

        Args:
            software_feature_bundle: Software that owns the requested node.
        """
        if not software_feature_bundle.external_program_definition:
            return None
        validated_software_program = self._get_current_program(software_feature_bundle.registered_software_identifier)
        if validated_software_program is None:
            raise RuntimeError(f"Check {software_feature_bundle.software_display_name.english_text_value} in Settings > Software")
        return validated_software_program

    def is_software_enabled(self, software_feature_bundle: SoftwareBundleDefinition) -> bool:
        """Check executable identity and the saved software switch.

        Args:
            software_feature_bundle: Bundle whose nodes would execute.
        """
        software_bundle_id = software_feature_bundle.registered_software_identifier
        if software_feature_bundle.external_program_definition and self._get_current_program(software_bundle_id) is None:
            return False
        if self.environment_settings_service and software_bundle_id in self.software_items_by_id:
            return self.environment_settings_service.runtime_settings_manager.current_saved_environment.is_software_enabled(
                software_bundle_id,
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
            software_list_entries: list[SoftwarePackageRecord] = []
            for registered_software_item in self.software_items_by_id.values():
                software_bundle_id = registered_software_item.registered_software_identifier
                is_bundle_enabled = saved_preference_file.is_software_enabled(
                    software_bundle_id, registered_software_item.is_software_enabled
                )
                external_program_info = registered_software_item.external_program_info
                external_program_spec = self._external_programs_by_id.get(software_bundle_id)
                if (
                    external_program_info
                    and external_program_info.program_availability_status == "ready"
                    and not self._validated_programs_by_id[software_bundle_id].is_program_current()
                ):
                    external_program_info = external_program_info.model_copy(
                        update={"program_availability_status": "invalid", "program_version_text": None}
                    )
                software_list_entries.append(
                    registered_software_item.model_copy(
                        update={
                            "is_software_enabled": is_bundle_enabled,
                            "is_program_available": _is_program_available(is_bundle_enabled, external_program_info),
                            "external_program_info": external_program_info,
                            "program_setting_records": _build_program_controls(
                                external_program_spec, saved_preference_file.software_preferences_by_identifier.get(software_bundle_id)
                            )
                            if external_program_spec
                            else [],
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
