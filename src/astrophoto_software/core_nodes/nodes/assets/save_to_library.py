"""Save a published image or sequence to the asset library."""

from typing import Annotated

from astrophoto.nodes import (
    IMAGE_OR_SEQUENCE_TYPE,
    FrameInputDefinition,
    FramePreviewPolicy,
    NodeParameterFactory,
    ResourceNodeContext,
    create_frame_definition,
)

LIBRARY_SAVE_DESCRIPTION = {
    "en": "Save an image or sequence on execution using the JSON catalog settings.",
    "zh": "正式运行时根据 JSON 入库设置保存图像或序列。",
}

LIBRARY_CATALOG_PARAMETER = NodeParameterFactory.create_resource_parameter(
    id="catalog",
    title={"en": "Save settings", "zh": "保存设置"},
    description=LIBRARY_SAVE_DESCRIPTION,
    resource_control_kind="image-catalog",
    default="",
)


def run_save_to_library_node(
    resource_node_context: ResourceNodeContext,
    source_reference_values: Annotated[object, "source"],
    catalog_settings_text: Annotated[str, "catalog"],
) -> int:
    """Submit the selected result to the library.

    Args:
        resource_node_context: Canvas services for this execution.
        source_reference_values: One image or an ordered sequence of references.
        catalog_settings_text: Serialized asset details.
    """
    return resource_node_context.save_library_asset(source_reference_values, catalog_settings_text)


COLLECT_RESULT_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoCollectResult",
    title={"en": "Save to Library", "zh": "保存至素材库"},
    category={"en": "Assets", "zh": "素材"},
    description=LIBRARY_SAVE_DESCRIPTION,
    inputs={
        "source": FrameInputDefinition(
            port_media_type=IMAGE_OR_SEQUENCE_TYPE,
            port_title_text={"en": "Image or sequence", "zh": "图像或序列"},
        ),
    },
    outputs={},
    parameters=(LIBRARY_CATALOG_PARAMETER,),
    preview=FramePreviewPolicy(preview_stretch_mode="normal", is_input_preview_enabled=True),
    execute=run_save_to_library_node,
    resource_action="collect",
    is_terminal_node=True,
)
