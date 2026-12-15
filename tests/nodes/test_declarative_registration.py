"""Exercise new static declarations and explicit V3 bundle injection."""

import asyncio
from dataclasses import replace

import pytest

from astrophoto.workflow import Feedback, Input, NodeGroup, Parameter, Preview, RectSelector, Slider, SoftwareBundle, register_nodes
from astrophoto_software.test.bundle import TestBundle as BUNDLE
from astrophoto_software.test.nodes import multiply


def test_bindings_and_per_field_translation():
    node = replace(multiply.NODE, components=None, feedback=(Feedback("temperature", "Float"),),
                   translations={"zh-CN": {"factor": "倍数"}})
    entry, batch = SoftwareBundle("demo", (node,)).registrations
    info = entry.describe("zh-CN")
    assert info["parameters"][0]["display_name"] == "倍数"
    assert info["parameters"][0]["tuning"] == list(multiply.factor.tuning)
    assert info["feedback"] == [{"id": "temperature", "type": "Float"}]
    assert [source["port"] for source in info["components"][0]["sources"]] == ["image", "result"]
    assert batch.describe()["inputs"][0]["type"] == "FOLDER_PATH"
    for components in ((), (Preview(multiply.result),)):
        item = SoftwareBundle("other", (replace(node, components=components),)).registrations[0]
        assert len(item.describe()["components"]) == len(components)
        assert item.describe()["inputs"][0]["preview"]


def test_reject_duplicate_ids_and_wrong_field_identity():
    with pytest.raises(ValueError, match="duplicate|Duplicate"):
        register_nodes(BUNDLE, BUNDLE)
    with pytest.raises(ValueError, match="duplicate|Duplicate"):
        SoftwareBundle("demo", (multiply.NODE, replace(multiply.NODE, node_id="TestMultiplyPixelsBatch")))
    for invalid in (Slider(replace(multiply.factor)), Preview(replace(multiply.image))):
        with pytest.raises(ValueError, match="component"):
            SoftwareBundle("demo", (replace(multiply.NODE, components=(invalid,)),))


def test_native_number_display_and_fits_range(extension):
    from astrophoto_software.test.bundle import PreviewBundle

    entries = {entry.node_id: entry for entry in PreviewBundle.registrations}
    for suffix in ("", "Batch"):
        schema = entries["TestGaussianDenoise" + suffix].node_type.define_schema()
        controls = {field.id: field.options for field in schema.inputs}
        assert controls["sigma"]["display_mode"] == "slider"
        assert controls["strength"]["step"] == 0.05
        schema = entries["TestLinearStretch" + suffix].node_type.define_schema()
        controls = {field.id: field.options for field in schema.inputs}
        for name in ("black", "white"):
            assert controls[name]["display_mode"] == "number"
            assert controls[name]["min"] < -65535 and controls[name]["max"] > 65535


def test_extra_inputs_and_group_provider(extension):
    ref = Input("reference", "IMAGE_PATH", preview=True)
    area = Parameter("area", "Rect", relative_to=ref)
    view = Preview(ref)
    node = replace(multiply.NODE, extra_inputs=(ref, Input("gain", "Float")), parameters=(multiply.factor, area),
                   components=(view, RectSelector(view, area)))
    group = NodeGroup((node,), lambda: pytest.fail("registration called env"))
    single, batch = SoftwareBundle("demo", (group,), object).registrations
    assert single.get_env is batch.get_env is group.get_env
    assert batch.describe()["extra_inputs"][0]["type"] == "IMAGE_PATH"
    assert "reference" in single.locale["inputs"]
    fields = {field.id: field for field in batch.node_type.define_schema().inputs}
    assert fields["gain"].options["force_input"]
    assert fields["on_error"].options["optional"]
    assert fields["on_error"].options["options"] == ["stop", "skip"]


def test_registration_with_host_double_without_processing_bundle(extension):
    plugin = extension.module.AstroPhotoExtension(node_bundles=(BUNDLE,))
    classes = asyncio.run(plugin.get_node_list())
    by_id = {node.define_schema().node_id: node for node in classes}
    assert len(BUNDLE.nodes) == 4 and len(BUNDLE.registrations) == 5
    assert len(classes) == len(by_id) == 12
    assert {key for key, cls in by_id.items() if cls.astrophoto_registration.bundle_id == "test"} == {
        "TestMultiplyPixels", "TestMultiplyPixelsBatch", "TestResult", "TestAverage", "TestAdd"}
    assert by_id["TestMultiplyPixels"].astrophoto_registration.node is multiply.NODE
    assert by_id["AstroPhotoFileSource"].astrophoto_registration.bundle_id == "core"
    assert plugin.processing_bundle is None
    with pytest.raises(ValueError, match="conflicts"):
        conflict = SoftwareBundle("demo", (replace(multiply.NODE, node_id="AstroPhotoFileSource"),))
        asyncio.run(extension.module.AstroPhotoExtension(node_bundles=(conflict,)).get_node_list())


def test_registration_is_inert_and_default_changes_reach_both_consumers(extension):
    calls = []
    factor = replace(multiply.factor, default=4.0)
    node = replace(multiply.NODE, parameters=(factor,), components=(Slider(factor), multiply.viewer),
                   backend=lambda ctx: calls.append(ctx))
    registration, batch = SoftwareBundle("demo", (node,), lambda: calls.append("env")).registrations
    for entry in (registration, batch):
        schema = entry.node_type.define_schema()
        field, = [field for field in schema.inputs if field.id == "factor"]
        assert field.options["default"] == 4
        assert entry.describe()["parameters"][0]["default"] == 4
        assert entry.describe()["components"][0]["bind"] == "factor"
        assert not entry.describe().get("feedback")
    assert calls == []


def test_only_science_file_producers_replay_intermediate_ui(extension):
    from astrophoto_software.test.bundle import PreviewBundle

    entries = {entry.node_id: entry for entry in (*BUNDLE.registrations, *PreviewBundle.registrations)}
    for name in ("TestMultiplyPixels", "TestSigmaClippingStack", "TestBackgroundExtraction"):
        schema = entries[name].node_type.define_schema()
        assert schema.has_intermediate_output and not schema.is_output_node
    for name in ("TestMultiplyPixelsBatch", "TestBackgroundExtractionBatch", "TestResult"):
        assert not entries[name].node_type.define_schema().has_intermediate_output
