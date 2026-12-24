"""Host-independent contract and real FITS round trips for the development bundle."""

import json
from dataclasses import replace
from pathlib import Path

import pytest
from tests.support.nodes.examples import examples, frames, image, read, result, source, transform

from astrophoto.core.config.system import RuntimeCacheSettings
from astrophoto.nodes import Batch, Input, NodeDefinition, Output, Parameter, Preview, Text, register
from astrophoto.nodes.declarations.locales import export_locales
from astrophoto.services.nodes.cache import CanvasCacheNodeRecord, CanvasCacheSnapshotRecord, CanvasResultCache
from astrophoto.services.nodes.execution import PublishedNodeExecutionResult, run_node_operation
from astrophoto.services.nodes.results import PublishedNodeReference

entries = register(examples)


@pytest.mark.parametrize("field", ["inputs", "parameters"])
def test_view_widget_name_is_reserved(field):
    declaration = transform.inputs[0] if field == "inputs" else transform.parameters[0]
    with pytest.raises(ValueError, match="^astrophoto_view$"):
        replace(transform, **{field: (replace(declaration, id="astrophoto_view"),)})


def test_registration_and_translations(tmp_path):
    assert len(entries) == 3
    assert entries[1].inputs[0].kind == "image"
    assert entries[2].inputs[0].kind == entries[2].outputs[0].kind == "sequence"
    labels = json.loads((Path(__file__).parents[3] / "locales/zh/nodeDefs.json").read_text(encoding="utf-8"))
    target = tmp_path / "nodeDefs.json"
    target.write_text('{"Existing": {}}', encoding="utf-8")
    export_locales(target, examples)
    generated = json.loads(target.read_text(encoding="utf-8"))
    assert generated["Existing"] == {}
    for entry in entries:
        assert generated[entry.node.node_id] == entry.locale()
        assert entry.node.node_id not in labels
    label = Text("Test", "Test")
    with pytest.raises(ValueError):
        register(examples, examples)
    with pytest.raises(ValueError):
        replace(source, outputs=(image, image))
    with pytest.raises(ValueError):
        replace(transform, components=(Preview(image),))
    with pytest.raises(ValueError):
        replace(transform, execution=Batch(Input.image("missing", label=label)))
    with pytest.raises(ValueError):
        Parameter.float("bad", label=label, default=11, max=10)
    with pytest.raises(ValueError):
        Parameter.choice("bad", label=label, default="a", options=("b",))
    second = Input.image("reference", label=label)
    twin = replace(transform, inputs=(*transform.inputs, second), outputs=(result, Output.image("extra", label=label)))
    assert register(replace(examples, nodes=(twin,)))[1].inputs[1] is second


@pytest.fixture
def results(tmp_path):
    cache = CanvasResultCache(tmp_path, RuntimeCacheSettings(minimum_free_bytes=0))
    cache.start_canvas_cache(frozenset(e.node.node_id for e in entries))
    cache.sync_canvas_cache(
        CanvasCacheSnapshotRecord(
            canvas="SDK",
            nodes=[CanvasCacheNodeRecord(id=str(i), name="Test", type=e.node.node_id) for i, e in enumerate((*entries, entries[1]), 1)],
        )
    )
    yield cache.node_result_store
    cache.close_canvas_cache()


def test_trial_chain_formal_reuse_and_batch(results):
    def run(i: int, preview: bool = True, **kwargs: object) -> PublishedNodeExecutionResult:
        return run_node_operation(entries[1 if i == 4 else i - 1], results, 1, str(i), kwargs, preview)

    trial = run(1)
    first = run(2, image=trial.resolve_output_port(image))
    second = run(4, image=first.resolve_output_port(result))
    with results.acquire_result_path(second.resolve_output_port(result), is_formal_lease=False) as path:
        pixels, header = read(path)
        assert pixels.shape == (32, 32)
        assert header["ROWORDER"] == "TOP-DOWN"
    with pytest.raises(RuntimeError):
        run(2, False, image=trial.resolve_output_port(image))
    full = run(1, False)
    assert run_node_operation(entries[0], results, 1, "1", {}, True) == full
    processed = run(2, False, image=full.resolve_output_port(image))
    assert run_node_operation(entries[1], results, 1, "2", {"image": full.resolve_output_port(image)}, True) == processed
    other = run(2, image=full.resolve_output_port(image), factor=3)
    with results.acquire_result_path(other.resolve_output_port(result), is_formal_lease=False) as path:
        assert read(path)[0].shape == (32, 32)
    with results.acquire_result_path(processed.resolve_output_port(result)) as path:
        assert read(path)[0].shape == (32, 32)
    batch = run(3, False, image=full.resolve_output_port(frames))
    members = batch.resolve_output_port(entries[2].outputs[0])
    assert isinstance(members, tuple) and len(members) == 2
    for i, ref in enumerate(members):
        with results.acquire_result_path(ref) as path:
            assert read(path)[0][0, 0] == (2 + i) * 2
    full_image = full.resolve_output_port(image)
    assert isinstance(full_image, PublishedNodeReference)
    with pytest.raises(ValueError, match="canvas"):
        run(2, image=replace(full_image, target_canvas_identifier=99))


