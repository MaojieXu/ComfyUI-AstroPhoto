"""Development-only FITS fixtures authored through the public SDK."""

from collections.abc import Callable
from functools import partial
from pathlib import Path

import numpy
from astropy.io import fits
from astropy.io.fits.header import Header
from numpy.typing import NDArray

from astrophoto.nodes import (
    BatchExecutionPolicy,
    HostNodeDefinition,
    LocalizedTextValue,
    NodeExecutionContext,
    NodeInputPort,
    NodeOutputPort,
    NodeParameterDescriptor,
    NodePreviewComponent,
    SliderControlComponent,
    SoftwareBundleDefinition,
)

fits_writer_callback: Callable[
    [Path, NDArray[numpy.float32], Header],
    None,
] = fits.writeto
fits_reader_callback: Callable[
    [Path],
    tuple[NDArray[numpy.float32], Header],
] = partial(fits.getdata, header=True)
fits_header_factory: Callable[[], Header] = Header

SDK_LEVEL_PARAMETER = NodeParameterDescriptor.create_integer_parameter(
    "level",
    parameter_display_label=LocalizedTextValue("Level", "亮度"),
    default_parameter_value=2,
    minimum_allowed_value=1,
    maximum_allowed_value=10,
)
SDK_IMAGE_OUTPUT = NodeOutputPort.create_image_output(
    "image", port_display_label=LocalizedTextValue("Image", "图像")
)
SDK_FRAMES_OUTPUT = NodeOutputPort.create_sequence_output(
    "frames",
    port_display_label=LocalizedTextValue("Frames", "序列"),
    sequence_member_count=2,
)


def generate_sdk_source(node_execution_context: NodeExecutionContext) -> None:
    """Write a deterministic ramp and an ordered sequence with per-frame offsets.

    Args:
        node_execution_context: Execution context supplying parameters and output paths.
    """
    ramp_pixel_values = numpy.arange(1024, dtype=numpy.float32).reshape(32, 32)
    offset_pixel_values = (
        ramp_pixel_values + node_execution_context[SDK_LEVEL_PARAMETER]
    )
    generated_fits_header = fits_header_factory()
    generated_fits_header["ROWORDER"] = "TOP-DOWN"
    fits_writer_callback(
        node_execution_context.get_output_path(SDK_IMAGE_OUTPUT),
        offset_pixel_values,
        generated_fits_header,
    )
    for sequence_frame_index in range(SDK_FRAMES_OUTPUT.sequence_member_count):
        fits_writer_callback(
            node_execution_context.get_output_path(SDK_FRAMES_OUTPUT, sequence_frame_index),
            offset_pixel_values + sequence_frame_index,
            generated_fits_header,
        )


SDK_SOURCE_DEFINITION = HostNodeDefinition(
    "AstroPhotoSdkSource",
    LocalizedTextValue("SDK Source", "SDK 测试源"),
    (SDK_IMAGE_OUTPUT, SDK_FRAMES_OUTPUT),
    generate_sdk_source,
    display_description_text=LocalizedTextValue("Generate an image and two frames.", "生成单张图像和两帧序列。"),
    declared_parameter_descriptors=(SDK_LEVEL_PARAMETER,),
    declared_component_descriptors=(
        SliderControlComponent(SDK_LEVEL_PARAMETER),
        NodePreviewComponent(
            SDK_IMAGE_OUTPUT,
            SDK_FRAMES_OUTPUT,
            default_preview_port=SDK_IMAGE_OUTPUT,
        ),
    ),
)

SDK_IMAGE_INPUT = NodeInputPort.create_image_input(
    "image", port_display_label=LocalizedTextValue("Image", "图像")
)
SDK_FACTOR_PARAMETER = NodeParameterDescriptor.create_float_parameter(
    "factor",
    parameter_display_label=LocalizedTextValue("Factor", "乘法系数"),
    default_parameter_value=2.0,
    minimum_allowed_value=0.0,
    maximum_allowed_value=10.0,
    parameter_step_increment=0.1,
)
SDK_RESULT_OUTPUT = NodeOutputPort.create_image_output(
    "result", port_display_label=LocalizedTextValue("Result", "结果")
)


def apply_pixel_multiplier(node_execution_context: NodeExecutionContext) -> None:
    """Scale the fixture pixels by the supplied factor and preserve the header.

    Args:
        node_execution_context: Execution context supplying inputs and parameters.
    """
    source_pixel_values, source_fits_header = fits_reader_callback(
        node_execution_context[SDK_IMAGE_INPUT]
    )
    fits_writer_callback(
        node_execution_context.get_output_path(SDK_RESULT_OUTPUT),
        source_pixel_values * node_execution_context[SDK_FACTOR_PARAMETER],
        source_fits_header,
    )


SDK_TRANSFORM_DEFINITION = HostNodeDefinition(
    "AstroPhotoSdkMultiply",
    LocalizedTextValue("SDK Multiply", "SDK 像素乘法"),
    (SDK_RESULT_OUTPUT,),
    apply_pixel_multiplier,
    display_description_text=LocalizedTextValue("Scale pixel values.", "按系数缩放像素值。"),
    declared_input_ports=(SDK_IMAGE_INPUT,),
    declared_parameter_descriptors=(SDK_FACTOR_PARAMETER,),
    batch_execution_policy=BatchExecutionPolicy(SDK_IMAGE_INPUT),
    declared_component_descriptors=(
        SliderControlComponent(SDK_FACTOR_PARAMETER),
        NodePreviewComponent(
            SDK_IMAGE_INPUT,
            SDK_RESULT_OUTPUT,
            default_preview_port=SDK_RESULT_OUTPUT,
        ),
    ),
)

SDK_EXAMPLE_BUNDLE = SoftwareBundleDefinition(
    "sdk",
    LocalizedTextValue("SDK", "SDK"),
    LocalizedTextValue("Development", "开发测试"),
    (SDK_SOURCE_DEFINITION, SDK_TRANSFORM_DEFINITION),
)
