"""Exercise optional image inputs across SDK registration, host schema, execution, and cache."""

import importlib
import sys
from dataclasses import dataclass, replace
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from astropy.io import fits
from numpy.typing import NDArray

from astrophoto.core.config.system import RuntimeCacheSettings
from astrophoto.host.nodes.views import receipt, view_schema
from astrophoto.nodes import (
    Batch,
    Input,
    NodeContext,
    NodeDefinition,
    Output,
    Preview,
    Registration,
    SoftwareBundle,
    Text,
    register,
)
from astrophoto.services.nodes.execution import PublishedNodeExecutionResult, run_node_operation
from astrophoto.services.nodes.results import NodeResultStore, PublishedNodeReference

LABEL = Text("Image", "图像")
REFERENCE_LABEL = Text("Reference", "参考图")
GAIN_LABEL = Text("Gain", "增益")

IMAGE = Input.image("image", label=LABEL)
REFERENCE = Input.optional_image("reference", label=REFERENCE_LABEL)
GAIN = Input.optional_image("gain", label=GAIN_LABEL)

SOURCE_IMAGE = Output.image("image", label=LABEL)
SOURCE_REFERENCE = Output.image("reference", label=REFERENCE_LABEL)
SOURCE_FRAMES = Output.sequence("frames", label=LABEL, members=2)
RESULT = Output.image("result", label=LABEL)


type Pixels = NDArray[np.float32]


def _write(path: Path, pixels: Pixels, header: fits.Header) -> None:
    fits.writeto(path, pixels, header=header, overwrite=True)


def _read(path: Path) -> tuple[Pixels, fits.Header]:
    data, header = fits.getdata(path, header=True, memmap=False)
    return np.asarray(data, dtype=np.float32), header


@dataclass(frozen=True)
class OptionalFixture:
    source: Registration
    single: Registration
    batch: Registration
    results: NodeResultStore
    seen: list[dict[str, object]]


def _fixture(tmp_path: Path) -> OptionalFixture:
    seen: list[dict[str, object]] = []

    def generate(ctx: NodeContext) -> None:
        header = fits.Header({"ROWORDER": "TOP-DOWN"})
        _write(ctx.output_path(SOURCE_IMAGE), np.full((6, 8), 2.0, dtype=np.float32), header.copy())
        _write(ctx.output_path(SOURCE_REFERENCE), np.full((6, 8), 5.0, dtype=np.float32), header.copy())
        for index, value in enumerate((1.0, 10.0)):
            _write(ctx.output_path(SOURCE_FRAMES, index), np.full((6, 8), value, dtype=np.float32), header.copy())

    def transform(ctx: NodeContext) -> None:
        pixels, header = _read(ctx[IMAGE])
        reference = ctx[REFERENCE]
        gain = ctx[GAIN]
        seen.append(
            {
                "image": ctx[IMAGE],
                "reference": reference,
                "gain": gain,
                "reference_size": ctx.input_sizes.get(REFERENCE),
                "gain_size": ctx.input_sizes.get(GAIN),
            }
        )
        if reference is not None:
            pixels = pixels + _read(reference)[0]
        if gain is not None:
            pixels = pixels * _read(gain)[0]
        _write(ctx.output_path(RESULT), pixels, header)

    source = NodeDefinition(
        "AstroPhotoSdkOptionalSource",
        LABEL,
        (SOURCE_IMAGE, SOURCE_REFERENCE, SOURCE_FRAMES),
        generate,
    )
    target = NodeDefinition(
        "AstroPhotoSdkOptionalInput",
        LABEL,
        (RESULT,),
        transform,
        inputs=(IMAGE, REFERENCE, GAIN),
        components=(Preview(IMAGE, REFERENCE, GAIN, RESULT, default=RESULT),),
        execution=Batch(IMAGE),
    )
    entries = {entry.node.node_id: entry for entry in register(SoftwareBundle("sdk-optional", LABEL, LABEL, (source, target)))}
    source_entry = entries[source.node_id]
    single_entry = entries[target.node_id]
    batch_entry = entries[target.node_id + "Batch"]
    results = NodeResultStore(RuntimeCacheSettings(minimum_free_bytes=0))
    for node_id, entry in (("1", source_entry), ("2", single_entry), ("3", batch_entry)):
        path = tmp_path / node_id
        path.mkdir()
        results.attach_node_cache(1, node_id, path, entry.node.node_id)
    return OptionalFixture(source_entry, single_entry, batch_entry, results, seen)


def _single_ref(publication: PublishedNodeExecutionResult) -> PublishedNodeReference:
    value = publication.resolve_output_port(RESULT)
    assert isinstance(value, PublishedNodeReference)
    return value


def _read_output(results: NodeResultStore, ref: PublishedNodeReference, *, formal: bool) -> tuple[Pixels, fits.Header]:
    with results.acquire_result_path(ref, is_formal_lease=formal) as path:
        return _read(path)


