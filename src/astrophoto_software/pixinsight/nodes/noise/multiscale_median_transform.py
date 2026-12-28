"""Set bias and noise reduction across four detail scales and the residual."""

from typing import Annotated

from astrophoto.nodes import BatchExecutionPolicy, FramePreviewPolicy, create_frame_definition

from ...adapter.driver import PixInsightFrameAdapter
from ..controls import IMAGE_INPUT_PORT, IMAGE_OUTPUT_PORT, INVERT_MASK_PARAMETER, MASK_INPUT_PORT, create_process_control


def run_pixinsight_multiscale_median_transform_node(
    pixinsight_frame_adapter: PixInsightFrameAdapter,
    layer1_bias_value: Annotated[float, "layer1_bias"],
    is_layer1_denoise_enabled: Annotated[bool, "layer1_denoise"],
    layer1_threshold_value: Annotated[float, "layer1_threshold"],
    layer1_amount_value: Annotated[float, "layer1_amount"],
    layer2_bias_value: Annotated[float, "layer2_bias"],
    is_layer2_denoise_enabled: Annotated[bool, "layer2_denoise"],
    layer2_threshold_value: Annotated[float, "layer2_threshold"],
    layer2_amount_value: Annotated[float, "layer2_amount"],
    layer3_bias_value: Annotated[float, "layer3_bias"],
    is_layer3_denoise_enabled: Annotated[bool, "layer3_denoise"],
    layer3_threshold_value: Annotated[float, "layer3_threshold"],
    layer3_amount_value: Annotated[float, "layer3_amount"],
    layer4_bias_value: Annotated[float, "layer4_bias"],
    is_layer4_denoise_enabled: Annotated[bool, "layer4_denoise"],
    layer4_threshold_value: Annotated[float, "layer4_threshold"],
    layer4_amount_value: Annotated[float, "layer4_amount"],
    layer5_bias_value: Annotated[float, "layer5_bias"],
    is_layer5_denoise_enabled: Annotated[bool, "layer5_denoise"],
    layer5_threshold_value: Annotated[float, "layer5_threshold"],
    layer5_amount_value: Annotated[float, "layer5_amount"],
    is_mask_inverted: Annotated[bool, "invert_mask"],
) -> None:
    """Bind MultiscaleMedianTransform parameters without reading pixel arrays.

    Args:
        pixinsight_frame_adapter: Current frame and leased sources.
        layer1_bias_value: Scale 1 Bias.
        is_layer1_denoise_enabled: Scale 1 Denoise.
        layer1_threshold_value: Scale 1 Threshold.
        layer1_amount_value: Scale 1 Amount.
        layer2_bias_value: Scale 2 Bias.
        is_layer2_denoise_enabled: Scale 2 Denoise.
        layer2_threshold_value: Scale 2 Threshold.
        layer2_amount_value: Scale 2 Amount.
        layer3_bias_value: Scale 3 Bias.
        is_layer3_denoise_enabled: Scale 3 Denoise.
        layer3_threshold_value: Scale 3 Threshold.
        layer3_amount_value: Scale 3 Amount.
        layer4_bias_value: Scale 4 Bias.
        is_layer4_denoise_enabled: Scale 4 Denoise.
        layer4_threshold_value: Scale 4 Threshold.
        layer4_amount_value: Scale 4 Amount.
        layer5_bias_value: Residual Bias.
        is_layer5_denoise_enabled: Residual Denoise.
        layer5_threshold_value: Residual Threshold.
        layer5_amount_value: Residual Amount.
        is_mask_inverted: Reverse the optional protection mask.
    """
    pixinsight_frame_adapter.run_view_process(
        "MultiscaleMedianTransform",
        is_mask_inverted=is_mask_inverted,
        layers=[
            [True, True, layer1_bias_value, is_layer1_denoise_enabled, layer1_threshold_value, layer1_amount_value, 0.0],
            [True, True, layer2_bias_value, is_layer2_denoise_enabled, layer2_threshold_value, layer2_amount_value, 0.0],
            [True, True, layer3_bias_value, is_layer3_denoise_enabled, layer3_threshold_value, layer3_amount_value, 0.0],
            [True, True, layer4_bias_value, is_layer4_denoise_enabled, layer4_threshold_value, layer4_amount_value, 0.0],
            [True, True, layer5_bias_value, is_layer5_denoise_enabled, layer5_threshold_value, layer5_amount_value, 0.0],
        ],
    )


