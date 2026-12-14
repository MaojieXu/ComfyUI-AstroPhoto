"""Exercise the formal output boundary independently of an external processor."""

import json
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import numpy as np
import pytest
from astropy.io import fits

from astrophoto.core.errors import StorageError
from astrophoto.storage.node_results import NodeResultStore
from astrophoto.workflow import Input, NodeDefinition, Output, Parameter, SoftwareBundle
from astrophoto.workflow.execution.executor import execute_node
from astrophoto.workflow.results import begin_prompt, end_prompt


@pytest.fixture
def runtime(tmp_path):
    return SimpleNamespace(node_results=NodeResultStore(tmp_path), owner=str(uuid4()))


def run(runtime, node, *, provider=None, checkpoint=lambda: None, **values):
    entry, = SoftwareBundle("demo", (node,), provider).registrations
    return execute_node(entry, {"astrophoto_result_scope": runtime.owner, **values}, runtime,
                        node_id="12", metadata=None, checkpoint=checkpoint)


image = Output("result", "IMAGE_PATH", generated=True)


def produce(ctx):
    fits.writeto(ctx.output_path(image), np.ones((2, 2), dtype=np.float32))


normal = NodeDefinition(node_id="Write", backend=produce, outputs=(image,))


def test_late_environment_cannot_replace_newer_execution(runtime):
    published = []

    def load():
        published.append(Path(run(runtime, normal).values[0]))
        return object()

    with pytest.raises(StorageError) as error:
        run(runtime, normal, provider=load)
    assert error.value.code == "OPERATION_CANCELLED"
    check_current(published[0])


def check_current(path):
    directory = path.parents[1]
    execution = directory.parent.parent
    assert json.loads((execution / "current/ref.json").read_text())["run_id"] == directory.name
    assert list(directory.parent.iterdir()) == [directory]
    assert not list(execution.parent.glob("working-*"))
    np.testing.assert_array_equal(fits.getdata(path), np.ones((2, 2)))


@pytest.mark.parametrize("invalid", ["missing", "corrupt", "empty", "subdirectory", "temporary"])
def test_invalid_mixed_outputs_preserve_current(runtime, invalid, tmp_path):
    previous = Path(run(runtime, normal).values[0])
    external = tmp_path / "existing.fit"
    external.write_bytes(previous.read_bytes())
    folder = Output("frames", "FOLDER_PATH", generated=True)
    reference = Output("existing", "IMAGE_PATH")

    def broken(ctx):
        produce(ctx)
        if invalid == "temporary":
            return ctx.output_path(image)
        dest = Path(ctx.output_path(folder))
        if invalid == "missing":
            dest.rmdir()
        if invalid == "corrupt":
            (dest / "frame.fit").write_bytes(b"unreadable FITS")
        if invalid == "subdirectory":
            (dest / "empty").mkdir()
        return str(external)

    outputs = (image, reference) if invalid == "temporary" else (image, folder, reference)

    with pytest.raises(StorageError) as error:
        run(runtime, NodeDefinition(node_id="Mixed", backend=broken, outputs=outputs))
    assert error.value.code == {
        "missing": "OUTPUT_NOT_FOUND", "corrupt": "FITS_INVALID", "empty": "OUTPUT_NOT_FOUND",
        "subdirectory": "INVALID_RESPONSE", "temporary": "INVALID_RESPONSE",
    }[invalid]
    check_current(previous)


def test_mixed_output_order_conditional_slot_and_existing_path(runtime, tmp_path):
    source = tmp_path / "external.fit"
    fits.writeto(source, np.ones((2, 2)))
    score = Output("score", "Float")
    disabled = Output("off", "IMAGE_PATH", generated=True, enabled_when=lambda ctx: False)
    external = Output("existing", "IMAGE_PATH")

    def process(ctx):
        produce(ctx)
        return {external: str(source), score: 0.5}

    values = run(runtime, NodeDefinition(node_id="Mixed", backend=process, outputs=(score, image, disabled, external))).values
    assert values == (0.5, values[1], None, str(source))
    check_current(Path(values[1]))


@pytest.mark.parametrize("value", [float("nan"), float("inf")])
def test_nonfinite_result_does_not_replace_current(runtime, value):
    previous = Path(run(runtime, normal).values[0])

    def measure(ctx):
        produce(ctx)
        return value

    node = NodeDefinition(node_id="Measurement", is_output_node=True, backend=measure, outputs=(image, Output("score", "Float")))
    with pytest.raises(StorageError, match="nonfinite output score"):
        run(runtime, node)
    check_current(previous)


def test_forwarded_result_is_pinned_before_same_scope_replacement(runtime):
    previous = Path(run(runtime, normal).values[0])
    reference = Output("existing", "IMAGE_PATH")

    def forward(ctx):
        produce(ctx)
        return str(previous)

    mixed = NodeDefinition(node_id="Mixed", backend=forward, outputs=(image, reference))
    with pytest.raises(StorageError, match="outside a prompt"):
        run(runtime, mixed)
    check_current(previous)
    begin_prompt("next")
    try:
        fresh, old = run(runtime, mixed).values
        assert Path(old) == previous
        assert Path(old).read_bytes() == Path(fresh).read_bytes()
    finally:
        end_prompt("next")
    assert not previous.exists()
    check_current(Path(fresh))


def test_prompt_and_independent_readers_hold_previous_version(runtime):
    store = runtime.node_results
    begin_prompt("p")
    try:
        old = Path(run(runtime, normal).values[0])
        with store.read_execution(old):
            new = Path(run(runtime, normal).values[0])
            end_prompt("p")
            assert old.read_bytes() and new.is_file()
        assert not old.exists()
        check_current(new)
        with store.read_execution(new):
            with pytest.raises(StorageError, match="active node"):
                store.for_scope(runtime.owner).clear()
            store.retire(runtime.owner)
            assert new.read_bytes()
        assert not new.exists()
    finally:
        end_prompt("p")


def test_cancel_during_windows_pointer_retry(runtime, monkeypatch):
    import os

    old = Path(run(runtime, normal).values[0])
    original = os.replace
    attempts = []

    def replace_file(src, dst):
        if Path(dst).parent.name == "current":
            attempts.append(dst)
            if len(attempts) == 1:
                exc = PermissionError("file in use")
                exc.winerror = 32
                raise exc
        return original(src, dst)

    def checkpoint():
        if attempts:
            raise StorageError("OPERATION_CANCELLED")

    monkeypatch.setattr(os, "replace", replace_file)
    with pytest.raises(StorageError, match="OPERATION_CANCELLED"):
        run(runtime, normal, checkpoint=checkpoint)
    assert len(attempts) == 1
    check_current(old)


@pytest.mark.parametrize("inputs", [{}, {"x": 1, "gain": True}, {"x": 1, "gain": float("nan")}, {"x": 1, "gain": 3}])
def test_invalid_input_does_not_invoke_backend(runtime, inputs):
    node = NodeDefinition(node_id="Bounds", inputs=(Input("x", "Int"),),
                          parameters=(Parameter("gain", "Float", 1, min=0, max=2),), backend=lambda ctx: pytest.fail())
    with pytest.raises(StorageError) as error:
        run(runtime, node, **inputs)
    assert error.value.code == "INVALID_REQUEST"
    assert error.value.diagnostic.stage == "resolve_inputs"
