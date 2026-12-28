"""Check private worker settings without opening the desktop application."""

import os
from unittest.mock import patch

import pytest

from astrophoto_software.pixinsight.adapter import session
from astrophoto_software.pixinsight.bundle import PIXINSIGHT_SOFTWARE_BUNDLE


@pytest.mark.skipif(os.name != "nt", reason="Windows startup flags")
def test_worker_configuration_applies_on_next_request(tmp_path):
    """Keep the current process stable and use committed settings for its replacement."""
    external_program_spec = PIXINSIGHT_SOFTWARE_BUNDLE.external_program_definition
    worker_session_manager = session.PixInsightSessionManager()
    worker_executable_path = tmp_path / "PixInsight.exe"
    default_settings_by_id = {
        program_setting_spec.program_setting_id: program_setting_spec.default_setting_value
        for program_setting_spec in external_program_spec.runtime_setting_definitions
    }
    worker_session_manager.apply_runtime_settings(default_settings_by_id)
    with (
        patch.object(session, "os") as worker_operating_system,
        patch.object(session, "start_managed_process") as launch_worker_process,
        patch.object(session.threading, "Timer") as schedule_worker_shutdown,
        patch.object(session.PixInsightProcessSession, "_read_worker_receipt") as read_worker_receipt,
    ):
        worker_operating_system.environ = {"QT_QPA_PLATFORM": "windows"}
        launch_worker_process.return_value.managed_process_id = 42
        launch_worker_process.return_value.read_exit_status.return_value = None
        read_worker_receipt.side_effect = [
            {"available": True},
            {"number": 1, "ok": True},
            {"available": True},
            {"number": 1, "ok": True},
        ]
        try:
            worker_session_manager.run_pixinsight_request(worker_executable_path, {}, lambda: None)
            assert launch_worker_process.call_args.args[0].process_environment_values["QT_QPA_PLATFORM"] == "offscreen"
            assert worker_operating_system.environ == {"QT_QPA_PLATFORM": "windows"}
            assert schedule_worker_shutdown.call_args.args[0] == 60
            worker_session_manager.apply_runtime_settings(
                {
                    "background_enabled": False,
                    "idle_timeout_seconds": 300,
                    "startup_timeout_seconds": 10,
                    "operation_timeout_seconds": 120,
                }
            )
            assert launch_worker_process.call_count == 1
            worker_session_manager.run_pixinsight_request(worker_executable_path, {}, lambda: None)
            assert launch_worker_process.call_count == 2
            assert "QT_QPA_PLATFORM" not in launch_worker_process.call_args.args[0].process_environment_values
            assert not launch_worker_process.call_args.args[0].is_window_hidden
            assert schedule_worker_shutdown.call_args.args[0] == 300
            assert [receipt_read_call.args[1] for receipt_read_call in read_worker_receipt.call_args_list] == [90, 300, 10, 120]
        finally:
            worker_session_manager.shutdown_pixinsight_session()
