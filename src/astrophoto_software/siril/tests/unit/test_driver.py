"""Validate Siril CLI discovery, session execution, and no-overwrite publication."""

from __future__ import annotations

import errno
import os
import shutil
import subprocess
from collections.abc import Callable
from functools import partial
from pathlib import Path
from unittest.mock import Mock

import numpy
import pytest
from astropy.io import fits

from astrophoto_software.siril.adapter import driver, session


class CancelledOperationError(Exception):
    """Signal cancellation requested by the operation callback."""


@pytest.mark.parametrize("windows_error_code", [32, 5])
def test_workspace_retries_only_sharing_violations(
    tmp_path, monkeypatch, windows_error_code
):
    """Retry workspace removal only for sharing violations and propagate others."""
    from astrophoto_software.siril.adapter import workspace

    original_remove_tree = shutil.rmtree
    recorded_remove_attempts = []
    workspace_directory_path = tmp_path / "work"
    workspace_directory_path.mkdir()

    def remove_workspace_directory(candidate_workspace_directory):
        """Record one removal attempt and fail the first attempt when requested.

        Args:
            candidate_workspace_directory: Directory path passed by the retry helper.
        """
        recorded_remove_attempts.append(candidate_workspace_directory)
        if len(recorded_remove_attempts) == 1:
            workspace_permission_error = PermissionError("busy")
            workspace_permission_error.winerror = windows_error_code
            raise workspace_permission_error
        original_remove_tree(candidate_workspace_directory)

    monkeypatch.setattr(shutil, "rmtree", remove_workspace_directory)
    if windows_error_code == 32:
        workspace.remove_workspace_directory(workspace_directory_path)
        assert recorded_remove_attempts == [
            workspace_directory_path,
            workspace_directory_path,
        ]
        assert not workspace_directory_path.exists()
    else:
        with pytest.raises(PermissionError):
            workspace.remove_workspace_directory(workspace_directory_path)
        assert recorded_remove_attempts == [workspace_directory_path]


class RecordingSirilSession:
    """Record shared Siril session calls and optionally stage generated outputs."""

    def __init__(self) -> None:
        """Initialize empty recording buffers for session interactions."""
        self.isolated_environment_paths: list[Path] = []
        self.recorded_command_calls: list[
            tuple[Path, tuple[str, ...], Callable[[], None], float]
        ] = []
        self.staged_result_stems: list[Path] = []
        self.result_writer_callback: Callable[[Path], object] | None = _write_float_fits

    def build_isolated_siril_environment(
        self, workspace_directory_path: Path
    ) -> dict[str, str]:
        """Record the requested workspace and return a minimal fake environment.

        Args:
            workspace_directory_path: Isolated workspace path requested by validation.

        Returns:
            Minimal environment mapping identifying the fake session.
        """
        self.isolated_environment_paths.append(workspace_directory_path)
        return {"HOME": str(workspace_directory_path), "FROM_SESSION": "1"}

    def run_siril_commands(
        self,
        executable_filesystem_path: Path,
        siril_command_lines: tuple[str, ...],
        *,
        cancellation_check_callback: Callable[[], None],
        operation_timeout_seconds: float,
    ) -> None:
        """Record one command batch and invoke the optional staged-output callback.

        Args:
            executable_filesystem_path: Executable path requested for the batch.
            siril_command_lines: Ordered Siril command lines to execute.
            cancellation_check_callback: Cancellation callback passed to the batch.
            operation_timeout_seconds: Timeout budget requested for the batch.
        """
        self.recorded_command_calls.append(
            (
                executable_filesystem_path,
                siril_command_lines,
                cancellation_check_callback,
                operation_timeout_seconds,
            )
        )
        staged_result_stem = _extract_result_stem(siril_command_lines)
        assert staged_result_stem.parent.is_dir()
        assert not staged_result_stem.exists()
        self.staged_result_stems.append(staged_result_stem)
        if self.result_writer_callback is not None:
            self.result_writer_callback(staged_result_stem.with_suffix(".fit"))

    def assert_single_workspace_removed(self) -> None:
        """Check that one session ran and released its task directory."""
        (staged_result_stem,) = self.staged_result_stems
        assert not staged_result_stem.parent.exists()


@pytest.fixture
def recording_siril_session(monkeypatch):
    """Patch shared session entry points with a recording fake session.

    Args:
        monkeypatch: Pytest fixture used to replace module-level session functions.
    """
    recording_fake_session = RecordingSirilSession()
    monkeypatch.setattr(
        session, "run_siril_commands", recording_fake_session.run_siril_commands
    )
    monkeypatch.setattr(
        session,
        "build_isolated_siril_environment",
        recording_fake_session.build_isolated_siril_environment,
    )
    return recording_fake_session


