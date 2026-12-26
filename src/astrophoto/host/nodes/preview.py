"""Internal output for trial prompts."""

from __future__ import annotations

from typing import Any

from comfy_api.latest import io

from ...services.nodes.results import PublishedNodeReference
from .identifiers import convert_execution_to_cache_node_identifier


def build_preview_target_node(bound_application_instance=None) -> type[io.ComfyNode]:
    """Build the internal host node that pins one preview target generation.

    Args:
        bound_application_instance: Optional application used to resolve native trials.

    Returns:
        Native ComfyUI node class for the preview target sink.
    """

    class PreviewTargetNodeAdapter(io.ComfyNode):
        """Pin and report the generation of one preview target result."""

        @classmethod
        def define_schema(cls) -> io.Schema:
            """Declare the native preview target schema and host hidden inputs."""
            return io.Schema(
                node_id="AstroPhotoPreviewTarget",
                category="examples",
                is_dev_only=True,
                hidden=[io.Hidden.prompt, io.Hidden.unique_id] if bound_application_instance else [],
                is_output_node=True,
                inputs=[io.AnyType.Input("image"), io.Int.Input("canvas_id", socketless=True, default=0)],
            )

        @classmethod
        def execute(cls, **native_node_input_values: Any) -> io.NodeOutput:
            """Resolve the upstream execution node and publish its preview generation.

            Args:
                native_node_input_values: Native IMAGE input and target canvas identifier supplied by ComfyUI.

            Returns:
                Node output carrying the resolved preview generation.
            """
            input_image_value = native_node_input_values["image"]
            if bound_application_instance and not isinstance(input_image_value, (PublishedNodeReference, tuple)):
                upstream_execution_node_identifier, input_slot_index = cls.hidden.prompt[cls.hidden.unique_id]["inputs"]["image"]
                upstream_cache_node_identifier = convert_execution_to_cache_node_identifier(str(upstream_execution_node_identifier))
                preview_result_reference = bound_application_instance.canvas_result_cache.node_result_store.create_native_image_reference(
                    native_node_input_values["canvas_id"],
                    upstream_cache_node_identifier,
                    input_slot_index,
                    input_image_value,
                    is_formal_publication=False,
                )
                return io.NodeOutput(ui={"generation": [preview_result_reference.result_publication_generation]})
            published_result_reference: PublishedNodeReference = (
                input_image_value[0] if isinstance(input_image_value, tuple) else input_image_value
            )
            if (
                not isinstance(published_result_reference, PublishedNodeReference)
                or published_result_reference.target_canvas_identifier != native_node_input_values["canvas_id"]
            ):
                raise ValueError("Invalid preview reference")
            return io.NodeOutput(ui={"generation": [published_result_reference.result_publication_generation]})

    return PreviewTargetNodeAdapter
