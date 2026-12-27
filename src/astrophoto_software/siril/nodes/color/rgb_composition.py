"""Compose pre-aligned monochrome channels with Siril."""

from astrophoto.nodes import (
    IMAGE_PATH_TYPE,
    FrameInputDefinition,
    FrameOutputDefinition,
    FramePreviewPolicy,
    create_frame_definition,
)

from ...adapter.driver import SirilFrameAdapter


def run_siril_rgb_composition(siril_frame_adapter: SirilFrameAdapter) -> None:
    """Pass the red, green and blue inputs to the official file command.

    Args:
        siril_frame_adapter: Current frame's command builder.
    """
    siril_frame_adapter.run_file_command("rgbcomp", "red", "green", "blue")


SIRIL_RGB_COMPOSITION_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoSirilRGBComposition",
    title={"en": "Siril RGB Composition", "zh": "Siril 合并 RGB"},
    category={"en": "Color", "zh": "色彩"},
    description={
        "en": "Combine three aligned monochrome images into an RGB image. Use equal dimensions and register the channels first.",
        "zh": "将三张已对齐的单色图像合并为 RGB 彩色图像。请先完成配准，确保三个通道的尺寸一致。",
    },
    search_aliases=["rgbcomp", "Merge RGB", "RGB 合并", "RGB合成", "通道合成"],
    inputs={
        "red": FrameInputDefinition(
            IMAGE_PATH_TYPE, {"en": "Red", "zh": "红通道"}, {"en": "Red channel monochrome image.", "zh": "红通道单色图像。"}
        ),
        "green": FrameInputDefinition(
            IMAGE_PATH_TYPE, {"en": "Green", "zh": "绿通道"}, {"en": "Green channel monochrome image.", "zh": "绿通道单色图像。"}
        ),
        "blue": FrameInputDefinition(
            IMAGE_PATH_TYPE, {"en": "Blue", "zh": "蓝通道"}, {"en": "Blue channel monochrome image.", "zh": "蓝通道单色图像。"}
        ),
    },
    outputs={
        "image": FrameOutputDefinition(
            IMAGE_PATH_TYPE,
            {"en": "RGB Image", "zh": "RGB 图像"},
            {"en": "RGB image without stretching.", "zh": "合并后的 RGB 图像，未额外拉伸。"},
        ),
    },
    parameters=(),
    preview=FramePreviewPolicy(preview_stretch_mode="auto"),
    execute=run_siril_rgb_composition,
)
