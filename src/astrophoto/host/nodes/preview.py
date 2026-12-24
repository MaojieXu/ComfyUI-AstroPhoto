"""Internal output for trial prompts."""

from __future__ import annotations

from typing import Any

from comfy_api.latest import io

from ...services.nodes.results import PublishedNodeReference


def preview_target(app=None) -> type[io.ComfyNode]:
    class PreviewTarget(io.ComfyNode):
        @classmethod
        def define_schema(cls) -> io.Schema:
            return io.Schema(
                node_id="AstroPhotoPreviewTarget",
                category="examples",
                is_dev_only=True,
                hidden=[io.Hidden.prompt, io.Hidden.unique_id] if app else [],
                is_output_node=True,
                inputs=[io.AnyType.Input("image"), io.Int.Input("canvas_id", socketless=True, default=0)],
            )

        @classmethod
        def execute(cls, **kwargs: Any) -> io.NodeOutput:
            image = kwargs["image"]
            if app:
                node, slot = cls.hidden.prompt[cls.hidden.unique_id]["inputs"]["image"]
                ref = app.node_cache.node_result_store.create_native_image_reference(
                    kwargs["canvas_id"], str(node), slot, image, is_formal_publication=False
                )
                return io.NodeOutput(ui={"generation": [ref.result_publication_generation]})
            ref: PublishedNodeReference = image[0] if isinstance(image, tuple) else image
            if not isinstance(ref, PublishedNodeReference) or ref.target_canvas_identifier != kwargs["canvas_id"]:
                raise ValueError("Invalid preview reference")
            return io.NodeOutput(ui={"generation": [ref.result_publication_generation]})

    return PreviewTarget