def test_optional_image_declaration_batch_and_view_projection() -> None:
    assert (IMAGE.kind, IMAGE.optional) == ("image", False)
    assert (REFERENCE.kind, REFERENCE.optional) == ("image", True)
    node = NodeDefinition(
        "AstroPhotoSdkOptionalContract",
        LABEL,
        (RESULT,),
        lambda ctx: None,
        inputs=(IMAGE, REFERENCE),
        execution=Batch(IMAGE),
    )
    single, batch = register(SoftwareBundle("optional-contract", LABEL, LABEL, (node,)))

    assert single.inputs[0] is IMAGE and single.inputs[1] is REFERENCE
    assert batch.inputs[0].kind == "sequence" and not batch.inputs[0].optional
    assert batch.inputs[1].kind == "image" and batch.inputs[1].optional
    assert view_schema(single)["inputs"] == ["image", "reference"]
    assert view_schema(batch)["inputs"] == ["image", "reference"]
    assert view_schema(batch)["batch"] == "image"
    assert set(single.locale()["inputs"]) == {"image", "reference"}

    with pytest.raises(ValueError, match="Invalid batch source"):
        replace(node, execution=Batch(REFERENCE))


def test_host_schema_marks_optional_image_port(monkeypatch: pytest.MonkeyPatch) -> None:
    class FakeCustom:
        def __init__(self, io_type: str) -> None:
            self.io_type = io_type

    class FakeMultiTypeInput:
        def __init__(self, id: str, types: list[FakeCustom], display_name: str | None = None, optional: bool = False) -> None:
            self.id = id
            self.types = types
            self.display_name = display_name
            self.optional = optional

    fake_io = SimpleNamespace(
        Custom=FakeCustom,
        MultiType=SimpleNamespace(Input=FakeMultiTypeInput),
    )
    module_name = "astrophoto.host.nodes.factory"
    package = sys.modules.get("astrophoto.host.nodes")
    previous_attribute = vars(package).get("factory") if package is not None else None
    previous = sys.modules.pop(module_name, None)
    monkeypatch.setitem(sys.modules, "comfy_api.latest", SimpleNamespace(io=fake_io))
    try:
        factory = importlib.import_module(module_name)
        required = factory._input(IMAGE, False)
        optional = factory._input(REFERENCE, False)
    finally:
        sys.modules.pop(module_name, None)
        if previous is not None:
            sys.modules[module_name] = previous
        if package is not None:
            if previous_attribute is None:
                vars(package).pop("factory", None)
            else:
                package.factory = previous_attribute

    assert required.id == "image" and required.optional is False
    assert optional.id == "reference" and optional.optional is True
    assert optional.display_name == "Reference"
    assert [item.io_type for item in optional.types] == ["ASTROPHOTO_IMAGE", "IMAGE_PATH"]


def test_optional_image_defaults_to_none_and_disconnect_invalidates_cache(tmp_path: Path) -> None:
    fixture = _fixture(tmp_path)
    generated = run_node_operation(fixture.source, fixture.results, 1, "1", {}, False)
    base = generated.resolve_output_port(SOURCE_IMAGE)
    reference = generated.resolve_output_port(SOURCE_REFERENCE)
    assert isinstance(base, PublishedNodeReference) and isinstance(reference, PublishedNodeReference)

    absent = run_node_operation(fixture.single, fixture.results, 1, "2", {"image": base}, False)
    assert fixture.seen[-1]["reference"] is None
    assert fixture.seen[-1]["gain"] is None
    assert fixture.seen[-1]["reference_size"] is None
    assert fixture.seen[-1]["gain_size"] is None
    np.testing.assert_array_equal(
        _read_output(fixture.results, _single_ref(absent), formal=True)[0],
        np.full((6, 8), 2.0, dtype=np.float32),
    )
    cached_absent = run_node_operation(fixture.single, fixture.results, 1, "2", {"image": base, "reference": None, "gain": None}, False)
    assert cached_absent == absent

    connected = run_node_operation(fixture.single, fixture.results, 1, "2", {"image": base, "reference": reference}, False)
    assert connected != absent
    assert fixture.seen[-1]["reference"] is not None
    assert fixture.seen[-1]["gain"] is None
    assert fixture.seen[-1]["reference_size"] == (8, 6)
    assert "reference" in receipt(fixture.single, fixture.results, connected, {"image": base, "reference": reference})["parents"]
    np.testing.assert_array_equal(
        _read_output(fixture.results, _single_ref(connected), formal=True)[0],
        np.full((6, 8), 7.0, dtype=np.float32),
    )
    assert run_node_operation(fixture.single, fixture.results, 1, "2", {"image": base, "reference": reference}, False) == connected

    gain_only = run_node_operation(fixture.single, fixture.results, 1, "2", {"image": base, "gain": reference}, False)
    assert gain_only != connected
    assert fixture.seen[-1]["reference"] is None
    assert fixture.seen[-1]["gain"] is not None
    assert fixture.seen[-1]["gain_size"] == (8, 6)
    np.testing.assert_array_equal(
        _read_output(fixture.results, _single_ref(gain_only), formal=True)[0],
        np.full((6, 8), 10.0, dtype=np.float32),
    )

    disconnected = run_node_operation(fixture.single, fixture.results, 1, "2", {"image": base}, False)
    assert disconnected != connected and disconnected != gain_only
    assert fixture.seen[-1]["reference"] is None
    assert fixture.seen[-1]["gain"] is None
    assert "reference" not in receipt(fixture.single, fixture.results, disconnected, {"image": base})["parents"]
    np.testing.assert_array_equal(
        _read_output(fixture.results, _single_ref(disconnected), formal=True)[0],
        np.full((6, 8), 2.0, dtype=np.float32),
    )


