"""Assemble public node declarations with optional display-only previews."""

from dataclasses import dataclass

from .ports import LocalizedText
from .preview import Preview

if __package__ == "extension.node_components":
    from astrophoto.workflow.node_definition import NodeDefinition as _NodeDefinition
    from astrophoto.workflow.preview.definition import FilePreview
else:
    from ...astrophoto.workflow.node_definition import NodeDefinition as _NodeDefinition
    from ...astrophoto.workflow.preview.definition import FilePreview


@dataclass(frozen=True, eq=False, kw_only=True)
class NodeDefinition(_NodeDefinition):
    """Declare a V3 node and bind its processing function and preview."""

    display_name: LocalizedText | None = None
    description: LocalizedText | None = None
    category: str = "AstroPhoto"
    preview: Preview | FilePreview | None = None

    def __post_init__(self):
        if self.display_name is None:
            object.__setattr__(self, "display_name", LocalizedText(self.node_id, self.node_id))
        if self.description is None:
            object.__setattr__(self, "description", LocalizedText("", ""))
        if not isinstance(self.preview, Preview):
            return
        fields = self.inputs + self.parameters + self.extra_inputs
        ports = fields if self.preview.mode == "input" else self.outputs
        expected = "IMAGE_PATH" if self.preview.mode == "input" else "IMAGE"
        if not any(port.id == self.preview.port and port.type_name == expected for port in ports):
            raise ValueError(f"{self.node_id} preview requires a declared {expected} port: {self.preview.port}")
        if self.preview.mode == "output":
            object.__setattr__(self, "is_output_node", True)
        for target in (self.preview.rectangle, self.preview.point):
            if target is not None and not any(port.id == target and port.type_name in {"String", "STRING"}
                                              for port in fields):
                raise ValueError(f"{self.node_id} selection requires a declared string widget: {target}")

    def node_output(self, result):
        """Publish a temporary image reference while preserving native outputs."""
        output = super().node_output(result)
        if not isinstance(self.preview, Preview) or self.preview.mode != "output" or output.block_execution is not None:
            return output
        from comfy_api.latest import io, ui

        index = next(index for index, port in enumerate(self.outputs) if port.id == self.preview.port)
        payload = ui.PreviewImage(output.args[index]).as_dict()
        existing = output.ui if isinstance(output.ui, dict) else output.ui.as_dict() if output.ui else {}
        return io.NodeOutput(*output.args, expand=output.expand,
                             ui={**existing, "astrophoto_preview_images": payload["images"]})
