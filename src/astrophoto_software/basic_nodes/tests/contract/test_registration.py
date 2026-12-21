"""Match SDK projections to the installed bundle and generated host locales."""

import json
import sys
from pathlib import Path

import pytest

from astrophoto.host.nodes.views import view_schema
from astrophoto.node_sdk import (
    NumberField,
    Parameter,
    PointsSelector,
    Preview,
    RectSelector,
    Select,
    Slider,
    Toggle,
    register,
)
from astrophoto_software.basic_nodes.bundle import BasicNodesBundle
from astrophoto_software.basic_nodes.registry import NODES
from astrophoto_software.registry import installed_bundles

EXPECTED = {
    "AstroPhotoAdd": {"inputs": (("left", "image"), ("right", "image")), "outputs": (("result", "image"),), "defaults": {}, "batch": False},
    "AstroPhotoMultiplyPixels": {
        "inputs": (("image", "image"),),
        "outputs": (("result", "image"),),
        "defaults": {"factor": 2.0},
        "batch": True,
    },
    "AstroPhotoAverage": {"inputs": (("frames", "sequence"),), "outputs": (("result", "image"),), "defaults": {}, "batch": False},
    "AstroPhotoThreshold": {
        "inputs": (("image", "image"),),
        "outputs": (("result", "image"),),
        "defaults": {"level": 0.5, "mode": "binary", "inclusive": True},
        "batch": False,
    },
    "AstroPhotoLinearStretch": {
        "inputs": (("image", "image"),),
        "outputs": (("result", "image"),),
        "defaults": {"black": 0.0, "white": 1.0},
        "batch": True,
    },
    "AstroPhotoAsinhStretch": {
        "inputs": (("image", "image"),),
        "outputs": (("result", "image"),),
        "defaults": {"strength": 10.0, "black_point": 0.0, "midtone": 0.5},
        "batch": True,
    },
    "AstroPhotoLogStretch": {
        "inputs": (("image", "image"),),
        "outputs": (("result", "image"),),
        "defaults": {"strength": 10.0},
        "batch": True,
    },
    "AstroPhotoGammaStretch": {
        "inputs": (("image", "image"),),
        "outputs": (("result", "image"),),
        "defaults": {"gamma": 2.2},
        "batch": True,
    },
    "AstroPhotoColorBalance": {
        "inputs": (("image", "image"),),
        "outputs": (("result", "image"),),
        "defaults": {"red_gain": 1.0, "green_gain": 1.0, "blue_gain": 1.0},
        "batch": True,
    },
    "AstroPhotoContrast": {
        "inputs": (("image", "image"),),
        "outputs": (("result", "image"),),
        "defaults": {"contrast": 1.0, "pivot": 0.5},
        "batch": True,
    },
    "AstroPhotoSaturation": {
        "inputs": (("image", "image"),),
        "outputs": (("result", "image"),),
        "defaults": {"saturation": 1.0},
        "batch": True,
    },
    "AstroPhotoMergeRGB": {
        "inputs": (("red", "image"), ("green", "image"), ("blue", "image")),
        "outputs": (("result", "image"),),
        "defaults": {},
        "batch": False,
    },
    "AstroPhotoSplitPlanes": {
        "inputs": (("image", "image"),),
        "outputs": (("red", "image"), ("green_1", "image"), ("green_2", "image"), ("blue", "image")),
        "defaults": {},
        "batch": True,
    },
    "AstroPhotoCrop": {"inputs": (("image", "image"),), "outputs": (("result", "image"),), "defaults": {"area": None}, "batch": True},
    "AstroPhotoBackgroundExtraction": {
        "inputs": (("image", "image"),),
        "outputs": (("result", "image"), ("background", "image")),
        "defaults": {
            "grid_size": 12,
            "sample_radius": 8,
            "degree": 2,
            "rejection_sigma": 2.5,
            "strength": 1.0,
            "preserve_background": True,
            "sample_points": None,
        },
        "batch": True,
    },
    "AstroPhotoSubtractPointMean": {
        "inputs": (("image", "image"),),
        "outputs": (("result", "image"),),
        "defaults": {"sample_points": None},
        "batch": True,
    },
    "AstroPhotoSubtractRegionMean": {
        "inputs": (("image", "image"),),
        "outputs": (("result", "image"),),
        "defaults": {"background_reference": None},
        "batch": True,
    },
    "AstroPhotoGaussianDenoise": {
        "inputs": (("image", "image"),),
        "outputs": (("result", "image"),),
        "defaults": {"sigma": 1.5, "strength": 0.5},
        "batch": True,
    },
    "AstroPhotoMedianDenoise": {
        "inputs": (("image", "image"),),
        "outputs": (("result", "image"),),
        "defaults": {"radius": 1, "strength": 0.5},
        "batch": True,
    },
    "AstroPhotoBilateralDenoise": {
        "inputs": (("image", "image"),),
        "outputs": (("result", "image"),),
        "defaults": {"sigma_color": 0.05, "sigma_spatial": 2.0, "strength": 0.5},
        "batch": True,
    },
    "AstroPhotoUnsharpMask": {
        "inputs": (("image", "image"),),
        "outputs": (("result", "image"),),
        "defaults": {"radius": 2.0, "amount": 1.0, "threshold": 0.0},
        "batch": True,
    },
    "AstroPhotoStarAlignment": {
        "inputs": (("image", "image"), ("reference", "image")),
        "outputs": (("result", "image"), ("mask", "image")),
        "defaults": {"max_control_points": 50, "detection_sigma": 5.0, "min_area": 5},
        "batch": True,
    },
    "AstroPhotoMedianStack": {"inputs": (("frames", "sequence"),), "outputs": (("result", "image"),), "defaults": {}, "batch": False},
    "AstroPhotoSigmaClippingStack": {
        "inputs": (("frames", "sequence"),),
        "outputs": (("result", "image"), ("rejection_map", "image")),
        "defaults": {"sigma_low": 3.0, "sigma_high": 3.0, "max_iterations": 5},
        "batch": False,
    },
}

