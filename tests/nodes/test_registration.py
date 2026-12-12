import asyncio
from collections import Counter
import json

import pytest


def test_business_node_descriptions_and_output_tooltips_are_bilingual(extension):
    plugin = asyncio.run(extension.module.comfy_entrypoint())
    classes = asyncio.run(plugin.get_node_list())
    translations = json.loads((extension.root / "locales/zh/nodeDefs.json").read_text(encoding="utf-8"))
    for node in classes:
        schema = node.define_schema()
        translation = translations[schema.node_id]
        assert schema.description and translation.get("description"), schema.node_id
        assert translation.get("display_name"), f"{schema.node_id}: Chinese display name"
        tooltips = {item.id: item.options.get("tooltip") for item in schema.inputs}
        for input_id, entry in translation.get("inputs", {}).items():
            assert entry.get("name"), f"{schema.node_id} input {input_id}: Chinese name"
            if tooltips.get(input_id):
                assert entry.get("tooltip"), f"{schema.node_id} input {input_id}: Chinese tooltip"
        for index, output in enumerate(schema.outputs):
            assert getattr(output, "tooltip", None), f"{schema.node_id} output {index}: English tooltip"
            assert translation.get("outputs", {}).get(str(index), {}).get("tooltip"), f"{schema.node_id} output {index}: Chinese tooltip"


def test_node_catalog_lists_every_registered_node(extension):
    plugin = asyncio.run(extension.module.comfy_entrypoint())
    catalog = (extension.root / "docs/modules/nodes.md").read_text(encoding="utf-8")
    for node in asyncio.run(plugin.get_node_list()):
        node_id = node.define_schema().node_id
        assert f"`{node_id}`" in catalog, f"docs/modules/nodes.md is missing {node_id}"


def test_bad_pixel_repair_routes_inputs_and_outputs(extension, monkeypatch):
    import sys
    from threading import Lock
    from types import ModuleType, SimpleNamespace

    import pytest

    management = ModuleType("comfy.model_management")
    management.throw_exception_if_processing_interrupted = lambda: None
    monkeypatch.setitem(sys.modules, "comfy", ModuleType("comfy"))
    monkeypatch.setitem(sys.modules, "comfy.model_management", management)
    plugin = asyncio.run(extension.module.comfy_entrypoint())
    node = next(item for item in asyncio.run(plugin.get_node_list())
                if item.define_schema().node_id == "AstroPhotoSirilBadPixelRepair")
    monkeypatch.setattr(node, "runtime", SimpleNamespace(storage=SimpleNamespace(formal_processing=Lock()), trusted_local=True,
                        processing_bundle=SimpleNamespace(software=object())))
    monkeypatch.setattr(node, "hidden", SimpleNamespace(extra_pnginfo={"workflow": {"id": "test-workflow"}}, unique_id="1"), raising=False)
    calls = []
    implementation = sys.modules[node.__module__]
    monkeypatch.setattr(implementation, "repair_pixels", lambda *args, **kwargs: calls.append((args, kwargs)) or (("result", {"total": 3, "failed": 1}) if args[4] else "result"))
    for source, cfa, batch in (({"image_path": "one.fit"}, "Normal", False),
                               ({"image_path": "one.fit"}, "CFA", False),
                               ({"folder_path": "frames"}, "Normal", True),
                               ({"folder_path": "frames"}, "CFA", True)):
        result = node.execute(cfa, 0.0, 3.0, **source).result
        assert result[1 if batch else 0] == "result"
        assert isinstance(result[0 if batch else 1], SimpleNamespace)
        assert calls[-1][0][4] is batch
        assert calls[-1][1]["image_type"] == cfa
    for source in ({}, {"image_path": "one.fit", "folder_path": "frames"}):
        with pytest.raises(implementation.errors.StorageError, match="Connect exactly one"):
            node.execute("Normal", 3.0, 3.0, **source)



