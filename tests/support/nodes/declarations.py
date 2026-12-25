"""Pure declaration fixtures that do not load file formats or host modules."""

from astrophoto.nodes import (
    Batch,
    Input,
    NodeDefinition,
    Output,
    Parameter,
    Preview,
    Slider,
    SoftwareBundle,
    Text,
)

DECLARATION_IMAGE_INPUT = Input.image("image", label=Text("Image", "图像"))
DECLARATION_SOURCE_OUTPUT = Output.image("source", label=Text("Source", "源图"))
DECLARATION_RESULT_OUTPUT = Output.image("result", label=Text("Result", "结果"))
DECLARATION_LEVEL_PARAMETER = Parameter.integer(
    "level",
    label=Text("Level", "亮度"),
    default=2,
    min=1,
    max=10,
    description=Text("Offset added to the generated image.", "生成图像时增加的偏移。"),
)
DECLARATION_FACTOR_PARAMETER = Parameter.float(
    "factor",
    label=Text("Factor", "系数"),
    default=2.0,
    min=0.0,
    max=10.0,
    step=0.1,
    description=Text("Scale applied to the input image.", "应用于输入图像的缩放系数。"),
)


def generate_declaration_source(node_execution_context):
    """Keep a callable declaration backend without touching files."""
    return None


def calculate_declared_image(node_execution_context):
    """Keep a callable batch declaration backend without touching files."""
    return None


DECLARATION_SOURCE_DEFINITION = NodeDefinition(
    "AstroPhotoDeclarationSource",
    Text("Declaration Source", "声明源"),
    (DECLARATION_SOURCE_OUTPUT,),
    generate_declaration_source,
    description=Text("Generate a pure declaration fixture result.", "生成纯声明夹具结果。"),
    parameters=(DECLARATION_LEVEL_PARAMETER,),
    components=(Slider(DECLARATION_LEVEL_PARAMETER), Preview(DECLARATION_SOURCE_OUTPUT)),
)

DECLARATION_TRANSFORM_DEFINITION = NodeDefinition(
    "AstroPhotoDeclarationTransform",
    Text("Declaration Transform", "声明变换"),
    (DECLARATION_RESULT_OUTPUT,),
    calculate_declared_image,
    description=Text("Scale a pure declaration fixture input.", "缩放纯声明夹具输入。"),
    inputs=(DECLARATION_IMAGE_INPUT,),
    parameters=(DECLARATION_FACTOR_PARAMETER,),
    components=(
        Slider(DECLARATION_FACTOR_PARAMETER),
        Preview(DECLARATION_IMAGE_INPUT, DECLARATION_RESULT_OUTPUT, default=DECLARATION_RESULT_OUTPUT),
    ),
    execution=Batch(DECLARATION_IMAGE_INPUT),
)

DECLARATION_EXAMPLE_BUNDLE = SoftwareBundle(
    "declaration_fixture",
    Text("Declaration Fixture", "声明夹具"),
    Text("Pure node declaration examples.", "纯节点声明示例。"),
    (DECLARATION_SOURCE_DEFINITION, DECLARATION_TRANSFORM_DEFINITION),
)
