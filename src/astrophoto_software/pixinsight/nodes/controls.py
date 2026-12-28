"""Shared ports and control declarations for native PixInsight processes."""

from astrophoto.nodes import (
    IMAGE_PATH_TYPE,
    FrameInputDefinition,
    FrameOutputDefinition,
    NodeControlComponent,
    NodeParameterFactory,
)

IMAGE_INPUT_PORT = FrameInputDefinition(
    IMAGE_PATH_TYPE,
    {"en": "Image path", "zh": "图像路径"},
    {"en": "Path to the image to process.", "zh": "待处理的图像路径。"},
)
IMAGE_OUTPUT_PORT = FrameOutputDefinition(
    IMAGE_PATH_TYPE,
    {"en": "Image path", "zh": "图像路径"},
    {"en": "Path to the new processed image.", "zh": "处理完成后生成的新图像路径。"},
)
MASK_INPUT_PORT = FrameInputDefinition(
    IMAGE_PATH_TYPE,
    {"en": "Mask path", "zh": "蒙版路径"},
    {"en": "Optional same-size monochrome mask. Black protects pixels.", "zh": "可选的同尺寸单色蒙版，黑色区域受保护。"},
    is_port_required=False,
)
INVERT_MASK_PARAMETER = NodeParameterFactory.create_boolean_parameter(
    id="invert_mask",
    title={"en": "Invert mask", "zh": "反转蒙版"},
    description={"en": "Reverse the connected mask's protection.", "zh": "调换保护区与处理区。未连接蒙版时无效。"},
    default=False,
    advanced=True,
)


def create_process_control(
    declared_parameter_identifier: str,
    english_label_text: str,
    chinese_label_text: str,
    default_control_value: int | float | str,
    minimum_control_value: float | None = None,
    maximum_control_value: float | None = None,
    control_step_value: float | None = None,
    *,
    choice_option_values: tuple[str, ...] = (),
    is_advanced_control: bool = False,
    help_text_pair: tuple[str, str] | None = None,
) -> NodeControlComponent:
    """Build a typed SDK control for a native process setting.

    Args:
        declared_parameter_identifier: Stable canvas and MCP identifier.
        english_label_text: English parameter label.
        chinese_label_text: Chinese parameter label.
        default_control_value: Initial value and widget type.
        minimum_control_value: Lower numeric bound.
        maximum_control_value: Upper numeric bound.
        control_step_value: Numeric editor increment.
        choice_option_values: Allowed process symbols.
        is_advanced_control: Whether to place this control in advanced settings.
        help_text_pair: Optional English and Chinese adjustment guidance.

    Returns:
        One control shared by the canvas, inspector and MCP.
    """
    control_factory_callback = {
        bool: NodeParameterFactory.create_boolean_parameter,
        int: NodeParameterFactory.create_integer_parameter,
        float: NodeParameterFactory.create_float_parameter,
        str: NodeParameterFactory.create_choice_parameter,
    }[type(default_control_value)]
    return control_factory_callback(
        id=declared_parameter_identifier,
        title={"en": english_label_text, "zh": chinese_label_text},
        description={"en": help_text_pair[0], "zh": help_text_pair[1]} if help_text_pair else None,
        default=default_control_value,
        min=minimum_control_value,
        max=maximum_control_value,
        step=control_step_value,
        options=choice_option_values,
        advanced=is_advanced_control,
    )
