"""Verify ordered RGB section reads, shape checks, and cancellation."""

import numpy as np
import pytest
from astropy.io import fits

from astrophoto_software.basic_nodes.nodes.stacking import sections


def _write_frames(tmp_path, values):
    paths = []
    for index, pixels in enumerate(values):
        path = tmp_path / f"{index:02d}.fits"
        fits.writeto(path, np.asarray(pixels, dtype=np.float32), fits.Header({"EXPTIME": 30}))
        paths.append(path)
    return tuple(paths)


def test_integrate_reads_ordered_rgb_chunks(tmp_path, monkeypatch):
    first = np.arange(30, dtype=np.float32).reshape(3, 5, 2)
    second = (first + 100.0).astype(np.float32)
    frames = _write_frames(tmp_path, [first, second])
    shapes = []
    checkpoints = 0

    def checkpoint():
        nonlocal checkpoints
        checkpoints += 1

    def combine(block):
        shapes.append(block.shape)
        assert np.array_equal(block[1], block[0] + 100.0)
        return block[0].copy()

    monkeypatch.setattr(sections, "_SECTION_BYTES", 2 * 2 * 4 * 3 * 2)
    result, header = sections.integrate(frames, checkpoint, combine)

    np.testing.assert_array_equal(result, first)
    assert shapes == [(2, 3, 2, 2), (2, 3, 2, 2), (2, 3, 1, 2)]
    assert header["EXPTIME"] == 30
    assert checkpoints == 6


def test_integrate_rejects_mismatched_frame_shape(tmp_path):
    frames = _write_frames(
        tmp_path,
        [np.zeros((2, 2), dtype=np.float32), np.zeros((3, 2), dtype=np.float32)],
    )
    with pytest.raises(ValueError, match="Stack expected"):
        sections.integrate(frames, lambda: None, lambda block: block[0].copy())


def test_integrate_propagates_checkpoint_cancellation(tmp_path):
    frames = _write_frames(
        tmp_path,
        [np.ones((2, 2), dtype=np.float32), np.full((2, 2), 2.0, dtype=np.float32)],
    )
    calls = 0

    def checkpoint():
        nonlocal calls
        calls += 1
        if calls == 2:
            raise RuntimeError("cancelled")

    with pytest.raises(RuntimeError, match="cancelled"):
        sections.integrate(frames, checkpoint, lambda block: block[0].copy())
    assert calls == 2
