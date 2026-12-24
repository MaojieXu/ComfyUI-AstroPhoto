"""Validate Siril CLI discovery, session execution, and no-overwrite publication."""

from __future__ import annotations

import errno
import os
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pytest
from astropy.io import fits

from astrophoto_software.siril.adapter import driver, session


class _Cancelled(Exception):
    pass


@pytest.mark.parametrize("code", [32, 5])
def test_workspace_retries_only_sharing_violations(tmp_path, monkeypatch, code):
    from astrophoto_software.siril.adapter import workspace

    original = shutil.rmtree
    attempts = []
    directory = tmp_path / "work"
    directory.mkdir()

    def remove(path):
        attempts.append(path)
        if len(attempts) == 1:
            error = PermissionError("busy")
            error.winerror = code
            raise error
        original(path)

    monkeypatch.setattr(shutil, "rmtree", remove)
    if code == 32:
        workspace.remove_workspace(directory)
        assert attempts == [directory, directory] and not directory.exists()
    else:
        with pytest.raises(PermissionError):
            workspace.remove_workspace(directory)
        assert attempts == [directory]


class _Session:
    def __init__(self) -> None:
        self.environments: list[Path] = []
        self.calls: list[tuple[Path, tuple[str, ...], Callable[[], None], float]] = []
        self.on_run: Callable[[Path, tuple[str, ...], Callable[[], None], float], None] | None = None

    def isolated_environment(self, workdir: Path) -> dict[str, str]:
        self.environments.append(workdir)
        return {"HOME": str(workdir), "FROM_SESSION": "1"}

    def run(
        self,
        executable: Path,
        commands: tuple[str, ...],
        *,
        cancel: Callable[[], None],
        timeout: float,
    ) -> None:
        self.calls.append((executable, commands, cancel, timeout))
        if self.on_run is not None:
            self.on_run(executable, commands, cancel, timeout)


@pytest.fixture
def fake_session(monkeypatch):
    fake = _Session()
    monkeypatch.setattr(session, "run", fake.run)
    monkeypatch.setattr(session, "isolated_environment", fake.isolated_environment)
    return fake


def _write_input(path: Path) -> None:
    fits.writeto(path, np.linspace(0, 1, 256, dtype=np.float32).reshape(16, 16), overwrite=False)


def _write_output(path: Path) -> None:
    fits.writeto(path, np.linspace(0, 1, 256, dtype=np.float32).reshape(16, 16), overwrite=False)


def _ready_driver(monkeypatch, executable: Path) -> driver.SirilDriver:
    monkeypatch.setattr(driver, "validate", lambda path: pytest.fail("constructor called validate"))
    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: pytest.fail("constructor launched a process"))
    return driver.SirilDriver(executable)


def _result_stem(commands: tuple[str, ...]) -> Path:
    assert len(commands) == 4
    save = commands[2]
    assert save.startswith('save "') and save.endswith('"')
    result = Path(save[len('save "') : -1])
    assert result.is_absolute()
    assert result.suffix == ""
    return result


def _write_result(commands: tuple[str, ...]) -> Path:
    result = _result_stem(commands)
    output = result.with_name(result.name + ".fit")
    _write_output(output)
    return result


def test_detect_returns_first_identified_candidate_without_validation(monkeypatch, tmp_path):
    path_bin = tmp_path / "path-bin"
    path_bin.mkdir()
    first = path_bin / "siril-cli.exe"
    first.write_bytes(b"")
    standard = tmp_path / "Program Files" / "Siril" / "bin" / "siril-cli.exe"
    standard.parent.mkdir(parents=True)
    standard.write_bytes(b"")

    monkeypatch.setenv("PATH", str(path_bin))
    monkeypatch.setenv("ProgramFiles", str(tmp_path / "Program Files"))
    monkeypatch.setenv("ProgramFiles(x86)", str(tmp_path / "Program Files (x86)"))
    monkeypatch.setenv("ProgramW6432", "")
    monkeypatch.setenv("LOCALAPPDATA", "")
    monkeypatch.setattr(driver, "_windows_product_name", lambda path: "Siril")
    monkeypatch.setattr(driver, "validate", lambda path: pytest.fail("detect called validate"))
    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: pytest.fail("detect launched a process"))

    assert driver.detect() == first