def _write_float_fits(output_file_path: Path) -> None:
    """Write one deterministic Float32 FITS image for a source or staged result.

    Args:
        output_file_path: Destination path for the synthetic result image.
    """
    fits.writeto(
        output_file_path,
        numpy.linspace(0, 1, 256, dtype=numpy.float32).reshape(16, 16),
        overwrite=False,
    )


def _create_ready_driver(
    monkeypatch_test_fixture, executable_file_path: Path
) -> driver.SirilCommandDriver:
    """Create a command driver without re-validating or launching the executable.

    Args:
        monkeypatch_test_fixture: Pytest monkeypatch fixture guarding constructor side effects.
        executable_file_path: Executable path handed to the driver constructor.

    Returns:
        Command driver bound to the provided executable path.
    """
    monkeypatch_test_fixture.setattr(
        driver,
        "validate_siril_executable",
        lambda candidate_executable_path: pytest.fail(
            "constructor called validate"
        ),
    )
    monkeypatch_test_fixture.setattr(
        driver,
        "start_managed_process",
        lambda *ignored_call_arguments, **ignored_keyword_arguments: pytest.fail(
            "constructor launched a process"
        ),
    )
    return driver.SirilCommandDriver(executable_file_path)


def _extract_result_stem(siril_command_lines: tuple[str, ...]) -> Path:
    """Extract the staged result base path from a four-command Siril sequence.

    Args:
        siril_command_lines: Ordered Siril commands containing the save target.

    Returns:
        Staged result base path without the FITS extension.
    """
    assert len(siril_command_lines) == 4
    save_command_line = siril_command_lines[2]
    assert save_command_line.startswith('save "') and save_command_line.endswith('"')
    result_base_path = Path(save_command_line[len('save "') : -1])
    assert result_base_path.is_absolute()
    assert result_base_path.suffix == ""
    return result_base_path


@pytest.fixture
def run_isolated_stretch(monkeypatch, tmp_path, recording_siril_session) -> Callable[..., None]:
    """Bind a real driver to a local source, exclusive target and recording session.

    Args:
        monkeypatch: Guard against launching a process during construction.
        tmp_path: Isolated directory for the executable, source and destination.
        recording_siril_session: Replacement session supplying staged outputs.

    Returns:
        Driver operation with representative defaults and optional keyword overrides.
    """
    siril_executable_path = tmp_path / "siril-cli.exe"
    siril_executable_path.write_bytes(b"")
    source_image_path = tmp_path / "source.fits"
    _write_float_fits(source_image_path)
    siril_command_driver = _create_ready_driver(monkeypatch, siril_executable_path)
    return partial(
        siril_command_driver.run_autostretch_operation,
        source_filesystem_path=source_image_path,
        target_filesystem_path=tmp_path / "target.fits",
        shadows_clipping_value=-2.8,
        target_background_value=0.25,
        is_linked_channels=True,
        operation_cancellation_callback=lambda: None,
    )


@pytest.fixture
def isolated_siril_detection(monkeypatch):
    """Limit detection to test paths and forbid validation or process launch.

    Args:
        monkeypatch: Replace the discovery environment and execution boundaries.
    """
    for search_environment_key in ("PATH", "ProgramFiles", "ProgramFiles(x86)", "ProgramW6432", "LOCALAPPDATA"):
        monkeypatch.setenv(search_environment_key, "")
    monkeypatch.setattr(driver, "_read_windows_product_name", Mock(return_value="Siril"))
    monkeypatch.setattr(driver, "validate_siril_executable", Mock(side_effect=pytest.fail.Exception("detect called validate")))
    monkeypatch.setattr(driver,"start_managed_process", Mock(side_effect=pytest.fail.Exception("detect launched a process")))


@pytest.mark.usefixtures("isolated_siril_detection")
def test_detect_returns_first_identified_candidate_without_validation(monkeypatch, tmp_path):
    """Return the first trusted PATH candidate without validating its version."""
    path_bin_directory = tmp_path / "path-bin"
    path_bin_directory.mkdir()
    first_executable_path = path_bin_directory / "siril-cli.exe"
    first_executable_path.write_bytes(b"")
    standard_executable_path = (
        tmp_path / "Program Files" / "Siril" / "bin" / "siril-cli.exe"
    )
    standard_executable_path.parent.mkdir(parents=True)
    standard_executable_path.write_bytes(b"")

    monkeypatch.setenv("PATH", str(path_bin_directory))
    monkeypatch.setenv("ProgramFiles", str(tmp_path / "Program Files"))
    monkeypatch.setenv("ProgramFiles(x86)", str(tmp_path / "Program Files (x86)"))

    assert driver.detect_siril_executable() == first_executable_path


@pytest.mark.usefixtures("isolated_siril_detection")
def test_detect_skips_missing_path_entry_and_finds_windows_standard(
    monkeypatch, tmp_path
):
    """Skip missing PATH entries and detect the standard Windows installation."""
    standard_executable_path = (
        tmp_path / "Program Files" / "Siril" / "bin" / "siril-cli.exe"
    )
    standard_executable_path.parent.mkdir(parents=True)
    standard_executable_path.write_bytes(b"")
    monkeypatch.setenv("PATH", str(tmp_path / "missing"))
    monkeypatch.setenv("ProgramFiles", str(tmp_path / "Program Files"))

    assert driver.detect_siril_executable() == standard_executable_path


