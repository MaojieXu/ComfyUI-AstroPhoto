"""Check the Siril auto-stretch node declaration and execution wiring."""

from pathlib import Path

import pytest

from astrophoto.node_sdk import Batch, Preview, Slider, Toggle
from astrophoto_software.siril.nodes.stretch import auto_stretch


class _Environment:
    def __init__(self) -> None:
        self.call = None

    def autostretch(self, source, target, **options) -> None:
        self.call = source, target, options


class _Context:
    def __init__(self, **overrides) -> None:
        self.values = {parameter: overrides.get(parameter.id, parameter.default) for parameter in auto_stretch.NODE.parameters}
        self.values[auto_stretch.IMAGE] = Path("input.fits")
        self.env = _Environment()

    def __getitem__(self, field):
        return self.values[field]

    def output_path(self, port, index=0):
        assert port is auto_stretch.RESULT
        return Path("output.fits")

    def checkpoint(self) -> None:
        pass


def test_declaration_exposes_single_and_batch_auto_stretch_controls():
    node = auto_stretch.NODE
    assert node.node_id == "AstroPhotoSirilAutoStretch"
    assert tuple(parameter.id for parameter in node.parameters) == ("shadowsclip", "targetbg", "linked")
    assert tuple(parameter.default for parameter in node.parameters) == (-2.8, 0.25, True)
    assert auto_stretch.LINKED.label.zh == "联动通道"
    assert node.outputs == (auto_stretch.RESULT,)
    assert node.outputs[0].display_range == (0.0, 1.0)
    assert node.execution == Batch(auto_stretch.IMAGE)
    assert tuple(type(component) for component in node.components) == (Slider, Slider, Toggle, Preview)
    assert [getattr(component, "bind", None) for component in node.components[:3]] == list(node.parameters)
    preview = node.components[3]
    assert preview.sources == (auto_stretch.IMAGE, auto_stretch.RESULT)
    assert preview.default is auto_stretch.RESULT
    assert preview.linear_display is True


def test_execute_delegates_to_environment_with_parameters_and_cancel_callback():
    ctx = _Context(shadowsclip=-1.5, targetbg=0.4, linked=False)
    auto_stretch.execute(ctx)
    source, target, options = ctx.env.call
    assert source == Path("input.fits")
    assert target == Path("output.fits")
    assert options == {
        "shadowsclip": -1.5,
        "targetbg": 0.4,
        "linked": False,
        "cancel": ctx.checkpoint,
    }


def test_execute_uses_declared_defaults():
    ctx = _Context()
    auto_stretch.execute(ctx)
    assert ctx.env.call[2] == {
        "shadowsclip": pytest.approx(-2.8),
        "targetbg": pytest.approx(0.25),
        "linked": True,
        "cancel": ctx.checkpoint,
    }
