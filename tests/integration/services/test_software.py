"""Exercise preference commits independently of host notification delivery."""

from astrophoto.nodes import (
    ExternalProgramDefinition,
    LocalizedTextValue,
    SoftwareBundleDefinition,
)
from astrophoto.schemas.software import SoftwareEnablementChange, SoftwareProgramPathSaveInput
from astrophoto.services.environment.service import EnvironmentSettingsService
from astrophoto.services.software import SoftwareRegistryService


def test_software_notification_failure_preserves_commit_and_shutdown(tmp_path):
    """Keep both committed revisions even if notification and session retirement fail."""
    initial_program_path = tmp_path / "initial.exe"
    updated_program_path = tmp_path / "updated.exe"
    initial_program_path.touch()
    updated_program_path.touch()
    program_shutdown_attempts = []
    notified_program_change_flags = []

    def notify_unavailable_host(is_program_changed):
        """Record the event before simulating an unavailable host.

        Args:
            is_program_changed: Whether the executable identity changed.
        """
        notified_program_change_flags.append(is_program_changed)
        raise ConnectionError("host unavailable")

    def close_unavailable_session():
        """Fail after receiving the request to retire the previous executable."""
        program_shutdown_attempts.append(True)
        raise RuntimeError("session unavailable")

    external_program_spec = ExternalProgramDefinition(
        "https://example.org/",
        lambda: initial_program_path,
        lambda _: ("ready", "1.0"),
        str,
        program_shutdown_callback=close_unavailable_session,
    )
    installed_software_bundle = SoftwareBundleDefinition(
        "fixture",
        LocalizedTextValue("Fixture", "Fixture"),
        LocalizedTextValue("Probe", "Probe"),
        (),
        external_program_definition=external_program_spec,
    )
    software_registry_service = SoftwareRegistryService(EnvironmentSettingsService(8188, tmp_path))
    software_registry_service.register_software_bundles((installed_software_bundle,), ())
    software_registry_service.software_change_listener = notify_unavailable_host

    program_save_catalog = software_registry_service.save_software_program(
        installed_software_bundle.registered_software_identifier,
        SoftwareProgramPathSaveInput(path=str(updated_program_path), expected_revision=0),
    )
    software_toggle_catalog = software_registry_service.set_software_enabled(
        installed_software_bundle.registered_software_identifier,
        SoftwareEnablementChange(enabled=False, expected_revision=1),
    )

    assert [
        program_save_catalog.preference_document_revision,
        software_toggle_catalog.preference_document_revision,
    ] == [1, 2]
    assert program_shutdown_attempts == [True]
    assert notified_program_change_flags == [True, False]
    reloaded_preference_document = EnvironmentSettingsService(8188, tmp_path).runtime_settings_manager.current_saved_environment
    saved_software_preferences = reloaded_preference_document.software_preferences_by_identifier[
        installed_software_bundle.registered_software_identifier
    ]
    assert saved_software_preferences.executable_file_path == str(updated_program_path)
    assert saved_software_preferences.is_software_enabled is False
