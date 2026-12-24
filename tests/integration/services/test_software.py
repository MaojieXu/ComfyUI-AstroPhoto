"""Exercise preference commits independently of host notification delivery."""

from astrophoto.nodes import ExternalProgram, SoftwareBundle, Text
from astrophoto.schemas.software import SaveProgram, Toggle
from astrophoto.services.environment.service import EnvironmentSettingsService
from astrophoto.services.software import SoftwareRegistryService


def test_software_notification_failure_preserves_commit_and_shutdown(tmp_path, monkeypatch):
    """Keep both committed revisions even if notification and session retirement fail."""
    initial_program_path = tmp_path / "initial.exe"
    updated_program_path = tmp_path / "updated.exe"
    initial_program_path.touch()
    updated_program_path.touch()
    retired_program_calls = []
    delivered_program_changes = []

    def notify_unavailable_host(is_program_changed):
        """Record the event before simulating an unavailable host.

        Args:
            is_program_changed: Whether the executable identity changed.
        """
        delivered_program_changes.append(is_program_changed)
        raise ConnectionError("host unavailable")

    def close_unavailable_session():
        """Fail after receiving the request to retire the previous executable."""
        retired_program_calls.append(True)
        raise RuntimeError("session unavailable")

    external_program_spec = ExternalProgram(
        "https://example.org/", lambda: initial_program_path, lambda _: ("ready", "1.0"), str, shutdown=close_unavailable_session
    )
    installed_software_bundle = SoftwareBundle(
        "fixture", Text("Fixture", "Fixture"), Text("Probe", "Probe"), (), external=external_program_spec
    )
    software_registry_service = SoftwareRegistryService(EnvironmentSettingsService(8188, tmp_path))
    software_registry_service.register_software_bundles((installed_software_bundle,), ())
    software_registry_service.software_change_listener = notify_unavailable_host

    program_save_result = software_registry_service.save_software_program(
        installed_software_bundle.id, SaveProgram(path=str(updated_program_path), expected_revision=0)
    )
    software_toggle_result = software_registry_service.set_software_enabled(
        installed_software_bundle.id, Toggle(enabled=False, expected_revision=1)
    )

    assert [program_save_result.revision, software_toggle_result.revision] == [1, 2]
    assert retired_program_calls == [True]
    assert delivered_program_changes == [True, False]
    saved_software_preferences = EnvironmentSettingsService(8188, tmp_path).runtime_settings_manager.current_saved_environment.software[
        installed_software_bundle.id
    ]
    assert saved_software_preferences.path == str(updated_program_path)
    assert saved_software_preferences.enabled is False
