"""Gamma Stretch for FITS images."""

from math import isfinite

import numpy
from astropy.visualization import PowerStretch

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

GAMMA_SOURCE_IMAGE_INPUT = NodeInputPort.create_image_input(
    "image", port_display_label=node_locale_catalog.inputs.image
)
GAMMA_STRETCHED_IMAGE_OUTPUT = NodeOutputPort.create_image_output(
    "result",
    port_display_label=node_locale_catalog.outputs.result,
    declared_display_range=(0.0, 1.0),
)

GAMMA_STRETCH_FACTOR_PARAMETER = NodeParameterDescriptor.create_float_parameter(
    "gamma",
    localized_help_record=node_locale_catalog.parameters.gamma,
    default_parameter_value=1.0,
    minimum_allowed_value=0.1,
    maximum_allowed_value=5.0,
    parameter_step_increment=0.1,
)


def stretch_gamma_image(
    source_image_pixels: Float32ImageArray,
    gamma_stretch_factor: float,
) -> Float32ImageArray:
    """Apply a power-law gamma stretch to image samples.

    Args:
        source_image_pixels: Float32 image samples to stretch.
        gamma_stretch_factor: Positive gamma value whose reciprocal is the power exponent.

    Returns:
        Float32 stretched image samples.

    Raises:
        ValueError: The gamma value is invalid or negative pixels use a non-integer exponent.
    """
    if not isfinite(gamma_stretch_factor) or gamma_stretch_factor <= 0.0:
        raise ValueError("Gamma Stretch requires a finite positive gamma")
    power_stretch_exponent = 1.0 / gamma_stretch_factor
    if not power_stretch_exponent.is_integer() and numpy.any(
        source_image_pixels < 0.0
    ):
        raise ValueError("Gamma Stretch domain requires nonnegative pixels for a non-integer exponent")
    stretched_image_pixels = numpy.empty_like(
        source_image_pixels, dtype=numpy.float32
    )
    PowerStretch(a=power_stretch_exponent)(
        source_image_pixels, clip=False, out=stretched_image_pixels
    )
    return stretched_image_pixels


def run_gamma_stretch_node(node_execution_context: NodeExecutionContext) -> None:
    """Run gamma stretching and publish the generated image.

    Args:
        node_execution_context: Active node execution context with resolved inputs and outputs.
    """
    source_image_pixels, source_fits_header = node_execution_context.software_environment_context.load_working_image(
        node_execution_context[GAMMA_SOURCE_IMAGE_INPUT]
    )
    validate_debayered_header(source_fits_header)
    stretched_image_pixels = stretch_gamma_image(
        source_image_pixels,
        node_execution_context[GAMMA_STRETCH_FACTOR_PARAMETER],
    )
    node_execution_context.software_environment_context.save_float32_result(
        stretched_image_pixels,
        source_fits_header,
        node_execution_context.get_output_path(GAMMA_STRETCHED_IMAGE_OUTPUT),
    )


GAMMA_STRETCH_NODE_PREVIEW_COMPONENT = NodePreviewComponent(
    GAMMA_SOURCE_IMAGE_INPUT,
    GAMMA_STRETCHED_IMAGE_OUTPUT,
    default_preview_port=GAMMA_STRETCHED_IMAGE_OUTPUT,
    is_linear_display_enabled=True,
)


GAMMA_STRETCH_NODE_DEFINITION = HostNodeDefinition(
    node_type_identifier="AstroPhotoGammaStretchV2",
    display_title_text=node_locale_catalog.title,
    category_label_text=node_locale_catalog.category,
    display_description_text=node_locale_catalog.description,
    declared_input_ports=(GAMMA_SOURCE_IMAGE_INPUT,),
    declared_output_ports=(GAMMA_STRETCHED_IMAGE_OUTPUT,),
    declared_parameter_descriptors=(GAMMA_STRETCH_FACTOR_PARAMETER,),
    declared_component_descriptors=(
        SliderControlComponent(GAMMA_STRETCH_FACTOR_PARAMETER),
        GAMMA_STRETCH_NODE_PREVIEW_COMPONENT,
    ),
    batch_execution_policy=BatchExecutionPolicy(GAMMA_SOURCE_IMAGE_INPUT),
    execution_backend_callback=run_gamma_stretch_node,
)
