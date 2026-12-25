"""Asinh Stretch for FITS images."""

from math import isfinite

import numpy
from astropy.visualization import AsinhStretch

from astrophoto.nodes import (
    BatchExecutionPolicy,
    HostNodeDefinition,
    NodeExecutionContext,
    NodeInputPort,
    NodeOutputPort,
    NodeParameterDescriptor,
    NodePreviewComponent,
    SliderControlComponent,
    load_localized_node_catalog,
)

from ...environment import Float32ImageArray, validate_debayered_header

node_locale_catalog = load_localized_node_catalog(__file__)

SOURCE_IMAGE_INPUT = NodeInputPort.create_image_input(
    "image", port_display_label=node_locale_catalog.inputs.image
)
ASINH_STRETCHED_IMAGE_OUTPUT = NodeOutputPort.create_image_output(
    "result",
    port_display_label=node_locale_catalog.outputs.result,
    declared_display_range=(0.0, 1.0),
)

ASINH_STRETCH_STRENGTH_PARAMETER = NodeParameterDescriptor.create_float_parameter(
    "strength",
    localized_help_record=node_locale_catalog.parameters.strength,
    default_parameter_value=10.0,
    minimum_allowed_value=0.1,
    maximum_allowed_value=100.0,
    parameter_step_increment=0.1,
)


def stretch_asinh_image(
    source_image_pixels: Float32ImageArray,
    asinh_stretch_strength: float,
) -> Float32ImageArray:
    """Apply an inverse hyperbolic sine stretch to image samples.

    Args:
        source_image_pixels: Float32 image samples to stretch.
        asinh_stretch_strength: Positive strength controlling the asinh curvature.

    Returns:
        Float32 stretched image samples.

    Raises:
        ValueError: The strength is non-finite or not positive.
    """
    if not isfinite(asinh_stretch_strength) or asinh_stretch_strength <= 0.0:
        raise ValueError("Asinh Stretch requires a finite positive strength")
    stretched_image_pixels = numpy.empty_like(
        source_image_pixels, dtype=numpy.float32
    )
    AsinhStretch(a=1.0 / asinh_stretch_strength)(
        source_image_pixels, clip=False, out=stretched_image_pixels
    )
    return stretched_image_pixels


def run_asinh_stretch_node(node_execution_context: NodeExecutionContext) -> None:
    """Run asinh stretching and publish the generated image.

    Args:
        node_execution_context: Active node execution context with resolved inputs and outputs.
    """
    source_image_pixels, source_fits_header = node_execution_context.software_environment_context.load_working_image(
        node_execution_context[SOURCE_IMAGE_INPUT]
    )
    validate_debayered_header(source_fits_header)
    stretched_image_pixels = stretch_asinh_image(
        source_image_pixels,
        node_execution_context[ASINH_STRETCH_STRENGTH_PARAMETER],
    )
    node_execution_context.software_environment_context.save_float32_result(
        stretched_image_pixels,
        source_fits_header,
        node_execution_context.get_output_path(ASINH_STRETCHED_IMAGE_OUTPUT),
    )


ASINH_STRETCH_NODE_PREVIEW_COMPONENT = NodePreviewComponent(
    SOURCE_IMAGE_INPUT,
    ASINH_STRETCHED_IMAGE_OUTPUT,
    default_preview_port=ASINH_STRETCHED_IMAGE_OUTPUT,
    is_linear_display_enabled=True,
)


ASINH_STRETCH_NODE_DEFINITION = HostNodeDefinition(
    node_type_identifier="AstroPhotoAsinhStretchV2",
    display_title_text=node_locale_catalog.title,
    category_label_text=node_locale_catalog.category,
    display_description_text=node_locale_catalog.description,
    declared_input_ports=(SOURCE_IMAGE_INPUT,),
    declared_output_ports=(ASINH_STRETCHED_IMAGE_OUTPUT,),
    declared_parameter_descriptors=(ASINH_STRETCH_STRENGTH_PARAMETER,),
    declared_component_descriptors=(
        SliderControlComponent(ASINH_STRETCH_STRENGTH_PARAMETER),
        ASINH_STRETCH_NODE_PREVIEW_COMPONENT,
    ),
    batch_execution_policy=BatchExecutionPolicy(SOURCE_IMAGE_INPUT),
    execution_backend_callback=run_asinh_stretch_node,
)