def test_detect_skips_missing_path_entry_and_finds_windows_standard(monkeypatch, tmp_path):
    standard = tmp_path / "Program Files" / "Siril" / "bin" / "siril-cli.exe"
    standard.parent.mkdir(parents=True)
    standard.write_bytes(b"")
    monkeypatch.setenv("PATH", str(tmp_path / "missing"))
    monkeypatch.setenv("ProgramFiles", str(tmp_path / "Program Files"))
    monkeypatch.setenv("ProgramFiles(x86)", "")
    monkeypatch.setenv("ProgramW6432", "")
    monkeypatch.setenv("LOCALAPPDATA", "")
    monkeypatch.setattr(driver, "_windows_product_name", lambda path: "Siril")
    monkeypatch.setattr(driver, "validate", lambda path: pytest.fail("detect called validate"))
    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: pytest.fail("detect launched a process"))

    assert driver.detect() == standard


def test_detect_skips_missing_and_unrelated_product_metadata(monkeypatch, tmp_path):
    if os.name != "nt":
        pytest.skip("Windows product metadata only applies on Windows")
    missing_dir = tmp_path / "missing-metadata"
    unrelated_dir = tmp_path / "unrelated"
    valid_dir = tmp_path / "valid"
    for directory in (missing_dir, unrelated_dir, valid_dir):
        directory.mkdir()
    missing = missing_dir / "siril-cli.exe"
    unrelated = unrelated_dir / "siril-cli.exe"
    valid = valid_dir / "siril-cli.exe"
    for executable in (missing, unrelated, valid):
        executable.write_bytes(b"")
    product_names = {
        missing.resolve(): None,
        unrelated.resolve(): "Microsoft Windows Operating System",
        valid.resolve(): "  sIrIl CLI  ",
    }
    monkeypatch.setenv("PATH", os.pathsep.join(str(directory) for directory in (missing_dir, unrelated_dir, valid_dir)))
    monkeypatch.setenv("ProgramFiles", "")
    monkeypatch.setenv("ProgramFiles(x86)", "")
    monkeypatch.setenv("ProgramW6432", "")
    monkeypatch.setenv("LOCALAPPDATA", "")
    monkeypatch.setattr(driver, "_windows_product_name", product_names.__getitem__)
    monkeypatch.setattr(driver, "validate", lambda path: pytest.fail("detect called validate"))
    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: pytest.fail("detect launched a process"))

    assert driver.detect() == valid


def test_detect_skips_relative_path_entries(monkeypatch):
    monkeypatch.setenv("PATH", "relative-bin")
    monkeypatch.setenv("ProgramFiles", "")
    monkeypatch.setenv("ProgramFiles(x86)", "")
    monkeypatch.setenv("ProgramW6432", "")
    monkeypatch.setenv("LOCALAPPDATA", "")
    monkeypatch.setattr(driver, "validate", lambda path: pytest.fail("detect called validate"))

    assert driver.detect() is None


@pytest.mark.parametrize(
    ("path", "status"),
    [
        (Path("siril-cli.exe"), "invalid"),
        (Path(r"\\server\share\siril-cli.exe"), "invalid"),
        (Path(r"\\?\C:\Program Files\Siril\bin\siril-cli.exe"), "invalid"),
    ],
)
def test_validate_rejects_relative_network_and_device_paths_without_running(path, status, monkeypatch):
    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: pytest.fail("process was launched"))

    assert driver.validate(path) == (status, None)


def test_validate_rejects_other_program_names_and_non_files(monkeypatch, tmp_path):
    program = tmp_path / "python.exe"
    directory = tmp_path / "siril-cli.exe"
    program.write_bytes(b"")
    directory.mkdir()
    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: pytest.fail("process was launched"))

    assert driver.validate(program) == ("invalid", None)
    assert driver.validate(directory) == ("invalid", None)
    assert driver.validate(tmp_path / "missing" / "siril-cli.exe") == ("not_found", None)


def test_validate_rejects_renamed_windows_executable_before_launch(monkeypatch, tmp_path):
    if os.name != "nt":
        pytest.skip("Windows version resources only apply on Windows")
    source = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "where.exe"
    if not source.is_file():
        pytest.skip("Windows where.exe is unavailable")
    renamed = tmp_path / "siril-cli.exe"
    shutil.copyfile(source, renamed)
    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: pytest.fail("renamed process was launched"))

    assert driver.validate(renamed) == ("invalid", None)


