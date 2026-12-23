"""Isolated two-node catalog. Ordinary installations retain their file nodes."""

from dataclasses import replace

from ..node_sdk import Output, Preview, Text
from .bundle import core_nodes
from .file_source import NODE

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


def image_bundles():
    from astrophoto_software.siril.bundle import SirilBundle
    from astrophoto_software.siril.image_bridge import bridge
    from astrophoto_software.siril.nodes.stretch.auto_stretch import IMAGE_NODE

    return replace(core_nodes, nodes=(SOURCE,)), replace(
        SirilBundle, nodes=(IMAGE_NODE,), external=replace(SirilBundle.external, shutdown=bridge.close)
    )
