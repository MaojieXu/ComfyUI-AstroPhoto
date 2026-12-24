"""Opt-in timings for Siril CLI discovery and autostretch processing."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from statistics import median
from time import perf_counter
from typing import TypeVar

import numpy as np
import pytest
from astropy.io import fits

FULL_FRAME = (6000, 4000)
SIZES = (
    ("1024", 1024, 1024),
    ("2048", 2048, 2048),
    ("4096", 4096, 4096),
    ("full-frame", *FULL_FRAME),
)
WARMUP_RUNS = 1
MEASURED_RUNS = 5
BATCH_FRAMES = 4
BATCH_SIZE = 1024
SHADOW_CLIP = -2.8
TARGET_BACKGROUND = 0.25
LINKED = True

T = TypeVar("T")


def _never_cancel() -> None:
    return None


def _write_synthetic_fits(path: Path, width: int, height: int, frame_index: int = 0) -> None:
    data = np.empty((height, width), dtype=np.uint16)
    columns = np.arange(width, dtype=np.uint32)
    for row in range(height):
        data[row] = 1000 + (columns + row * 7 + frame_index * 257) % 50000
    fits.writeto(path, data, header=fits.Header({"BUNIT": "ADU"}), overwrite=False)


def _assert_fits_output(path: Path, shape: tuple[int, int]) -> None:
    assert path.is_file() and path.stat().st_size > 0
    with fits.open(path, memmap=True, do_not_scale_image_data=True) as hdus:
        image = hdus[0].data
        assert image is not None
        assert image.shape == shape
        y_step = max(1, shape[0] // 64)
        x_step = max(1, shape[1] // 64)
        sample = np.array(image[::y_step, ::x_step], copy=True)
    assert sample.size > 0 and np.isfinite(sample).all()


def _repeat[T](operation: Callable[[], T]) -> tuple[list[T], list[float]]:
    """Run the selected Siril operation for the configured sample count."""
    results: list[T] = []
    durations: list[float] = []
    for attempt in range(WARMUP_RUNS + MEASURED_RUNS):
        started = perf_counter()
        result = operation()
        elapsed = (perf_counter() - started) * 1000.0
        if attempt >= WARMUP_RUNS:
            results.append(result)
            durations.append(elapsed)
    return results, durations


def _measure_single_autostretch(
    siril_driver,
    source: Path,
    target_dir: Path,
    label: str,
    shape: tuple[int, int],
) -> list[float]:
    durations: list[float] = []
    for attempt in range(WARMUP_RUNS + MEASURED_RUNS):
        target = target_dir / f"{label}-{attempt}.fits"
        target.unlink(missing_ok=True)
        started = perf_counter()
        try:
            siril_driver.autostretch(
                source,
                target,
                shadowsclip=SHADOW_CLIP,
                targetbg=TARGET_BACKGROUND,
                linked=LINKED,
                cancel=_never_cancel,
            )
            elapsed = (perf_counter() - started) * 1000.0
            _assert_fits_output(target, shape)
        finally:
            target.unlink(missing_ok=True)
        if attempt >= WARMUP_RUNS:
            durations.append(elapsed)
    return durations


@pytest.fixture(scope="module")
def siril_driver():
    """Provide a driver bound to the installed Siril executable."""
    from astrophoto_software.siril.adapter import driver

    executable = driver.detect()
    if executable is None:
        pytest.skip("Siril CLI was not detected")
    status, version = driver.validate(executable)
    assert status == "ready", status
    assert version
    return driver.SirilDriver(executable)


@pytest.mark.parametrize(("label", "width", "height"), SIZES)
def test_autostretch_sizes(siril_driver, tmp_path, label, width, height):
    source_dir = tmp_path / "source"
    target_dir = tmp_path / "target"
    source_dir.mkdir()
    target_dir.mkdir()
    source = source_dir / "frame.fits"
    shape = (height, width)
    _write_synthetic_fits(source, width, height)

    durations = _measure_single_autostretch(siril_driver, source, target_dir, label, shape)

    assert len(durations) == MEASURED_RUNS
    print(f"autostretch {width}x{height}: median {median(durations):.3f} ms over {MEASURED_RUNS} runs")


def test_autostretch_batch(siril_driver, tmp_path):
    source_dir = tmp_path / "source"
    target_dir = tmp_path / "target"
    source_dir.mkdir()
    target_dir.mkdir()
    sources = [source_dir / f"frame-{index:02d}.fits" for index in range(BATCH_FRAMES)]
    for index, source in enumerate(sources):
        _write_synthetic_fits(source, BATCH_SIZE, BATCH_SIZE, frame_index=index)

    durations: list[float] = []
    for attempt in range(WARMUP_RUNS + MEASURED_RUNS):
        targets = [target_dir / f"batch-{attempt}-{index:02d}.fits" for index in range(BATCH_FRAMES)]
        for target in targets:
            target.unlink(missing_ok=True)
        started = perf_counter()
        try:
            for source, target in zip(sources, targets, strict=True):
                siril_driver.autostretch(
                    source,
                    target,
                    shadowsclip=SHADOW_CLIP,
                    targetbg=TARGET_BACKGROUND,
                    linked=LINKED,
                    cancel=_never_cancel,
                )
            elapsed = (perf_counter() - started) * 1000.0
            for target in targets:
                _assert_fits_output(target, (BATCH_SIZE, BATCH_SIZE))
        finally:
            for target in targets:
                target.unlink(missing_ok=True)
        if attempt >= WARMUP_RUNS:
            durations.append(elapsed)

    per_frame = [duration / BATCH_FRAMES for duration in durations]
    print(
        f"autostretch batch {BATCH_FRAMES}x{BATCH_SIZE}x{BATCH_SIZE}: "
        f"median total {median(durations):.3f} ms, per frame {median(per_frame):.3f} ms over {MEASURED_RUNS} batches"
    )


def test_detect_and_version():
    """Measure local Siril detection and version checks."""
    from astrophoto_software.siril.adapter import driver

    locations, detect_durations = _repeat(driver.detect)
    missing = [location is None for location in locations]
    assert all(missing) or not any(missing), locations
    if all(missing):
        print(f"detect: median {median(detect_durations):.3f} ms; Siril CLI was not detected")
        pytest.skip("Siril CLI was not detected")

    executable = locations[0]
    assert isinstance(executable, Path)
    assert all(location == executable for location in locations)
    validations, validation_durations = _repeat(lambda: driver.validate(executable))
    assert all(status == "ready" for status, _ in validations), validations[0]
    versions = [version for _, version in validations]
    assert all(versions)
    print(
        f"detect: median {median(detect_durations):.3f} ms; "
        f"validate: median {median(validation_durations):.3f} ms; "
        f"path={executable}; version={versions[0]}"
    )
