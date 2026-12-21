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
    RegionsSelector,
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
            "sample_regions": None,
            "grid_size": 12,
            "sample_statistic": "median",
            "pixel_method": "mad",
            "sigma_low": 3.0,
            "sigma_high": 2.5,
            "pixel_iterations": 3,
            "min_fraction": 0.5,
            "correction": "subtract",
            "degree": 2,
            "rejection_sigma": 2.5,
            "rejection_iterations": 3,
            "strength": 1.0,
            "preserve_background": True,
            "offset": 0.0,
        },
        "batch": True,
    },
    "AstroPhotoBackgroundNeutralization": {
        "inputs": (("image", "image"),),
        "outputs": (("result", "image"),),
        "defaults": {
            "sample_regions": None,
            "aggregate": "median",
            "target": "median",
            "custom_target": 0.0,
            "strength": 1.0,
            "sample_statistic": "median",
            "pixel_method": "mad",
            "sigma_low": 3.0,
            "sigma_high": 2.5,
            "pixel_iterations": 3,
            "min_fraction": 0.5,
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
    "AstroPhotoImageCalibration": {
        "inputs": tuple((name, "image") for name in ("image", "master_bias", "master_dark", "master_flat", "master_dark_flat")),
        "outputs": (("result", "image"),),
        "defaults": {
            "calibration_type": "light",
            "dark_contains_bias": True,
            "flat_normalization": "median",
            "normalize_flat_output": False,
            "output_offset": 0.0,
        },
        "batch": True,
    },
}

# Existing positional widgets must keep their original slots when new controls are appended.
RANGE_DEFAULTS = {"range_mode": "input", "percentile_low": 0.001, "percentile_high": 99.999}
CURVE_DEFAULTS = {
    "black_point": 0.0,
    "white_point": 1.0,
    "midtone": 0.5,
    "highlight_protection": 0.0,
    **RANGE_DEFAULTS,
    "manual_low": 0.0,
    "manual_high": 1.0,
}
SAMPLING_DEFAULTS = {
    "pixel_channel_mode": "linked",
    "quality_channel_mode": "linked",
    "dispersion_rejection": False,
    "dispersion_sigma": 3.0,
}
ADDITIONS = {
    "AstroPhotoBackgroundExtraction": {**SAMPLING_DEFAULTS, "model_channel_mode": "linked", "model_rejection": True, "auto_filter": False},
    "AstroPhotoBackgroundNeutralization": {**SAMPLING_DEFAULTS, "auto_filter": False},
    "AstroPhotoLinearStretch": RANGE_DEFAULTS,
    "AstroPhotoGammaStretch": CURVE_DEFAULTS,
    "AstroPhotoLogStretch": CURVE_DEFAULTS,
    "AstroPhotoAsinhStretch": {
        "white_point": 1.0,
        "highlight_protection": 0.0,
        "luminance_mode": False,
        "linked_range": True,
        **RANGE_DEFAULTS,
        "manual_low": 0.0,
        "manual_high": 1.0,
    },
    "AstroPhotoAdd": {"left_weight": 1.0, "right_weight": 1.0, "offset": 0.0},
    "AstroPhotoMultiplyPixels": {"offset": 0.0},
    "AstroPhotoAverage": {"ignore_invalid": False},
    "AstroPhotoThreshold": {"units": "relative", "physical_level": 0.0, "use_upper": False, "upper": 1.0, "invert": False},
    "AstroPhotoColorBalance": {"preserve_luminosity": False, "highlight_protection": 0.0},
    "AstroPhotoContrast": {"pivot_mode": "relative", "physical_pivot": 0.5, "shadow_protection": 0.0, "highlight_protection": 0.0},
    "AstroPhotoSaturation": {"preserve_luminosity": True, "highlight_protection": 0.0},
    "AstroPhotoMergeRGB": {"red_weight": 1.0, "green_weight": 1.0, "blue_weight": 1.0, "match_channels": False},
    "AstroPhotoSubtractPointMean": {"statistic": "mean", "strength": 1.0, "offset": 0.0},
    "AstroPhotoSubtractRegionMean": {"statistic": "mean", "strength": 1.0, "offset": 0.0},
    "AstroPhotoGaussianDenoise": {"boundary_mode": "reflect", "highlight_protection": 0.0},
    "AstroPhotoMedianDenoise": {"outlier_threshold": 0.0},
    "AstroPhotoBilateralDenoise": {"sigma_color_mode": "relative"},
    "AstroPhotoUnsharpMask": {"threshold_unit": "relative", "shadow_protection": 0.0, "highlight_protection": 0.0, "max_correction": 0.0},
    "AstroPhotoStarAlignment": {"fill_policy": "nan", "detection_region": None},
    "AstroPhotoMedianStack": {"min_valid_frames": 1, "normalization": "none", "reference_frame": 0},
    "AstroPhotoSigmaClippingStack": {
        "center_estimator": "median",
        "deviation_estimator": "mad_std",
        "normalization": "none",
        "reference_frame": 0,
    },
}

CATEGORIES = {
    "Pixel Math": {"AstroPhotoAdd", "AstroPhotoMultiplyPixels", "AstroPhotoAverage", "AstroPhotoThreshold"},
    "Stretch": {"AstroPhotoLinearStretch", "AstroPhotoAsinhStretch", "AstroPhotoLogStretch", "AstroPhotoGammaStretch"},
    "Color": {"AstroPhotoColorBalance", "AstroPhotoContrast", "AstroPhotoSaturation", "AstroPhotoMergeRGB", "AstroPhotoSplitPlanes"},
    "Geometry": {"AstroPhotoCrop"},
    "Background": {
        "AstroPhotoBackgroundExtraction",
        "AstroPhotoBackgroundNeutralization",
        "AstroPhotoSubtractPointMean",
        "AstroPhotoSubtractRegionMean",
    },
    "Denoise": {"AstroPhotoGaussianDenoise", "AstroPhotoMedianDenoise", "AstroPhotoBilateralDenoise"},
    "Sharpen": {"AstroPhotoUnsharpMask"},
    "Registration": {"AstroPhotoStarAlignment"},
    "Stacking": {"AstroPhotoMedianStack", "AstroPhotoSigmaClippingStack"},
    "Calibration": {"AstroPhotoImageCalibration"},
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


def _expected_control(parameter: Parameter[object]) -> type[object]:
    if parameter.geometry == "rect":
        return RectSelector
    if parameter.geometry == "points":
        return PointsSelector
    if parameter.geometry == "regions":
        return RegionsSelector
    if type(parameter.default) is bool:
        return Toggle
    if parameter.options:
        return Select
    if parameter.min is None or parameter.max is None or parameter.id in ("percentile_low", "percentile_high"):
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
    assert [(parameter.id, parameter.default) for parameter in parameters] == [
        *expected["defaults"].items(),
        *ADDITIONS.get(base_id, {}).items(),
    ]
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
            "AstroPhotoBackgroundNeutralization",
            "AstroPhotoSubtractPointMean",
            "AstroPhotoSubtractRegionMean",
        )
        else node.outputs[0]
    )
    assert preview.default is expected_default

    controls = [component for component in entry.components if not isinstance(component, Preview)]
    assert [component.bind for component in controls] == list(parameters)
    assert [type(component) for component in controls] == [_expected_control(parameter) for parameter in parameters]

    if base_id in ("AstroPhotoLinearStretch", "AstroPhotoAsinhStretch", "AstroPhotoLogStretch", "AstroPhotoGammaStretch"):
        assert node.outputs[0].display_range == (0.0, 1.0)
    elif base_id in ("AstroPhotoThreshold", "AstroPhotoMergeRGB"):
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
            else "regions"
            if parameter.geometry == "regions"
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
            assert len(component.labels) == len(parameter.options)
            assert all(label.zh and label.en for label in component.labels)
            item["optionLabels"] = [
                {"value": value, "en": label.en, "zh": label.zh}
                for value, label in zip(parameter.options, component.labels, strict=True)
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
        if kind == "regions":
            grid = any(p.id == "grid_size" for p in parameters)
            item["regions"] = {
                "grid": "grid_size" if grid else None, "defaultSize": [32, 32],
                "overrides": {"method": "pixel_method", "sigma_low": "sigma_low", "sigma_high": "sigma_high", "iterations": "pixel_iterations"},
                "autoFilter": "auto_filter",
                "indicators": ["pixel_channel_mode", "quality_channel_mode"] + (["model_channel_mode"] if grid else []),
            }
        expected_controls.append(item)
    assert layout["controls"] == expected_controls
    assert layout["viewers"] == [{"id": "0", **_viewer_spec(entry, preview)}]
    assert layout.get("batch") == ("image" if entry.batch else None)