@pytest.mark.usefixtures("isolated_siril_detection")
def test_detect_skips_missing_and_unrelated_product_metadata(monkeypatch, tmp_path):
    """Skip candidates with missing or unrelated Windows product metadata."""
    if os.name != "nt":
        pytest.skip("Windows product metadata only applies on Windows")
    search_root_path = tmp_path.resolve()
    valid_executable_path = search_root_path / "valid" / "siril-cli.exe"
    product_names_by_path = {
        search_root_path / "missing-metadata" / "siril-cli.exe": None,
        search_root_path / "unrelated" / "siril-cli.exe": "Microsoft Windows Operating System",
        valid_executable_path: "  sIrIl CLI  ",
    }
    for candidate_executable_path in product_names_by_path:
        candidate_executable_path.parent.mkdir()
        candidate_executable_path.write_bytes(b"")
    monkeypatch.setenv("PATH", os.pathsep.join(str(candidate_executable_path.parent) for candidate_executable_path in product_names_by_path))
    monkeypatch.setattr(
        driver, "_read_windows_product_name", product_names_by_path.__getitem__
    )
    assert driver.detect_siril_executable() == valid_executable_path


@pytest.mark.usefixtures("isolated_siril_detection")
def test_detect_skips_relative_path_entries(monkeypatch):
    """Return None when the only search-path entry is relative."""
    monkeypatch.setenv("PATH", "relative-bin")

    assert driver.detect_siril_executable() is None


@pytest.mark.parametrize(
    ("candidate_executable_path", "expected_status_name"),
    [
        (Path("siril-cli.exe"), "invalid"),
        (Path(r"\\server\share\siril-cli.exe"), "invalid"),
        (Path(r"\\?\C:\Program Files\Siril\bin\siril-cli.exe"), "invalid"),
    ],
)
def test_validate_rejects_relative_network_and_device_paths_without_running(
    candidate_executable_path, expected_status_name, monkeypatch
):
    """Reject relative, network, and device paths without launching a process."""
    monkeypatch.setattr(
        driver,
        "start_managed_process",
        lambda *ignored_call_arguments, **ignored_keyword_arguments: pytest.fail(
            "process was launched"
        ),
    )

    assert driver.validate_siril_executable(candidate_executable_path) == (
        expected_status_name,
        None,
    )


def test_validate_rejects_other_program_names_and_non_files(monkeypatch, tmp_path):
    """Reject unrelated executable names, directories, and missing paths."""
    python_program_file = tmp_path / "python.exe"
    named_directory_path = tmp_path / "siril-cli.exe"
    python_program_file.write_bytes(b"")
    named_directory_path.mkdir()
    monkeypatch.setattr(
        driver,
        "start_managed_process",
        lambda *ignored_call_arguments, **ignored_keyword_arguments: pytest.fail(
            "process was launched"
        ),
    )

    assert driver.validate_siril_executable(python_program_file) == ("invalid", None)
    assert driver.validate_siril_executable(named_directory_path) == (
        "invalid",
        None,
    )
    assert driver.validate_siril_executable(
        tmp_path / "missing" / "siril-cli.exe"
    ) == (
        "not_found",
        None,
    )


def test_validate_rejects_renamed_windows_executable_before_launch(
    monkeypatch, tmp_path
):
    """Reject a renamed unrelated Windows executable before launching it."""
    if os.name != "nt":
        pytest.skip("Windows version resources only apply on Windows")
    system_root_directory = os.environ.get("SYSTEMROOT", r"C:\Windows")
    system_where_executable_path = (
        Path(system_root_directory) / "System32" / "where.exe"
    )
    if not system_where_executable_path.is_file():
        pytest.skip("Windows where.exe is unavailable")
    renamed_executable_path = tmp_path / "siril-cli.exe"
    shutil.copyfile(system_where_executable_path, renamed_executable_path)
    monkeypatch.setattr(
        driver,
        "start_managed_process",
        lambda *ignored_call_arguments, **ignored_keyword_arguments: pytest.fail(
            "renamed process was launched"
        ),
    )

    assert driver.validate_siril_executable(renamed_executable_path) == (
        "invalid",
        None,
    )