@pytest.mark.parametrize(
    ("result", "expected"),
    [
        (subprocess.CompletedProcess([], 0, "siril 1.4.0\n", ""), ("unsupported", "1.4.0")),
        (subprocess.CompletedProcess([], 0, "siril 1.4.4\n", ""), ("unsupported", "1.4.4")),
        (subprocess.CompletedProcess([], 0, "siril 1.4.5\n", ""), ("ready", "1.4.5")),
        (subprocess.CompletedProcess([], 0, "siril 1.5.0\n", ""), ("ready", "1.5.0")),
        (subprocess.CompletedProcess([], 0, "siril 2.0.0\n", ""), ("ready", "2.0.0")),
        (subprocess.CompletedProcess([], 0, "siril 1.3.9\n", ""), ("unsupported", "1.3.9")),
        (subprocess.CompletedProcess([], 0, "not siril\n", ""), ("invalid", None)),
        (subprocess.CompletedProcess([], 1, "siril 1.4.5\n", ""), ("invalid", None)),
    ],
)
def test_validate_uses_cli_version_for_supported_range(result, expected, monkeypatch, tmp_path, fake_session):
    executable = tmp_path / "siril-cli.exe"
    executable.write_bytes(b"")
    calls = []
    monkeypatch.setattr(driver, "_windows_product_name", lambda path: "Siril")

    def run(command, **options):
        calls.append((command, options))
        return result

    monkeypatch.setattr(subprocess, "run", run)

    assert driver.validate(executable) == expected
    assert len(calls) == 1
    command, options = calls[0]
    assert command == [str(executable), "--version"]
    assert options["shell"] is False
    assert options["timeout"] == driver.VERSION_TIMEOUT_SECONDS
    assert Path(options["cwd"]).name.startswith("astrophoto-siril-version-")
    assert options["env"] == {"HOME": str(options["cwd"]), "FROM_SESSION": "1"}
    assert fake_session.environments == [Path(options["cwd"])]


@pytest.mark.parametrize("product_name", [None, "  sIrIl  ", "Siril Portable", "Siril-CLI"])
def test_validate_accepts_missing_or_matching_product_metadata(product_name, monkeypatch, tmp_path, fake_session):
    executable = tmp_path / "siril-cli.exe"
    executable.write_bytes(b"")
    monkeypatch.setattr(driver, "_windows_product_name", lambda path: product_name)
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *args, **kwargs: subprocess.CompletedProcess([], 0, "siril 1.4.5\n", ""),
    )

    assert driver.validate(executable) == ("ready", "1.4.5")
    assert len(fake_session.environments) == 1


def test_validate_rejects_unrelated_product_metadata_before_launch(monkeypatch, tmp_path, fake_session):
    executable = tmp_path / "siril-cli.exe"
    executable.write_bytes(b"")
    monkeypatch.setattr(driver, "_windows_product_name", lambda path: "Microsoft Windows Operating System")
    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: pytest.fail("unrelated process was launched"))

    assert driver.validate(executable) == ("invalid", None)
    assert fake_session.environments == []


def test_validate_maps_timeout_and_launch_failure_to_invalid(monkeypatch, tmp_path, fake_session):
    executable = tmp_path / "siril-cli.exe"
    executable.write_bytes(b"")

    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired("siril", driver.VERSION_TIMEOUT_SECONDS)

    monkeypatch.setattr(subprocess, "run", timeout)
    assert driver.validate(executable) == ("invalid", None)

    def launch(*args, **kwargs):
        raise OSError("cannot launch")

    monkeypatch.setattr(subprocess, "run", launch)
    assert driver.validate(executable) == ("invalid", None)
    assert len(fake_session.environments) == 2


def test_driver_constructor_stores_validated_path_without_rechecking(monkeypatch, tmp_path):
    executable = tmp_path / "python.exe"
    monkeypatch.setattr(driver, "validate", lambda path: pytest.fail("constructor called validate"))
    monkeypatch.setattr(driver, "_trusted_executable", lambda path: pytest.fail("constructor repeated path validation"))
    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: pytest.fail("process was launched"))

    assert driver.SirilDriver(executable).path == executable


