"""Check frame attribution, policy selection and cancellation of directory transforms."""

import json
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from astropy.io import fits

from astrophoto.core.errors import StorageError
from astrophoto.storage.node_results import NodeResultStore
from astrophoto.workflow import Batch, SoftwareBundle
from astrophoto.workflow.execution.batch import FrameFailure
from astrophoto.workflow.execution.executor import execute_node
from astrophoto_software.test.nodes import multiply


@pytest.fixture
def batch(tmp_path):
    folder = tmp_path / "source"
    folder.mkdir()
    for i in range(3):
        fits.writeto(folder / f"{i}.fit", np.ones((2, 2), dtype="float32") * i)
    storage = SimpleNamespace(node_results=NodeResultStore(tmp_path))

    def call(node=multiply.NODE, mode="stop"):
        from astrophoto_software.test.bundle import TestBundle

        _, entry = SoftwareBundle("test", (node,), TestBundle.get_env).registrations
        return execute_node(entry, {"image": str(folder), "on_error": mode}, storage, node_id="2",
                            metadata={"workflow": {"id": "demo"}}, checkpoint=lambda: None)

    return folder, call


def test_skip_and_stop_use_only_identified_successes(batch):
    folder, call = batch
    (folder / "1.fit").write_bytes(b"not fits")
    with pytest.raises(StorageError, match="1.fit"):
        call()
    partial = call(mode="skip")
    result = Path(partial.values[0])
    assert sorted(p.name for p in result.iterdir()) == ["0.fit", "2.fit"]
    np.testing.assert_array_equal(fits.getdata(result / "2.fit"), np.full((2, 2), 4))
    failures = json.loads((result.parent / "failures.json").read_text())["failures"]
    assert failures == partial.ui["astrophoto_batch_failures"]
    assert [item["filename"] for item in failures] == ["1.fit"]
    (folder / "1.fit").unlink()
    success = call()
    assert success.ui.keys() == partial.ui.keys()
    assert success.ui["astrophoto_batch_failures"] == []
    assert partial.ui["astrophoto_batch_status"] == ["partial"]
    assert success.ui["astrophoto_batch_status"] == ["succeeded"]


@pytest.mark.parametrize("failure", [OSError("session disconnected"), ValueError("invalid setting"), StorageError("OPERATION_CANCELLED")])
def test_skip_cannot_hide_task_failure(batch, failure):
    _, call = batch
    previous = Path(call().values[0])
    calls = []

    def perform(ctx):
        calls.append(ctx[multiply.image])
        if len(calls) == 2:
            raise failure
        multiply.NODE.backend(ctx)

    with pytest.raises(StorageError, match=str(failure)):
        call(replace(multiply.NODE, backend=perform), mode="skip")
    assert len(calls) == 2
    assert previous.is_dir()


def test_native_policy_and_no_fallback(batch):
    _, call = batch
    modes = []

    def native(ctx):
        modes.append(ctx.on_error)
        raise OSError("session disconnected")

    node = replace(multiply.NODE, execution=Batch(multiply.image, native=native))
    with pytest.raises(StorageError, match="invalid batch mode"):
        call(node, "skip")
    with pytest.raises(StorageError, match="session disconnected"):
        call(node)
    assert modes == ["stop"]
    fallback = replace(node, execution=replace(node.execution, supports_native=lambda ctx: False))
    assert Path(call(fallback).values[0]).is_dir()
    assert modes == ["stop"]


@pytest.mark.parametrize("bad", ["duplicate", "unknown", "missing", "all", None])
def test_native_partial_receipt_requires_exact_frame_set(batch, bad):
    _, call = batch

    def native(ctx):
        assert ctx.on_error == "skip"
        for name in ("0.fit", "2.fit"):
            if bad == "missing" and name == "2.fit":
                continue
            fits.writeto(Path(ctx.output_path(multiply.result)) / name, np.ones((2, 2)))
        names = {"duplicate": ["1.fit", "1.fit"], "unknown": ["bad.fit"], "all": ["0.fit", "1.fit", "2.fit"]}
        return [FrameFailure(name, "read", "bad input") for name in names.get(bad, ["1.fit"])]

    node = replace(multiply.NODE, execution=Batch(multiply.image, native=native, native_reports_frames=True))
    if bad:
        with pytest.raises(StorageError):
            call(node, "skip")
    else:
        assert call(node, "skip").ui["astrophoto_batch_status"] == ["partial"]


def test_native_runs_once_and_empty_input_never_starts(batch):
    folder, call = batch
    calls = []

    def native(ctx):
        calls.append(ctx[multiply.factor])
        for path in Path(ctx[multiply.image]).iterdir():
            fits.writeto(Path(ctx.output_path(multiply.result)) / path.name, fits.getdata(path) * ctx[multiply.factor])

    node = replace(multiply.NODE, execution=Batch(multiply.image, native=native))
    result = call(node)
    assert calls == [2]
    np.testing.assert_array_equal(fits.getdata(Path(result.values[0]) / "2.fit"), 4)
    for path in folder.iterdir():
        path.unlink()
    with pytest.raises(StorageError, match="no FITS"):
        call(node)
    assert calls == [2]
