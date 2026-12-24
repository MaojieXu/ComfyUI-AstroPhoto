"""Isolated two-node catalog. Ordinary installations retain their file nodes."""

import json
from dataclasses import replace
from pathlib import Path

from astrophoto.nodes import Input, NodeDefinition, Output, Parameter, Preview, Slider, Text, Toggle

from .basic_nodes.nodes.resources.bundle import core_nodes
from .basic_nodes.nodes.resources.file_source import NODE

IMAGE = Output.image("image", label=Text("Image", "图像"))
SOURCE = replace(
    NODE,
    node_id="AstroPhotoImageSource",
    title=Text("Image Source", "图像来源"),
    description=Text("Load one library image as IMAGE.", "从素材库读取单张原生图像。"),
    parameters=(replace(NODE.parameters[0], resource="matrix-source"),),
    resource="matrix",
    outputs=(IMAGE,),
    components=(Preview(IMAGE),),
)


def _stretch_node(run) -> NodeDefinition:
    """Bind the isolated bridge to the current IMAGE runtime and localized help."""
    root = Path(__file__).parent / "siril/i18n"
    docs = [json.loads((root / lang / "stretch/auto_stretch.json").read_text(encoding="utf8")) for lang in ("en", "zh-CN")]

    def text(*keys: str) -> Text:
        """Read the corresponding fields from both language files."""
        values = []
        for value in docs:
            for key in keys:
                value = value[key]
            values.append(value)
        return Text(*values)

    def help_for(name: str) -> dict[str, Text]:
        """Project the software-owned help into the current parameter contract."""
        return {key: text("parameters", name, key) for key in ("label", "description")}

    image = Input.image("image", label=text("inputs", "image"))
    result = Output.image("result", label=text("outputs", "result"), display_range=(0.0, 1.0))
    clip = Parameter.float("shadowsclip", default=-2.8, min=-10.0, max=10.0, step=0.1, **help_for("shadowsclip"))
    background = Parameter.float("targetbg", default=0.25, min=0.0, max=1.0, step=0.01, **help_for("targetbg"))
    linked = Parameter.boolean("linked", default=True, **help_for("linked"))
    return NodeDefinition(
        node_id="AstroPhotoSirilImageAutoStretch",
        title=text("title"),
        description=text("description"),
        category=text("category"),
        inputs=(image,),
        outputs=(result,),
        parameters=(clip, background, linked),
        components=(Slider(clip), Slider(background), Toggle(linked), Preview(image, result, default=result, linear_display=True)),
        backend=None,
        image_backend=run,
        terminal=True,
    )


def image_bundles():
    """Load the experiment only when selected by the local development host."""
    from astrophoto_software.siril.adapter.image_bridge import bridge
    from astrophoto_software.siril.bundle import SirilBundle

    return replace(core_nodes, nodes=(SOURCE,)), replace(
        SirilBundle, nodes=(_stretch_node(bridge.run),), external=replace(SirilBundle.external, shutdown=bridge.close)
    )