def test_trial_and_formal_execute_independently_on_same_grid(results):
    full = run_node_operation(entries[0], results, 1, "1", {}, False)
    params = {"image": full.resolve_output_port(image)}
    calls = []
    transform_entry = entries[1]

    def recorded(ctx):
        calls.append(ctx[transform.inputs[0]])
        transform.backend(ctx)

    entry = replace(transform_entry, node=replace(transform, backend=recorded))
    trial = run_node_operation(entry, results, 1, "2", params, True)
    formal = run_node_operation(entry, results, 1, "2", params, False)
    assert trial.result_publication_kind == "preview" and formal.result_publication_kind == "output"
    with results.acquire_result_path(full.resolve_output_port(image)) as path:
        assert calls == [path, path]
    with (
        results.acquire_result_path(trial.execution_result_references[0], is_formal_lease=False) as first,
        results.acquire_result_path(formal.execution_result_references[0]) as second,
    ):
        a, a_header = read(first)
        b, b_header = read(second)
        assert a.shape == b.shape == (32, 32)
        assert (a == b).all()
        for key in ("BITPIX", "NAXIS1", "NAXIS2", "ROWORDER"):
            assert a_header[key] == b_header[key]
    assert run_node_operation(entry, results, 1, "2", params, True) == formal
    assert len(calls) == 2


def test_failed_batch_keeps_complete_generation(results):
    full = run_node_operation(entries[0], results, 1, "1", {}, False)
    params = {"image": full.resolve_output_port(frames)}
    good = run_node_operation(entries[2], results, 1, "3", params, False)
    count = 0

    def fail(ctx):
        nonlocal count
        count += 1
        if count == 2:
            raise RuntimeError("second member")
        transform.backend(ctx)

    entry = replace(entries[2], node=replace(entries[2].node, backend=fail))
    with pytest.raises(RuntimeError, match="second member"):
        run_node_operation(entry, results, 1, "3", dict(params, factor=3), False)
    assert run_node_operation(entries[2], results, 1, "3", params, False) == good


def test_trial_invalidated_when_reused_formal_disappears(results):
    full = run_node_operation(entries[0], results, 1, "1", {}, False)
    stamp = results.calculate_input_fingerprint(1, "1", "preview", (2,), registered_node_type=source.node_id)
    with results.acquire_result_path(full.resolve_output_port(image)) as path:
        pass
    path.unlink()
    assert results.calculate_input_fingerprint(1, "1", "preview", (2,), registered_node_type=source.node_id) != stamp
    assert run_node_operation(entries[0], results, 1, "1", {}, True).result_publication_kind == "preview"


def test_readonly_resource_preview_can_only_reuse_formal_image_result(results):
    with pytest.raises(ValueError, match="Run the upstream"):
        run_node_operation(entries[0], results, 1, "1", {}, True, is_readonly_execution=True)
    assert results.used_cache_bytes == 0
    formal = run_node_operation(entries[0], results, 1, "1", {}, False)
    assert run_node_operation(entries[0], results, 1, "1", {}, True, is_readonly_execution=True) == formal


def test_queued_source_cannot_replace_another_type(tmp_path):
    cache = CanvasResultCache(tmp_path, RuntimeCacheSettings(minimum_free_bytes=0))
    cache.start_canvas_cache(frozenset(e.node.node_id for e in entries))

    def sync(first: NodeDefinition) -> int | None:
        return cache.sync_canvas_cache(
            CanvasCacheSnapshotRecord(
                canvas="SDK",
                nodes=[
                    CanvasCacheNodeRecord(id="1", name="Same", type=first.node_id),
                    CanvasCacheNodeRecord(id="2", name="Source", type=source.node_id),
                ],
            )
        ).scope_canvas_identifier

    try:
        assert sync(source) == sync(transform) == 1
        results = cache.node_result_store
        original = run_node_operation(entries[0], results, 1, "2", {}, False)
        inputs = {"image": original.resolve_output_port(image)}
        current = run_node_operation(entries[1], results, 1, "1", inputs, False)
        used = results.used_cache_bytes
        with pytest.raises(RuntimeError, match="type changed"):
            run_node_operation(entries[0], results, 1, "1", {}, False)
        with pytest.raises(RuntimeError, match="type changed"):
            with results.begin_result_stage(1, "1", "output", (), 0, registered_node_type=source.node_id):
                pytest.fail("Stale writer admitted")
        assert results.used_cache_bytes == used
        assert run_node_operation(entries[1], results, 1, "1", inputs, False) == current
        assert not list(cache.cache_storage_root.rglob("temp"))
    finally:
        cache.close_canvas_cache()


def test_source_reclaims_only_idle_trial_at_publish(results):
    trial = run_node_operation(entries[0], results, 1, "1", {}, True)
    # Three 32x32 float FITS files, one header and two data blocks each.
    limit = 3 * 3 * 2880
    results.runtime_cache_settings = RuntimeCacheSettings(cache_limit_bytes=limit, minimum_free_bytes=0)
    with results.acquire_result_path(trial.resolve_output_port(image), is_formal_lease=False) as path:
        with pytest.raises(OSError, match="Insufficient"):
            run_node_operation(entries[0], results, 1, "1", {}, False)
        assert path.is_file()
    full = run_node_operation(entries[0], results, 1, "1", {}, False)
    assert full.result_publication_kind == "output"
    assert not path.exists()
    assert results.used_cache_bytes == limit
