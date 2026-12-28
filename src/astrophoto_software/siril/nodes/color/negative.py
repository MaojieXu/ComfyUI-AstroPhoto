"""Invert image intensities."""

from astrophoto.nodes import (
    IMAGE_PATH_TYPE,
    BatchExecutionPolicy,
    FrameInputDefinition,
    FrameOutputDefinition,
    FramePreviewPolicy,
    create_frame_definition,
)

from ...adapter.driver import SirilFrameAdapter


def run_siril_negative_node(
    siril_frame_adapter: SirilFrameAdapter,
) -> None:
    """Build the Siril commands for invert.

    Args:
        siril_frame_adapter: Commands for the current operation.

    """
    siril_frame_adapter.run_frame_command("neg")


SIRIL_NEGATIVE_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoSirilNegative",
    title={"en": "Siril Invert", "zh": "Siril 图像反相"},
    category={"en": "Color", "zh": "色彩"},
    description={"en": "Invert image intensities.", "zh": "将亮部与暗部反转。"},
    search_aliases=["neg"],
    inputs={
        "image": FrameInputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Input Image Path", "zh": "输入图像路径"},
            port_description_text={"en": "Invert source (Input Image).", "zh": "图像反相的输入图像。"},
        ),
    },
    outputs={
        "image": FrameOutputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Output Image Path", "zh": "输出图像路径"},
            port_description_text={"en": "Invert result (Output Image).", "zh": "图像反相的输出图像。"},
        ),
    },
    parameters=(),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="none"),
    execute=run_siril_negative_node,
)
