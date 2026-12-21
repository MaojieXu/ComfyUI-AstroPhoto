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


def test_sigma_stack_center_estimator_changes_rejection():
    block = np.array([0.0, 0.0, 0.0, 0.0, 9.9], dtype=np.float32).reshape(5, 1, 1)
    robust, robust_fraction = combine(
        block,
        3.0,
        3.0,
        5,
        center_estimator="median",
        deviation_estimator="mad_std",
    )
    mean, mean_fraction = combine(
        block,
        3.0,
        3.0,
        5,
        center_estimator="mean",
        deviation_estimator="mad_std",
    )
    assert robust.item() == pytest.approx(0.0)
    assert robust_fraction.item() == pytest.approx(0.2)
    assert mean.item() == pytest.approx(1.98)
    assert mean_fraction.item() == pytest.approx(0.0)


def test_sigma_stack_deviation_estimator_changes_rejection():
    block = np.array([0.0, 0.0, 0.0, 0.0, 4.0, 5.0], dtype=np.float32).reshape(6, 1, 1)
    mad, mad_fraction = combine(block, 3.0, 3.0, 5, deviation_estimator="mad_std")
    std, std_fraction = combine(block, 3.0, 3.0, 5, deviation_estimator="std")
    assert mad.item() == pytest.approx(0.0)
    assert mad_fraction.item() == pytest.approx(2.0 / 6.0)
    assert std.item() == pytest.approx(1.5)
    assert std_fraction.item() == pytest.approx(0.0)


def test_sigma_stack_rejects_unknown_estimators():
    block = np.arange(6, dtype=np.float32).reshape(2, 1, 3)
    with pytest.raises(ValueError, match="center estimator"):
        combine(block, 3.0, 3.0, 1, center_estimator="mode")
    with pytest.raises(ValueError, match="deviation estimator"):
        combine(block, 3.0, 3.0, 1, deviation_estimator="variance")
