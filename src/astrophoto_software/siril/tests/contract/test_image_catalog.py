"""Exercise the developer catalog without running an external process."""

from astrophoto.nodes import Preview, register
from astrophoto_software.image_demo import image_bundles
from astrophoto_software.siril.adapter.image_bridge import bridge
from astrophoto_software.siril.bundle import SirilBundle


def test_experimental_image_node_is_isolated_and_does_not_stretch_the_preview_twice():
    source, stretch = register(*image_bundles())

    assert source.node.node_id == "AstroPhotoImageSource"
    node = stretch.node
    assert node.node_id == "AstroPhotoSirilImageAutoStretch"
    assert node.node_id not in {entry.node.node_id for entry in register(SirilBundle)}
    assert node.image_backend == bridge.run
    assert [port.id for port in node.inputs] == ["image"]
    assert [port.id for port in node.outputs] == ["result"]
    assert {p.id: p.default for p in node.parameters} == {"shadowsclip": -2.8, "targetbg": 0.25, "linked": True}
    assert all(p.description.en and p.description.zh for p in node.parameters)
    (viewer,) = (item for item in node.components if isinstance(item, Preview))
    assert viewer.default is node.outputs[0]
    assert viewer.linear_display
