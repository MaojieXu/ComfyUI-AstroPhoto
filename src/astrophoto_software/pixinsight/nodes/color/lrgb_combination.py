"""Bind aligned monochrome views to PixInsight's native LRGBCombination process."""

from typing import Annotated

from astrophoto.nodes import (
    IMAGE_PATH_TYPE,
    FrameInputDefinition,
    FrameOutputDefinition,
    FramePreviewPolicy,
    LocalizedTextValue,
    NodeControlComponent,
    NodeParameterFactory,
    create_frame_definition,
)

from ...adapter.driver import PixInsightFrameAdapter

CHANNEL_WEIGHTS_GROUP = LocalizedTextValue("Channel weights", "通道权重")
TRANSFER_FUNCTIONS_GROUP = LocalizedTextValue("Transfer functions", "传递函数")
CHROMINANCE_REDUCTION_GROUP = LocalizedTextValue("Chrominance noise reduction", "色度降噪")


def _create_channel_weight(channel_identifier_text: str, channel_weight_title: dict[str, str]) -> NodeControlComponent:
    """Expose a native weight for one connected source.

    Args:
        channel_identifier_text: Stable port name shared with saved workflows.
        channel_weight_title: Localized name including the channel symbol.

    Returns:
        A bilingual slider with the precision of the native channel table.
    """
    return NodeParameterFactory.create_float_parameter(
        id=f"{channel_identifier_text}_weight",
        title=channel_weight_title,
        description={
            "en": "Set this channel's contribution to the combined image. Disconnect the source to omit it.",
            "zh": "调整此通道对合成图像的贡献。断开该通道即可停用。",
        },
        default=1.0,
        min=0.0,
        max=1.0,
        step=0.00001,
        group=CHANNEL_WEIGHTS_GROUP,
    )


LUMINANCE_WEIGHT_PARAMETER = _create_channel_weight("luminance", {"en": "L weight", "zh": "L 权重"})
RED_WEIGHT_PARAMETER = _create_channel_weight("red", {"en": "R weight", "zh": "R 权重"})
GREEN_WEIGHT_PARAMETER = _create_channel_weight("green", {"en": "G weight", "zh": "G 权重"})
BLUE_WEIGHT_PARAMETER = _create_channel_weight("blue", {"en": "B weight", "zh": "B 权重"})

UNIFORM_RANGES_PARAMETER = NodeParameterFactory.create_boolean_parameter(
    id="uniform_ranges",
    title={"en": "Uniform RGB dynamic ranges", "zh": "统一 RGB 动态范围"},
    description={
        "en": "Use the same dynamic range for the combined RGB channels.",
        "zh": "让合成后的红、绿、蓝通道使用统一的动态范围。",
    },
    default=True,
    group=CHANNEL_WEIGHTS_GROUP,
)

LIGHTNESS_TRANSFER_PARAMETER = NodeParameterFactory.create_float_parameter(
    id="lightness",
    title={"en": "Lightness", "zh": "亮度"},
    description={
        "en": "Set the lightness midtones balance. Start at 0.5 for a neutral transfer.",
        "zh": "控制亮度的中间调平衡。保留原亮度曲线时使用 0.5。",
    },
    default=0.5,
    min=0.001,
    max=1.0,
    step=0.001,
    group=TRANSFER_FUNCTIONS_GROUP,
)

SATURATION_TRANSFER_PARAMETER = NodeParameterFactory.create_float_parameter(
    id="saturation",
    title={"en": "Saturation", "zh": "饱和度"},
    description={
        "en": "Set the saturation midtones balance. Values below 0.5 increase saturation.",
        "zh": "控制饱和度的中间调平衡。低于 0.5 时提高饱和度。",
    },
    default=0.5,
    min=0.001,
    max=1.0,
    step=0.001,
    group=TRANSFER_FUNCTIONS_GROUP,
)

CHROMINANCE_REDUCTION_PARAMETER = NodeParameterFactory.create_boolean_parameter(
    id="noise_reduction",
    title={"en": "Reduce chrominance noise", "zh": "启用色度降噪"},
    description={"en": "Smooth color noise after combining the channels.", "zh": "通道合成后使用 PixInsight 的小波色度降噪。"},
    default=False,
    group=CHROMINANCE_REDUCTION_GROUP,
)

SMOOTHED_LAYERS_PARAMETER = NodeParameterFactory.create_integer_parameter(
    id="smoothed_layers",
    title={"en": "Smoothed wavelet layers", "zh": "平滑小波层数"},
    description={"en": "Smooth color variations on these wavelet scales.", "zh": "设置平滑色度噪声的小波层数。"},
    default=4,
    min=1,
    max=6,
    step=1,
    group=CHROMINANCE_REDUCTION_GROUP,
    visible_when=(CHROMINANCE_REDUCTION_PARAMETER, (True,)),
)

PROTECTED_LAYERS_PARAMETER = NodeParameterFactory.create_integer_parameter(
    id="protected_layers",
    title={"en": "Protected wavelet layers", "zh": "保护小波层数"},
    description={"en": "Protect fine details. Use fewer layers than the smoothed layer count.", "zh": "保护细节，层数须小于平滑小波层数。"},
    default=2,
    min=0,
    max=5,
    step=1,
    group=CHROMINANCE_REDUCTION_GROUP,
    visible_when=(CHROMINANCE_REDUCTION_PARAMETER, (True,)),
)