@pytest.mark.parametrize("operation", ["grey_flat", "fix_xtrans"])
def test_cfa_operation_uses_single_file_result_scope(extension, monkeypatch, operation):
    import sys
    from threading import Lock
    from types import ModuleType, SimpleNamespace
    from uuid import uuid4

    management = ModuleType("comfy.model_management")
    management.throw_exception_if_processing_interrupted = lambda: None
    monkeypatch.setitem(sys.modules, "comfy", ModuleType("comfy"))
    monkeypatch.setitem(sys.modules, "comfy.model_management", management)
    plugin = asyncio.run(extension.module.comfy_entrypoint())
    node = next(item for item in asyncio.run(plugin.get_node_list())
                if item.define_schema().node_id == f"AstroPhotoSiril_{operation}")
    monkeypatch.setattr(node, "runtime", SimpleNamespace(storage=SimpleNamespace(formal_processing=Lock()),
                        trusted_local=True, processing_bundle=SimpleNamespace(software=object())))
    monkeypatch.setattr(node, "hidden", SimpleNamespace(extra_pnginfo={"workflow": {"id": "test-workflow"}}, unique_id="1"), raising=False)
    calls = []
    implementation = sys.modules[node.__module__]
    runner = "edit_single_frame"
    monkeypatch.setattr(implementation, runner, lambda *args, **kwargs: calls.append((args, kwargs)) or "result.fit")
    owner = str(uuid4())
    assert node.execute(image_path="source.fit", astrophoto_result_scope=owner).result == ("result.fit",)
    assert calls[0][0][2] == "source.fit"
    assert calls[0][0][3:5] == (owner, operation)
    schema = node.define_schema()
    assert [item.id for item in schema.inputs] == ["image_path", "astrophoto_result_scope"]
    assert schema.outputs[0].io_type == "IMAGE_PATH"


def test_calibration_routes_options_and_input(extension, monkeypatch):
    import sys
    from threading import Lock
    from types import ModuleType, SimpleNamespace
    from uuid import uuid4
    import pytest

    management = ModuleType("comfy.model_management")
    management.throw_exception_if_processing_interrupted = lambda: None
    monkeypatch.setitem(sys.modules, "comfy", ModuleType("comfy"))
    monkeypatch.setitem(sys.modules, "comfy.model_management", management)
    plugin = asyncio.run(extension.module.comfy_entrypoint())
    node = next(item for item in asyncio.run(plugin.get_node_list())
                if item.define_schema().node_id == "AstroPhotoSirilCalibration")
    monkeypatch.setattr(node, "runtime", SimpleNamespace(storage=SimpleNamespace(formal_processing=Lock()),
                        trusted_local=True, processing_bundle=SimpleNamespace(software=object())))
    monkeypatch.setattr(node, "hidden", SimpleNamespace(extra_pnginfo={"workflow": {"id": "test-workflow"}}, unique_id="1"), raising=False)
    implementation = sys.modules[node.__module__]
    calls = []
    monkeypatch.setattr(implementation, "calibrate_images", lambda *args, **kwargs: calls.append((args, kwargs)) or (("result", {"total": 3, "failed": 1}) if args[4] else "result"))
    owner = str(uuid4())
    result = node.execute(folder_path="frames", dark="dark.fit", correction="Dark", cold_sigma="0", hot_sigma="3",
                          debayer=True, astrophoto_result_scope=owner)
    assert result.result[1] == "result" and calls[-1][0][4] is True
    assert result.ui["astrophoto_batch"] == [{"total": 3, "failed": 1}]
    assert calls[-1][0][3] == owner
    assert calls[-1][1]["calibration_options"]["debayer"] is True
    assert node.execute(image_path="one.fit").result[0] == "result"
    with pytest.raises(implementation.errors.StorageError):
        node.execute(image_path="one.fit", folder_path="frames")
    with pytest.raises(implementation.errors.StorageError):
        node.execute(image_path="one.fit", correction="Dark")
    with pytest.raises(implementation.errors.StorageError):
        node.execute(image_path="one.fit", dark="dark.fit", correction="Dark", cold_sigma="1")


