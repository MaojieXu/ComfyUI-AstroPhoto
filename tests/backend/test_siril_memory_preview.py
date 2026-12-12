from concurrent.futures import ThreadPoolExecutor
from multiprocessing.shared_memory import SharedMemory
from unittest.mock import Mock

import numpy as np
import pytest

from astrophoto_software.siril import memory_preview, preview_worker


def test_worker_reuses_only_bounded_display_mappings(monkeypatch):
    monkeypatch.setattr(memory_preview, "MIN_REUSABLE_DISPLAY_BYTES", 10)
    monkeypatch.setattr(memory_preview, "MAX_REUSABLE_DISPLAY_BYTES", 20)
    allocations = []

    def allocate(*, create, size):
        assert create
        mapping = Mock(size=size)
        allocations.append(mapping)
        return mapping

    monkeypatch.setattr(memory_preview, "SharedMemory", allocate)
    worker = memory_preview.SirilMemoryPreview.__new__(memory_preview.SirilMemoryPreview)
    worker._display_buffer = None
    with worker._display_mapping(12) as first:
        pass
    with worker._display_mapping(12) as repeated:
        assert repeated is first
    assert len(allocations) == 1
    first.close.assert_not_called()
    with worker._display_mapping(9) as smaller:
        first.close.assert_called_once()
        smaller.close.assert_not_called()
    smaller.close.assert_called_once()
    assert worker._display_buffer is None


@pytest.mark.parametrize("bottom_up", [False, True])
@pytest.mark.parametrize("unsigned16", [False, True])
def test_worker_writes_display_strips_in_view_order(bottom_up, unsigned16):
    if unsigned16:
        data = np.linspace(0, 65535, 3 * 17 * 19, dtype=np.uint16).reshape(3, 17, 19)
    else:
        data = np.linspace(.05, .85, 3 * 17 * 19, dtype=np.float32).reshape(3, 17, 19)
    channels, height, width = data.shape

    class Bridge:
        def get_image_pixeldata(self, region):
            x, y, region_width, rows = region
            assert x == 0 and region_width == width
            start = height - y - rows
            return data[:, start:start + rows]

    mapping = SharedMemory(create=True, size=data.size)
    try:
        with ThreadPoolExecutor(max_workers=3) as pool:
            result = preview_worker.write_display(Bridge(), {"shape": (channels, height, width),
                                                  "strip_rows": 5, "pixels": mapping.name,
                                                  "bottom_up": bottom_up, "unsigned16": unsigned16}, pool)
        assert not result["has_invalid"]
        expected = np.rint((data.astype(np.float64) / (65535 if unsigned16 else 1)) * 255).astype(np.uint8)
        actual = np.ndarray(data.shape, dtype=np.uint8, buffer=mapping.buf)
        try:
            np.testing.assert_array_equal(actual, expected[:, ::-1] if bottom_up else expected)
        finally:
            del actual
    finally:
        mapping.unlink()
        mapping.close()


def test_unsigned16_display_table_matches_fits_quantization_for_every_sample():
    pixels = np.arange(65536, dtype=np.float64)
    expected = np.rint(pixels / 65535 * 255).astype(np.uint8)
    np.testing.assert_array_equal(preview_worker.unsigned16_display_table(), expected)
