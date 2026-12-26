"""Verify Image Stack methods, invalid handling, and node execution."""

from unittest.mock import Mock

import numpy
import pytest
from astropy.io import fits

from astrophoto.nodes import (
    ChoiceSelectControl,
    NodeExecutionContext,
    NodePreviewComponent,
    SliderControlComponent,
)
from astrophoto_software.basic_nodes.environment import BasicNodesEnvironment
from astrophoto_software.basic_nodes.nodes.stacking import sections
from astrophoto_software.basic_nodes.nodes.stacking.image_stack import (
    IMAGE_STACK_NODE_DEFINITION,
    SIGMA_CLIPPING_THRESHOLD_PARAMETER,
    SOURCE_FRAMES_INPUT,
    STACKED_IMAGE_OUTPUT,
    STACKING_METHOD_PARAMETER,
    calculate_stack_combination,
    run_image_stack_node,
)


def test_mean_ignores_invalid_samples_and_leaves_empty_pixels_nan():
    """Average finite frame samples per pixel and keep empty pixels as NaN."""
    source_block_pixels = numpy.array(
        [
            [[1.0, numpy.nan], [5.0, numpy.nan]],
            [[3.0, numpy.nan], [7.0, numpy.nan]],
            [[numpy.nan, numpy.nan], [9.0, numpy.nan]],
        ],
        dtype=numpy.float32,
    )
    mean_result_pixels = calculate_stack_combination(
        source_block_pixels, stacking_method_name="mean"
    )
    assert mean_result_pixels.dtype == numpy.float32
    numpy.testing.assert_allclose(
        mean_result_pixels,
        [[2.0, numpy.nan], [7.0, numpy.nan]],
        equal_nan=True,
    )


def test_median_ignores_invalid_samples_and_leaves_empty_pixels_nan():
    """Take the median of finite frame samples and keep empty pixels as NaN."""
    source_block_pixels = numpy.array(
        [
            [[1.0, numpy.nan], [1.0, numpy.nan]],
            [[100.0, numpy.nan], [2.0, numpy.nan]],
            [[3.0, numpy.nan], [100.0, numpy.nan]],
        ],
        dtype=numpy.float32,
    )
    median_result_pixels = calculate_stack_combination(
        source_block_pixels, stacking_method_name="median"
    )
    numpy.testing.assert_allclose(
        median_result_pixels,
        [[3.0, numpy.nan], [2.0, numpy.nan]],
        equal_nan=True,
    )


def test_median_checks_block_finiteness_once(monkeypatch):
    """Reject both signs of infinity in a read-only frame block with a single mask."""
    source_block_pixels = numpy.array([[[numpy.inf, -numpy.inf]], [[1, 2]], [[3, 4]]], dtype=numpy.float32)
    source_block_pixels.flags.writeable = False
    finite_check_mock = Mock(wraps=numpy.isfinite)
    with monkeypatch.context() as numpy_patch_context:
        numpy_patch_context.setattr(numpy, "isfinite", finite_check_mock)
        median_result_pixels = calculate_stack_combination(source_block_pixels, "median")
    numpy.testing.assert_array_equal(median_result_pixels, [[2, 3]])
    assert sum(
        check_call_record.args[0] is source_block_pixels for check_call_record in finite_check_mock.call_args_list
    ) == 1


def test_sigma_clipped_mean_rejects_outliers_unless_threshold_is_high():
    """Clip outliers at the default sigma while a large sigma leaves samples intact."""
    source_block_pixels = numpy.array(
        [0.0, 1.0, 2.0, 3.0, 4.0, 10.0, 100.0, numpy.nan], dtype=numpy.float32
    )
    source_block_pixels = source_block_pixels.reshape(8, 1, 1)
    source_block_pixels = numpy.concatenate(
        [
            source_block_pixels,
            numpy.full((8, 1, 1), numpy.nan, dtype=numpy.float32),
        ],
        axis=2,
    )

    sigma_clipped_pixels = calculate_stack_combination(source_block_pixels)
    assert sigma_clipped_pixels.dtype == numpy.float32
    numpy.testing.assert_allclose(
        sigma_clipped_pixels, [[2.0, numpy.nan]], equal_nan=True
    )

    unclipped_mean_pixels = calculate_stack_combination(
        source_block_pixels, sigma_clipping_threshold=1000.0
    )
    assert unclipped_mean_pixels[0, 0] == pytest.approx(120.0 / 7.0, rel=1e-5)


def test_rejects_unknown_method_and_nonpositive_sigma():
    """Reject an unknown stacking method and a non-positive sigma threshold."""
    source_block_pixels = numpy.zeros((3, 1, 1), dtype=numpy.float32)
    with pytest.raises(ValueError, match="method"):
        calculate_stack_combination(
            source_block_pixels, stacking_method_name="maximum"
        )
    with pytest.raises(ValueError, match="sigma"):
        calculate_stack_combination(
            source_block_pixels, sigma_clipping_threshold=0.0
        )