@pytest.mark.parametrize(
    ("completed_process_result", "expected_validation_pair"),
    [
        (
            subprocess.CompletedProcess([], 0, "siril 1.4.0\n", ""),
            ("unsupported", "1.4.0"),
        ),
        (
            subprocess.CompletedProcess([], 0, "siril 1.4.4\n", ""),
            ("unsupported", "1.4.4"),
        ),
        (
            subprocess.CompletedProcess([], 0, "siril 1.4.5\n", ""),
            ("ready", "1.4.5"),
        ),
        (
            subprocess.CompletedProcess([], 0, "siril 1.5.0\n", ""),
            ("ready", "1.5.0"),
        ),
        (
            subprocess.CompletedProcess([], 0, "siril 2.0.0\n", ""),
            ("ready", "2.0.0"),
        ),
        (
            subprocess.CompletedProcess([], 0, "siril 1.3.9\n", ""),
            ("unsupported", "1.3.9"),
        ),
        (subprocess.CompletedProcess([], 0, "not siril\n", ""), ("invalid", None)),
        (
            subprocess.CompletedProcess([], 1, "siril 1.4.5\n", ""),
            ("invalid", None),
        ),
    ],
)
def test_validate_uses_cli_version_for_supported_range(
    completed_process_result,
    expected_validation_pair,
    monkeypatch,
    tmp_path,
    recording_siril_session,
):
    """Report supported status from the CLI version string across version cases."""
    candidate_executable_path = tmp_path / "siril-cli.exe"
    candidate_executable_path.write_bytes(b"")
    monkeypatch.setattr(
        driver,
        "_read_windows_product_name",
        lambda candidate_path_value: "Siril",
    )

    version_process_session = Mock()
    version_process_session.wait_for_exit.return_value=completed_process_result.returncode
    version_process_session.read_exit_status.return_value=completed_process_result.returncode
    version_process_session.process_output_stream.read.return_value=(completed_process_result.stdout+completed_process_result.stderr).encode()
    version_probe_mock = Mock(return_value=version_process_session)
    monkeypatch.setattr(driver,"start_managed_process",version_probe_mock)

    assert driver.validate_siril_executable(candidate_executable_path) == (
        expected_validation_pair
    )
    version_probe_mock.assert_called_once()
    (version_process_options,) = version_probe_mock.call_args.args
    assert version_process_options.program_command_arguments == [str(candidate_executable_path), "--version"]
    version_process_session.wait_for_exit.assert_called_once_with(5.0)
    version_process_session.close_process_session.assert_called_once_with()
    assert version_process_options.is_window_hidden and version_process_options.has_output_pipe and version_process_options.should_merge_errors
    assert version_process_options.working_directory_path.name.startswith("astrophoto-siril-version-")
    assert version_process_options.process_environment_values == {"HOME":str(version_process_options.working_directory_path),"FROM_SESSION":"1"}
    assert recording_siril_session.isolated_environment_paths == [version_process_options.working_directory_path]


@pytest.mark.parametrize(
    "reported_product_name", [None, "  sIrIl  ", "Siril Portable", "Siril-CLI"]
)
def test_validate_accepts_missing_or_matching_product_metadata(
    reported_product_name, monkeypatch, tmp_path, recording_siril_session
):
    """Accept missing product metadata and names beginning with Siril."""
    candidate_executable_path = tmp_path / "siril-cli.exe"
    candidate_executable_path.write_bytes(b"")
    monkeypatch.setattr(
        driver,
        "_read_windows_product_name",
        lambda candidate_path_value: reported_product_name,
    )
    version_process_session = Mock()
    version_process_session.wait_for_exit.return_value=0
    version_process_session.read_exit_status.return_value=0
    version_process_session.process_output_stream.read.return_value=b"siril 1.4.5\n"
    monkeypatch.setattr(driver,"start_managed_process",Mock(return_value=version_process_session))

    assert driver.validate_siril_executable(candidate_executable_path) == (
        "ready",
        "1.4.5",
    )
    assert len(recording_siril_session.isolated_environment_paths) == 1


def test_validate_rejects_unrelated_product_metadata_before_launch(
    monkeypatch, tmp_path, recording_siril_session
):
    """Reject executables whose Windows product name does not identify Siril."""
    candidate_executable_path = tmp_path / "siril-cli.exe"
    candidate_executable_path.write_bytes(b"")
    monkeypatch.setattr(
        driver,
        "_read_windows_product_name",
        lambda candidate_path_value: "Microsoft Windows Operating System",
    )
    monkeypatch.setattr(
        driver,
        "start_managed_process",
        lambda *ignored_call_arguments, **ignored_keyword_arguments: pytest.fail(
            "unrelated process was launched"
        ),
    )

    assert driver.validate_siril_executable(candidate_executable_path) == (
        "invalid",
        None,
    )
    assert recording_siril_session.isolated_environment_paths == []