def test_v3_registration_and_definition(extension):
    module = extension.module
    assert not hasattr(module, "NODE_CLASS_MAPPINGS")
    plugin = asyncio.run(module.comfy_entrypoint())
    classes = asyncio.run(plugin.get_node_list())
    assert classes == asyncio.run(plugin.get_node_list())
    by_id = {node.define_schema().node_id: node for node in classes}
    assert len(by_id) == len(classes)
    native = {node_id for node_id in by_id if not node_id.startswith("AstroPhotoSiril")}
    assert native == {"AstroPhotoFileSource", "AstroPhotoFolderSource", "AstroPhotoAggregate",
                      "AstroPhotoExtractFiles", "AstroPhotoCollectResult"}
    from astrophoto_software.siril.command_presentation import PRESENTATION, SEQUENCE_VARIANTS
    from astrophoto_software.siril.commands import COMMANDS, catalogue

    from scripts.node_locales import sync

    assert sync(check=True)
    assert COMMANDS.keys() == PRESENTATION.keys()
    rows = catalogue()["commands"]
    assert all(row["title_zh"] and row["description_zh"] and row["description"] != row["usage"] for row in rows)
    generated = {node_id for node_id in by_id if node_id.startswith("AstroPhotoSiril")}
    assert len(COMMANDS) == 201
    assert generated == {
        "AstroPhotoSirilAutoStretch", "AstroPhotoSirilBadPixelRepair", "AstroPhotoSirilCalibration",
        "AstroPhotoSiril_binxy", "AstroPhotoSiril_crop", "AstroPhotoSiril_fix_xtrans",
        "AstroPhotoSiril_grey_flat", "AstroPhotoSiril_register", "AstroPhotoSiril_stack", "AstroPhotoSiril_flip", "AstroPhotoSiril_rotate",
        "AstroPhotoSiril_extract_Green", "AstroPhotoSirilExtractHa", "AstroPhotoSiril_extract_HaOIII",
        "AstroPhotoSiril_icc", "AstroPhotoSiril_background", "AstroPhotoSiril_resample",
        "AstroPhotoSiril_merge_cfa", "AstroPhotoSiril_pcc", "AstroPhotoSiril_rmgreen", "AstroPhotoSiril_rgbcomp",
        "AstroPhotoSiril_satu", "AstroPhotoSiril_ccm", "AstroPhotoSiril_split", "AstroPhotoSiril_asinh", "AstroPhotoSiril_autoghs", "AstroPhotoSiril_clahe", "AstroPhotoSiril_split_cfa", "AstroPhotoSiril_spcc", "AstroPhotoSiril_ght", "AstroPhotoSiril_mtf", "AstroPhotoSiril_linear_match", "AstroPhotoSiril_linstretch", "AstroPhotoSiril_modasinh", "AstroPhotoSiril_neg", "AstroPhotoSiril_denoise", "AstroPhotoSiril_epf", "AstroPhotoSiril_fixbanding", "AstroPhotoSiril_fmedian", "AstroPhotoSiril_unpurple", "AstroPhotoSiril_gauss", "AstroPhotoSiril_extract", "AstroPhotoSiril_wavelet", "AstroPhotoSiril_rgradient", "AstroPhotoSiril_unsharp", "AstroPhotoSiril_wiener", "AstroPhotoSiril_sb", "AstroPhotoSiril_makepsf", "AstroPhotoSiril_synthstar", "AstroPhotoSiril_rl", "AstroPhotoSiril_starnet", "AstroPhotoSiril_unclipstars", "AstroPhotoSiril_background_statistics", "AstroPhotoSiril_cdg", "AstroPhotoSiril_entropy", "AstroPhotoSiril_star_psf", "AstroPhotoSiril_arithmetic", "AstroPhotoSiril_addwcs", "AstroPhotoSiril_platesolve", "AstroPhotoSiril_light_curve", "AstroPhotoSiril_fft", "AstroPhotoSiril_fill", "AstroPhotoSiril_limit", "AstroPhotoSiril_nozero", "AstroPhotoSiril_thresh", "AstroPhotoSiril_export",
    }
    assert len(rows) == len(generated)
    assert {row["node_id"] for row in rows} == generated
    definitions = {node_id: by_id[node_id].define_schema() for node_id in generated}
    for node_id in ("AstroPhotoSirilAutoStretch", "AstroPhotoSiril_asinh"):
        assert definitions[node_id].hidden == ["UNIQUE_ID"]
        assert definitions[node_id].is_output_node
    expected = json.loads((extension.root / "tests/nodes/siril_schema.json").read_text(encoding="utf-8"))
    for node_id, schema in definitions.items():
        actual = {
            "inputs": [[item.id, item.io_type, {k: v for k, v in item.options.items() if k not in {"display_name", "tooltip"}}]
                       for item in schema.inputs],
            "outputs": [[item.id, item.io_type] for item in schema.outputs],
        }
        assert actual == expected[node_id], node_id
    translations = json.loads((extension.root / "locales/zh/nodeDefs.json").read_text(encoding="utf-8"))
    assert {node_id for node_id in translations if node_id.startswith("AstroPhotoSiril")} == generated
    for node_id, schema in definitions.items():
        translation = translations[node_id]
        assert set(translation.get("inputs", {})) <= {item.id for item in schema.inputs}, node_id
        assert set(translation.get("outputs", {})) == {str(index) for index in range(len(schema.outputs))}, node_id
    repair = definitions["AstroPhotoSirilBadPixelRepair"]
    grey_flat = definitions["AstroPhotoSiril_grey_flat"]
    assert [item.id for item in grey_flat.inputs] == ["image_path", "astrophoto_result_scope"]
    assert grey_flat.outputs[0].io_type == "IMAGE_PATH"
    assert [item.id for item in repair.inputs] == ["image_path", "folder_path", "image_type", "cold_sigma", "hot_sigma", "astrophoto_result_scope"]
    assert [item.io_type for item in repair.outputs] == ["IMAGE_PATH", "FOLDER_PATH"]
    assert all(item.options["min"] == 0 and item.options["max"] > 1e100 for item in repair.inputs[-3:-1])
    stretch_inputs = {item.id: item for item in definitions["AstroPhotoSirilAutoStretch"].inputs}
    for node_id in ("AstroPhotoSirilAutoStretch",):
        schema = definitions[node_id]
        assert schema.inputs[0].options["display_name"] == "To stretch · File path"
        assert schema.inputs[0].io_type == schema.outputs[0].io_type == "IMAGE_PATH"
        assert schema.outputs[0].display_name == "Stretched · File path"
    shadows = stretch_inputs["shadowsclip"]
    assert shadows.options["min"] < -1e100 and shadows.options["max"] > 1e100
    assert COMMANDS["autostretch"].values({"shadowsclip": -10000.0, "targetbg": 0.25, "linked": True}, 3)["shadowsclip"] == -10000.0
    prefix = "AstroPhoto/Siril/"
    assert Counter(schema.category.removeprefix(prefix) for schema in definitions.values()) == {
        "01 Preprocessing/01 Calibration and Defects": 4,
        "01 Preprocessing/02 Registration and Stacking": 2,
        "01 Preprocessing/03 CFA Signals and Channels": 5,
        "02 Linear Processing/01 Background and Matching": 2,
        "02 Linear Processing/02 Astrometry and Color Calibration": 4,
        "02 Linear Processing/03 Channels and Color Management": 3,
        "03 Stretch and Nonlinear/01 Image Stretch": 6,
        "03 Stretch and Nonlinear/02 Color and Contrast": 4,
        "04 Cross-stage Image Processing/01 Geometry and Composition": 5,
        "04 Cross-stage Image Processing/02 Noise and Banding": 4,
        "04 Cross-stage Image Processing/03 Detail and Deconvolution": 9,
        "04 Cross-stage Image Processing/04 Star Processing": 3,
        "05 Analysis and Advanced Operations/01 Image Measurement": 5,
        "05 Analysis and Advanced Operations/02 Pixels and Frequency": 6,
        "05 Analysis and Advanced Operations/03 General Image Operations": 3,
        "06 Output": 1,
    }
    assert all(schema.category.startswith("AstroPhoto/Siril/") and not schema.display_name.startswith("Siril ·")
               for schema in definitions.values())
    for row in rows:
        schema = definitions[row["node_id"]]
        assert schema.category == row["category"], row["id"]
        assert schema.search_aliases == row["search_aliases"], row["id"]
        assert row["title_zh"] in schema.search_aliases, row["id"]
    for variant, base in SEQUENCE_VARIANTS.items():
        assert COMMANDS[variant].category == COMMANDS[base].category
    assert definitions["AstroPhotoSiril_crop"].description.startswith("Keep a rectangular region")
    assert [item.io_type for item in definitions["AstroPhotoSiril_crop"].outputs] == ["IMAGE_PATH", "FOLDER_PATH"]
    assert COMMANDS["seqcrop"].describe()["node_id"] is None
    assert "去梯度" in COMMANDS["seqsubsky"].search_aliases
    for name in ("crop",):
        assert by_id["AstroPhotoSiril_" + name].define_schema().outputs[0].io_type == "IMAGE_PATH"
    assert [item.io_type for item in definitions["AstroPhotoSirilCalibration"].outputs] == ["IMAGE_PATH", "FOLDER_PATH"]
    assert [item.options["display_name"] for item in definitions["AstroPhotoSirilCalibration"].inputs[:2]] == ["To calibrate · File path", "To calibrate · Folder path"]
    assert [item.display_name for item in definitions["AstroPhotoSirilCalibration"].outputs] == ["Calibrated · File path", "Calibrated · Folder path"]
    assert all(by_id[node_id].define_schema().category == "AstroPhoto/Common Nodes" for node_id in (
        "AstroPhotoFileSource", "AstroPhotoFolderSource", "AstroPhotoAggregate", "AstroPhotoExtractFiles",
        "AstroPhotoCollectResult",
    ))
    file = by_id["AstroPhotoFileSource"].define_schema()
    folder = by_id["AstroPhotoFolderSource"].define_schema()
    aggregate = by_id["AstroPhotoAggregate"].define_schema()
    assert file.outputs[0].io_type == "IMAGE_PATH"
    assert folder.outputs[0].io_type == aggregate.outputs[0].io_type == "FOLDER_PATH"
    assert len(file.outputs) == len(folder.outputs) == 1
    assert (extension.root / module.WEB_DIRECTORY / "main.js").is_file()
