"""Internal output for trial prompts."""

from __future__ import annotations

from typing import Any

from comfy_api.latest import io

from ...services.nodes.results import NodeResult


def preview_target() -> type[io.ComfyNode]:
    class PreviewTarget(io.ComfyNode):
        @classmethod
        def define_schema(cls) -> io.Schema:
            return io.Schema(
                node_id="AstroPhotoPreviewTarget",
                category="examples",
                is_dev_only=True,
                is_output_node=True,
                inputs=[io.AnyType.Input("image"), io.Int.Input("canvas_id", socketless=True, default=0)],
            )

        @classmethod
        def execute(cls, **kwargs: Any) -> io.NodeOutput:
            image = kwargs["image"]
            ref: NodeResult = image[0] if isinstance(image, tuple) else image
            if not isinstance(ref, NodeResult) or ref.canvas_id != kwargs["canvas_id"]:
                raise ValueError("Invalid preview reference")
            return io.NodeOutput(ui={"generation": [ref.generation]})

    return PreviewTarget