def test_image_stack_declares_single_result_and_minimal_parameters():
    """Declare image stack outputs, parameter defaults, visibility, and preview."""
    assert IMAGE_STACK_NODE_DEFINITION.node_type_identifier == "AstroPhotoImageStack"
    assert IMAGE_STACK_NODE_DEFINITION.declared_output_ports == (STACKED_IMAGE_OUTPUT,)
    assert [
        stack_node_parameter.declared_parameter_identifier
        for stack_node_parameter in IMAGE_STACK_NODE_DEFINITION.declared_parameter_descriptors
    ] == [
        "method",
        "sigma",
    ]
    assert STACKING_METHOD_PARAMETER.default_parameter_value == "sigma_clipped_mean"
    assert STACKING_METHOD_PARAMETER.choice_option_values == (
        "mean",
        "median",
        "sigma_clipped_mean",
    )
    assert SIGMA_CLIPPING_THRESHOLD_PARAMETER.default_parameter_value == 3.0
    assert IMAGE_STACK_NODE_DEFINITION.category_label_text is not None
    assert (
        IMAGE_STACK_NODE_DEFINITION.category_label_text.english_text_value,
        IMAGE_STACK_NODE_DEFINITION.category_label_text.chinese_text_value,
    ) == ("Registration & Stacking", "配准与叠加")
    stack_control_components = [
        stack_node_component
        for stack_node_component in IMAGE_STACK_NODE_DEFINITION.declared_component_descriptors
        if isinstance(
            stack_node_component,
            (ChoiceSelectControl, SliderControlComponent),
        )
    ]
    assert [
        type(stack_control_component)
        for stack_control_component in stack_control_components
    ] == [ChoiceSelectControl, SliderControlComponent]
    assert stack_control_components[1].control_visibility_condition == (
        STACKING_METHOD_PARAMETER,
        ("sigma_clipped_mean",),
    )
    (stack_preview_component,) = [
        stack_node_component
        for stack_node_component in IMAGE_STACK_NODE_DEFINITION.declared_component_descriptors
        if isinstance(stack_node_component, NodePreviewComponent)
    ]
    assert stack_preview_component.preview_source_ports == (
        SOURCE_FRAMES_INPUT,
        STACKED_IMAGE_OUTPUT,
    )
    assert stack_preview_component.default_preview_port is STACKED_IMAGE_OUTPUT


def test_execute_writes_median_result_in_bounded_sections(tmp_path, monkeypatch, stacking_frame_writer):
    """Stack median frames in bounded sections and save a Float32 FITS result."""
    frame_pixel_arrays = [
        numpy.array(
            [[1.0, 10.0], [100.0, numpy.nan], [5.0, 6.0], [7.0, 8.0]],
            dtype=numpy.float32,
        ),
        numpy.array(
            [[3.0, 20.0], [numpy.nan, numpy.nan], [5.0, 6.0], [7.0, 8.0]],
            dtype=numpy.float32,
        ),
        numpy.array(
            [[5.0, 30.0], [numpy.nan, numpy.nan], [5.0, 6.0], [7.0, 8.0]],
            dtype=numpy.float32,
        ),
    ]
    frame_file_paths = stacking_frame_writer(frame_pixel_arrays, exposure_time_seconds=60)
    output_file_path = tmp_path / "stacked.fits"
    checkpoint_progress_mock = Mock()

    monkeypatch.setattr(
        sections, "_SECTION_BUFFER_MAX_BYTES", len(frame_pixel_arrays) * frame_pixel_arrays[0][0].nbytes
    )
    node_execution_context = NodeExecutionContext(
        {
            SOURCE_FRAMES_INPUT: frame_file_paths,
            STACKING_METHOD_PARAMETER: "median",
            SIGMA_CLIPPING_THRESHOLD_PARAMETER: 3.0,
        },
        {STACKED_IMAGE_OUTPUT: (output_file_path,)},
        BasicNodesEnvironment(),
        checkpoint_progress_mock,
    )

    run_image_stack_node(node_execution_context)

    stacked_result_pixels, stacked_fits_header = fits.getdata(
        output_file_path, header=True
    )
    expected_stacked_pixels = numpy.array(
        [[3.0, 20.0], [100.0, numpy.nan], [5.0, 6.0], [7.0, 8.0]],
        dtype=numpy.float32,
    )
    assert (
        stacked_result_pixels.dtype.kind == "f"
        and stacked_result_pixels.dtype.itemsize == 4
    )
    numpy.testing.assert_allclose(
        stacked_result_pixels, expected_stacked_pixels, equal_nan=True
    )
    assert (
        stacked_fits_header["EXPTIME"] == 60
        and stacked_fits_header["BITPIX"] == -32
    )
    assert checkpoint_progress_mock.call_count == len(frame_pixel_arrays) * expected_stacked_pixels.shape[0] + 1
