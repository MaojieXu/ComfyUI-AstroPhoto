"""Repair imperfect star profiles using synthetic stars."""

from astrophoto.nodes import (
    IMAGE_PATH_TYPE,
    BatchExecutionPolicy,
    FrameInputDefinition,
    FrameOutputDefinition,
    FramePreviewPolicy,
    create_frame_definition,
)

from ...adapter.driver import SirilFrameAdapter


def run_siril_star_reconstruction_node(
    siril_frame_adapter: SirilFrameAdapter,
) -> None:
    """Build the Siril commands for synthetic star repair.

    Args:
        siril_frame_adapter: Commands for the current operation.

    """
    siril_frame_adapter.run_frame_command("synthstar")


SIRIL_STAR_RECONSTRUCTION_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoSirilStarReconstruction",
    title={"en": "Siril Synthetic Star Repair", "zh": "Siril 合成星点修复"},
    category={"en": "Stars", "zh": "星点处理"},
    description={"en": "Repair imperfect star profiles using synthetic stars.", "zh": "用合成星点修复不规则轮廓，输出用于展示。"},
    search_aliases=["synthstar"],
    inputs={
        "image": FrameInputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Input Image Path", "zh": "输入图像路径"},
            port_description_text={"en": "Synthetic Star Repair source (Input Image).", "zh": "合成星点修复的输入图像。"},
        ),
    },
    outputs={
        "image": FrameOutputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Output Image Path", "zh": "输出图像路径"},
            port_description_text={"en": "Synthetic Star Repair result (Output Image).", "zh": "合成星点修复的输出图像。"},
        ),
    },
    parameters=(),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="none"),
    execute=run_siril_star_reconstruction_node,
)