def test_validate_maps_timeout_and_launch_failure_to_invalid(
    monkeypatch, tmp_path, recording_siril_session
):
    """Map subprocess timeout and launch OSError to invalid validation status."""
    candidate_executable_path = tmp_path / "siril-cli.exe"
    candidate_executable_path.write_bytes(b"")

    def raise_version_timeout(*ignored_call_arguments, **ignored_keyword_arguments):
        """Raise a version check timeout for the launched process."""
        raise subprocess.TimeoutExpired("siril", driver.VERSION_PROBE_TIMEOUT_SECONDS)

    monkeypatch.setattr(driver, "start_managed_process", raise_version_timeout)
    assert driver.validate_siril_executable(candidate_executable_path) == (
        "invalid",
        None,
    )

    def raise_launch_failure(*ignored_call_arguments, **ignored_keyword_arguments):
        """Raise an operating system launch failure for the version process."""
        raise OSError("cannot launch")

    monkeypatch.setattr(driver,"start_managed_process",raise_launch_failure)
    assert driver.validate_siril_executable(candidate_executable_path) == (
        "invalid",
        None,
    )
    assert len(recording_siril_session.isolated_environment_paths) == 2


def test_driver_constructor_stores_validated_path_without_rechecking(
    monkeypatch, tmp_path
):
    """Store the supplied executable path without re-validating or launching it."""
    candidate_executable_path = tmp_path / "python.exe"
    monkeypatch.setattr(
        driver,
        "validate_siril_executable",
        lambda candidate_path_value: pytest.fail("constructor called validate"),
    )
    monkeypatch.setattr(
        driver,
        "_inspect_trusted_executable",
        lambda candidate_path_value: pytest.fail(
            "constructor repeated path validation"
        ),
    )
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *ignored_call_arguments, **ignored_keyword_arguments: pytest.fail(
            "process was launched"
        ),
    )

    assert (
        driver.SirilCommandDriver(
            candidate_executable_path
        ).executable_filesystem_path
        == candidate_executable_path
    )


def test_run_image_sends_fixed_operation_and_cleans_task_directory(
    monkeypatch, tmp_path, recording_siril_session
):
    """Send one fixed Siril operation, publish its result, and remove the task directory."""
    executable_file_path = tmp_path / "siril-cli.exe"
    executable_file_path.write_bytes(b"")
    source_image_path = tmp_path / "source image.fits"
    target_image_path = tmp_path / "output image.fits"
    _write_float_fits(source_image_path)
    siril_command_driver = _create_ready_driver(monkeypatch, executable_file_path)
    operation_render_spy = Mock(wraps=driver._render_operation_command)
    monkeypatch.setattr(driver, "_render_operation_command", operation_render_spy)

    siril_command_driver.run_image_operation(
        source_image_path,
        target_image_path,
        siril_operation_tokens=("mtf", "0.0", "0.5", "1.0"),
        operation_cancellation_callback=lambda: None,
    )

    (
        executable_filesystem_path,
        siril_command_lines,
        cancellation_check_callback,
        operation_timeout_seconds,
    ) = recording_siril_session.recorded_command_calls[0]
    (staged_result_stem,) = recording_siril_session.staged_result_stems
    assert executable_filesystem_path == siril_command_driver.executable_filesystem_path == executable_file_path.resolve()
    assert operation_timeout_seconds == driver.IMAGE_OPERATION_TIMEOUT_SECONDS
    assert callable(cancellation_check_callback)
    assert siril_command_lines == (
        f'load "{source_image_path.resolve().as_posix()}"',
        "mtf 0.0 0.5 1.0",
        f'save "{staged_result_stem.as_posix()}"',
        "close",
    )
    assert not staged_result_stem.parent.exists()
    assert target_image_path.is_file()
    operation_render_spy.assert_called_once_with(("mtf", "0.0", "0.5", "1.0"))


@pytest.mark.parametrize(
    "invalid_operation_tokens",
    [
        (),
        ("bad command",),
        ("mtf", "0.0\n"),
        ("mtf", 'bad"token'),
        (1, "0.0"),
    ],
)
def test_run_image_rejects_invalid_operation_tokens_without_running(
    invalid_operation_tokens, monkeypatch, tmp_path, recording_siril_session
):
    """Reject malformed operation tokens before contacting the shared session."""
    executable_file_path = tmp_path / "siril-cli.exe"
    executable_file_path.write_bytes(b"")
    source_image_path = tmp_path / "source.fits"
    target_image_path = tmp_path / "target.fits"
    _write_float_fits(source_image_path)
    siril_command_driver = _create_ready_driver(monkeypatch, executable_file_path)

    with pytest.raises((TypeError, ValueError)):
        siril_command_driver.run_image_operation(
            source_image_path,
            target_image_path,
            siril_operation_tokens=invalid_operation_tokens,
            operation_cancellation_callback=lambda: None,
        )

    assert recording_siril_session.recorded_command_calls == []
    assert not target_image_path.exists()


def test_run_image_rejects_non_callable_cancel(
    monkeypatch, tmp_path, recording_siril_session
):
    """Reject a non-callable cancellation argument before running any command."""
    executable_file_path = tmp_path / "siril-cli.exe"
    executable_file_path.write_bytes(b"")
    source_image_path = tmp_path / "source.fits"
    _write_float_fits(source_image_path)
    siril_command_driver = _create_ready_driver(monkeypatch, executable_file_path)

    with pytest.raises(TypeError, match="callable"):
        siril_command_driver.run_image_operation(
            source_image_path,
            tmp_path / "target.fits",
            siril_operation_tokens=("neg",),
            operation_cancellation_callback=None,
        )

    assert recording_siril_session.recorded_command_calls == []


