"""Small arrays shared by the independent node algorithms."""

import numpy as np
import pytest


@pytest.fixture
def curve():
    return np.array([-1.0, 0.0, 0.001, 0.1, 0.5, 1.0, 1.2])


@pytest.fixture
def rgb(sky):
    return np.stack([sky, sky * 2, sky * 3])


@pytest.fixture
def noisy():
    plane = np.random.default_rng(38).normal(0.15, 0.01, (64, 64)).astype("f4")
    plane[:, 32:] += 0.6
    plane[40, 15] = 1.0
    return plane
