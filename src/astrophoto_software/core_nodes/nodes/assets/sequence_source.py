"""Resolve a library sequence for use on the canvas."""

from typing import Annotated

from astrophoto.nodes import (
    SEQUENCE_PATH_TYPE,
    FrameOutputDefinition,
    FramePreviewPolicy,
    ImageSourceContext,
    NodeParameterFactory,
    create_frame_definition,
)

SEQUENCE_SOURCE_PARAMETER = NodeParameterFactory.create_sequence_source_parameter(
    id="source",
    title={"en": "Sequence", "zh": "序列"},
    description={"en": "Use included frames of a library sequence.", "zh": "使用素材库序列中未排除的帧。"},
    default="",
)


def run_sequence_source_node(image_source_context: ImageSourceContext, source_locator_value: Annotated[str, "source"]) -> object:
    """Resolve the selected sequence in the current canvas cache.

    Args:
        image_source_context: Source operations bound to the current canvas.
        source_locator_value: Library sequence selector.
    """
    return image_source_context.resolve_sequence_source(source_locator_value)


FOLDER_SOURCE_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoFolderSource",
    title={"en": "Sequence Source", "zh": "序列来源"},
    category={"en": "Assets", "zh": "素材"},
    description={"en": "Use included frames of a library sequence.", "zh": "使用素材库序列中未排除的帧。"},
    inputs={},
    outputs={"folder_path": FrameOutputDefinition(
        port_media_type=SEQUENCE_PATH_TYPE, port_title_text={"en": "Sequence path", "zh": "序列路径"},
    )},
    parameters=(SEQUENCE_SOURCE_PARAMETER,),
    preview=FramePreviewPolicy(preview_stretch_mode="normal"),
    execute=run_sequence_source_node,
    resource_action="folder",
)
