"""Verify reference normalization, chunk consistency, and node control metadata."""

from pathlib import Path

import numpy as np
import pytest
from astropy.io import fits

from astrophoto_software.basic_nodes import environment as stacking_environment
from astrophoto_software.basic_nodes.environment import BasicNodesEnvironment
from astrophoto_software.basic_nodes.nodes.stacking.median_stack import NODE as MEDIAN_STACK
from astrophoto_software.basic_nodes.nodes.stacking.sigma_stack import NODE as SIGMA_STACK


def _write_frames(directory: Path, values: list[np.ndarray]) -> tuple[Path, ...]:
    frames = []
    for index, value in enumerate(values):
        path = directory / f"{index:02d}.fits"
        fits.writeto(path, np.asarray(value, dtype=np.float32))
        frames.append(path)
    return tuple(frames)


def _normalized_first_frame(
    frames: tuple[Path, ...],
    *,
    normalization: str,
    reference_frame: int = 0,
) -> np.ndarray:
    def first(block: np.ndarray) -> tuple[np.ndarray, None]:
        return block[0].copy(), None

    result, _ = BasicNodesEnvironment().integrate(
        frames,
        lambda: None,
        first,
        normalization=normalization,
        reference_frame=reference_frame,
    )
    return result


@pytest.mark.parametrize(
    ("normalization", "expected"),
    [
        ("none", [0.0, 2.0, 4.0, 6.0]),
        ("additive", [8.5, 10.5, 12.5, 14.5]),
        ("multiplicative", [0.0, 2.0 * 11.5 / 3.0, 4.0 * 11.5 / 3.0, 6.0 * 11.5 / 3.0]),
        ("additive_scaling", [10.0, 11.0, 12.0, 13.0]),
        ("multiplicative_scaling", [10.0, 11.0, 12.0, 13.0]),
    ],
)
def test_reference_normalization_modes(tmp_path, normalization, expected):
    frames = _write_frames(
        tmp_path,
        [
            np.array([[0.0, 2.0], [4.0, 6.0]], dtype=np.float32),
            np.array([[10.0, 11.0], [12.0, 13.0]], dtype=np.float32),
        ],
    )
    result = _normalized_first_frame(frames, normalization=normalization, reference_frame=1)
    np.testing.assert_allclose(result, np.asarray(expected).reshape(2, 2), rtol=1e-6, atol=1e-6)


def test_normalization_uses_selected_reference_and_keeps_invalid_samples(tmp_path):
    frames = _write_frames(
        tmp_path,
        [
            np.array([[0.0, np.nan], [4.0, 6.0]], dtype=np.float32),
            np.array([[10.0, 11.0], [12.0, 13.0]], dtype=np.float32),
            np.array([[20.0, 21.0], [22.0, 23.0]], dtype=np.float32),
        ],
    )
    first_reference = _normalized_first_frame(frames, normalization="additive", reference_frame=0)
    second_reference = _normalized_first_frame(frames, normalization="additive_scaling", reference_frame=1)
    np.testing.assert_array_equal(first_reference, [[0.0, np.nan], [4.0, 6.0]])
    np.testing.assert_allclose(second_reference, [[9.5, np.nan], [11.5, 12.5]], equal_nan=True)


@pytest.mark.parametrize(
    ("normalization", "expected"),
    [
        ("additive_scaling", [7.0, 9.0, 11.0, 13.0]),
        ("multiplicative_scaling", [0.0, 20.0 / 3.0, 40.0 / 3.0, 20.0]),
    ],
)
def test_scaling_does_not_flatten_when_reference_mad_is_zero(tmp_path, normalization, expected):
    frames = _write_frames(
        tmp_path,
        [
            np.array([[0.0, 2.0], [4.0, 6.0]], dtype=np.float32),
            np.full((2, 2), 10.0, dtype=np.float32),
        ],
    )
    result = _normalized_first_frame(frames, normalization=normalization, reference_frame=1)
    np.testing.assert_allclose(result, np.asarray(expected).reshape(2, 2), rtol=1e-6, atol=1e-6)