@pytest.mark.parametrize("is_linked_channels", [True, False])
def test_autostretch_sends_ordered_commands_and_cleans_task_directory(
    is_linked_channels, monkeypatch, tmp_path, recording_siril_session
):
    """Send ordered autostretch commands and publish without modifying the source."""
    executable_file_path = tmp_path / "bin" / "siril-cli.exe"
    executable_file_path.parent.mkdir()
    executable_file_path.write_bytes(b"")
    source_image_path = tmp_path / "source image.fits"
    target_image_path = tmp_path / "output image.fits"
    _write_float_fits(source_image_path)
    source_bytes_before_run = source_image_path.read_bytes()
    source_stat_before_run = source_image_path.stat()
    recorded_cancel_calls: list[int] = []

    def record_cancellation_call() -> None:
        """Record each cancellation poll issued around the session run."""
        recorded_cancel_calls.append(len(recorded_cancel_calls) + 1)

    def write_stretch_result(staged_result_path: Path) -> None:
        """Verify that the first cancellation poll precedes output creation.

        Args:
            staged_result_path: File requested by the save command.
        """
        assert recorded_cancel_calls == [1]
        _write_float_fits(staged_result_path)

    recording_siril_session.result_writer_callback = write_stretch_result
    siril_command_driver = _create_ready_driver(monkeypatch, executable_file_path)

    siril_command_driver.run_autostretch_operation(
        source_image_path,
        target_image_path,
        shadows_clipping_value=-2.8,
        target_background_value=0.25,
        is_linked_channels=is_linked_channels,
        operation_cancellation_callback=record_cancellation_call,
    )

    assert len(recording_siril_session.recorded_command_calls) == 1
    (
        executable_filesystem_path,
        siril_command_lines,
        cancellation_check_callback,
        operation_timeout_seconds,
    ) = recording_siril_session.recorded_command_calls[0]
    assert executable_filesystem_path == siril_command_driver.executable_filesystem_path == executable_file_path.resolve()
    assert cancellation_check_callback is record_cancellation_call
    assert operation_timeout_seconds == driver.IMAGE_OPERATION_TIMEOUT_SECONDS
    assert recorded_cancel_calls == [1, 2]
    assert recording_siril_session.isolated_environment_paths == []
    (staged_result_stem,) = recording_siril_session.staged_result_stems
    assert staged_result_stem.parent.name.startswith("astrophoto-siril-")
    assert siril_command_lines == (
        f'load "{source_image_path.resolve().as_posix()}"',
        f"autostretch{' -linked' if is_linked_channels else ''} -2.8 0.25",
        f'save "{staged_result_stem.as_posix()}"',
        "close",
    )
    assert all(
        "\n" not in siril_command_line and "\r" not in siril_command_line
        for siril_command_line in siril_command_lines
    )
    assert not staged_result_stem.parent.exists()
    assert target_image_path.is_file()
    with fits.open(target_image_path, mode="readonly") as opened_fits_hdus:
        output_image_pixels = opened_fits_hdus[0].data
        assert output_image_pixels is not None and output_image_pixels.dtype.itemsize == 4
    assert source_image_path.read_bytes() == source_bytes_before_run
    source_stat_after_run = source_image_path.stat()
    assert source_stat_after_run.st_mtime_ns == source_stat_before_run.st_mtime_ns
    assert source_stat_after_run.st_size == source_stat_before_run.st_size


def test_autostretch_uses_shared_session_and_distinct_task_directories(
    monkeypatch, tmp_path, recording_siril_session
):
    """Run two drivers through the shared session with distinct task directories."""
    executable_file_path = tmp_path / "siril-cli.exe"
    executable_file_path.write_bytes(b"")
    first_source_image_path = tmp_path / "first.fits"
    second_source_image_path = tmp_path / "second.fits"
    first_target_image_path = tmp_path / "first-output.fits"
    second_target_image_path = tmp_path / "second-output.fits"
    _write_float_fits(first_source_image_path)
    _write_float_fits(second_source_image_path)
    first_siril_command_driver = _create_ready_driver(
        monkeypatch, executable_file_path
    )
    second_siril_command_driver = _create_ready_driver(
        monkeypatch, executable_file_path
    )

    first_siril_command_driver.run_autostretch_operation(
        first_source_image_path,
        first_target_image_path,
        shadows_clipping_value=-2.8,
        target_background_value=0.25,
        is_linked_channels=True,
        operation_cancellation_callback=lambda: None,
    )
    second_siril_command_driver.run_autostretch_operation(
        second_source_image_path,
        second_target_image_path,
        shadows_clipping_value=-1.5,
        target_background_value=0.4,
        is_linked_channels=False,
        operation_cancellation_callback=lambda: None,
    )

    assert len(recording_siril_session.recorded_command_calls) == 2
    staged_result_stems = recording_siril_session.staged_result_stems
    assert len(staged_result_stems) == 2
    assert staged_result_stems[0].parent != staged_result_stems[1].parent
    assert all(
        not staged_result_stem.parent.exists()
        for staged_result_stem in staged_result_stems
    )
    assert first_target_image_path.is_file()
    assert second_target_image_path.is_file()


