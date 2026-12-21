"""Only publish migrated SDK nodes."""

from dataclasses import replace

from astrophoto.node_sdk import Text

from .nodes import asinh_stretch, gamma_stretch, linear_stretch, log_stretch, multiply

GROUPS = (
    (Text("Pixel Math", "像素运算"), (multiply.NODE,)),
    (Text("Stretch", "拉伸"), (linear_stretch.NODE, asinh_stretch.NODE, log_stretch.NODE, gamma_stretch.NODE)),
)

NODES = tuple(replace(node, category=label) for label, nodes in GROUPS for node in nodes)