def test_multiplicative_scaling_uses_residual_after_center_alignment(tmp_path):
    reference = np.array([[10.0, 11.0], [12.0, 13.0]], dtype=np.float32)
    frames = _write_frames(tmp_path, [reference * 2.0, reference])
    result = _normalized_first_frame(frames, normalization="multiplicative_scaling", reference_frame=1)
    np.testing.assert_allclose(result, reference, rtol=1e-6, atol=1e-6)


@pytest.mark.parametrize("normalization", ["multiplicative", "multiplicative_scaling"])
@pytest.mark.parametrize(
    "source,reference",
    [
        ([[-3.0, 0.0], [0.0, 3.0]], [[10.0, 11.0], [12.0, 13.0]]),
        ([[0.0, 2.0], [4.0, 6.0]], [[-1.0, 0.0], [0.0, 1.0]]),
    ],
)
def test_multiplicative_modes_reject_zero_medians(tmp_path, normalization, source, reference):
    frames = _write_frames(
        tmp_path,
        [
            np.asarray(source, dtype=np.float32),
            np.asarray(reference, dtype=np.float32),
        ],
    )
    with pytest.raises(ValueError, match="median"):
        _normalized_first_frame(frames, normalization=normalization, reference_frame=1)


def test_normalization_rejects_reference_outside_sequence(tmp_path):
    frames = _write_frames(tmp_path, [np.zeros((2, 2), dtype=np.float32)])
    with pytest.raises(ValueError, match="reference frame"):
        _normalized_first_frame(frames, normalization="additive", reference_frame=1)
    with pytest.raises(ValueError, match="Unsupported normalization"):
        _normalized_first_frame(frames, normalization="unknown")


def test_normalization_statistics_are_shared_across_sections(tmp_path, monkeypatch):
    frames = _write_frames(
        tmp_path,
        [
            np.arange(0.0, 16.0, 2.0, dtype=np.float32).reshape(4, 2),
            np.arange(10.0, 26.0, 2.0, dtype=np.float32).reshape(4, 2),
        ],
    )
    monkeypatch.setattr(stacking_environment, "_SECTION_BYTES", 16)
    sections = []

    def collect(block: np.ndarray) -> tuple[np.ndarray, None]:
        sections.append(block[0].copy())
        return block[0].copy(), None

    result, _ = BasicNodesEnvironment().integrate(
        frames,
        lambda: None,
        collect,
        normalization="additive_scaling",
        reference_frame=1,
    )
    assert len(sections) == 4
    np.testing.assert_allclose(result, np.arange(10.0, 26.0, 2.0).reshape(4, 2))
    np.testing.assert_allclose(np.concatenate(sections, axis=0), result)


def test_stacking_nodes_append_advanced_controls_with_conditional_reference():
    expected_parameters = {
        MEDIAN_STACK: ("min_valid_frames", "normalization", "reference_frame"),
        SIGMA_STACK: (
            "sigma_low",
            "sigma_high",
            "max_iterations",
            "center_estimator",
            "deviation_estimator",
            "normalization",
            "reference_frame",
        ),
    }
    for node, identifiers in expected_parameters.items():
        assert tuple(parameter.id for parameter in node.parameters) == identifiers
        for parameter in node.parameters:
            assert parameter.label.en and parameter.label.zh
            assert parameter.description and parameter.description.en and parameter.description.zh
        controls = {component.bind: component for component in node.components if hasattr(component, "bind")}
        normalization = next(parameter for parameter in node.parameters if parameter.id == "normalization")
        reference = next(parameter for parameter in node.parameters if parameter.id == "reference_frame")
        for parameter in node.parameters:
            if parameter.id != "sigma_low" and parameter.id != "sigma_high" and parameter.id != "max_iterations":
                assert controls[parameter].advanced is True
        assert controls[reference].visible_when == (
            normalization,
            ("additive", "multiplicative", "additive_scaling", "multiplicative_scaling"),
        )
