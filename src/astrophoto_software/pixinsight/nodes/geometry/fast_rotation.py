"""Rotate by a right angle or mirror without interpolation."""

from typing import Annotated

from astrophoto.nodes import BatchExecutionPolicy, FramePreviewPolicy, create_frame_definition

from ...adapter.driver import PixInsightFrameAdapter
from ..controls import IMAGE_INPUT_PORT, IMAGE_OUTPUT_PORT, create_process_control


def run_pixinsight_fast_rotation_node(
    pixinsight_frame_adapter: PixInsightFrameAdapter,
    rotation_mode_name: Annotated[str, "mode"],
) -> None:
    """Bind FastRotation parameters without reading pixel arrays.

    Args:
        pixinsight_frame_adapter: Current frame and leased sources.
        rotation_mode_name: Transform.
    """
    pixinsight_frame_adapter.run_view_process(
        "FastRotation",
        mode={"Rotate180": 0, "Rotate90CW": 1, "Rotate90CCW": 2, "HorizontalMirror": 3, "VerticalMirror": 4}[rotation_mode_name],
        noGUIMessages=True,
    )


PIXINSIGHT_FAST_ROTATION_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoPixInsightFastRotation",
    title={"en": "PixInsight Fast Rotation", "zh": "PixInsight 直角旋转与镜像"},
    category={"en": "Geometry", "zh": "几何处理"},
    description={"en": "Rotate by a right angle or mirror without interpolation.", "zh": "按直角旋转或镜像，不进行插值。"},
    search_aliases=["FastRotation"],
    inputs={
        "image": IMAGE_INPUT_PORT,
    },
    outputs={"image": IMAGE_OUTPUT_PORT},
    parameters=(
        create_process_control(
            "mode",
            "Transform",
            "变换",
            "Rotate180",
            choice_option_values=("Rotate180", "Rotate90CW", "Rotate90CCW", "HorizontalMirror", "VerticalMirror"),
        ),
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="normal"),
    execute=run_pixinsight_fast_rotation_node,
)
