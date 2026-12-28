"""Integrate three or more registered frames into one image."""

from typing import Annotated

from astrophoto.nodes import SEQUENCE_PATH_TYPE, FrameInputDefinition, FramePreviewPolicy, create_frame_definition

from ...adapter.driver import PixInsightFrameAdapter
from ..controls import IMAGE_OUTPUT_PORT, create_process_control


def run_pixinsight_image_integration_node(
    pixinsight_frame_adapter: PixInsightFrameAdapter,
    frame_combination_method: Annotated[str, "combination"],
    weight_mode_value: Annotated[str, "weight_mode"],
    frame_normalization_method: Annotated[str, "normalization"],
    pixel_rejection_method: Annotated[str, "rejection"],
    rejection_normalization_value: Annotated[str, "rejection_normalization"],
    sigma_low_value: Annotated[float, "sigma_low"],
    sigma_high_value: Annotated[float, "sigma_high"],
    min_max_low_value: Annotated[int, "min_max_low"],
    min_max_high_value: Annotated[int, "min_max_high"],
    pc_clip_low_value: Annotated[float, "pc_clip_low"],
    pc_clip_high_value: Annotated[float, "pc_clip_high"],
    linear_fit_low_value: Annotated[float, "linear_fit_low"],
    linear_fit_high_value: Annotated[float, "linear_fit_high"],
    is_clip_low_enabled: Annotated[bool, "clip_low"],
    is_clip_high_enabled: Annotated[bool, "clip_high"],
    is_range_clip_low_enabled: Annotated[bool, "range_clip_low"],
    range_low_value: Annotated[float, "range_low"],
    is_range_clip_high_enabled: Annotated[bool, "range_clip_high"],
    range_high_value: Annotated[float, "range_high"],
) -> None:
    """Bind ImageIntegration parameters without reading pixel arrays.

    Args:
        pixinsight_frame_adapter: Current frame and leased sources.
        frame_combination_method: Combination.
        weight_mode_value: Weights.
        frame_normalization_method: Normalization.
        pixel_rejection_method: Rejection.
        rejection_normalization_value: Rejection normalization.
        sigma_low_value: Low sigma.
        sigma_high_value: High sigma.
        min_max_low_value: Reject lowest.
        min_max_high_value: Reject highest.
        pc_clip_low_value: Low percentile.
        pc_clip_high_value: High percentile.
        linear_fit_low_value: Low fit.
        linear_fit_high_value: High fit.
        is_clip_low_enabled: Reject low.
        is_clip_high_enabled: Reject high.
        is_range_clip_low_enabled: Clip lower range.
        range_low_value: Lower bound.
        is_range_clip_high_enabled: Clip upper range.
        range_high_value: Upper bound.
    """
    pixinsight_frame_adapter.run_global_process(
        "ImageIntegration",
        combination={"Average": 0, "Median": 1, "Minimum": 2, "Maximum": 3}[frame_combination_method],
        weightMode={
            "DontCare": 0,
            "PSFSignalWeight": 7,
            "SNREstimate": 2,
            "SignalWeight": 3,
            "MedianWeight": 4,
            "AverageWeight": 5,
            "PSFSNR": 8,
            "PSFScaleSNR": 9,
        }[weight_mode_value],
        normalization={"NoNormalization": 0, "Additive": 1, "Multiplicative": 2, "AdditiveWithScaling": 3, "MultiplicativeWithScaling": 4}[
            frame_normalization_method
        ],
        rejection={
            "NoRejection": 0,
            "MinMax": 1,
            "PercentileClip": 2,
            "SigmaClip": 3,
            "WinsorizedSigmaClip": 4,
            "AveragedSigmaClip": 5,
            "LinearFit": 6,
        }[pixel_rejection_method],
        rejectionNormalization={"NoRejectionNormalization": 0, "Scale": 1, "EqualizeFluxes": 2}[rejection_normalization_value],
        sigmaLow=sigma_low_value,
        sigmaHigh=sigma_high_value,
        minMaxLow=min_max_low_value,
        minMaxHigh=min_max_high_value,
        pcClipLow=pc_clip_low_value,
        pcClipHigh=pc_clip_high_value,
        linearFitLow=linear_fit_low_value,
        linearFitHigh=linear_fit_high_value,
        clipLow=is_clip_low_enabled,
        clipHigh=is_clip_high_enabled,
        rangeClipLow=is_range_clip_low_enabled,
        rangeLow=range_low_value,
        rangeClipHigh=is_range_clip_high_enabled,
        rangeHigh=range_high_value,
        generateRejectionMaps=False,
        useCache=False,
        noGUIMessages=True,
    )


