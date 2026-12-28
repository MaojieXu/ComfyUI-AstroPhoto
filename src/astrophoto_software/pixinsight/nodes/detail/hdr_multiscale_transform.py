"""Reveal structures in bright cores."""

from typing import Annotated

from astrophoto.nodes import BatchExecutionPolicy, FramePreviewPolicy, create_frame_definition

from ...adapter.driver import PixInsightFrameAdapter
from ..controls import IMAGE_INPUT_PORT, IMAGE_OUTPUT_PORT, INVERT_MASK_PARAMETER, MASK_INPUT_PORT, create_process_control


def run_pixinsight_hdr_multiscale_transform_node(
    pixinsight_frame_adapter: PixInsightFrameAdapter,
    number_of_layers_value: Annotated[int, "number_of_layers"],
    number_of_iterations_value: Annotated[int, "number_of_iterations"],
    is_inverted_iterations_enabled: Annotated[bool, "inverted_iterations"],
    contrast_overdrive_value: Annotated[float, "overdrive"],
    is_median_transform_enabled: Annotated[bool, "median_transform"],
    midtones_balance_mode_value: Annotated[str, "midtones_balance_mode"],
    midtones_balance_value: Annotated[float, "midtones_balance"],
    is_to_lightness_enabled: Annotated[bool, "to_lightness"],
    is_preserve_hue_enabled: Annotated[bool, "preserve_hue"],
    is_luminance_mask_enabled: Annotated[bool, "luminance_mask"],
    is_mask_inverted: Annotated[bool, "invert_mask"],
) -> None:
    """Bind HDRMultiscaleTransform parameters without reading pixel arrays.

    Args:
        pixinsight_frame_adapter: Current frame and leased sources.
        number_of_layers_value: Layers.
        number_of_iterations_value: Iterations.
        is_inverted_iterations_enabled: Invert iterations.
        contrast_overdrive_value: Overdrive.
        is_median_transform_enabled: Median transform.
        midtones_balance_mode_value: Midtones mode.
        midtones_balance_value: Midtones.
        is_to_lightness_enabled: Lightness.
        is_preserve_hue_enabled: Preserve hue.
        is_luminance_mask_enabled: Luminance mask.
        is_mask_inverted: Reverse the optional protection mask.
    """
    pixinsight_frame_adapter.run_view_process(
        "HDRMultiscaleTransform",
        is_mask_inverted=is_mask_inverted,
        numberOfLayers=number_of_layers_value,
        numberOfIterations=number_of_iterations_value,
        invertedIterations=is_inverted_iterations_enabled,
        overdrive=contrast_overdrive_value,
        medianTransform=is_median_transform_enabled,
        midtonesBalanceMode={"NoMidtonesBalance": 0, "Automatic": 1, "Manual": 2}[midtones_balance_mode_value],
        midtonesBalance=midtones_balance_value,
        toLightness=is_to_lightness_enabled,
        preserveHue=is_preserve_hue_enabled,
        luminanceMask=is_luminance_mask_enabled,
    )


PIXINSIGHT_HDR_MULTISCALE_TRANSFORM_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoPixInsightHDRMultiscaleTransform",
    title={"en": "PixInsight HDR Multiscale Transform", "zh": "PixInsight HDR 多尺度变换"},
    category={"en": "Detail", "zh": "细节"},
    description={"en": "Reveal structures in bright cores.", "zh": "压缩高亮动态范围，显示星系核心结构。"},
    search_aliases=["HDRMultiscaleTransform"],
    inputs={
        "image": IMAGE_INPUT_PORT,
        "mask": MASK_INPUT_PORT,
    },
    outputs={"image": IMAGE_OUTPUT_PORT},
    parameters=(
        create_process_control("number_of_layers", "Layers", "尺度层数", 6, 2, 10, 1),
        create_process_control("number_of_iterations", "Iterations", "迭代次数", 1, 1, 10, 1),
        create_process_control("inverted_iterations", "Invert iterations", "反相迭代", True),
        create_process_control("overdrive", "Overdrive", "过驱动", 0.0, 0, 1, 0.01),
        create_process_control("median_transform", "Median transform", "中值变换", False),
        create_process_control(
            "midtones_balance_mode",
            "Midtones mode",
            "中间调模式",
            "Automatic",
            choice_option_values=("NoMidtonesBalance", "Automatic", "Manual"),
        ),
        create_process_control("midtones_balance", "Midtones", "中间调", 0.5, 0, 1, 0.001, is_advanced_control=True),
        create_process_control("to_lightness", "Lightness", "处理亮度", False, is_advanced_control=True),
        create_process_control("preserve_hue", "Preserve hue", "保留色相", False, is_advanced_control=True),
        create_process_control("luminance_mask", "Luminance mask", "亮度蒙版", False, is_advanced_control=True),
        INVERT_MASK_PARAMETER,
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="normal"),
    execute=run_pixinsight_hdr_multiscale_transform_node,
)
