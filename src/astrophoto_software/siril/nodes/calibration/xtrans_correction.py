"""Correct autofocus pixels in compatible Fujifilm X-Trans frames."""

from astrophoto.nodes import (
    IMAGE_PATH_TYPE,
    BatchExecutionPolicy,
    FrameInputDefinition,
    FrameOutputDefinition,
    FramePreviewPolicy,
    create_frame_definition,
)

from ...adapter.driver import SirilFrameAdapter


def run_siril_xtrans_correction_node(
    siril_frame_adapter: SirilFrameAdapter,
) -> None:
    """Build the Siril commands for x-trans correction.

    Args:
        siril_frame_adapter: Commands for the current operation.

    """
    siril_frame_adapter.run_frame_command("fix_xtrans")


SIRIL_XTRANS_CORRECTION_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoSirilXtransCorrection",
    title={"en": "Siril X-Trans Correction", "zh": "Siril X-Trans 像素修复"},
    category={"en": "Calibration", "zh": "图像校准"},
    description={
        "en": "Correct autofocus pixels in compatible Fujifilm X-Trans frames.",
        "zh": "仅处理兼容富士 X-Trans 图像的对焦像素。",
    },
    search_aliases=["fix_xtrans"],
    inputs={
        "image": FrameInputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Input Image Path", "zh": "输入图像路径"},
            port_description_text={"en": "X-Trans Correction source (Input Image).", "zh": "X-Trans 像素修复的输入图像。"},
        ),
    },
    outputs={
        "image": FrameOutputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Output Image Path", "zh": "输出图像路径"},
            port_description_text={"en": "X-Trans Correction result (Output Image).", "zh": "X-Trans 像素修复的输出图像。"},
        ),
    },
    parameters=(),
    batch_execution_policy=BatchExecutionPolicy("image"),
    trial_policy="disabled",
    preview=FramePreviewPolicy(preview_stretch_mode="none"),
    execute=run_siril_xtrans_correction_node,
)
