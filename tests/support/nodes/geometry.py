"""Development-only FITS examples for the SDK geometry selectors."""

from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import Any

import numpy
from astropy.io import fits
from astropy.io.fits.header import Header
from numpy.typing import NDArray

from astrophoto.nodes import (
    HostNodeDefinition,
    LocalizedTextValue,
    NodeExecutionContext,
    NodeInputPort,
    NodeOutputPort,
    NodeParameterDescriptor,
    NodePreviewComponent,
    PointSelectorControl,
    RectangleSelectorControl,
    SoftwareBundleDefinition,
)

type PixelMatrixArray = NDArray[numpy.number[Any]]


_read_fixture_fits_reader: Callable[[Path], tuple[PixelMatrixArray, Header]] = partial(fits.getdata, header=True)
_write_fixture_fits_writer: Callable[[Path, PixelMatrixArray, Header], None] = fits.writeto

_FIXTURE_IMAGE_INPUT = NodeInputPort.create_image_input(
    "image", port_display_label=LocalizedTextValue("Image", "图像")
)
_FIXTURE_RESULT_OUTPUT = NodeOutputPort.create_image_output(
    "result", port_display_label=LocalizedTextValue("Result", "结果")
)
_FIXTURE_AREA_PARAMETER = NodeParameterDescriptor.create_rectangle_parameter(
    "area",
    parameter_display_label=LocalizedTextValue("Crop area", "裁剪区域"),
    relative_input_port=_FIXTURE_IMAGE_INPUT,
)
_FIXTURE_SAMPLES_PARAMETER = NodeParameterDescriptor.create_points_parameter(
    "sample_points",
    parameter_display_label=LocalizedTextValue("Sample points", "采样点"),
    relative_input_port=_FIXTURE_IMAGE_INPUT,
)
fixture_crop_preview = NodePreviewComponent(_FIXTURE_IMAGE_INPUT, _FIXTURE_RESULT_OUTPUT)
fixture_points_preview = NodePreviewComponent(_FIXTURE_IMAGE_INPUT, _FIXTURE_RESULT_OUTPUT)


def _is_header_top_down(fits_header_record: Header) -> bool:
    """Check whether FITS storage rows follow display order."""
    return (
        "ROWORDER" in fits_header_record
        and str(fits_header_record["ROWORDER"]).strip().upper() == "TOP-DOWN"
    )


def _crop_selected_region(node_execution_context: NodeExecutionContext) -> None:
    """Select the requested rectangle in source row order.

    Args:
        node_execution_context: Execution context carrying inputs and parameters.
    """
    source_pixel_values, source_fits_header = _read_fixture_fits_reader(
        node_execution_context[_FIXTURE_IMAGE_INPUT]
    )
    selected_crop_area = node_execution_context[_FIXTURE_AREA_PARAMETER]
    if selected_crop_area is not None:
        (
            crop_origin_x,
            crop_origin_y,
            crop_region_width_pixels,
            crop_region_height_pixels,
        ) = selected_crop_area
        # The selector uses display rows, while CRPIX follows the stored FITS axes.
        source_row_index = (
            crop_origin_y
            if _is_header_top_down(source_fits_header)
            else source_pixel_values.shape[-2]
            - crop_origin_y
            - crop_region_height_pixels
        )
        source_pixel_values = source_pixel_values[
            ...,
            source_row_index : source_row_index + crop_region_height_pixels,
            crop_origin_x : crop_origin_x + crop_region_width_pixels,
        ]
        for header_keyword_name, coordinate_offset_value in (
            ("CRPIX1", crop_origin_x),
            ("CRPIX2", source_row_index),
        ):
            if header_keyword_name in source_fits_header:
                source_fits_header[header_keyword_name] = (
                    float(source_fits_header[header_keyword_name])
                    - coordinate_offset_value
                )
    _write_fixture_fits_writer(
        node_execution_context.get_output_path(_FIXTURE_RESULT_OUTPUT),
        source_pixel_values,
        source_fits_header,
    )


def _apply_sample_point_subtraction(
    node_execution_context: NodeExecutionContext,
) -> None:
    """Apply the fixture transform at the selected image coordinates.

    Args:
        node_execution_context: Execution context carrying inputs and parameters.
    """
    source_pixel_values, source_fits_header = _read_fixture_fits_reader(
        node_execution_context[_FIXTURE_IMAGE_INPUT]
    )
    sampled_coordinate_pairs = node_execution_context[
        _FIXTURE_SAMPLES_PARAMETER
    ]
    if sampled_coordinate_pairs:
        sample_column_indices, sample_row_indices = zip(
            *sampled_coordinate_pairs,
            strict=True,
        )
        if not _is_header_top_down(source_fits_header):
            sample_row_indices = tuple(
                source_pixel_values.shape[-2] - 1 - image_row_index
                for image_row_index in sample_row_indices
            )
        sampled_mean_value = source_pixel_values[
            ...,
            sample_row_indices,
            sample_column_indices,
        ].mean(axis=-1)
        source_pixel_values = source_pixel_values - sampled_mean_value[
            ...,
            None,
            None,
        ]
    _write_fixture_fits_writer(
        node_execution_context.get_output_path(_FIXTURE_RESULT_OUTPUT),
        source_pixel_values,
        source_fits_header,
    )


SDK_GEOMETRY_BUNDLE = SoftwareBundleDefinition(
    registered_software_identifier="sdk_geometry",
    software_display_name=LocalizedTextValue("SDK", "SDK"),
    software_description_text=LocalizedTextValue("Development geometry examples", "开发几何示例"),
    declared_node_definitions=(
        HostNodeDefinition(
            "AstroPhotoSdkCrop",
            LocalizedTextValue("SDK Crop", "SDK 裁剪"),
            (_FIXTURE_RESULT_OUTPUT,),
            _crop_selected_region,
            display_description_text=LocalizedTextValue(
                "Keep the selected rectangle.", "保留所选矩形区域。"
            ),
            declared_input_ports=(_FIXTURE_IMAGE_INPUT,),
            declared_parameter_descriptors=(_FIXTURE_AREA_PARAMETER,),
            declared_component_descriptors=(
                fixture_crop_preview,
                RectangleSelectorControl(
                    fixture_crop_preview,
                    _FIXTURE_AREA_PARAMETER,
                    crop_output_port=_FIXTURE_RESULT_OUTPUT,
                ),
            ),
        ),
        HostNodeDefinition(
            "AstroPhotoSdkPoints",
            LocalizedTextValue("SDK Subtract Sample Mean", "SDK 减去采样均值"),
            (_FIXTURE_RESULT_OUTPUT,),
            _apply_sample_point_subtraction,
            display_description_text=LocalizedTextValue(
                "Subtract the selected sample mean from each channel.",
                "从每个通道减去该通道的采样点均值。",
            ),
            declared_input_ports=(_FIXTURE_IMAGE_INPUT,),
            declared_parameter_descriptors=(_FIXTURE_SAMPLES_PARAMETER,),
            declared_component_descriptors=(
                fixture_points_preview,
                PointSelectorControl(
                    fixture_points_preview,
                    _FIXTURE_SAMPLES_PARAMETER,
                ),
            ),
        ),
    ),
)
