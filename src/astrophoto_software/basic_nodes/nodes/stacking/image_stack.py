"""Stack a FITS sequence using mean, median, or sigma-clipped mean."""

from math import isfinite
from typing import cast

import numpy

from astrophoto.nodes import (
    ChoiceSelectControl,
    HostNodeDefinition,
    NodeExecutionContext,
    NodeInputPort,
    NodeOutputPort,
    NodeParameterDescriptor,
    NodePreviewComponent,
    SliderControlComponent,
    load_localized_node_catalog,
)

from ...environment import Float32ImageArray
from .sections import calculate_fits_sequence_stack

node_locale_catalog = load_localized_node_catalog(__file__)

SOURCE_FRAMES_INPUT = NodeInputPort.create_sequence_input(
    "frames", port_display_label=node_locale_catalog.inputs.frames
)
STACKED_IMAGE_OUTPUT = NodeOutputPort.create_image_output(
    "result", port_display_label=node_locale_catalog.outputs.result
)

STACKING_METHOD_PARAMETER = NodeParameterDescriptor.create_choice_parameter(
    "method",
    localized_help_record=node_locale_catalog.parameters.method,
    default_parameter_value="sigma_clipped_mean",
    choice_option_values=("mean", "median", "sigma_clipped_mean"),
)
SIGMA_CLIPPING_THRESHOLD_PARAMETER = NodeParameterDescriptor.create_float_parameter(
    "sigma",
    localized_help_record=node_locale_catalog.parameters.sigma,
    default_parameter_value=3.0,
    minimum_allowed_value=0.5,
    maximum_allowed_value=10.0,
    parameter_step_increment=0.1,
)

IMAGE_STACK_NODE_PREVIEW_COMPONENT = NodePreviewComponent(
    SOURCE_FRAMES_INPUT,
    STACKED_IMAGE_OUTPUT,
    default_preview_port=STACKED_IMAGE_OUTPUT,
)
_MAX_SIGMA_CLIPPING_ITERATIONS = 5


def calculate_stack_combination(
    source_block_pixels: numpy.ndarray,
    stacking_method_name: str = "sigma_clipped_mean",
    sigma_clipping_threshold: float = 3.0,
) -> Float32ImageArray:
    """Combine one shape-compatible block of frame samples.

    Args:
        source_block_pixels: Frame block with frame axis first.
        stacking_method_name: Mean, median, or sigma-clipped mean.
        sigma_clipping_threshold: Positive standard-deviation clipping threshold.

    Returns:
        Float32 samples with NaN where no valid frame contributes.

    Raises:
        ValueError: The method is unsupported or the sigma threshold is invalid.
    """
    if stacking_method_name not in STACKING_METHOD_PARAMETER.choice_option_values:
        raise ValueError(
            f"Unsupported Image Stack method: {stacking_method_name}"
        )
    finite_sample_mask = numpy.isfinite(source_block_pixels)

    if stacking_method_name == "mean":
        valid_frame_counts = finite_sample_mask.sum(axis=0)
        finite_sample_sum = numpy.where(
            finite_sample_mask, source_block_pixels, 0.0
        ).sum(axis=0, dtype=numpy.float64)
        combined_image_pixels = numpy.full(
            finite_sample_sum.shape, numpy.nan, dtype=numpy.float64
        )
        numpy.divide(
            finite_sample_sum,
            valid_frame_counts,
            out=combined_image_pixels,
            where=valid_frame_counts > 0,
        )
    elif stacking_method_name == "median":
        combined_image_pixels = numpy.ma.median(
            numpy.ma.MaskedArray(source_block_pixels, mask=~finite_sample_mask, copy=False), axis=0
        ).filled(numpy.nan)
    else:
        if (
            not isfinite(sigma_clipping_threshold)
            or sigma_clipping_threshold <= 0.0
        ):
            raise ValueError("Image Stack sigma must be finite and positive")
        from astropy.stats import SigmaClip

        sigma_clip_estimator = SigmaClip(
            sigma=sigma_clipping_threshold,
            maxiters=_MAX_SIGMA_CLIPPING_ITERATIONS,
            cenfunc="median",
            stdfunc="mad_std",
        )
        clipped_sample_array = cast(
            numpy.ma.MaskedArray,
            sigma_clip_estimator(
                numpy.ma.array(
                    numpy.where(finite_sample_mask, source_block_pixels, 0.0),
                    mask=~finite_sample_mask,
                ),
                axis=0,
            ),
        )
        combined_image_pixels = clipped_sample_array.mean(axis=0).filled(
            numpy.nan
        )

    return numpy.asarray(combined_image_pixels, dtype=numpy.float32)


def run_image_stack_node(node_execution_context: NodeExecutionContext) -> None:
    """Run sequence stacking and publish the generated image.

    Args:
        node_execution_context: Active node execution context with resolved inputs and outputs.
    """

    def calculate_image_stack_block(
        source_stack_block: numpy.ndarray,
    ) -> Float32ImageArray:
        """Combine one loaded frame block with the selected node parameters.

        Args:
            source_stack_block: Frame block prepared by the section integrator.

        Returns:
            Float32 image samples combined for that section.
        """
        return calculate_stack_combination(
            source_stack_block,
            node_execution_context[STACKING_METHOD_PARAMETER],
            node_execution_context[SIGMA_CLIPPING_THRESHOLD_PARAMETER],
        )

    stacked_image_pixels, source_fits_header = calculate_fits_sequence_stack(
        node_execution_context[SOURCE_FRAMES_INPUT],
        node_execution_context.execution_checkpoint_callback,
        calculate_image_stack_block,
    )
    node_execution_context.execution_checkpoint_callback()
    node_execution_context.software_environment_context.save_float32_result(
        stacked_image_pixels,
        source_fits_header,
        node_execution_context.get_output_path(STACKED_IMAGE_OUTPUT),
    )


IMAGE_STACK_NODE_DEFINITION = HostNodeDefinition(
    node_type_identifier="AstroPhotoImageStack",
    display_title_text=node_locale_catalog.title,
    category_label_text=node_locale_catalog.category,
    display_description_text=node_locale_catalog.description,
    declared_input_ports=(SOURCE_FRAMES_INPUT,),
    declared_output_ports=(STACKED_IMAGE_OUTPUT,),
    declared_parameter_descriptors=(
        STACKING_METHOD_PARAMETER,
        SIGMA_CLIPPING_THRESHOLD_PARAMETER,
    ),
    declared_component_descriptors=(
        ChoiceSelectControl(STACKING_METHOD_PARAMETER, is_segmented_selection=True),
        SliderControlComponent(
            SIGMA_CLIPPING_THRESHOLD_PARAMETER,
            control_visibility_condition=(
                STACKING_METHOD_PARAMETER,
                ("sigma_clipped_mean",),
            ),
        ),
        IMAGE_STACK_NODE_PREVIEW_COMPONENT,
    ),
    execution_backend_callback=run_image_stack_node,
)
