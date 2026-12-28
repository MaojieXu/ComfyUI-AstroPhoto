"""Return the corrected image and the fitted background model."""

from typing import Annotated

from astrophoto.nodes import IMAGE_PATH_TYPE, BatchExecutionPolicy, FrameOutputDefinition, FramePreviewPolicy, create_frame_definition

from ...adapter.driver import PixInsightFrameAdapter
from ..controls import IMAGE_INPUT_PORT, create_process_control


def run_pixinsight_automatic_background_extraction_node(
    pixinsight_frame_adapter: PixInsightFrameAdapter,
    target_correction_value: Annotated[str, "target_correction"],
    poly_degree_value: Annotated[int, "poly_degree"],
    box_size_value: Annotated[int, "box_size"],
    box_separation_value: Annotated[int, "box_separation"],
    sample_tolerance_value: Annotated[float, "tolerance"],
    sample_deviation_value: Annotated[float, "deviation"],
    sample_unbalance_value: Annotated[float, "unbalance"],
    min_box_fraction_value: Annotated[float, "min_box_fraction"],
    is_use_brightness_limits_enabled: Annotated[bool, "use_brightness_limits"],
    min_background_value: Annotated[float, "min_background"],
    max_background_value: Annotated[float, "max_background"],
    is_normalize_enabled: Annotated[bool, "normalize"],
    abe_downsample_value: Annotated[float, "abe_downsample"],
) -> None:
    """Bind AutomaticBackgroundExtractor parameters without reading pixel arrays.

    Args:
        pixinsight_frame_adapter: Current frame and leased sources.
        target_correction_value: Correction.
        poly_degree_value: Degree.
        box_size_value: Sample size.
        box_separation_value: Sample separation.
        sample_tolerance_value: Tolerance.
        sample_deviation_value: Deviation.
        sample_unbalance_value: Unbalance.
        min_box_fraction_value: Minimum fraction.
        is_use_brightness_limits_enabled: Limit brightness.
        min_background_value: Minimum background.
        max_background_value: Maximum background.
        is_normalize_enabled: Normalize.
        abe_downsample_value: Downsampling.

    Raises:
        ValueError: An interval is reversed or empty.
    """
    if min_background_value >= max_background_value:
        raise ValueError("Invalid AutomaticBackgroundExtractor range: check minBackground, maxBackground")
    pixinsight_frame_adapter.run_view_process(
        "AutomaticBackgroundExtractor",
        targetCorrection={"Subtract": 1, "Divide": 2}[target_correction_value],
        polyDegree=poly_degree_value,
        boxSize=box_size_value,
        boxSeparation=box_separation_value,
        tolerance=sample_tolerance_value,
        deviation=sample_deviation_value,
        unbalance=sample_unbalance_value,
        minBoxFraction=min_box_fraction_value,
        useBrightnessLimits=is_use_brightness_limits_enabled,
        minBackground=min_background_value,
        maxBackground=max_background_value,
        normalize=is_normalize_enabled,
        abeDownsample=abe_downsample_value,
        replaceTarget=True,
        discardModel=False,
    )


PIXINSIGHT_AUTOMATIC_BACKGROUND_EXTRACTION_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoPixInsightAutomaticBackgroundExtractor",
    title={"en": "PixInsight Automatic Background Extractor", "zh": "PixInsight 自动背景提取"},
    category={"en": "Background", "zh": "背景校正"},
    description={"en": "Return the corrected image and the fitted background model.", "zh": "自动估计背景，分别输出校正图和背景模型。"},
    search_aliases=["AutomaticBackgroundExtractor", "ABE"],
    inputs={
        "image": IMAGE_INPUT_PORT,
    },
    outputs={
        "image": FrameOutputDefinition(IMAGE_PATH_TYPE, {"en": "Corrected image path", "zh": "校正图路径"}),
        "model": FrameOutputDefinition(IMAGE_PATH_TYPE, {"en": "Background model path", "zh": "背景模型路径"}),
    },
    parameters=(
        create_process_control("target_correction", "Correction", "校正方式", "Subtract", choice_option_values=("Subtract", "Divide")),
        create_process_control("poly_degree", "Degree", "多项式阶数", 4, 1, 10, 1),
        create_process_control("box_size", "Sample size", "采样框大小", 5, 1, 100, 1),
        create_process_control("box_separation", "Sample separation", "采样间隔", 5, 0, 100, 1),
        create_process_control("tolerance", "Tolerance", "容差", 1.0, 0, 10, 0.01),
        create_process_control("deviation", "Deviation", "偏差", 0.8, 0, 10, 0.01),
        create_process_control("unbalance", "Unbalance", "不平衡度", 1.8, 0, 10, 0.01, is_advanced_control=True),
        create_process_control("min_box_fraction", "Minimum fraction", "最小采样比例", 0.05, 0, 1, 0.01, is_advanced_control=True),
        create_process_control("use_brightness_limits", "Limit brightness", "限制亮度", False, is_advanced_control=True),
        create_process_control("min_background", "Minimum background", "背景下限", 0.0, 0, 1, 0.001, is_advanced_control=True),
        create_process_control("max_background", "Maximum background", "背景上限", 1.0, 0, 1, 0.001, is_advanced_control=True),
        create_process_control("normalize", "Normalize", "归一化", False, is_advanced_control=True),
        create_process_control("abe_downsample", "Downsampling", "降采样", 2.0, 1, 10, 0.1, is_advanced_control=True),
    ),
    trial_policy="disabled",
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="normal"),
    execute=run_pixinsight_automatic_background_extraction_node,
)
