"""Auto-stretch FITS images with Siril."""

from astrophoto.node_sdk import (
    Batch,
    Input,
    NodeContext,
    NodeDefinition,
    Output,
    Parameter,
    Preview,
    Slider,
    Text,
    Toggle,
)


IMAGE = Input.image("image", label=Text("Image", "图像"))
RESULT = Output.image("result", label=Text("Result", "结果"), display_range=(0.0, 1.0))

SHADOWSCLIP = Parameter.float(
    "shadowsclip",
    label=Text("Shadows Clip", "暗部截断"),
    default=-2.8,
    min=-10.0,
    max=10.0,
    step=0.1,
    description=Text(
        "Shadows clipping point in sigma units from the main histogram peak.",
        "从主直方图峰值起按 sigma 单位计算的暗部截断点。",
    ),
)
TARGETBG = Parameter.float(
    "targetbg",
    label=Text("Target Background", "目标背景"),
    default=0.25,
    min=0.0,
    max=1.0,
    step=0.01,
    description=Text("Target background brightness after stretching.", "拉伸后的目标背景亮度。"),
)
LINKED = Parameter.boolean(
    "linked",
    label=Text("Linked", "联动通道"),
    default=True,
    description=Text(
        "Use the same stretch parameters for all color channels.",
        "所有颜色通道使用相同的拉伸参数。",
    ),
)


def execute(ctx: NodeContext) -> None:
    ctx.env.autostretch(
        ctx[IMAGE],
        ctx.output_path(RESULT),
        shadowsclip=ctx[SHADOWSCLIP],
        targetbg=ctx[TARGETBG],
        linked=ctx[LINKED],
        cancel=ctx.checkpoint,
    )


NODE = NodeDefinition(
    node_id="AstroPhotoSirilAutoStretch",
    title=Text("Siril Auto Stretch", "Siril 自动拉伸"),
    category=Text("Stretch", "拉伸"),
    description=Text(
        "Auto-stretch FITS images with the configured Siril CLI.",
        "使用已配置的 Siril CLI 自动拉伸 FITS 图像。",
    ),
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(SHADOWSCLIP, TARGETBG, LINKED),
    components=(
        Slider(SHADOWSCLIP),
        Slider(TARGETBG),
        Toggle(LINKED),
        Preview(IMAGE, RESULT, default=RESULT, linear_display=True),
    ),
    execution=Batch(IMAGE),
    backend=execute,
)