CATEGORIES = {
    "Pixel Math": {"AstroPhotoAdd", "AstroPhotoMultiplyPixels", "AstroPhotoAverage", "AstroPhotoThreshold"},
    "Stretch": {"AstroPhotoLinearStretch", "AstroPhotoAsinhStretch", "AstroPhotoLogStretch", "AstroPhotoGammaStretch"},
    "Color": {"AstroPhotoColorBalance", "AstroPhotoContrast", "AstroPhotoSaturation", "AstroPhotoMergeRGB", "AstroPhotoSplitPlanes"},
    "Geometry": {"AstroPhotoCrop"},
    "Background": {"AstroPhotoBackgroundExtraction", "AstroPhotoSubtractPointMean", "AstroPhotoSubtractRegionMean"},
    "Denoise": {"AstroPhotoGaussianDenoise", "AstroPhotoMedianDenoise", "AstroPhotoBilateralDenoise"},
    "Sharpen": {"AstroPhotoUnsharpMask"},
    "Registration": {"AstroPhotoStarAlignment"},
    "Stacking": {"AstroPhotoMedianStack", "AstroPhotoSigmaClippingStack"},
}

entries = register(BasicNodesBundle)
locales = Path(__file__).resolve().parents[5] / "locales/zh"
definitions = json.loads((locales / "nodeDefs.json").read_text(encoding="utf-8"))


def _expected_entries():
    ids = []
    for node_id, specification in EXPECTED.items():
        ids.append(node_id)
        if specification["batch"]:
            ids.append(node_id + "Batch")
    return ids


def _expected_control(parameter: Parameter[object], node_id: str) -> type[object]:
    if parameter.geometry == "rect":
        return RectSelector
    if parameter.geometry == "points":
        return PointsSelector
    if type(parameter.default) is bool:
        return Toggle
    if parameter.options:
        return Select
    if node_id in ("AstroPhotoLinearStretch", "AstroPhotoLinearStretchBatch") and parameter.id in ("black", "white"):
        return NumberField
    return Slider


def _viewer_spec(entry, preview):
    node = entry.node
    sources = []
    for port in preview.sources:
        if port in node.inputs:
            index = node.inputs.index(port)
            kind, direction = entry.inputs[index].kind, "input"
        else:
            index = node.outputs.index(port)
            kind, direction = entry.outputs[index].kind, "output"
        sources.append(
            {
                "direction": direction,
                "port": port.id,
                "slot": index,
                "sequence": kind in ("sequence", "folder"),
            }
        )
    return {"sources": sources, "default": preview.sources.index(preview.default)}


