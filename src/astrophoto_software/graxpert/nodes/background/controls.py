"""Common GraXpert background controls and paired image destinations."""

from astrophoto.nodes import IMAGE_PATH_TYPE, FrameOutputDefinition, NodeParameterFactory

BACKGROUND_OUTPUT_PORTS = {
    "image": FrameOutputDefinition(IMAGE_PATH_TYPE, {"en": "Corrected image path", "zh": "校正图像路径"}),
    "background": FrameOutputDefinition(IMAGE_PATH_TYPE, {"en": "Background path", "zh": "背景模型路径"}),
}
BACKGROUND_CORRECTION_CONTROL = NodeParameterFactory.create_choice_parameter(
    id="correction",
    title={"en": "Correction", "zh": "校正方式"},
    default="Subtraction",
    options=("Subtraction", "Division"),
    description={
        "en": "Subtract additive gradients or divide by a multiplicative background.",
        "zh": "光污染梯度使用减法，乘性亮度不均可尝试除法。",
    },
)
BACKGROUND_SMOOTHING_CONTROL = NodeParameterFactory.create_float_parameter(
    id="smoothing",
    title={"en": "Smoothing", "zh": "平滑强度"},
    default=0.0,
    min=0.0,
    max=1.0,
    step=0.01,
    description={"en": "Increase to smooth the fitted background.", "zh": "调高可平滑背景模型。检查背景图，避免天体结构被扣除。"},
)