def test_optional_image_is_fixed_for_batch_preview_and_formal(tmp_path: Path) -> None:
    fixture = _fixture(tmp_path)
    generated = run_node_operation(fixture.source, fixture.results, 1, "1", {}, False)
    frames = generated.resolve_output_port(SOURCE_FRAMES)
    reference = generated.resolve_output_port(SOURCE_REFERENCE)
    assert isinstance(frames, tuple) and len(frames) == 2
    assert isinstance(reference, PublishedNodeReference)

    fixture.seen.clear()
    trial_absent = run_node_operation(
        fixture.batch,
        fixture.results,
        1,
        "3",
        {"image": frames, "astrophoto_frame": 1},
        True,
    )
    assert trial_absent.result_publication_kind == "preview"
    assert tuple(ref.output_port_identifier for ref in trial_absent.execution_result_references) == ("result.1",)
    assert fixture.seen[-1]["reference"] is None
    pixels, _ = _read_output(fixture.results, trial_absent.execution_result_references[0], formal=False)
    assert pixels.shape == (6, 8)
    np.testing.assert_array_equal(pixels, np.full((6, 8), 10.0, dtype=np.float32))
    assert fixture.results.read_result_metadata(trial_absent.execution_result_references[0]).member_frame_count == 2

    fixture.seen.clear()
    trial_reference = run_node_operation(
        fixture.batch,
        fixture.results,
        1,
        "3",
        {"image": frames, "reference": reference, "astrophoto_frame": 1},
        True,
    )
    assert trial_reference != trial_absent
    assert fixture.seen[-1]["reference"] is not None
    assert fixture.seen[-1]["reference_size"] == (8, 6)
    pixels, _ = _read_output(fixture.results, trial_reference.execution_result_references[0], formal=False)
    assert pixels.shape == (6, 8)
    np.testing.assert_array_equal(pixels, np.full((6, 8), 15.0, dtype=np.float32))

    fixture.seen.clear()
    trial_all = run_node_operation(fixture.batch, fixture.results, 1, "3", {"image": frames, "reference": reference}, True)
    assert tuple(ref.output_port_identifier for ref in trial_all.execution_result_references) == ("result.0", "result.1")
    assert len(fixture.seen) == 2
    assert fixture.seen[0]["reference"] is not None
    assert fixture.seen[0]["reference"] == fixture.seen[1]["reference"]
    assert fixture.seen[0]["image"] != fixture.seen[1]["image"]
    for ref, expected in zip(trial_all.execution_result_references, (6.0, 15.0), strict=True):
        pixels, _ = _read_output(fixture.results, ref, formal=False)
        assert pixels.shape == (6, 8)
        np.testing.assert_array_equal(pixels, np.full((6, 8), expected, dtype=np.float32))

    fixture.seen.clear()
    formal = run_node_operation(fixture.batch, fixture.results, 1, "3", {"image": frames, "reference": reference}, False)
    assert tuple(ref.output_port_identifier for ref in formal.execution_result_references) == ("result.0", "result.1")
    assert len(fixture.seen) == 2
    assert fixture.seen[0]["reference"] == fixture.seen[1]["reference"]
    assert fixture.seen[0]["reference_size"] == (8, 6)
    for ref, expected in zip(formal.execution_result_references, (6.0, 15.0), strict=True):
        pixels, _ = _read_output(fixture.results, ref, formal=True)
        assert pixels.shape == (6, 8)
        np.testing.assert_array_equal(pixels, np.full((6, 8), expected, dtype=np.float32))
    assert run_node_operation(fixture.batch, fixture.results, 1, "3", {"image": frames, "reference": reference}, False) == formal

    fixture.seen.clear()
    disconnected = run_node_operation(fixture.batch, fixture.results, 1, "3", {"image": frames}, False)
    assert disconnected != formal
    assert len(fixture.seen) == 2
    assert fixture.seen[0]["reference"] is None and fixture.seen[1]["reference"] is None
    for ref, expected in zip(disconnected.execution_result_references, (1.0, 10.0), strict=True):
        pixels, _ = _read_output(fixture.results, ref, formal=True)
        np.testing.assert_array_equal(pixels, np.full((6, 8), expected, dtype=np.float32))