def run_pixinsight_lrgb_combination_node(
    pixinsight_frame_adapter: PixInsightFrameAdapter,
    luminance_channel_weight: Annotated[float, "luminance_weight"],
    red_channel_weight: Annotated[float, "red_weight"],
    green_channel_weight: Annotated[float, "green_weight"],
    blue_channel_weight: Annotated[float, "blue_weight"],
    lightness_transfer_value: Annotated[float, "lightness"],
    saturation_transfer_value: Annotated[float, "saturation"],
    is_dynamic_range_uniform: Annotated[bool, "uniform_ranges"],
    is_chrominance_reduction_enabled: Annotated[bool, "noise_reduction"],
    smoothed_wavelet_layers: Annotated[int, "smoothed_layers"],
    protected_wavelet_layers: Annotated[int, "protected_layers"],
) -> None:
    """Map the visible L/R/G/B controls to the native R/G/B/L channel table.

    Args:
        pixinsight_frame_adapter: Bindings for the connected monochrome sources.
        luminance_channel_weight: Contribution of the optional lightness source.
        red_channel_weight: Contribution of the red source.
        green_channel_weight: Contribution of the green source.
        blue_channel_weight: Contribution of the blue source.
        lightness_transfer_value: Native lightness midtones setting.
        saturation_transfer_value: Native saturation midtones setting.
        is_dynamic_range_uniform: Whether RGB channels use a common dynamic range.
        is_chrominance_reduction_enabled: Whether to request native chrominance smoothing.
        smoothed_wavelet_layers: Number of wavelet scales to smooth.
        protected_wavelet_layers: Number of fine scales to protect.

    Raises:
        ValueError: The selected protection would cover all smoothed layers.
    """
    if is_chrominance_reduction_enabled and protected_wavelet_layers >= smoothed_wavelet_layers:
        raise ValueError("protected_layers must be smaller than smoothed_layers")
    pixinsight_frame_adapter.run_global_process(
        "LRGBCombination",
        channels=[
            pixinsight_frame_adapter.bind_image_channel("red", red_channel_weight),
            pixinsight_frame_adapter.bind_image_channel("green", green_channel_weight),
            pixinsight_frame_adapter.bind_image_channel("blue", blue_channel_weight),
            pixinsight_frame_adapter.bind_image_channel("luminance", luminance_channel_weight),
        ],
        mL=lightness_transfer_value,
        mc=saturation_transfer_value,
        clipHighlights=is_dynamic_range_uniform,
        noiseReduction=is_chrominance_reduction_enabled,
        layersRemoved=smoothed_wavelet_layers,
        layersProtected=protected_wavelet_layers,
        inheritAstrometricSolution=False,
    )


PIXINSIGHT_LRGB_COMBINATION_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoPixInsightLRGBCombination",
    title={"en": "PixInsight LRGB Combination", "zh": "PixInsight LRGB 合成"},
    category={"en": "Color", "zh": "色彩"},
    description={
        "en": "Combine aligned monochrome channels into a color image with PixInsight. Connect at least one source of matching size.",
        "zh": "用 PixInsight 将已配准的等尺寸单色图合成为彩色图。至少连接一个通道，仅连接红、绿、蓝即可合成 RGB。",
    },
    search_aliases=["LRGBCombination", "LRGB", "RGB Combination", "LRGB 合成", "RGB 合成", "通道合成"],
    inputs={
        "luminance": FrameInputDefinition(
            IMAGE_PATH_TYPE,
            {"en": "L · Lightness", "zh": "L 亮度"},
            {"en": "Optional monochrome lightness image.", "zh": "可选的亮度单色图像路径。"},
            is_port_required=False,
        ),
        "red": FrameInputDefinition(
            IMAGE_PATH_TYPE,
            {"en": "R · Red", "zh": "R 红色"},
            {"en": "Red channel image path.", "zh": "红通道单色图像路径。"},
            is_port_required=False,
        ),
        "green": FrameInputDefinition(
            IMAGE_PATH_TYPE,
            {"en": "G · Green", "zh": "G 绿色"},
            {"en": "Green channel image path.", "zh": "绿通道单色图像路径。"},
            is_port_required=False,
        ),
        "blue": FrameInputDefinition(
            IMAGE_PATH_TYPE,
            {"en": "B · Blue", "zh": "B 蓝色"},
            {"en": "Blue channel image path.", "zh": "蓝通道单色图像路径。"},
            is_port_required=False,
        ),
    },
    outputs={
        "image": FrameOutputDefinition(
            IMAGE_PATH_TYPE,
            {"en": "RGB Image", "zh": "RGB 图像"},
            {"en": "Combined RGB image path.", "zh": "原生 LRGB 合成后的 RGB 图像路径。"},
        ),
    },
    parameters=(
        LUMINANCE_WEIGHT_PARAMETER,
        RED_WEIGHT_PARAMETER,
        GREEN_WEIGHT_PARAMETER,
        BLUE_WEIGHT_PARAMETER,
        UNIFORM_RANGES_PARAMETER,
        LIGHTNESS_TRANSFER_PARAMETER,
        SATURATION_TRANSFER_PARAMETER,
        CHROMINANCE_REDUCTION_PARAMETER,
        SMOOTHED_LAYERS_PARAMETER,
        PROTECTED_LAYERS_PARAMETER,
    ),
    preview=FramePreviewPolicy(preview_stretch_mode="normal"),
    execute=run_pixinsight_lrgb_combination_node,
)
