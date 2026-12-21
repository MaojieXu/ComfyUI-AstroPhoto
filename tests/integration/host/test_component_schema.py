"""Verify SDK component inference and declaration identity."""

from dataclasses import replace

import pytest

from tests.support.node_sdk.examples import examples, transform
from astrophoto.node_sdk import (
    Batch,
    Geometry,
    NodeContext,
    NumberField,
    Output,
    Parameter,
    PointsSelector,
    Preview,
    RectSelector,
    Select,
    Slider,
    Text,
    Toggle,
    register,
    resolve_components,
)

LABEL = Text("Sample", "采样")


def test_inferred_view_and_opt_out() -> None:
    inferred = replace(transform, components=None)
    (preview,) = resolve_components(inferred)
    assert isinstance(preview, Preview)
    assert preview.sources == (*inferred.inputs, *inferred.outputs)
    assert preview.default is inferred.outputs[0]
    assert resolve_components(replace(inferred, components=())) == ()


def test_batch_components_reference_original_fields() -> None:
    image = transform.inputs[0]
    result = transform.outputs[0]
    area = Parameter.rect("area", label=LABEL, relative_to=image)
    points = Parameter.points("points", label=LABEL, relative_to=image)
    assert (area.geometry, points.geometry) == ("rect", "points")
    assert area.default is None
    assert points.default is None

    view = Preview(image, result)
    components = (view, RectSelector(view, area, crop_output=result), PointsSelector(view, points))
    definition = replace(transform, parameters=(area, points), components=components, execution=Batch(image, require_same_size=True))
    single, batch = register(replace(examples, nodes=(definition,)))

    assert single.components is batch.components is components
    assert view.default is image
    assert batch.inputs[0] is not image and batch.outputs[0] is not result
    assert batch.inputs[0].kind == batch.outputs[0].kind == "sequence"
    assert area.relative_to is points.relative_to is image
    assert batch.node.execution is not None and batch.node.execution.require_same_size
    assert not Batch(image).require_same_size


def test_geometry_scale_and_context_default() -> None:
    geometry = Geometry((32, 20), (16, 15))
    assert (geometry.scale_x, geometry.scale_y) == (0.5, 0.75)
    ctx = NodeContext({}, {}, None, 1, lambda: None)
    ctx.geometry[transform.inputs[0]] = geometry
    assert NodeContext({}, {}, None, 1, lambda: None).geometry == {}


def test_style_controls_and_identity_validation() -> None:
    amount = Parameter.float("amount", label=LABEL, default=0.5, min=0.0, max=1.0)
    count = Parameter.integer("count", label=LABEL, default=1)
    active = Parameter.boolean("active", label=LABEL, default=False)
    mode = Parameter.choice("mode", label=LABEL, default="a", options=("a", "b"))
    controls = (Slider(amount), NumberField(count), Toggle(active), Select(mode))
    node = replace(transform, parameters=(amount, count, active, mode), components=controls)
    assert resolve_components(node) is controls

    with pytest.raises(ValueError, match="binding"):
        replace(node, components=(Slider(replace(amount)),))
    with pytest.raises(ValueError, match="duplicate"):
        replace(node, components=(Slider(amount), NumberField(amount)))


def test_invalid_preview_and_geometry_references() -> None:
    image = transform.inputs[0]
    result = transform.outputs[0]
    area = Parameter.rect("area", label=LABEL, relative_to=image)
    view = Preview(image, result)
    with pytest.raises(ValueError, match="preview source"):
        replace(transform, components=(Preview(replace(image)),))
    with pytest.raises(ValueError, match="geometry reference"):
        replace(transform, components=(), parameters=(replace(area, relative_to=replace(image)),))
    with pytest.raises(ValueError, match="geometry selector"):
        replace(transform, parameters=(area,), components=(view, RectSelector(Preview(image, result), area)))
    with pytest.raises(ValueError, match="crop output"):
        replace(transform, parameters=(area,), components=(view, RectSelector(view, area, crop_output=replace(result))))


def test_output_display_range() -> None:
    assert Output.image("result", label=LABEL).display_range is None
    assert Output.sequence("frames", label=LABEL, members=2, display_range=(0.0, 1.0)).display_range == (0.0, 1.0)
    with pytest.raises(ValueError, match="display range"):
        Output.image("result", label=LABEL, display_range=(1.0, 1.0))


def test_internal_frame_id_is_reserved() -> None:
    frame = Parameter.integer("astrophoto_frame", label=LABEL, default=0)
    with pytest.raises(ValueError, match="astrophoto_frame"):
        replace(transform, parameters=(frame,), components=())
