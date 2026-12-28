"""Separate the starless image and the stars. Use unscreen for screen blending."""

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

from ..adapter.driver import RcAstroFrameAdapter


def run_rc_astro_star_x_terminator_node(
    frame_operation_adapter: RcAstroFrameAdapter,
    selected_model_version: Annotated[float, "model_version"],
    is_unscreen_enabled: Annotated[bool, "unscreen"],
    tile_overlap_fraction: Annotated[float, "overlap"],
) -> None:
    """Bind the native StarXTerminator operation.

    Args:
        frame_operation_adapter: Current RC Astro frame.
        selected_model_version: Licensed version or zero for automatic selection.
        is_unscreen_enabled: Unscreen Stars.
        tile_overlap_fraction: Shared tile fraction.
    """
    frame_operation_adapter.bind_product_request(
        "sxt", selected_model_version, unscreen=is_unscreen_enabled, overlap=tile_overlap_fraction, stars=True
    )


RC_ASTRO_STAR_X_TERMINATOR_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoRcAstroStarXTerminator",
    title={"en": "RC Astro StarXTerminator", "zh": "RC Astro StarXTerminator 星点分离"},
    category={"en": "RC Astro", "zh": "RC Astro"},
    description={
        "en": "Separate the starless image and the stars. Use unscreen for screen blending.",
        "zh": "分别输出无星图和星点图。使用滤色混合还原时可开启反滤色。",
    },
    search_aliases=["SXT", "StarXTerminator", "星点分离"],
    inputs={"image": FrameInputDefinition(IMAGE_PATH_TYPE, {"en": "Image path", "zh": "图像路径"})},
    outputs={
        "starless": FrameOutputDefinition(IMAGE_PATH_TYPE, {"en": "Starless path", "zh": "无星图路径"}),
        "stars": FrameOutputDefinition(IMAGE_PATH_TYPE, {"en": "Stars path", "zh": "星点图路径"}),
    },
    parameters=(
        NodeParameterFactory.create_float_parameter(
            id="model_version",
            title={"en": "Model version", "zh": "模型版本"},
            description={"en": "Use 0 for the default. Check licensed versions in Software.", "zh": "0 使用默认模型。可用版本见软件管理。"},
            default=0.0,
            min=0.0,
            step=0.1,
            ui="number",
            advanced=True,
        ),
        NodeParameterFactory.create_boolean_parameter(
            id="unscreen",
            title={"en": "Unscreen Stars", "zh": "反滤色分离星点"},
            default=False,
            description={"en": "Unscreen stars; requires Generate Star Image.", "zh": "生成适合滤色混合的星点图。"},
        ),
        NodeParameterFactory.create_float_parameter(
            id="overlap",
            title={"en": "Tile Overlap", "zh": "图块重叠比例"},
            default=0.2,
            min=0,
            max=0.5,
            step=0.01,
            advanced=True,
            description={"en": "Fractional overlap between adjacent tiles.", "zh": "增大图块重叠范围可减轻拼接痕迹，但耗时增加。"},
        ),
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    trial_policy="disabled",
    preview=FramePreviewPolicy(preview_stretch_mode="normal"),
    execute=run_rc_astro_star_x_terminator_node,
)