def test_run_image_sends_fixed_operation_and_cleans_task_directory(monkeypatch, tmp_path, fake_session):
    executable = tmp_path / "siril-cli.exe"
    executable.write_bytes(b"")
    source = tmp_path / "source image.fits"
    target = tmp_path / "output image.fits"
    _write_input(source)
    task_results: list[Path] = []

    def on_run(executable_arg, commands, cancel_arg, timeout) -> None:
        assert executable_arg == executable.resolve()
        assert timeout == driver.PROCESS_TIMEOUT_SECONDS
        task_results.append(_write_result(commands))

    fake_session.on_run = on_run
    instance = _ready_driver(monkeypatch, executable)

    instance.run_image(
        source,
        target,
        operation=("mtf", "0.0", "0.5", "1.0"),
        cancel=lambda: None,
    )

    executable_arg, commands, cancel_arg, timeout = fake_session.calls[0]
    result = task_results[0]
    assert executable_arg == instance.path
    assert timeout == driver.PROCESS_TIMEOUT_SECONDS
    assert callable(cancel_arg)
    assert commands == (
        f'load "{source.resolve().as_posix()}"',
        "mtf 0.0 0.5 1.0",
        f'save "{result.as_posix()}"',
        "close",
    )
    assert not result.parent.exists()
    assert target.is_file()


@pytest.mark.parametrize(
    "operation",
    [
        (),
        ("bad command",),
        ("mtf", "0.0\n"),
        ("mtf", 'bad"token'),
        (1, "0.0"),
    ],
)
def test_run_image_rejects_invalid_operation_tokens_without_running(operation, monkeypatch, tmp_path, fake_session):
    executable = tmp_path / "siril-cli.exe"
    executable.write_bytes(b"")
    source = tmp_path / "source.fits"
    target = tmp_path / "target.fits"
    _write_input(source)
    instance = _ready_driver(monkeypatch, executable)

    with pytest.raises((TypeError, ValueError)):
        instance.run_image(source, target, operation=operation, cancel=lambda: None)

    assert fake_session.calls == []
    assert not target.exists()


def test_run_image_rejects_non_callable_cancel(monkeypatch, tmp_path, fake_session):
    executable = tmp_path / "siril-cli.exe"
    executable.write_bytes(b"")
    source = tmp_path / "source.fits"
    _write_input(source)
    instance = _ready_driver(monkeypatch, executable)

    with pytest.raises(TypeError, match="callable"):
        instance.run_image(source, tmp_path / "target.fits", operation=("neg",), cancel=None)

    assert fake_session.calls == []


@pytest.mark.parametrize("linked", [True, False])
def test_autostretch_sends_ordered_commands_and_cleans_task_directory(linked, monkeypatch, tmp_path, fake_session):
    executable = tmp_path / "bin" / "siril-cli.exe"
    executable.parent.mkdir()
    executable.write_bytes(b"")
    source = tmp_path / "source image.fits"
    target = tmp_path / "output image.fits"
    _write_input(source)
    before_bytes = source.read_bytes()
    before_stat = source.stat()
    cancel_calls: list[int] = []
    task_results: list[Path] = []

    def cancel() -> None:
        cancel_calls.append(len(cancel_calls) + 1)

    def on_run(executable_arg, commands, cancel_arg, timeout) -> None:
        assert executable_arg == executable.resolve()
        assert cancel_arg is cancel
        assert timeout == driver.PROCESS_TIMEOUT_SECONDS
        assert cancel_calls == [1]
        result = _result_stem(commands)
        assert result.parent.is_dir()
        assert not result.exists()
        task_results.append(result)
        _write_output(result.with_name(result.name + ".fit"))

    fake_session.on_run = on_run
    instance = _ready_driver(monkeypatch, executable)

    instance.autostretch(
        source,
        target,
        shadowsclip=-2.8,
        targetbg=0.25,
        linked=linked,
        cancel=cancel,
    )

    assert len(fake_session.calls) == 1
    executable_arg, commands, cancel_arg, timeout = fake_session.calls[0]
    assert executable_arg == instance.path
    assert cancel_arg is cancel
    assert timeout == driver.PROCESS_TIMEOUT_SECONDS
    assert cancel_calls == [1, 2]
    assert fake_session.environments == []
    assert len(task_results) == 1
    result = task_results[0]
    assert result.parent.name.startswith("astrophoto-siril-")
    assert commands == (
        f'load "{source.resolve().as_posix()}"',
        f"autostretch{' -linked' if linked else ''} -2.8 0.25",
        f'save "{result.as_posix()}"',
        "close",
    )
    assert all("\n" not in command and "\r" not in command for command in commands)
    assert not result.parent.exists()
    assert target.is_file()
    with fits.open(target, mode="readonly") as hdus:
        assert hdus[0].data is not None and hdus[0].data.dtype.itemsize == 4
    assert source.read_bytes() == before_bytes
    assert (source.stat().st_mtime_ns, source.stat().st_size) == (before_stat.st_mtime_ns, before_stat.st_size)


