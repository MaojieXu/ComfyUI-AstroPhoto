"""Project settings into the local environment API and inspect library health."""

import os
from pathlib import Path

from sqlalchemy.exc import SQLAlchemyError

from ...core.config import RuntimeSettingsManager
from ...core.config.preferences import RuntimePreferenceFile, RuntimePreferenceSettings
from ...core.errors.exceptions import AstroPhotoError
from ...database.repositories.assets.queries import read_registered_size_bytes
from ...database.repositories.diagnostics import read_database_diagnostics
from ...schemas.environment import EnvironmentDetails, EnvironmentPatch, EnvironmentResult
from ...storage.library.layout import LibraryStorageLayout, can_initialize_library
from ...storage.library.postgres import validate_library_postgres_layout
from ..media.runtime import MediaLibraryService
from .diagnostics import inspect_storage_dependencies, read_storage_capacity


def validate_library_replacement_root(current_library_root: Path, proposed_library_root: Path) -> None:
    """Reject nested or unrecognized libraries before saving a restart preference.

    Args:
        current_library_root: Active library root.
        proposed_library_root: Proposed root, already normalized by settings validation.
    """
    if current_library_root == proposed_library_root:
        return
    if current_library_root in proposed_library_root.parents or proposed_library_root in current_library_root.parents:
        raise ValueError("Nested data directory")
    library_storage_layout = LibraryStorageLayout(proposed_library_root)
    try:
        library_storage_layout.validate_library_storage_volume()
        if not can_initialize_library(library_storage_layout):
            validate_library_postgres_layout(library_storage_layout)
    except (SQLAlchemyError, AstroPhotoError) as library_validation_error:
        raise ValueError("Unavailable library") from library_validation_error
    existing_parent_dir = next(
        (candidate_parent_dir for candidate_parent_dir in proposed_library_root.parents if candidate_parent_dir.exists()), None
    )
    if not existing_parent_dir or not existing_parent_dir.is_dir():
        raise ValueError("Invalid parent directory")


class EnvironmentSettingsService:
    """Bind the library validator and present environment diagnostics."""

    def __init__(self, host_http_port: int, configuration_root_dir: Path | None = None):
        """Load the host before constructing storage or registering software."""
        self.runtime_settings_manager = RuntimeSettingsManager.load_runtime_manager(
            host_http_port,
            configuration_root_directory=configuration_root_dir,
            replacement_home_validator=validate_library_replacement_root,
        )

    def build_environment_snapshot(self, saved_preference_file: RuntimePreferenceFile | None = None) -> EnvironmentResult:
        """Report one revision with saved, external and startup-effective values.

        Args:
            saved_preference_file: Persisted snapshot to describe; defaults to the manager's current snapshot.

        Returns:
            The environment view, including source labels, pending restarts and pixel budget.
        """
        runtime_settings_manager = self.runtime_settings_manager
        saved_preference_file = saved_preference_file or runtime_settings_manager.current_saved_environment
        saved_preference_values = saved_preference_file.saved_preference_values
        resolved_preference_values = saved_preference_values.model_copy(update=dict(runtime_settings_manager.external_process_overrides))
        active_preference_values = resolved_preference_values.model_copy(
            update={
                preference_field_name: getattr(runtime_settings_manager.startup_preference_values, preference_field_name)
                for preference_field_name in runtime_settings_manager.restart_required_field_names
            }
        )
        effective_media_settings = resolved_preference_values.resolve_media_settings(
            runtime_settings_manager.get_runtime_settings().runtime_system_settings.media
        )
        return EnvironmentResult(
            revision=saved_preference_file.revision,
            values=resolved_preference_values,
            defaults=runtime_settings_manager.default_preference_values,
            choices=RuntimePreferenceSettings.allowed_preference_field_values,
            effective=active_preference_values,
            sources={
                preference_field_name: "external"
                if preference_field_name in runtime_settings_manager.external_process_overrides
                else "user"
                if saved_field_value != getattr(runtime_settings_manager.default_preference_values, preference_field_name)
                else "default"
                for preference_field_name, saved_field_value in saved_preference_values
            },
            restart_required=[
                restart_field_name
                for restart_field_name in runtime_settings_manager.restart_required_field_names
                if getattr(resolved_preference_values, restart_field_name) != getattr(active_preference_values, restart_field_name)
            ],
            pixel_limit=min(effective_media_settings.max_decoded_bytes, effective_media_settings.import_pixel_budget_bytes),
        )

    def read_environment_details(self, library_media_runtime: MediaLibraryService | None) -> EnvironmentDetails:
        """Read the current library independently of pending folder changes.

        Args:
            library_media_runtime: Active library runtime when the storage binding is ready.
        """
        library_storage_totals: dict[str, int | bool | None] = {
            "can_open": library_media_runtime is not None and hasattr(os, "startfile"),
            **read_storage_capacity(library_media_runtime.managed_media_paths.library_storage_layout if library_media_runtime else None),
        }
        postgres_server_metrics = None
        if library_media_runtime:
            try:
                with library_media_runtime.database_transaction_manager.open_read_session() as database_read_session:
                    library_storage_totals["registered"] = read_registered_size_bytes(database_read_session)
                    postgres_server_metrics = read_database_diagnostics(database_read_session)
            except (SQLAlchemyError, AstroPhotoError):
                library_storage_totals["registered"] = None
        storage_dependency_report = inspect_storage_dependencies(
            library_media_runtime.managed_media_paths.library_storage_layout if library_media_runtime else None,
            postgres_server_metrics=postgres_server_metrics,
        )
        return EnvironmentDetails(
            **dict(self.build_environment_snapshot()),
            storage=library_storage_totals,
            diagnostics=storage_dependency_report,
            preference_schema=self.runtime_settings_manager.build_preferences_schema(),
        )

    def save_environment_preferences(self, environment_preference_patch: EnvironmentPatch) -> EnvironmentResult:
        """Return the exact revision committed by this request."""
        return self.build_environment_snapshot(
            self.runtime_settings_manager.update_preference_changes(
                environment_preference_patch.changes, environment_preference_patch.expected_revision
            )
        )
