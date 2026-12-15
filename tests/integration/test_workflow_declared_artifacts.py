"""Read published science files through the original job, including replacement."""

import asyncio
from pathlib import Path
from uuid import uuid4

import numpy as np
import pytest
from astropy.io import fits

from astrophoto.core.errors import StorageError
from astrophoto.host.bootstrap import initialize_storage_runtime
from astrophoto.host.queue import HostQueue
from astrophoto.workflow.canvas.routes import canvas_routes
from astrophoto.workflow.execution.artifacts import task_artifacts
from astrophoto.workflow.execution.executor import execute_node
from astrophoto_software.test.bundle import TestBundle as Bundle
from tests.integration.test_canvas_direct import _agent, _host


def test_job_files_are_not_input_aliases_or_latest_pointers(tmp_path, monkeypatch):
    runtime = _host(tmp_path / "data")
    initialize_storage_runtime(runtime)
    canvas_routes(runtime)
    task = str(uuid4())
    source = tmp_path / "light.fit"
    fits.writeto(source, np.full((8, 12), .1, dtype="float32"))
    entries = {entry.node_id: entry for entry in Bundle.registrations}

    def execute(name, node, **inputs):
        return execute_node(entries[name], inputs, runtime.storage, node_id=node, metadata={"workflow": {"id": "demo"}},
                            checkpoint=lambda: None)

    async def run():
        product = execute("TestMultiplyPixels", "12", image=str(source), factor=3.)
        terminal = execute("TestResult", "15", image=product.values[0])
        outputs = {"12": product.ui, "15": terminal.ui}

        async def job(self, identifier):
            return {"id": task, "status": "completed", "outputs": outputs}

        monkeypatch.setattr(HostQueue, "job", job)
        async with _agent(runtime) as call:
            status = (await call("workflow_status", task_id=task)).data
            artifact = task + ":0"
            assert status["outputs"] == [dict(node_id="12", port="result", artifact_id=artifact, media_type="fits")]
            original = (await call("artifact_get", artifact_id=artifact)).data
            assert original["availability"] == "available"
            path = Path(original["metadata"]["path"])
            assert path.is_relative_to(runtime.storage.node_results.root) and path.name == "image.fit"
            pixels = fits.getdata(path)
            assert pixels.shape == (8, 12)
            np.testing.assert_allclose(pixels, .3, rtol=1e-6)
            assert (await call("artifact_get", artifact_id=task + ":1")).is_error
            assert (await call("artifact_get", artifact_id=str(uuid4()) + ":0")).is_error
            descriptor, = product.ui["astrophoto_execution"]
            for key, value in [("run_id", "../preview"), ("port", "../result"), ("filename", str(source)),
                               ("scope", "wf-demo/node-15"), ("fingerprint", [False] * 5)]:
                malformed = {**descriptor, key: value}
                with pytest.raises(StorageError) as invalid:
                    task_artifacts(task, {"12": {"astrophoto_execution": [malformed]}})
                assert invalid.value.code == "INVALID_RESPONSE"
            descriptor["fingerprint"][0] += 1
            assert (await call("artifact_get", artifact_id=artifact)).data["availability"] == "missing"
            descriptor["fingerprint"][0] -= 1
            execute("TestMultiplyPixels", "12", image=str(source), factor=5.)
            missing = (await call("artifact_get", artifact_id=artifact)).data
            assert missing == dict(availability="missing", metadata=status["outputs"][0])

    try:
        asyncio.run(run())
    finally:
        runtime.storage.close()
