"""Apply a logarithmic scale to emphasize faint signal."""

from astrophoto.nodes import (
    IMAGE_PATH_TYPE,
    BatchExecutionPolicy,
    FrameInputDefinition,
    FrameOutputDefinition,
    FramePreviewPolicy,
    create_frame_definition,
)

from ...adapter.driver import SirilFrameAdapter


def run_siril_log_stretch_node(
    siril_frame_adapter: SirilFrameAdapter,
) -> None:
    """Build the Siril commands for logarithmic stretch.

    Args:
        siril_frame_adapter: Commands for the current operation.

    """
    siril_frame_adapter.run_frame_command("log")


SIRIL_LOG_STRETCH_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoSirilLogStretch",
    title={"en": "Siril Logarithmic Stretch", "zh": "Siril 对数拉伸"},
    category={"en": "Stretch", "zh": "拉伸"},
    description={"en": "Apply a logarithmic scale to emphasize faint signal.", "zh": "用对数变换增强暗部信号。"},
    search_aliases=["log"],
    inputs={
        "image": FrameInputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Input Image Path", "zh": "输入图像路径"},
            port_description_text={"en": "Logarithmic Stretch source (Input Image).", "zh": "对数拉伸的输入图像。"},
        ),
    },
    outputs={
        "image": FrameOutputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Output Image Path", "zh": "输出图像路径"},
            port_description_text={"en": "Logarithmic Stretch result (Output Image).", "zh": "对数拉伸的输出图像。"},
        ),
    },
    parameters=(),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="none"),
    execute=run_siril_log_stretch_node,
)
