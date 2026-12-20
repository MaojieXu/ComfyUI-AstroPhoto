"""Development host node for checking canvas membership without external software."""

from comfy_api.latest import io


class AstroPhotoCacheTest(io.ComfyNode):
    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="AstroPhotoCacheTest",
            display_name="AstroPhoto Cache Test",
            description="Passes text through unchanged to test how the canvas creates and removes node cache folders.",
            category="AstroPhoto",
            search_aliases=["AstroPhotoCacheTest", "缓存测试"],
            inputs=[io.String.Input("value", default="AstroPhoto")],
            outputs=[io.String.Output()],
        )

    @classmethod
    def execute(cls, value: str) -> io.NodeOutput:
        return io.NodeOutput(value)
