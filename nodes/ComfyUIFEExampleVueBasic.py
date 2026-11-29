"""V3 adapter for the existing drawing widget and host LoadImage node."""

from comfy_api.latest import io


class ComfyUIFEExampleVueBasic(io.ComfyNode):
    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="vue-basic",
            display_name="Vue Basic",
            description="Draw an image and pass it to the workflow.",
            category="examples",
            inputs=[io.Custom("CUSTOM_VUE_COMPONENT_BASIC").Input("custom_vue_component_basic", display_name="Drawing")],
            outputs=[io.Image.Output(display_name="Image", tooltip="Image drawn on the canvas.")],
        )

    @classmethod
    def execute(cls, custom_vue_component_basic: dict) -> io.NodeOutput:
        if not isinstance(custom_vue_component_basic, dict) or not isinstance(custom_vue_component_basic.get("image"), str):
            raise ValueError("Drawing widget must provide an uploaded image path")
        import nodes as host_nodes

        output_image, _mask = host_nodes.LoadImage().load_image(image=custom_vue_component_basic["image"])
        return io.NodeOutput(output_image)