def test_autostretch_uses_shared_session_and_distinct_task_directories(monkeypatch, tmp_path, fake_session):
    executable = tmp_path / "siril-cli.exe"
    executable.write_bytes(b"")
    first_source = tmp_path / "first.fits"
    second_source = tmp_path / "second.fits"
    first_target = tmp_path / "first-output.fits"
    second_target = tmp_path / "second-output.fits"
    _write_input(first_source)
    _write_input(second_source)
    task_results: list[Path] = []

    def on_run(executable_arg, commands, cancel_arg, timeout) -> None:
        task_results.append(_write_result(commands))

    fake_session.on_run = on_run
    first_driver = _ready_driver(monkeypatch, executable)
    second_driver = _ready_driver(monkeypatch, executable)

    first_driver.autostretch(
        first_source,
        first_target,
        shadowsclip=-2.8,
        targetbg=0.25,
        linked=True,
        cancel=lambda: None,
    )
    second_driver.autostretch(
        second_source,
        second_target,
        shadowsclip=-1.5,
        targetbg=0.4,
        linked=False,
        cancel=lambda: None,
    )

    assert len(fake_session.calls) == 2
    assert len(task_results) == 2
    assert task_results[0].parent != task_results[1].parent
    assert all(not result.parent.exists() for result in task_results)
    assert first_target.is_file()
    assert second_target.is_file()


def test_autostretch_rejects_bad_parameters_and_existing_or_same_target(monkeypatch, tmp_path, fake_session):
    executable = tmp_path / "siril-cli.exe"
    executable.write_bytes(b"")
    source = tmp_path / "source.fits"
    _write_input(source)
    existing = tmp_path / "existing.fits"
    existing.write_bytes(b"keep")
    instance = _ready_driver(monkeypatch, executable)

    with pytest.raises(ValueError, match="finite"):
        instance.autostretch(source, tmp_path / "out.fits", shadowsclip=float("nan"), targetbg=0.25, linked=True, cancel=lambda: None)
    with pytest.raises(ValueError, match="between"):
        instance.autostretch(source, tmp_path / "out.fits", shadowsclip=-2.8, targetbg=1.1, linked=True, cancel=lambda: None)
    with pytest.raises(TypeError, match="boolean"):
        instance.autostretch(source, tmp_path / "out.fits", shadowsclip=-2.8, targetbg=0.25, linked=1, cancel=lambda: None)
    with pytest.raises(TypeError, match="callable"):
        instance.autostretch(source, tmp_path / "out.fits", shadowsclip=-2.8, targetbg=0.25, linked=True, cancel=None)
    with pytest.raises(ValueError, match="differ"):
        instance.autostretch(source, source, shadowsclip=-2.8, targetbg=0.25, linked=True, cancel=lambda: None)
    with pytest.raises(FileExistsError):
        instance.autostretch(source, existing, shadowsclip=-2.8, targetbg=0.25, linked=True, cancel=lambda: None)

    assert existing.read_bytes() == b"keep"
    assert fake_session.calls == []
    assert fake_session.environments == []


@pytest.mark.parametrize(
    "writer",
    [
        lambda result: result.write_bytes(b"not fits"),
        lambda result: fits.writeto(result, np.ones((4, 4), dtype=np.float64)),
        lambda result: fits.writeto(result, np.ones((4, 4), dtype=np.int16)),
        lambda result: fits.writeto(result, np.ones((4, 4), dtype=np.uint16)),
    ],
)
def test_autostretch_rejects_invalid_isolated_output_before_publish(writer, monkeypatch, tmp_path, fake_session):
    executable = tmp_path / "siril-cli.exe"
    executable.write_bytes(b"")
    source = tmp_path / "source.fits"
    target = tmp_path / "target.fits"
    _write_input(source)
    task_directories: list[Path] = []

    def on_run(executable_arg, commands, cancel_arg, timeout) -> None:
        result = _result_stem(commands)
        task_directories.append(result.parent)
        writer(result.with_name(result.name + ".fit"))

    fake_session.on_run = on_run
    instance = _ready_driver(monkeypatch, executable)

    with pytest.raises(RuntimeError, match="invalid FITS|must be 32-bit float"):
        instance.autostretch(source, target, shadowsclip=-2.8, targetbg=0.25, linked=True, cancel=lambda: None)

    assert not target.exists()
    assert len(task_directories) == 1 and not task_directories[0].exists()
    assert fake_session.environments == []