PIXINSIGHT_IMAGE_INTEGRATION_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoPixInsightImageIntegration",
    title={"en": "PixInsight Image Integration", "zh": "PixInsight 图像叠加"},
    category={"en": "Integration", "zh": "叠加与归一化"},
    description={
        "en": "Integrate three or more registered frames into one image.",
        "zh": "将至少三张已配准的同尺寸图像叠加为一张。无拍摄元数据时可选等权。",
    },
    search_aliases=["ImageIntegration"],
    inputs={"sequence": FrameInputDefinition(SEQUENCE_PATH_TYPE, {"en": "Sequence path", "zh": "序列路径"})},
    trial_policy="disabled",
    outputs={"image": IMAGE_OUTPUT_PORT},
    parameters=(
        create_process_control(
            "combination", "Combination", "合成方式", "Average", choice_option_values=("Average", "Median", "Minimum", "Maximum")
        ),
        create_process_control(
            "weight_mode",
            "Weights",
            "权重",
            "PSFSignalWeight",
            choice_option_values=(
                "DontCare",
                "PSFSignalWeight",
                "SNREstimate",
                "SignalWeight",
                "MedianWeight",
                "AverageWeight",
                "PSFSNR",
                "PSFScaleSNR",
            ),
        ),
        create_process_control(
            "normalization",
            "Normalization",
            "归一化",
            "AdditiveWithScaling",
            choice_option_values=("NoNormalization", "Additive", "Multiplicative", "AdditiveWithScaling", "MultiplicativeWithScaling"),
        ),
        create_process_control(
            "rejection",
            "Rejection",
            "异常值剔除",
            "NoRejection",
            choice_option_values=(
                "NoRejection",
                "MinMax",
                "PercentileClip",
                "SigmaClip",
                "WinsorizedSigmaClip",
                "AveragedSigmaClip",
                "LinearFit",
            ),
        ),
        create_process_control(
            "rejection_normalization",
            "Rejection normalization",
            "剔除归一化",
            "Scale",
            choice_option_values=("NoRejectionNormalization", "Scale", "EqualizeFluxes"),
        ),
        create_process_control("sigma_low", "Low sigma", "低端 σ", 4.0, 0, 10, 0.1),
        create_process_control("sigma_high", "High sigma", "高端 σ", 3.0, 0, 10, 0.1, is_advanced_control=True),
        create_process_control("min_max_low", "Reject lowest", "剔除最低数量", 1, 0, 100, 1, is_advanced_control=True),
        create_process_control("min_max_high", "Reject highest", "剔除最高数量", 1, 0, 100, 1, is_advanced_control=True),
        create_process_control("pc_clip_low", "Low percentile", "低端百分位", 0.2, 0, 1, 0.01, is_advanced_control=True),
        create_process_control("pc_clip_high", "High percentile", "高端百分位", 0.1, 0, 1, 0.01, is_advanced_control=True),
        create_process_control("linear_fit_low", "Low fit", "拟合下限", 5.0, 0, 10, 0.1, is_advanced_control=True),
        create_process_control("linear_fit_high", "High fit", "拟合上限", 4.0, 0, 10, 0.1, is_advanced_control=True),
        create_process_control("clip_low", "Reject low", "剔除低值", True, is_advanced_control=True),
        create_process_control("clip_high", "Reject high", "剔除高值", True, is_advanced_control=True),
        create_process_control("range_clip_low", "Clip lower range", "截去范围下方", True, is_advanced_control=True),
        create_process_control("range_low", "Lower bound", "范围下限", 0.0, 0, 1, 0.001, is_advanced_control=True),
        create_process_control("range_clip_high", "Clip upper range", "截去范围上方", False, is_advanced_control=True),
        create_process_control("range_high", "Upper bound", "范围上限", 0.98, 0, 1, 0.001, is_advanced_control=True),
    ),
    preview=FramePreviewPolicy(preview_stretch_mode="normal"),
    execute=run_pixinsight_image_integration_node,
)
