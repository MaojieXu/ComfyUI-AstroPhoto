"""Pure declaration fixtures that do not load file formats or host modules."""

from astrophoto.nodes import (
    BatchExecutionPolicy,
    HostNodeDefinition,
    LocalizedTextValue,
    NodeInputPort,
    NodeOutputPort,
    NodeParameterDescriptor,
    NodePreviewComponent,
    SliderControlComponent,
    SoftwareBundleDefinition,
)

DECLARATION_IMAGE_INPUT = NodeInputPort.create_image_input(
    "image", port_display_label=LocalizedTextValue("Image", "图像")
)
DECLARATION_SOURCE_OUTPUT = NodeOutputPort.create_image_output(
    "source", port_display_label=LocalizedTextValue("Source", "源图")
)
DECLARATION_RESULT_OUTPUT = NodeOutputPort.create_image_output(
    "result", port_display_label=LocalizedTextValue("Result", "结果")
)
DECLARATION_LEVEL_PARAMETER = NodeParameterDescriptor.create_integer_parameter(
    "level",
    parameter_display_label=LocalizedTextValue("Level", "亮度"),
    default_parameter_value=2,
    minimum_allowed_value=1,
    maximum_allowed_value=10,
    parameter_description_text=LocalizedTextValue("Offset added to the generated image.", "生成图像时增加的偏移。"),
)
DECLARATION_FACTOR_PARAMETER = NodeParameterDescriptor.create_float_parameter(
    "factor",
    parameter_display_label=LocalizedTextValue("Factor", "系数"),
    default_parameter_value=2.0,
    minimum_allowed_value=0.0,
    maximum_allowed_value=10.0,
    parameter_step_increment=0.1,
    parameter_description_text=LocalizedTextValue(
        "Scale applied to the input image.", "应用于输入图像的缩放系数。"
    ),
)


def generate_declaration_source(node_execution_context):
    """Keep a callable declaration backend without touching files."""
    return None


def calculate_declared_image(node_execution_context):
    """Keep a callable batch declaration backend without touching files."""
    return None


DECLARATION_SOURCE_DEFINITION = HostNodeDefinition(
    "AstroPhotoDeclarationSource",
    LocalizedTextValue("Declaration Source", "声明源"),
    (DECLARATION_SOURCE_OUTPUT,),
    generate_declaration_source,
    display_description_text=LocalizedTextValue(
        "Generate a pure declaration fixture result.", "生成纯声明夹具结果。"
    ),
    declared_parameter_descriptors=(DECLARATION_LEVEL_PARAMETER,),
    declared_component_descriptors=(
        SliderControlComponent(DECLARATION_LEVEL_PARAMETER),
        NodePreviewComponent(DECLARATION_SOURCE_OUTPUT),
    ),
)

DECLARATION_TRANSFORM_DEFINITION = HostNodeDefinition(
    "AstroPhotoDeclarationTransform",
    LocalizedTextValue("Declaration Transform", "声明变换"),
    (DECLARATION_RESULT_OUTPUT,),
    calculate_declared_image,
    display_description_text=LocalizedTextValue(
        "Scale a pure declaration fixture input.", "缩放纯声明夹具输入。"
    ),
    declared_input_ports=(DECLARATION_IMAGE_INPUT,),
    declared_parameter_descriptors=(DECLARATION_FACTOR_PARAMETER,),
    declared_component_descriptors=(
        SliderControlComponent(DECLARATION_FACTOR_PARAMETER),
        NodePreviewComponent(
            DECLARATION_IMAGE_INPUT,
            DECLARATION_RESULT_OUTPUT,
            default_preview_port=DECLARATION_RESULT_OUTPUT,
        ),
    ),
    batch_execution_policy=BatchExecutionPolicy(DECLARATION_IMAGE_INPUT),
)

DECLARATION_EXAMPLE_BUNDLE = SoftwareBundleDefinition(
    "declaration_fixture",
    LocalizedTextValue("Declaration Fixture", "声明夹具"),
    LocalizedTextValue("Pure node declaration examples.", "纯节点声明示例。"),
    (DECLARATION_SOURCE_DEFINITION, DECLARATION_TRANSFORM_DEFINITION),
)