def test_autostretch_rejects_bad_parameters_and_existing_or_same_target(
    tmp_path, recording_siril_session, run_isolated_stretch
):
    """Reject non-finite values, invalid ranges, wrong types, and unsafe targets."""
    existing_target_file_path = tmp_path / "existing.fits"
    existing_target_file_path.write_bytes(b"keep")

    with pytest.raises(TypeError, match="^shadowsclip must be a finite number$"):
        run_isolated_stretch(shadows_clipping_value=True)
    with pytest.raises(ValueError, match="finite"):
        run_isolated_stretch(shadows_clipping_value=float("nan"))
    with pytest.raises(ValueError, match="between"):
        run_isolated_stretch(target_background_value=1.1)
    with pytest.raises(TypeError, match="boolean"):
        run_isolated_stretch(is_linked_channels=1)
    with pytest.raises(TypeError, match="callable"):
        run_isolated_stretch(operation_cancellation_callback=None)
    with pytest.raises(ValueError, match="differ"):
        run_isolated_stretch(target_filesystem_path=tmp_path / "source.fits")
    with pytest.raises(FileExistsError):
        run_isolated_stretch(target_filesystem_path=existing_target_file_path)

    assert existing_target_file_path.read_bytes() == b"keep"
    assert recording_siril_session.recorded_command_calls == []
    assert recording_siril_session.isolated_environment_paths == []


@pytest.mark.parametrize(
    "invalid_output_writer",
    [
        lambda isolated_result_path: isolated_result_path.write_bytes(b"not fits"),
        lambda isolated_result_path: fits.writeto(
            isolated_result_path, numpy.ones((4, 4), dtype=numpy.float64)
        ),
        lambda isolated_result_path: fits.writeto(
            isolated_result_path, numpy.ones((4, 4), dtype=numpy.int16)
        ),
        lambda isolated_result_path: fits.writeto(
            isolated_result_path, numpy.ones((4, 4), dtype=numpy.uint16)
        ),
    ],
)
def test_autostretch_rejects_invalid_isolated_output_before_publish(
    invalid_output_writer, tmp_path, recording_siril_session, run_isolated_stretch
):
    """Reject invalid staged FITS outputs before publishing to the target path."""
    recording_siril_session.result_writer_callback = invalid_output_writer

    with pytest.raises(RuntimeError, match="invalid FITS|must be 32-bit float"):
        run_isolated_stretch()

    assert not (tmp_path / "target.fits").exists()
    recording_siril_session.assert_single_workspace_removed()
    assert recording_siril_session.isolated_environment_paths == []


def test_autostretch_requires_created_result_fit(
    tmp_path, recording_siril_session, run_isolated_stretch
):
    """Fail when the session does not create the expected staged result.fit."""
    recording_siril_session.result_writer_callback = None

    with pytest.raises(RuntimeError, match="did not create result.fit"):
        run_isolated_stretch()

    assert not (tmp_path / "target.fits").exists()
    recording_siril_session.assert_single_workspace_removed()


def test_autostretch_propagates_session_failure_without_touching_target(
    tmp_path, recording_siril_session, run_isolated_stretch
):
    """Propagate a session error and remove the staged task directory."""
    recording_siril_session.result_writer_callback = Mock(side_effect=RuntimeError("Siril autostretch failed with exit code 3"))

    with pytest.raises(RuntimeError, match="exit code 3"):
        run_isolated_stretch()

    assert not (tmp_path / "target.fits").exists()
    recording_siril_session.assert_single_workspace_removed()


def test_autostretch_cancel_before_session_does_not_start_run(
    tmp_path, recording_siril_session, run_isolated_stretch
):
    """Raise cancellation before the session starts when the first poll raises."""
    with pytest.raises(CancelledOperationError, match="stop"):
        run_isolated_stretch(operation_cancellation_callback=Mock(side_effect=CancelledOperationError("stop")))

    assert recording_siril_session.recorded_command_calls == []
    assert not (tmp_path / "target.fits").exists()


def test_autostretch_cancel_after_session_prevents_publish(
    tmp_path, recording_siril_session, run_isolated_stretch
):
    """Raise cancellation after the run and avoid publishing the result."""
    cancellation_check_mock = Mock(side_effect=[None, CancelledOperationError("stop")])

    with pytest.raises(CancelledOperationError, match="stop"):
        run_isolated_stretch(operation_cancellation_callback=cancellation_check_mock)

    assert cancellation_check_mock.call_count == 2
    assert not (tmp_path / "target.fits").exists()
    recording_siril_session.assert_single_workspace_removed()