PIXINSIGHT_MULTISCALE_MEDIAN_TRANSFORM_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoPixInsightMultiscaleMedianTransform",
    title={"en": "PixInsight Multiscale Median Transform", "zh": "PixInsight 多尺度中值变换"},
    category={"en": "Noise reduction", "zh": "降噪"},
    description={
        "en": "Set bias and noise reduction across four detail scales and the residual.",
        "zh": "调节四层细节与残差层的偏置和降噪。",
    },
    search_aliases=["MultiscaleMedianTransform", "MMT"],
    inputs={
        "image": IMAGE_INPUT_PORT,
        "mask": MASK_INPUT_PORT,
    },
    outputs={"image": IMAGE_OUTPUT_PORT},
    parameters=(
        create_process_control("layer1_bias", "Scale 1 Bias", "1 层偏置", 0.0, -1, 1, 0.001),
        create_process_control("layer1_denoise", "Scale 1 Denoise", "1 层降噪", False),
        create_process_control("layer1_threshold", "Scale 1 Threshold", "1 层阈值", 1.0, 0, 10, 0.01),
        create_process_control("layer1_amount", "Scale 1 Amount", "1 层强度", 1.0, 0, 1, 0.01),
        create_process_control("layer2_bias", "Scale 2 Bias", "2 层偏置", 0.0, -1, 1, 0.001),
        create_process_control("layer2_denoise", "Scale 2 Denoise", "2 层降噪", False),
        create_process_control("layer2_threshold", "Scale 2 Threshold", "2 层阈值", 1.0, 0, 10, 0.01, is_advanced_control=True),
        create_process_control("layer2_amount", "Scale 2 Amount", "2 层强度", 1.0, 0, 1, 0.01, is_advanced_control=True),
        create_process_control("layer3_bias", "Scale 3 Bias", "3 层偏置", 0.0, -1, 1, 0.001, is_advanced_control=True),
        create_process_control("layer3_denoise", "Scale 3 Denoise", "3 层降噪", False, is_advanced_control=True),
        create_process_control("layer3_threshold", "Scale 3 Threshold", "3 层阈值", 1.0, 0, 10, 0.01, is_advanced_control=True),
        create_process_control("layer3_amount", "Scale 3 Amount", "3 层强度", 1.0, 0, 1, 0.01, is_advanced_control=True),
        create_process_control("layer4_bias", "Scale 4 Bias", "4 层偏置", 0.0, -1, 1, 0.001, is_advanced_control=True),
        create_process_control("layer4_denoise", "Scale 4 Denoise", "4 层降噪", False, is_advanced_control=True),
        create_process_control("layer4_threshold", "Scale 4 Threshold", "4 层阈值", 1.0, 0, 10, 0.01, is_advanced_control=True),
        create_process_control("layer4_amount", "Scale 4 Amount", "4 层强度", 1.0, 0, 1, 0.01, is_advanced_control=True),
        create_process_control("layer5_bias", "Residual Bias", "残差偏置", 0.0, -1, 1, 0.001, is_advanced_control=True),
        create_process_control("layer5_denoise", "Residual Denoise", "残差降噪", False, is_advanced_control=True),
        create_process_control("layer5_threshold", "Residual Threshold", "残差阈值", 1.0, 0, 10, 0.01, is_advanced_control=True),
        create_process_control("layer5_amount", "Residual Amount", "残差强度", 1.0, 0, 1, 0.01, is_advanced_control=True),
        INVERT_MASK_PARAMETER,
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="normal"),
    execute=run_pixinsight_multiscale_median_transform_node,
)
