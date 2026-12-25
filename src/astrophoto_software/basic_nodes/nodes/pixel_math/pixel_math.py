"""Apply an arithmetic operation with a constant."""

import numpy

from astrophoto.nodes import (
    BatchExecutionPolicy,
    ChoiceSelectControl,
    HostNodeDefinition,
    NodeExecutionContext,
    NodeInputPort,
    NodeOutputPort,
    NodeParameterDescriptor,
    NodePreviewComponent,
    NumberFieldControlComponent,
    load_localized_node_catalog,
)

from ...environment import Float32ImageArray

node_locale_catalog = load_localized_node_catalog(__file__)

SOURCE_IMAGE_INPUT = NodeInputPort.create_image_input(
    "image", port_display_label=node_locale_catalog.inputs.image
)
PIXEL_MATH_RESULT_OUTPUT = NodeOutputPort.create_image_output(
    "result", port_display_label=node_locale_catalog.outputs.result
)
PIXEL_MATH_OPERATION_CHOICES = ("add", "subtract", "multiply", "divide")
PIXEL_MATH_OPERATION_PARAMETER = NodeParameterDescriptor.create_choice_parameter(
    "operation",
    localized_help_record=node_locale_catalog.parameters.operation,
    default_parameter_value="multiply",
    choice_option_values=PIXEL_MATH_OPERATION_CHOICES,
)
PIXEL_MATH_CONSTANT_PARAMETER = NodeParameterDescriptor.create_float_parameter(
    "constant",
    localized_help_record=node_locale_catalog.parameters.constant,
    default_parameter_value=1.0,
    parameter_step_increment=0.1,
)


def calculate_pixel_arithmetic(
    source_image_pixels: Float32ImageArray,
    arithmetic_operation_name: str = "multiply",
    constant_numeric_operand: float = 1.0,
) -> Float32ImageArray:
    """Apply an arithmetic operation with one scalar to image samples.

    Args:
        source_image_pixels: Float32 image samples used as the left operand.
        arithmetic_operation_name: One of add, subtract, multiply, or divide.
        constant_numeric_operand: Scalar right operand applied to every sample.

    Returns:
        Float32 image samples containing the arithmetic result.

    Raises:
        ValueError: The operation is unsupported.
    """
    float32_image_pixels = numpy.asarray(source_image_pixels, dtype=numpy.float32)
    if arithmetic_operation_name == "add":
        operation_result_pixels = numpy.add(
            float32_image_pixels, constant_numeric_operand
        )
    elif arithmetic_operation_name == "subtract":
        operation_result_pixels = numpy.subtract(
            float32_image_pixels, constant_numeric_operand
        )
    elif arithmetic_operation_name == "multiply":
        operation_result_pixels = numpy.multiply(
            float32_image_pixels, constant_numeric_operand
        )
    elif arithmetic_operation_name == "divide":
        if constant_numeric_operand == 0.0:
            return numpy.full(
                float32_image_pixels.shape, numpy.nan, dtype=numpy.float32
            )
        with numpy.errstate(divide="ignore", invalid="ignore"):
            operation_result_pixels = numpy.divide(
                float32_image_pixels, constant_numeric_operand
            )
    else:
        raise ValueError(f"Unsupported pixel operation: {arithmetic_operation_name}")
    return numpy.asarray(operation_result_pixels, dtype=numpy.float32)


def run_pixel_math_node(node_execution_context: NodeExecutionContext) -> None:
    """Run scalar pixel arithmetic and publish the generated image.

    Args:
        node_execution_context: Active node execution context with resolved inputs and outputs.
    """
    source_image_pixels, source_fits_header = node_execution_context.software_environment_context.load_working_image(
        node_execution_context[SOURCE_IMAGE_INPUT]
    )
    pixel_math_result_pixels = calculate_pixel_arithmetic(
        source_image_pixels,
        node_execution_context[PIXEL_MATH_OPERATION_PARAMETER],
        node_execution_context[PIXEL_MATH_CONSTANT_PARAMETER],
    )
    node_execution_context.software_environment_context.save_float32_result(
        pixel_math_result_pixels,
        source_fits_header,
        node_execution_context.get_output_path(PIXEL_MATH_RESULT_OUTPUT),
    )


PIXEL_MATH_NODE_PREVIEW_COMPONENT = NodePreviewComponent(
    SOURCE_IMAGE_INPUT,
    PIXEL_MATH_RESULT_OUTPUT,
    default_preview_port=PIXEL_MATH_RESULT_OUTPUT,
)


PIXEL_MATH_NODE_DEFINITION = HostNodeDefinition(
    node_type_identifier="AstroPhotoPixelMath",
    display_title_text=node_locale_catalog.title,
    category_label_text=node_locale_catalog.category,
    display_description_text=node_locale_catalog.description,
    declared_input_ports=(SOURCE_IMAGE_INPUT,),
    declared_output_ports=(PIXEL_MATH_RESULT_OUTPUT,),
    declared_parameter_descriptors=(
        PIXEL_MATH_OPERATION_PARAMETER,
        PIXEL_MATH_CONSTANT_PARAMETER,
    ),
    declared_component_descriptors=(
        ChoiceSelectControl(PIXEL_MATH_OPERATION_PARAMETER, is_segmented_selection=True),
        NumberFieldControlComponent(PIXEL_MATH_CONSTANT_PARAMETER),
        PIXEL_MATH_NODE_PREVIEW_COMPONENT,
    ),
    batch_execution_policy=BatchExecutionPolicy(SOURCE_IMAGE_INPUT),
    execution_backend_callback=run_pixel_math_node,
)
