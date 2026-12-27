"""Apply Siril auto-stretch to a single image or each frame of a sequence."""

from typing import Annotated

from astrophoto.nodes import (
    IMAGE_PATH_TYPE,
    BatchExecutionPolicy,
    FrameInputDefinition,
    FrameOutputDefinition,
    FramePreviewPolicy,
    NodeParameterFactory,
    create_frame_definition,
)

from ...adapter.driver import SirilFrameAdapter

SHADOWS_CLIPPING_PARAMETER = NodeParameterFactory.create_float_parameter(
    id="shadowsclip",
    title={"en": "Shadows Clip", "zh": "暗部截断"},
    description={
        "en": "Offset the black point from the histogram peak in units of σ. "
        "Raising the value clips more shadows to black. If faint edges disappear, "
        "keep Target Background fixed and try a more negative value on the original input.",
        "zh": "以直方图主峰为基准，用标准差（σ）表示黑场偏移。调高会截去更多暗部细节。"
        "若星云边缘消失，先保持目标背景不变，用原图尝试更负的值。",
    },
    default=-2.8,
    min=-10.0,
    max=10.0,
    step=0.1,
)

TARGET_BACKGROUND_PARAMETER = NodeParameterFactory.create_float_parameter(
    id="targetbg",
    title={"en": "Target Background", "zh": "目标背景"},
    description={
        "en": "Set the sky brightness after adjusting Shadows Clip. Raise it to reveal "
        "faint structures or lower it if the sky looks washed out. "
        "This cannot restore clipped detail.",
        "zh": "确定暗部截断后，再调整拉伸后的天空亮度。微弱结构太暗时调高，背景发灰时调低。调高亮度无法恢复已截掉的细节。",
    },
    default=0.25,
    min=0.0,
    max=1.0,
    step=0.01,
)

LINKED_CHANNELS_PARAMETER = NodeParameterFactory.create_boolean_parameter(
    id="linked",
    title={"en": "Linked Channels", "zh": "联动通道"},
    description={
        "en": "Keep RGB channels linked after color calibration. Stretching each channel "
        "independently can change white balance. No effect on grayscale images.",
        "zh": "校色后请保持开启，让 RGB 通道共用拉伸曲线。关闭后各通道独立拉伸，可能改变白平衡。对灰度图无影响。",
    },
    default=True,
)


def run_siril_auto_stretch_node(
    siril_frame_adapter: SirilFrameAdapter,
    shadows_clipping_value: Annotated[float, "shadowsclip"],
    target_background_value: Annotated[float, "targetbg"],
    is_linked_channels: Annotated[bool, "linked"],
) -> None:
    """Build the auto-stretch command for the current frame.

    Args:
        siril_frame_adapter: Commands for the current frame.
        shadows_clipping_value: Black point offset in sigma.
        target_background_value: Target sky brightness.
        is_linked_channels: Whether channels share the same stretch.
    """
    siril_frame_adapter.run_frame_command(
        "autostretch",
        "-linked" if is_linked_channels else None,
        shadows_clipping_value,
        target_background_value,
    )


SIRIL_AUTO_STRETCH_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoSirilAutoStretch",
    title={"en": "Siril Auto Stretch", "zh": "Siril 自动拉伸"},
    category={"en": "Stretch", "zh": "拉伸"},
    description={
        "en": "Stretch linear images to reveal faint nebulae and galaxy outskirts. "
        "Siril adjusts the black point and midtones. Use preview stretch only "
        "if downstream processing still requires linear data.",
        "zh": "拉伸线性图像，显现暗淡的星云和星系外围结构。"
        "Siril 自动调整黑场和中间调。若下游仍需线性数据且只想查看细节，请仅开启预览拉伸。",
    },
    search_aliases=[
        "AutoStretch",
        "Histogram Stretch",
        "Nonlinear Stretch",
        "直方图拉伸",
        "非线性拉伸",
        "暗部增强",
    ],
    inputs={
        "image": FrameInputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Input Image Path", "zh": "输入图像路径"},
            port_description_text={
                "en": "Connect a linear grayscale or RGB image.",
                "zh": "连接待拉伸的线性灰度或 RGB 图像。",
            },
        ),
    },
    outputs={
        "image": FrameOutputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Output Image Path", "zh": "输出图像路径"},
            port_description_text={
                "en": "Nonlinear image after stretching.",
                "zh": "拉伸后的非线性图像。",
            },
        ),
    },
    parameters=(
        SHADOWS_CLIPPING_PARAMETER,
        TARGET_BACKGROUND_PARAMETER,
        LINKED_CHANNELS_PARAMETER,
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="none"),
    execute=run_siril_auto_stretch_node,
)
