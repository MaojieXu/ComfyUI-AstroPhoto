"""Check asymmetric rejection and the valid-sample denominator."""

import numpy as np
import pytest

from astrophoto_software.basic_nodes.nodes.stacking.sigma_stack import combine


def test_sigma_stack_reports_rejected_fraction():
    block = np.stack([np.full((2, 2), value, dtype=np.float32) for value in (1, 1, 1, 1, 100)])
    block[:, 0, 0] = np.nan
    result, fraction = combine(block, sigma_low=3.0, sigma_high=3.0, max_iterations=1)
    assert np.isnan(result[0, 0]) and np.isnan(fraction[0, 0])
    assert result[1, 1] == pytest.approx(1)
    assert fraction[1, 1] == pytest.approx(0.2)
    assert fraction[0, 1] == pytest.approx(0.2)
