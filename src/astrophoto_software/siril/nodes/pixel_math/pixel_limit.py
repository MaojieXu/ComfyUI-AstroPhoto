"""Clamp floating samples to the unit interval."""

from astrophoto.nodes import (
    IMAGE_PATH_TYPE,
    BatchExecutionPolicy,
    FrameInputDefinition,
    FrameOutputDefinition,
    FramePreviewPolicy,
    create_frame_definition,
)

from ...adapter.driver import SirilFrameAdapter


def run_siril_pixel_limit_node(
    siril_frame_adapter: SirilFrameAdapter,
) -> None:
    """Build the Siril commands for limit range.

    Args:
        siril_frame_adapter: Commands for the current operation.

    """
    siril_frame_adapter.run_frame_command("limit")


SIRIL_PIXEL_LIMIT_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoSirilPixelLimit",
    title={"en": "Siril Limit Range", "zh": "Siril 像素范围限制"},
    category={"en": "Pixel Math", "zh": "像素数学"},
    description={"en": "Clamp floating samples to the unit interval.", "zh": "将浮点像素限制在 0 到 1 之间。"},
    search_aliases=["limit"],
    inputs={
        "image": FrameInputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Input Image Path", "zh": "输入图像路径"},
            port_description_text={"en": "Limit Range source (Input Image).", "zh": "像素范围限制的输入图像。"},
        ),
    },
    outputs={
        "image": FrameOutputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Output Image Path", "zh": "输出图像路径"},
            port_description_text={"en": "Limit Range result (Output Image).", "zh": "像素范围限制的输出图像。"},
        ),
    },
    parameters=(),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="none"),
    execute=run_siril_pixel_limit_node,
)
