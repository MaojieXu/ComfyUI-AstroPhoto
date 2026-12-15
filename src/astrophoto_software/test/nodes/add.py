"""Sum two equally shaped FITS images without broadcasting."""

from astrophoto.workflow import Input, NodeDefinition, Output, Preview

from . import CATEGORY


def add(env, left_path: str, right_path: str, destination: str) -> None:
    """Combine both independent branches in the first image's geometry."""
    a, header = env.load(left_path)
    b, _ = env.load(right_path)
    if a.shape != b.shape:
        raise ValueError(f"Add requires matching image shapes, got {a.shape} and {b.shape}")
    env.save(a + b, header, destination)


left = Input("left", "IMAGE_PATH", preview=True, display_name="Left")
right = Input("right", "IMAGE_PATH", preview=True, display_name="Right")
result = Output("result", "IMAGE_PATH", generated=True, preview=True)
NODE = NodeDefinition(
    category=CATEGORY, require_same_size=True,
    node_id="TestAdd", display_name="Add", inputs=(left, right), outputs=(result,),
    components=(Preview(left, right, result, default=result),),
    backend=lambda ctx: add(ctx.env, ctx[left], ctx[right], ctx.output_path(result)),
)