def test_registry_order_batch_variants_and_categories():
    assert BasicNodesBundle in installed_bundles()
    assert [node.node_id for node in NODES] == list(EXPECTED)
    assert [entry.node.node_id for entry in entries] == _expected_entries()
    labels = json.loads((locales / "main.json").read_text(encoding="utf-8"))["nodeCategories"]
    for node in NODES:
        module = sys.modules[node.backend.__module__]
        assert module.NODE is node
        assert module.execute is node.backend
        assert node.category is not None
        assert labels[node.category.en] == node.category.zh
        assert any(node.node_id in ids for ids in CATEGORIES.values())


@pytest.mark.parametrize("entry", entries, ids=lambda e: e.node.node_id)
def test_schema(entry):
    node = entry.node
    base_id = node.node_id.removesuffix("Batch")
    expected = EXPECTED[base_id]
    assert entry.bundle.id == "basic_nodes"
    assert definitions[node.node_id] == entry.locale()

    expected_inputs = tuple(
        (field_id, "sequence" if entry.batch and field_id == "image" else kind) for field_id, kind in expected["inputs"]
    )
    assert [(field.id, field.kind) for field in entry.inputs] == list(expected_inputs)
    expected_outputs = tuple((field_id, "sequence" if entry.batch else kind) for field_id, kind in expected["outputs"])
    assert [(field.id, field.kind) for field in entry.outputs] == list(expected_outputs)

    parameters = node.parameters
    assert [(parameter.id, parameter.default) for parameter in parameters] == list(expected["defaults"].items())
    assert all(parameter.label.en and parameter.label.zh for parameter in parameters)
    assert all(parameter.description and parameter.description.en and parameter.description.zh for parameter in parameters)

    previews = [component for component in entry.components if isinstance(component, Preview)]
    assert len(previews) == 1
    preview = previews[0]
    assert preview.sources == (*node.inputs, *node.outputs)
    expected_default = (
        node.inputs[0]
        if base_id
        in (
            "AstroPhotoCrop",
            "AstroPhotoBackgroundExtraction",
            "AstroPhotoSubtractPointMean",
            "AstroPhotoSubtractRegionMean",
        )
        else node.outputs[0]
    )
    assert preview.default is expected_default

    controls = [component for component in entry.components if not isinstance(component, Preview)]
    assert [component.bind for component in controls] == list(parameters)
    assert [type(component) for component in controls] == [_expected_control(parameter, node.node_id) for parameter in parameters]

    if base_id in ("AstroPhotoLinearStretch", "AstroPhotoAsinhStretch", "AstroPhotoLogStretch", "AstroPhotoGammaStretch"):
        assert node.outputs[0].display_range == (0.0, 1.0)
    elif base_id == "AstroPhotoThreshold":
        assert callable(node.outputs[0].display_range)
    else:
        assert node.outputs[0].display_range is None
    for port in node.outputs[1:]:
        assert port.display_range == ((0.0, 1.0) if port.id in ("mask", "rejection_map") else None)

    layout = view_schema(entry)
    assert layout["inputs"] == [field.id for field in entry.inputs]
    expected_controls = []
    for parameter, component in zip(parameters, controls, strict=True):
        kind = (
            "rect"
            if parameter.geometry == "rect"
            else "points"
            if parameter.geometry == "points"
            else "toggle"
            if type(parameter.default) is bool
            else "select"
            if parameter.options
            else "number"
            if isinstance(component, NumberField)
            else "slider"
        )
        item = {"id": parameter.id, "kind": kind}
        if parameter.relative_to is not None:
            item["view"] = "0"
            item["relativeTo"] = parameter.relative_to.id
        if isinstance(component, RectSelector) and component.crop_output is not None:
            item["cropOutput"] = component.crop_output.id
        expected_controls.append(item)
    assert layout["controls"] == expected_controls
    assert layout["viewers"] == [{"id": "0", **_viewer_spec(entry, preview)}]
    assert layout.get("batch") == ("image" if entry.batch else None)
