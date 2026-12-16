"""Opt-in workloads for official processing nodes. Run this file explicitly with pytest."""

import pytest

from ..cases import ALL, BATCH, SCALED_PREVIEWS, SINGLE_FRAME
from ..checks import check_batch_parity, check_native_preview


@pytest.mark.parametrize("name", BATCH)
@pytest.mark.parametrize("count", [17, 100])
def test_batch_parity(name, count, stars, sky, write, execute, tmp_path):
    check_batch_parity(name, count, stars, sky, write, execute, tmp_path)


@pytest.mark.parametrize("name", [name for name in ALL if name not in SCALED_PREVIEWS])
def test_scaled_preview(graph, execute, write, sky, stars, name):
    check_native_preview(graph, execute, write, sky, stars, name, (2,))


@pytest.mark.parametrize("name", [name for name in BATCH if name not in SINGLE_FRAME])
def test_single_frame_batch(name, stars, sky, write, execute, tmp_path):
    check_batch_parity(name, 1, stars, sky, write, execute, tmp_path)
