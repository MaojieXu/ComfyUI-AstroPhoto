"""Verify the Windows filesystem boundary and non-Windows refusal paths."""

import builtins
import runpy
import sys
from pathlib import Path
from types import ModuleType
from unittest.mock import Mock

import pytest

from astrophoto.core.filesystem import local_filesystem_driver, operations


def test_non_windows_rename_noreplace_refuses_without_overwriting(tmp_path, monkeypatch):
    """Refuse non-replacing publication when Windows rename semantics are unavailable."""
    source_file_path = tmp_path / "source"
    target_file_path = tmp_path / "target"
    source_file_path.write_bytes(b"new")
    target_file_path.write_bytes(b"existing")
    monkeypatch.setattr(local_filesystem_driver, "is_windows_platform", lambda: False)

    with pytest.raises(NotImplementedError, match="Windows"):
        operations.rename_without_replacement(source_file_path, target_file_path)

    assert source_file_path.read_bytes() == b"new"
    assert target_file_path.read_bytes() == b"existing"


def test_non_windows_atomic_create_preserves_target_and_cleans_stage(tmp_path, monkeypatch):
    """Leave the destination untouched and remove the unpublished temporary file."""
    target_document_path = tmp_path / "state.json"
    target_document_path.write_bytes(b"existing")
    monkeypatch.setattr(local_filesystem_driver, "is_windows_platform", lambda: False)

    with pytest.raises(NotImplementedError, match="Windows"):
        operations.write_atomic_bytes(
            target_document_path,
            b"replacement",
            should_replace_destination=False,
        )

    assert target_document_path.read_bytes() == b"existing"
    assert list(tmp_path.iterdir()) == [target_document_path]


def test_non_windows_retry_does_not_classify_winerror_without_capability(monkeypatch):
    """Do not apply Windows sharing-error retries when native semantics are unavailable."""
    windows_permission_error = PermissionError("locked")
    windows_permission_error.winerror = 32
    failing_file_operation = Mock(side_effect=windows_permission_error)
    monkeypatch.setattr(local_filesystem_driver, "is_windows_platform", lambda: False)

    with pytest.raises(PermissionError):
        operations.retry_file_operation(failing_file_operation)

    failing_file_operation.assert_called_once()


def test_windows_exclusive_probe_uses_zero_share_mode_and_closes_handle(tmp_path, monkeypatch):
    """Open an exclusive read probe and release its native handle before returning."""
    session_log_path = tmp_path / "session.jsonl"
    session_log_path.touch()
    opened_native_handle = object()
    native_handle_api = ModuleType("_winapi")
    native_handle_api.GENERIC_READ = 1
    native_handle_api.OPEN_EXISTING = 3
    native_handle_api.CreateFile = Mock(return_value=opened_native_handle)
    native_handle_api.CloseHandle = Mock()
    monkeypatch.setitem(sys.modules, "_winapi", native_handle_api)
    monkeypatch.setattr(local_filesystem_driver, "is_windows_platform", lambda: True)

    local_filesystem_driver.probe_exclusive_file(session_log_path)

    native_handle_api.CreateFile.assert_called_once_with(
        str(session_log_path),
        native_handle_api.GENERIC_READ,
        0,
        0,
        native_handle_api.OPEN_EXISTING,
        0,
        0,
    )
    native_handle_api.CloseHandle.assert_called_once_with(opened_native_handle)


def test_non_windows_exclusive_probe_does_not_load_handle_api(tmp_path, monkeypatch):
    """Reject exclusive probing before touching native Windows handle APIs."""
    native_handle_api = ModuleType("_winapi")
    native_handle_api.CreateFile = Mock(side_effect=AssertionError("must not probe"))
    monkeypatch.setitem(sys.modules, "_winapi", native_handle_api)
    monkeypatch.setattr(local_filesystem_driver, "is_windows_platform", lambda: False)

    with pytest.raises(NotImplementedError, match="Windows"):
        local_filesystem_driver.probe_exclusive_file(tmp_path / "session.jsonl")

    native_handle_api.CreateFile.assert_not_called()


def test_windows_adapter_loads_without_requesting_native_handles(monkeypatch):
    original_import_callable = builtins.__import__

    def validate_native_handle_import(
        imported_module_name,
        *positional_import_arguments,
        **import_keyword_arguments,
    ):
        """Fail if loading the adapter requests the native handle API.

        Args:
            imported_module_name: Module requested by the import statement.
            positional_import_arguments: Positional arguments passed to the original import.
            import_keyword_arguments: Keyword arguments passed to the original import.
        """
        if imported_module_name == "_winapi":
            pytest.fail("Native handles must be loaded only when probing a file")
        return original_import_callable(
            imported_module_name,
            *positional_import_arguments,
            **import_keyword_arguments,
        )

    monkeypatch.setattr(builtins, "__import__", validate_native_handle_import)
    loaded_adapter_namespace = runpy.run_path(str(Path(local_filesystem_driver.__file__)))
    assert callable(loaded_adapter_namespace["probe_exclusive_file"])