def test_autostretch_requires_a_created_result_fit(monkeypatch, tmp_path, fake_session):
    executable = tmp_path / "siril-cli.exe"
    executable.write_bytes(b"")
    source = tmp_path / "source.fits"
    target = tmp_path / "target.fits"
    _write_input(source)
    task_directories: list[Path] = []

    def on_run(executable_arg, commands, cancel_arg, timeout) -> None:
        task_directories.append(_result_stem(commands).parent)

    fake_session.on_run = on_run
    instance = _ready_driver(monkeypatch, executable)

    with pytest.raises(RuntimeError, match="did not create result.fit"):
        instance.autostretch(source, target, shadowsclip=-2.8, targetbg=0.25, linked=True, cancel=lambda: None)

    assert not target.exists()
    assert len(task_directories) == 1 and not task_directories[0].exists()


def test_autostretch_propagates_session_failure_without_touching_target(monkeypatch, tmp_path, fake_session):
    executable = tmp_path / "siril-cli.exe"
    executable.write_bytes(b"")
    source = tmp_path / "source.fits"
    target = tmp_path / "target.fits"
    _write_input(source)
    task_directories: list[Path] = []

    def fail(executable_arg, commands, cancel_arg, timeout) -> None:
        task_directories.append(_result_stem(commands).parent)
        raise RuntimeError("Siril autostretch failed with exit code 3")

    fake_session.on_run = fail
    instance = _ready_driver(monkeypatch, executable)

    with pytest.raises(RuntimeError, match="exit code 3"):
        instance.autostretch(source, target, shadowsclip=-2.8, targetbg=0.25, linked=True, cancel=lambda: None)

    assert not target.exists()
    assert len(task_directories) == 1 and not task_directories[0].exists()


def test_autostretch_cancel_before_session_does_not_start_run(monkeypatch, tmp_path, fake_session):
    executable = tmp_path / "siril-cli.exe"
    executable.write_bytes(b"")
    source = tmp_path / "source.fits"
    target = tmp_path / "target.fits"
    _write_input(source)
    fake_session.on_run = lambda *args: pytest.fail("session ran after cancellation")

    def cancel() -> None:
        raise _Cancelled("stop")

    instance = _ready_driver(monkeypatch, executable)

    with pytest.raises(_Cancelled, match="stop"):
        instance.autostretch(source, target, shadowsclip=-2.8, targetbg=0.25, linked=True, cancel=cancel)

    assert fake_session.calls == []
    assert not target.exists()


def test_autostretch_cancel_after_session_prevents_publish(monkeypatch, tmp_path, fake_session):
    executable = tmp_path / "siril-cli.exe"
    executable.write_bytes(b"")
    source = tmp_path / "source.fits"
    target = tmp_path / "target.fits"
    _write_input(source)
    cancel_calls: list[int] = []
    task_directories: list[Path] = []

    def cancel() -> None:
        cancel_calls.append(len(cancel_calls) + 1)
        if len(cancel_calls) >= 2:
            raise _Cancelled("stop")

    def on_run(executable_arg, commands, cancel_arg, timeout) -> None:
        task_directories.append(_write_result(commands).parent)

    fake_session.on_run = on_run
    instance = _ready_driver(monkeypatch, executable)

    with pytest.raises(_Cancelled, match="stop"):
        instance.autostretch(source, target, shadowsclip=-2.8, targetbg=0.25, linked=True, cancel=cancel)

    assert cancel_calls == [1, 2]
    assert not target.exists()
    assert len(task_directories) == 1 and not task_directories[0].exists()


