"""Compare preview pixels and port geometry with formal FITS products."""

import pytest

from ..cases import ALL, SCALED_PREVIEWS
from ..checks import check_native_preview


@pytest.mark.parametrize("name", ALL)
def test_native_and_preview(graph, execute, write, sky, stars, name):
    factors = (1, 2) if name in SCALED_PREVIEWS else (1,)
    check_native_preview(graph, execute, write, sky, stars, name, factors)
