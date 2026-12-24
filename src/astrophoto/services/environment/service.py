"""Project settings into the local environment API and inspect library health."""

import os
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from ...core.config import RuntimeSettingsManager
from ...core.config.preferences import RuntimePreferenceFile, RuntimePreferenceSettings
from ...core.errors.exceptions import AstroPhotoError
from ...database.repositories.assets.queries import read_registered_size_bytes
from ...schemas.environment import EnvironmentDetails, EnvironmentPatch, EnvironmentResult
from ...storage.library.layout import LibraryStorageLayout, can_initialize_library
from ...storage.library.postgres import validate_library_postgres_layout
from ..media.runtime import MediaRuntime
from .diagnostics import disk_capacity, inspect_storage


def _check_home(current: Path, target: Path) -> None:
    """Validate layout and identity. Actual storage operations decide write access."""
    if current == target:
        return
    if current in target.parents or target in current.parents:
        raise ValueError("Nested data directory")
    layout = LibraryStorageLayout(target)
    layout.validate_library_storage_volume()
    if not can_initialize_library(layout):
        validate_library_postgres_layout(layout)
    parent = next((p for p in target.parents if p.exists()), None)
    if not parent or not parent.is_dir():
        raise ValueError("Invalid parent directory")


class Environment:
    """Bind the library validator and present environment diagnostics."""

    def __init__(self, http_port: int, root: Path | None = None):
        """Load the host before constructing storage or registering software."""
        self.manager = RuntimeSettingsManager.load_runtime_manager(
            http_port, configuration_root_directory=root, replacement_home_validator=_validate_storage_target
        )

    def snapshot(self, saved: RuntimePreferenceFile | None = None) -> EnvironmentResult:
        """Report one revision with saved, external and startup-effective values.

        Args:
            saved: Persisted snapshot to describe; defaults to the manager's current snapshot.

        Returns:
            The environment view, including source labels, pending restarts and pixel budget.
        """
        manager = self.manager
        saved = saved or manager.current_saved_environment
        saved_preference_values = saved.saved_preference_values
        values = saved_preference_values.model_copy(update=dict(manager.external_process_overrides))
        active = values.model_copy(
            update={key: getattr(manager.startup_preference_values, key) for key in manager.restart_required_field_names}
        )
        media = values.resolve_media_settings(manager.get_runtime_settings().runtime_system_settings.media)
        return EnvironmentResult(
            revision=saved.revision,
            values=values,
            defaults=manager.default_preference_values,
            choices=RuntimePreferenceSettings.allowed_preference_field_values,
            effective=active,
            sources={
                key: "external"
                if key in manager.external_process_overrides
                else "user"
                if value != getattr(manager.default_preference_values, key)
                else "default"
                for key, value in saved_preference_values
            },
            restart_required=[k for k in manager.restart_required_field_names if getattr(values, k) != getattr(active, k)],
            pixel_limit=min(media.max_decoded_bytes, media.import_pixel_budget_bytes),
        )

    def details(self, media: MediaRuntime | None) -> EnvironmentDetails:
        """Read the current library independently of any pending data folder change."""
        storage: dict[str, int | bool | None] = {
            "can_open": media is not None and hasattr(os, "startfile"),
            **disk_capacity(media.files.library_storage_layout if media else None),
        }
        server = None
        if media:
            try:
                with media.database.open_read_session() as session:
                    storage["registered"] = read_registered_size_bytes(session)
                    server = session.execute(
                        text("SELECT current_setting(\x27server_version\x27), pg_database_size(current_database())")
                    ).one()
            except (SQLAlchemyError, AstroPhotoError):
                storage["registered"] = None
        diagnostics = inspect_storage(media.files.library_storage_layout if media else None, server=server)
        return EnvironmentDetails(
            **dict(self.snapshot()), storage=storage, diagnostics=diagnostics, preference_schema=self.manager.build_preferences_schema()
        )

    def save(self, patch: EnvironmentPatch) -> EnvironmentResult:
        """Return the exact revision committed by this request."""
        return self.snapshot(self.manager.update_preference_changes(patch.changes, patch.expected_revision))


def _validate_storage_target(current: Path, target: Path) -> None:
    """Translate storage failures into a rejected preference change."""
    try:
        _check_home(current, target)
    except (SQLAlchemyError, AstroPhotoError) as exc:
        raise ValueError("Unavailable library") from exc
