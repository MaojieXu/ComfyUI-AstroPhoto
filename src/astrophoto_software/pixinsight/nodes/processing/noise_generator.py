"""Add controlled synthetic noise."""

from typing import Annotated

from astrophoto.nodes import BatchExecutionPolicy, FramePreviewPolicy, create_frame_definition

from ...adapter.driver import PixInsightFrameAdapter
from ..controls import IMAGE_INPUT_PORT, IMAGE_OUTPUT_PORT, INVERT_MASK_PARAMETER, MASK_INPUT_PORT, create_process_control


def run_pixinsight_noise_generator_node(
    pixinsight_frame_adapter: PixInsightFrameAdapter,
    generated_noise_amount: Annotated[float, "amount"],
    noise_distribution_name: Annotated[str, "distribution"],
    impulsional_noise_probability_value: Annotated[float, "impulsional_noise_probability"],
    preserve_brightness_value: Annotated[str, "preserve_brightness"],
    is_mask_inverted: Annotated[bool, "invert_mask"],
) -> None:
    """Bind NoiseGenerator parameters without reading pixel arrays.

    Args:
        pixinsight_frame_adapter: Current frame and leased sources.
        generated_noise_amount: Amount.
        noise_distribution_name: Distribution.
        impulsional_noise_probability_value: Impulse probability.
        preserve_brightness_value: Brightness.
        is_mask_inverted: Reverse the optional protection mask.
    """
    pixinsight_frame_adapter.run_view_process(
        "NoiseGenerator",
        is_mask_inverted=is_mask_inverted,
        amount=generated_noise_amount,
        distribution={"Uniform": 0, "Normal": 1, "Poisson": 2, "Impulsional": 3}[noise_distribution_name],
        impulsionalNoiseProbability=impulsional_noise_probability_value,
        preserveBrightness={"None": 0, "PreserveMedian": 1, "PreserveMean": 2}[preserve_brightness_value],
    )


PIXINSIGHT_NOISE_GENERATOR_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoPixInsightNoiseGenerator",
    title={"en": "PixInsight Noise Generator", "zh": "PixInsight 添加噪声"},
    category={"en": "Image processing", "zh": "图像处理"},
    description={"en": "Add controlled synthetic noise.", "zh": "按指定分布向图像添加模拟噪声。"},
    search_aliases=["NoiseGenerator"],
    inputs={
        "image": IMAGE_INPUT_PORT,
        "mask": MASK_INPUT_PORT,
    },
    outputs={"image": IMAGE_OUTPUT_PORT},
    parameters=(
        create_process_control("amount", "Amount", "强度", 0.1, 0, 1, 0.01),
        create_process_control(
            "distribution", "Distribution", "分布", "Uniform", choice_option_values=("Uniform", "Normal", "Poisson", "Impulsional")
        ),
        create_process_control("impulsional_noise_probability", "Impulse probability", "脉冲概率", 0.05, 0, 1, 0.01),
        create_process_control(
            "preserve_brightness", "Brightness", "亮度保护", "None", choice_option_values=("None", "PreserveMedian", "PreserveMean")
        ),
        INVERT_MASK_PARAMETER,
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="normal"),
    execute=run_pixinsight_noise_generator_node,
)
