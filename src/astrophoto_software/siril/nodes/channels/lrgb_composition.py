"""Combine luminance and aligned monochrome channels into RGB."""

from astrophoto.nodes import (
    IMAGE_PATH_TYPE,
    FrameInputDefinition,
    FrameOutputDefinition,
    FramePreviewPolicy,
    create_frame_definition,
)

from ...adapter.driver import SirilFrameAdapter


def run_siril_lrgb_composition_node(
    siril_frame_adapter: SirilFrameAdapter,
) -> None:
    """Build the Siril commands for lrgb composition.

    Args:
        siril_frame_adapter: Commands for the current operation.

    """
    siril_frame_adapter.run_frame_command("rgbcomp", "-lum=luminance.fit", "red.fit", "green.fit", "blue.fit", "-out=result.fit")


SIRIL_LRGB_COMPOSITION_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoSirilLRGBComposition",
    title={"en": "Siril LRGB Composition", "zh": "Siril 合并 LRGB"},
    category={"en": "Channels", "zh": "通道处理"},
    description={
        "en": "Combine luminance and aligned monochrome channels into RGB.",
        "zh": "将已对齐、尺寸一致的亮度和红绿蓝单色通道合成为 RGB 图像。",
    },
    search_aliases=["rgbcomp"],
    inputs={
        "luminance": FrameInputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Luminance Path", "zh": "亮度通道路径"},
            port_description_text={"en": "LRGB Composition source (Luminance).", "zh": "合并 LRGB的亮度通道。"},
        ),
        "red": FrameInputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Red Path", "zh": "红通道路径"},
            port_description_text={"en": "LRGB Composition source (Red).", "zh": "合并 LRGB的红通道。"},
        ),
        "green": FrameInputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Green Path", "zh": "绿通道路径"},
            port_description_text={"en": "LRGB Composition source (Green).", "zh": "合并 LRGB的绿通道。"},
        ),
        "blue": FrameInputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Blue Path", "zh": "蓝通道路径"},
            port_description_text={"en": "LRGB Composition source (Blue).", "zh": "合并 LRGB的蓝通道。"},
        ),
    },
    outputs={
        "image": FrameOutputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Output Image Path", "zh": "输出图像路径"},
            port_description_text={"en": "LRGB Composition result (Output Image).", "zh": "合并 LRGB的输出图像。"},
        ),
    },
    parameters=(),
    trial_policy="disabled",
    preview=FramePreviewPolicy(preview_stretch_mode="auto"),
    execute=run_siril_lrgb_composition_node,
)