def test_autostretch_passes_timeout_and_propagates_session_timeout(
    monkeypatch, tmp_path, recording_siril_session, run_isolated_stretch
):
    """Pass the configured process timeout and propagate a session timeout error."""
    monkeypatch.setattr(driver, "IMAGE_OPERATION_TIMEOUT_SECONDS", 7.5)

    def raise_session_timeout(staged_result_path: Path) -> None:
        """Simulate a timeout after creating a valid result.

        Args:
            staged_result_path: Command output that must not be published.
        """
        _write_float_fits(staged_result_path)
        raise TimeoutError("Siril autostretch exceeded 7.5 seconds")

    recording_siril_session.result_writer_callback = raise_session_timeout

    with pytest.raises(TimeoutError, match="exceeded"):
        run_isolated_stretch()

    ((_, _, _, received_timeout_seconds),) = recording_siril_session.recorded_command_calls
    assert received_timeout_seconds == 7.5
    assert not (tmp_path / "target.fits").exists()
    recording_siril_session.assert_single_workspace_removed()


def test_autostretch_source_change_during_session_run_prevents_publish(
    tmp_path, recording_siril_session, run_isolated_stretch
):
    """Prevent publication when the source file changes during the session run."""
    source_image_path = tmp_path / "source.fits"

    def replace_source_image(staged_result_path: Path) -> None:
        """Stage a result and mutate the source to simulate concurrent changes.

        Args:
            staged_result_path: Session result for the original input.
        """
        _write_float_fits(staged_result_path)
        source_image_path.write_bytes(b"changed during processing")

    recording_siril_session.result_writer_callback = replace_source_image

    with pytest.raises(RuntimeError, match="Source image changed"):
        run_isolated_stretch()

    assert not (tmp_path / "target.fits").exists()
    recording_siril_session.assert_single_workspace_removed()


def test_autostretch_publish_does_not_overwrite_target_created_during_run(
    tmp_path, recording_siril_session, run_isolated_stretch
):
    """Raise FileExistsError without replacing a target created during the run."""
    target_image_path = tmp_path / "target.fits"

    def create_competing_target(staged_result_path: Path) -> None:
        """Stage a result and create the destination file during the run.

        Args:
            staged_result_path: Generated result whose destination is taken.
        """
        _write_float_fits(staged_result_path)
        target_image_path.write_bytes(b"other owner")

    recording_siril_session.result_writer_callback = create_competing_target

    with pytest.raises(FileExistsError):
        run_isolated_stretch()

    assert target_image_path.read_bytes() == b"other owner"
    recording_siril_session.assert_single_workspace_removed()


@pytest.fixture
def cross_device_link_mock(monkeypatch):
    """Force exclusive copy by failing the initial hard link across volumes.

    Args:
        monkeypatch: Replace the link call for this publication attempt.

    Returns:
        Mock recording the cross-volume link attempt.
    """
    hard_link_mock = Mock(side_effect=OSError(errno.EXDEV, "cross-device link"))
    monkeypatch.setattr(driver.os, "link", hard_link_mock)
    return hard_link_mock


def test_autostretch_publish_falls_back_to_exclusive_copy(
    tmp_path, run_isolated_stretch, cross_device_link_mock
):
    """Publish through an exclusive copy when hard linking is unsupported."""
    run_isolated_stretch()
    cross_device_link_mock.assert_called_once()
    target_image_path = tmp_path / "target.fits"
    assert target_image_path.is_file()
    with fits.open(target_image_path, mode="readonly") as opened_fits_hdus:
        output_image_pixels = opened_fits_hdus[0].data
        assert output_image_pixels is not None
        assert output_image_pixels.dtype.kind == "f"
        assert output_image_pixels.dtype.itemsize == 4


def test_autostretch_copy_failure_removes_only_the_exclusively_created_target(
    monkeypatch, tmp_path, run_isolated_stretch, cross_device_link_mock
):
    """Remove a partially copied target after an exclusive copy failure."""

    def raise_file_copy_failure(
        source_file_stream, destination_file_stream, copy_buffer_bytes
    ):
        """Write partial bytes and raise after the exclusive target is created.

        Args:
            source_file_stream: Open staged source file object.
            destination_file_stream: Open exclusive destination file object.
            copy_buffer_bytes: Buffer size passed to the stream copier.
        """
        destination_file_stream.write(b"partial")
        raise OSError("disk full")

    monkeypatch.setattr(driver.shutil, "copyfileobj", raise_file_copy_failure)

    with pytest.raises(OSError, match="disk full"):
        run_isolated_stretch()

    cross_device_link_mock.assert_called_once()
    assert not (tmp_path / "target.fits").exists()
