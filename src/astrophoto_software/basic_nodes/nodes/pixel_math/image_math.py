"""Apply an arithmetic operation to two FITS images."""

import numpy

from astrophoto.nodes import (
    ChoiceSelectControl,
    HostNodeDefinition,
    NodeExecutionContext,
    NodeInputPort,
    NodeOutputPort,
    NodeParameterDescriptor,
    NodePreviewComponent,
    load_localized_node_catalog,
)

from ...environment import Float32ImageArray

node_locale_catalog = load_localized_node_catalog(__file__)

LEFT_IMAGE_INPUT = NodeInputPort.create_image_input(
    "left", port_display_label=node_locale_catalog.inputs.left
)
RIGHT_IMAGE_INPUT = NodeInputPort.create_image_input(
    "right", port_display_label=node_locale_catalog.inputs.right
)
IMAGE_MATH_RESULT_OUTPUT = NodeOutputPort.create_image_output(
    "result", port_display_label=node_locale_catalog.outputs.result
)
IMAGE_MATH_OPERATION_CHOICES = ("add", "subtract", "multiply", "divide")
IMAGE_MATH_OPERATION_PARAMETER = NodeParameterDescriptor.create_choice_parameter(
    "operation",
    localized_help_record=node_locale_catalog.parameters.operation,
    default_parameter_value="add",
    choice_option_values=IMAGE_MATH_OPERATION_CHOICES,
)


def calculate_image_arithmetic(
    source_left_pixels: Float32ImageArray,
    source_right_pixels: Float32ImageArray,
    arithmetic_operation_name: str = "add",
) -> Float32ImageArray:
    """Apply an arithmetic operation to two images with optional RGB broadcasting.

    Args:
        source_left_pixels: Float32 left operand image samples.
        source_right_pixels: Float32 right operand image samples.
        arithmetic_operation_name: One of add, subtract, multiply, or divide.

    Returns:
        Float32 image samples containing the arithmetic result.

    Raises:
        ValueError: Shapes cannot broadcast or the operation is unsupported.
    """
    left_image_pixels = numpy.asarray(source_left_pixels, dtype=numpy.float32)
    right_image_pixels = numpy.asarray(source_right_pixels, dtype=numpy.float32)
    if left_image_pixels.shape == right_image_pixels.shape:
        result_image_shape = left_image_pixels.shape
    elif (
        left_image_pixels.ndim == 3
        and left_image_pixels.shape[0] == 3
        and right_image_pixels.shape == left_image_pixels.shape[1:]
    ):
        right_image_pixels = right_image_pixels[numpy.newaxis, ...]
        result_image_shape = left_image_pixels.shape
    elif (
        right_image_pixels.ndim == 3
        and right_image_pixels.shape[0] == 3
        and left_image_pixels.shape == right_image_pixels.shape[1:]
    ):
        left_image_pixels = left_image_pixels[numpy.newaxis, ...]
        result_image_shape = right_image_pixels.shape
    else:
        raise ValueError(
            "Image Math requires matching shapes or RGB with an equal-sized monochrome image, "
            f"received {source_left_pixels.shape} and {source_right_pixels.shape}"
        )

    if arithmetic_operation_name == "add":
        operation_result_pixels = numpy.add(left_image_pixels, right_image_pixels)
    elif arithmetic_operation_name == "subtract":
        operation_result_pixels = numpy.subtract(left_image_pixels, right_image_pixels)
    elif arithmetic_operation_name == "multiply":
        operation_result_pixels = numpy.multiply(left_image_pixels, right_image_pixels)
    elif arithmetic_operation_name == "divide":
        operation_result_pixels = numpy.full(
            result_image_shape, numpy.nan, dtype=numpy.float32
        )
        with numpy.errstate(divide="ignore", invalid="ignore"):
            numpy.divide(
                left_image_pixels,
                right_image_pixels,
                out=operation_result_pixels,
                where=right_image_pixels != 0.0,
            )
    else:
        raise ValueError(f"Unsupported image operation: {arithmetic_operation_name}")
    return numpy.asarray(operation_result_pixels, dtype=numpy.float32)


def run_image_math_node(node_execution_context: NodeExecutionContext) -> None:
    """Run two-image arithmetic and publish the generated image.

    Args:
        node_execution_context: Active node execution context with resolved inputs and outputs.
    """
    left_image_pixels, left_fits_header = node_execution_context.software_environment_context.load_working_image(
        node_execution_context[LEFT_IMAGE_INPUT]
    )
    right_image_pixels, right_fits_header = node_execution_context.software_environment_context.load_working_image(
        node_execution_context[RIGHT_IMAGE_INPUT]
    )
    operation_result_pixels = calculate_image_arithmetic(
        left_image_pixels,
        right_image_pixels,
        node_execution_context[IMAGE_MATH_OPERATION_PARAMETER],
    )
    output_fits_header = (
        left_fits_header
        if operation_result_pixels.shape == left_image_pixels.shape
        else right_fits_header
    )
    if operation_result_pixels.ndim == 3:
        output_fits_header["CTYPE3"] = "RGB"
    node_execution_context.software_environment_context.save_float32_result(
        operation_result_pixels,
        output_fits_header,
        node_execution_context.get_output_path(IMAGE_MATH_RESULT_OUTPUT),
    )


IMAGE_MATH_NODE_PREVIEW_COMPONENT = NodePreviewComponent(
    LEFT_IMAGE_INPUT,
    RIGHT_IMAGE_INPUT,
    IMAGE_MATH_RESULT_OUTPUT,
    default_preview_port=IMAGE_MATH_RESULT_OUTPUT,
)


IMAGE_MATH_NODE_DEFINITION = HostNodeDefinition(
    node_type_identifier="AstroPhotoImageMath",
    display_title_text=node_locale_catalog.title,
    category_label_text=node_locale_catalog.category,
    display_description_text=node_locale_catalog.description,
    declared_input_ports=(LEFT_IMAGE_INPUT, RIGHT_IMAGE_INPUT),
    declared_output_ports=(IMAGE_MATH_RESULT_OUTPUT,),
    declared_parameter_descriptors=(IMAGE_MATH_OPERATION_PARAMETER,),
    declared_component_descriptors=(
        ChoiceSelectControl(IMAGE_MATH_OPERATION_PARAMETER, is_segmented_selection=True),
        IMAGE_MATH_NODE_PREVIEW_COMPONENT,
    ),
    execution_backend_callback=run_image_math_node,
)