def test_autostretch_passes_timeout_and_propagates_session_timeout(monkeypatch, tmp_path, fake_session):
    executable = tmp_path / "siril-cli.exe"
    executable.write_bytes(b"")
    source = tmp_path / "source.fits"
    target = tmp_path / "target.fits"
    _write_input(source)
    task_directories: list[Path] = []
    monkeypatch.setattr(driver, "PROCESS_TIMEOUT_SECONDS", 7.5)

    def timeout(executable_arg, commands, cancel_arg, timeout_value) -> None:
        task_directories.append(_write_result(commands).parent)
        raise TimeoutError("Siril autostretch exceeded 7.5 seconds")

    fake_session.on_run = timeout
    instance = _ready_driver(monkeypatch, executable)

    with pytest.raises(TimeoutError, match="exceeded"):
        instance.autostretch(source, target, shadowsclip=-2.8, targetbg=0.25, linked=True, cancel=lambda: None)

    assert fake_session.calls[0][3] == 7.5
    assert not target.exists()
    assert len(task_directories) == 1 and not task_directories[0].exists()


def test_autostretch_source_change_during_session_run_prevents_publish(monkeypatch, tmp_path, fake_session):
    executable = tmp_path / "siril-cli.exe"
    executable.write_bytes(b"")
    source = tmp_path / "source.fits"
    target = tmp_path / "target.fits"
    _write_input(source)
    task_directories: list[Path] = []

    def on_run(executable_arg, commands, cancel_arg, timeout) -> None:
        task_directories.append(_write_result(commands).parent)
        source.write_bytes(b"changed during processing")

    fake_session.on_run = on_run
    instance = _ready_driver(monkeypatch, executable)

    with pytest.raises(RuntimeError, match="Source image changed"):
        instance.autostretch(source, target, shadowsclip=-2.8, targetbg=0.25, linked=True, cancel=lambda: None)

    assert not target.exists()
    assert len(task_directories) == 1 and not task_directories[0].exists()


def test_autostretch_publish_does_not_overwrite_target_created_during_run(monkeypatch, tmp_path, fake_session):
    executable = tmp_path / "siril-cli.exe"
    executable.write_bytes(b"")
    source = tmp_path / "source.fits"
    target = tmp_path / "target.fits"
    _write_input(source)
    task_directories: list[Path] = []

    def on_run(executable_arg, commands, cancel_arg, timeout) -> None:
        task_directories.append(_write_result(commands).parent)
        target.write_bytes(b"other owner")

    fake_session.on_run = on_run
    instance = _ready_driver(monkeypatch, executable)

    with pytest.raises(FileExistsError):
        instance.autostretch(source, target, shadowsclip=-2.8, targetbg=0.25, linked=True, cancel=lambda: None)

    assert target.read_bytes() == b"other owner"
    assert len(task_directories) == 1 and not task_directories[0].exists()


def test_autostretch_publish_falls_back_to_exclusive_copy(monkeypatch, tmp_path, fake_session):
    executable = tmp_path / "siril-cli.exe"
    executable.write_bytes(b"")
    source = tmp_path / "source.fits"
    target = tmp_path / "target.fits"
    _write_input(source)
    fake_session.on_run = lambda executable_arg, commands, cancel_arg, timeout: _write_result(commands)

    def no_link(source_path, target_path):
        raise OSError(errno.EXDEV, "cross-device link")

    monkeypatch.setattr(driver.os, "link", no_link)
    instance = _ready_driver(monkeypatch, executable)

    instance.autostretch(source, target, shadowsclip=-2.8, targetbg=0.25, linked=True, cancel=lambda: None)

    assert target.is_file()
    with fits.open(target, mode="readonly") as hdus:
        data = hdus[0].data
        assert data is not None and data.dtype.kind == "f" and data.dtype.itemsize == 4


def test_autostretch_copy_failure_removes_only_the_exclusively_created_target(monkeypatch, tmp_path, fake_session):
    executable = tmp_path / "siril-cli.exe"
    executable.write_bytes(b"")
    source = tmp_path / "source.fits"
    target = tmp_path / "target.fits"
    _write_input(source)
    fake_session.on_run = lambda executable_arg, commands, cancel_arg, timeout: _write_result(commands)

    def no_link(source_path, target_path):
        raise OSError(errno.EXDEV, "cross-device link")

    def failed_copy(origin, destination, length):
        destination.write(b"partial")
        raise OSError("disk full")

    monkeypatch.setattr(driver.os, "link", no_link)
    monkeypatch.setattr(driver.shutil, "copyfileobj", failed_copy)
    instance = _ready_driver(monkeypatch, executable)

    with pytest.raises(OSError, match="disk full"):
        instance.autostretch(source, target, shadowsclip=-2.8, targetbg=0.25, linked=True, cancel=lambda: None)

    assert not target.exists()
