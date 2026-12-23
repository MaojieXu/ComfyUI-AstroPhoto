"""Internal output for trial prompts."""

from __future__ import annotations

from typing import Any

from comfy_api.latest import io

from ...services.nodes.results import NodeResult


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
                ref = app.node_cache.results.image_ref(kwargs["canvas_id"], str(node), slot, image, formal=False)
                return io.NodeOutput(ui={"generation": [ref.generation]})
            ref: NodeResult = image[0] if isinstance(image, tuple) else image
            if not isinstance(ref, NodeResult) or ref.canvas_id != kwargs["canvas_id"]:
                raise ValueError("Invalid preview reference")
            return io.NodeOutput(ui={"generation": [ref.generation]})

    return PreviewTarget
