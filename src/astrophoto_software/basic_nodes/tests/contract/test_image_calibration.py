"""Check Image Calibration V2 registration and projected controls."""

from astrophoto.host.nodes.localization import build_node_locale_entry
from astrophoto.host.nodes.views import build_view_schema
from astrophoto.nodes import Preview, Select, Toggle, register
from astrophoto_software.basic_nodes.bundle import BasicNodesBundle
from astrophoto_software.basic_nodes.nodes.calibration.image_calibration import (
    CALIBRATION_TYPE,
    DARK_CONTAINS_BIAS,
    IMAGE,
    MASTER_BIAS,
    MASTER_DARK,
    MASTER_DARK_FLAT,
    MASTER_FLAT,
    NODE,
    RESULT,
)


def test_image_calibration_declaration():
    assert NODE.node_id == "AstroPhotoImageCalibrationV2"
    assert NODE.title.en == "Image Calibration" and NODE.title.zh == "图像校准"
    assert NODE.category is not None
    assert NODE.category.en == "Calibration" and NODE.category.zh == "校准"
    assert NODE.inputs == (IMAGE, MASTER_BIAS, MASTER_DARK, MASTER_FLAT, MASTER_DARK_FLAT)
    assert [field.id for field in NODE.inputs] == [
        "image",
        "master_bias",
        "master_dark",
        "master_flat",
        "master_dark_flat",
    ]
    assert [field.kind for field in NODE.inputs] == ["image"] * 5
    assert [field.optional for field in NODE.inputs] == [False, True, True, True, True]
    assert NODE.outputs == (RESULT,)

    assert [parameter.id for parameter in NODE.parameters] == [
        "calibration_type",
        "dark_contains_bias",
    ]
    assert [(parameter.id, parameter.default) for parameter in NODE.parameters] == [
        ("calibration_type", "light"),
        ("dark_contains_bias", True),
    ]
    assert CALIBRATION_TYPE.options == ("light", "flat")
    assert DARK_CONTAINS_BIAS.default is True

    controls = [component for component in NODE.components if not isinstance(component, Preview)]
    assert [type(component) for component in controls] == [Select, Toggle]
    assert [component.bind for component in controls] == list(NODE.parameters)
    assert controls[1].visible_when == (CALIBRATION_TYPE, ("light",))
    (preview,) = [component for component in NODE.components if isinstance(component, Preview)]
    assert preview.sources == (*NODE.inputs, RESULT)
    assert preview.default is RESULT


def test_image_calibration_single_and_batch_registration():
    entries = {entry.node.node_id: entry for entry in register(BasicNodesBundle)}
    single = entries["AstroPhotoImageCalibrationV2"]
    batch = entries["AstroPhotoImageCalibrationV2Batch"]
    assert not single.batch and batch.batch
    assert single.bundle is BasicNodesBundle
    assert [field.id for field in single.inputs] == [field.id for field in NODE.inputs]
    assert [field.kind for field in single.inputs] == ["image"] * 5
    assert [field.kind for field in batch.inputs] == ["sequence", "image", "image", "image", "image"]
    assert [port.kind for port in single.outputs] == ["image"]
    assert [port.kind for port in batch.outputs] == ["sequence"]

    layout = build_view_schema(single)
    assert layout["inputs"] == [field.id for field in NODE.inputs]
    assert "batch" not in layout
    assert build_view_schema(batch)["batch"] == "image"
    assert layout["controls"] == [
        {
            "id": "calibration_type",
            "kind": "select",
            "segmented": True,
            "optionLabels": [
                {"value": "light", "en": "Light", "zh": "亮场"},
                {"value": "flat", "en": "Flat", "zh": "平场"},
            ],
            "help": {
                "summary": {
                    "en": CALIBRATION_TYPE.summary.en,
                    "zh": CALIBRATION_TYPE.summary.zh,
                },
                "description": {
                    "en": CALIBRATION_TYPE.description.en,
                    "zh": CALIBRATION_TYPE.description.zh,
                },
            },
        },
        {
            "id": "dark_contains_bias",
            "kind": "toggle",
            "visibleWhen": {"field": "calibration_type", "values": ["light"]},
            "help": {
                "summary": {
                    "en": DARK_CONTAINS_BIAS.summary.en,
                    "zh": DARK_CONTAINS_BIAS.summary.zh,
                },
                "description": {
                    "en": DARK_CONTAINS_BIAS.description.en,
                    "zh": DARK_CONTAINS_BIAS.description.zh,
                },
            },
        },
    ]
    assert layout["viewers"] == [
        {
            "id": "0",
            "sources": [
                {"direction": "input", "port": "image", "slot": 0, "sequence": False},
                {"direction": "input", "port": "master_bias", "slot": 1, "sequence": False},
                {"direction": "input", "port": "master_dark", "slot": 2, "sequence": False},
                {"direction": "input", "port": "master_flat", "slot": 3, "sequence": False},
                {"direction": "input", "port": "master_dark_flat", "slot": 4, "sequence": False},
                {"direction": "output", "port": "result", "slot": 0, "sequence": False},
            ],
            "default": 5,
        }
    ]


def test_image_calibration_bilingual_resources():
    locale = build_node_locale_entry(
        next(entry for entry in register(BasicNodesBundle) if entry.node.node_id == "AstroPhotoImageCalibrationV2")
    )
    assert locale["display_name"] == "图像校准"
    assert locale["description"]
    assert set(locale["inputs"]) == {
        "image",
        "master_bias",
        "master_dark",
        "master_flat",
        "master_dark_flat",
        "calibration_type",
        "dark_contains_bias",
    }
    assert all(item["name"] for item in locale["inputs"].values())
    assert locale["outputs"] == {"0": {"name": "结果"}}
    assert all(parameter.label.en and parameter.label.zh for parameter in NODE.parameters)
    assert all(parameter.description and parameter.description.en and parameter.description.zh for parameter in NODE.parameters)
