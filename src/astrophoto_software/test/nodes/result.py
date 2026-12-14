"""Terminate a prompt and report the file actually received by the last consumer."""

from astrophoto.workflow import Input, NodeDefinition, Output

from . import CATEGORY


def inspect_result(env, path: str):
    """Read the published image and report its dimensions without making a copy."""
    pixels, _ = env.load(path)
    return {result: path, width: pixels.shape[-1], height: pixels.shape[-2]}


# Preview the incoming frame without invoking the terminal execution node.
image = Input("image", "IMAGE_PATH", preview=True, display_name="Image")
result = Output("result", "IMAGE_PATH")
width = Output("width", "Int")
height = Output("height", "Int")
NODE = NodeDefinition(
    category=CATEGORY,
    node_id="TestResult", display_name="Result", is_output_node=True,
    inputs=(image,), outputs=(result, width, height),
    backend=lambda ctx: inspect_result(ctx.env, ctx[image]),
)
