"""Match SDK projections to the installed bundle and generated host locales."""

import json
import sys
from pathlib import Path

import pytest

from astrophoto.host.nodes.localization import build_node_locale_entry
from astrophoto.host.nodes.views import build_view_schema
from astrophoto.nodes import (
    NumberField,
    Parameter,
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

# Stable public types, their batch source and serialized control defaults.
EXPECTED = {
    "AstroPhotoImageCalibrationV2": ("image", {"calibration_type": "light", "dark_contains_bias": True}),
    "AstroPhotoDebayer": ("image", {"pattern": "header"}),
    "AstroPhotoStarAlignmentV2": ("image", {}),
    "AstroPhotoImageStack": (None, {"method": "sigma_clipped_mean", "sigma": 3.0}),
    "AstroPhotoCrop": ("image", {"area": None}),
    "AstroPhotoBackgroundExtractionV2": ("image", {"box_size": 128}),
    "AstroPhotoBackgroundNeutralizationV2": ("image", {"sky_region": None}),
    "AstroPhotoWhiteBalance": ("image", {"neutral_reference": None}),
    "AstroPhotoRGBGain": ("image", {"red_gain": 1.0, "green_gain": 1.0, "blue_gain": 1.0}),
    "AstroPhotoGaussianDenoiseV2": ("image", {"sigma": 0.8}),
    "AstroPhotoTVDenoise": ("image", {"weight": 0.001}),
    "AstroPhotoMedianFilter": ("image", {"size": "3"}),
    "AstroPhotoUnsharpMaskV2": ("image", {"radius": 1.0, "amount": 0.5}),
    "AstroPhotoLinearStretchV2": ("image", {"black": 0.0, "white": 1.0}),
    "AstroPhotoAsinhStretchV2": ("image", {"strength": 10.0}),
    "AstroPhotoGammaStretchV2": ("image", {"gamma": 1.0}),
    "AstroPhotoLogStretchV2": ("image", {"strength": 100.0}),
    "AstroPhotoAutoStretch": ("image", {}),
    "AstroPhotoSaturationV2": ("image", {"saturation": 1.0}),
    "AstroPhotoHue": ("image", {"hue": 0.0}),
    "AstroPhotoContrastV2": ("image", {"contrast": 1.0, "pivot": 0.5}),
    "AstroPhotoSplitRGB": ("image", {}),
    "AstroPhotoMergeRGBV2": (None, {}),
    "AstroPhotoImageMath": (None, {"operation": "add"}),
    "AstroPhotoPixelMath": ("image", {"operation": "multiply", "constant": 1.0}),
    "AstroPhotoClip": ("image", {"minimum": 0.0, "maximum": 1.0}),
    "AstroPhotoThresholdMask": ("image", {"threshold": 0.5, "invert": False}),
}

entries = register(BasicNodesBundle)
locales = Path(__file__).resolve().parents[5] / "locales/zh"
definitions = json.loads((locales / "nodeDefs.json").read_text(encoding="utf-8"))


def _expected_entries():
    ids = []
    for node_id, specification in EXPECTED.items():
        ids.append(node_id)
        if specification[0]:
            ids.append(node_id + "Batch")
    return ids


def _expected_control(parameter: Parameter[object]) -> type[object]:
    if parameter.geometry == "rect":
        return RectSelector
    if type(parameter.default) is bool:
        return Toggle
    if parameter.options:
        return Select
    if parameter.min is None or parameter.max is None:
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
    return {
        "sources": sources,
        "default": preview.sources.index(preview.default),
        **({"linearDisplay": True} if preview.linear_display else {}),
    }


def test_registry_types_batch_variants_and_categories():
    assert BasicNodesBundle in installed_bundles()
    assert sorted(node.node_id for node in NODES) == sorted(EXPECTED)
    assert sorted(entry.node.node_id for entry in entries) == sorted(_expected_entries())
    labels = json.loads((locales / "main.json").read_text(encoding="utf-8"))["nodeCategories"]
    for node in NODES:
        module = sys.modules[node.backend.__module__]
        assert module.NODE is node
        assert module.execute is node.backend
        assert node.category is not None
        assert labels[node.category.en] == node.category.zh


@pytest.mark.parametrize("entry", entries, ids=lambda e: e.node.node_id)
def test_schema(entry):
    node = entry.node
    base_id = node.node_id.removesuffix("Batch")
    batch_source, defaults = EXPECTED[base_id]
    assert entry.bundle.id == "basic_nodes"
    assert definitions[node.node_id] == build_node_locale_entry(entry)
    inputs = {
        "AstroPhotoImageCalibrationV2": ["image", "master_bias", "master_dark", "master_flat", "master_dark_flat"],
        "AstroPhotoStarAlignmentV2": ["image", "reference"],
        "AstroPhotoImageStack": ["frames"],
        "AstroPhotoMergeRGBV2": ["red", "green", "blue"],
        "AstroPhotoImageMath": ["left", "right"],
    }
    outputs = {
        "AstroPhotoSplitRGB": ["red", "green", "blue"],
        "AstroPhotoBackgroundExtractionV2": ["result", "background"],
    }
    assert [port.id for port in entry.inputs] == inputs.get(base_id, ["image"])
    assert [port.id for port in entry.outputs] == outputs.get(base_id, ["result"])
    assert [port.kind for port in entry.inputs] == [
        "sequence" if (entry.batch and port.id == batch_source) or port.id == "frames" else "image" for port in node.inputs
    ]
    assert all(port.kind == ("sequence" if entry.batch else "image") for port in entry.outputs)
    parameters = node.parameters
    assert [(parameter.id, parameter.default) for parameter in parameters] == list(defaults.items())
    assert all(parameter.label.en and parameter.label.zh for parameter in parameters)
    assert all(parameter.description and parameter.description.en and parameter.description.zh for parameter in parameters)

    previews = [component for component in entry.components if isinstance(component, Preview)]
    assert len(previews) == 1
    preview = previews[0]
    assert preview.sources == (*node.inputs, *node.outputs)
    controls = [component for component in entry.components if not isinstance(component, Preview)]
    assert [component.bind for component in controls] == list(parameters)
    assert [type(component) for component in controls] == [_expected_control(parameter) for parameter in parameters]
    if node.category.en == "Stretch":
        assert preview.linear_display
        assert node.outputs[0].display_range == (0.0, 1.0)
    assert preview.default is (node.inputs[0] if any(p.geometry for p in parameters) else node.outputs[0])

    layout = build_view_schema(entry)
    assert layout["inputs"] == [field.id for field in entry.inputs]
    expected_controls = []
    for parameter, component in zip(parameters, controls, strict=True):
        kind = (
            "rect"
            if parameter.geometry == "rect"
            else "toggle"
            if type(parameter.default) is bool
            else "select"
            if parameter.options
            else "number"
            if isinstance(component, NumberField)
            else "slider"
        )
        item = {"id": parameter.id, "kind": kind}
        if group := getattr(component, "group", None):
            item["group"] = {"en": group.en, "zh": group.zh}
        if isinstance(component, Select):
            resolved_option_labels = component.labels or parameter.option_labels
            assert len(resolved_option_labels) == len(parameter.options)
            assert all(label.zh and label.en for label in resolved_option_labels)
            item["optionLabels"] = [
                {"value": value, "en": label.en, "zh": label.zh}
                for value, label in zip(parameter.options, resolved_option_labels, strict=True)
            ]
            if component.segmented:
                item["segmented"] = True
        if getattr(component, "advanced", False):
            item["advanced"] = True
        if condition := getattr(component, "visible_when", None):
            selector, options = condition
            item["visibleWhen"] = {"field": selector.id, "values": list(options)}
        if parameter.relative_to is not None:
            item["view"] = "0"
            item["relativeTo"] = parameter.relative_to.id
        if isinstance(component, RectSelector) and component.crop_output is not None:
            item["cropOutput"] = component.crop_output.id
        if parameter.summary:
            item["help"] = {
                "summary": {"en": parameter.summary.en, "zh": parameter.summary.zh},
                "description": {
                    "en": parameter.description.en,
                    "zh": parameter.description.zh,
                },
            }
            if parameter.tips:
                item["help"]["tips"] = [
                    {"en": translated_tip_value.en, "zh": translated_tip_value.zh} for translated_tip_value in parameter.tips
                ]
        expected_controls.append(item)
    assert layout["controls"] == expected_controls
    assert layout["viewers"] == [{"id": "0", **_viewer_spec(entry, preview)}]
    assert layout.get("batch") == (batch_source if entry.batch else None)
