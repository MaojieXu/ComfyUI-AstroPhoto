import asyncio
from base64 import b64decode
from io import BytesIO
from threading import Event
from time import monotonic

import numpy as np
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from astropy.io import fits
from PIL import Image


def test_declared_candidate_path(extension, tmp_path):
    from importlib import import_module

    package = extension.module.__name__
    api = import_module(f"{package}.astrophoto.api.routes")
    boot = import_module(f"{package}.astrophoto.host.bootstrap")
    definition = import_module(f"{package}.astrophoto.workflow.node_definition")
    preview = import_module(f"{package}.astrophoto.workflow.preview.candidates")

    def formal_backend(**_inputs):
        raise AssertionError("A preview must never dispatch to the formal backend")

    candidate_files = []
    in_candidate, disconnected = Event(), Event()

    def candidate(source, output, checkpoint, *, strength):
        checkpoint()
        candidate_files.append(output)
        fits.writeto(output, fits.getdata(source) * strength)
        if strength == 0:
            raise preview.StorageError("INVALID_REQUEST", "Invalid test stretch")
        if strength < 0:
            in_candidate.set()
            end = monotonic() + 3
            try:
                while monotonic() < end:
                    checkpoint()
                    disconnected.wait(0.01)
            except preview.StorageError as exc:
                if exc.code == "OPERATION_CANCELLED":
                    disconnected.set()
                raise

    name = definition.LocalizedText("Stretch", "拉伸")
    fields = {
        "display_name": name,
        "description": name,
        "category": "Test",
        "inputs": (definition.Input("frame", "IMAGE_PATH"),),
        "parameters": (definition.Input("strength", "Float"),),
        "backend": formal_backend,
    }
    active = definition.NodeDefinition(
        node_id="CandidateStretch", **fields,
        preview=definition.PreviewConfig("parameter_change", source_input="frame", candidate=candidate),
    )
    inactive = definition.NodeDefinition(
        node_id="MetadataOnly", **fields, preview=definition.PreviewConfig("parameter_change"),
    )

    runtime = boot.bootstrap(lambda: True, boot.AppConfig("test", "0.0.1", tmp_path / "data"))
    runtime.preview_candidates = preview.registered_candidates((active.load(), inactive.load()))
    runtime.trusted_local = True
    app = web.Application()
    routes = web.RouteTableDef()
    api.register_routes(routes, runtime)
    app.add_routes(routes)
    source = tmp_path / "source.fit"
    fits.writeto(source, np.linspace(0.1, 0.8, 64, dtype=np.float32).reshape(8, 8))
    original = source.read_bytes()
    headers = {"X-AstroPhoto-Local": "1"}
    path = api.BASE + "/previews/nodes"
    request = {"image_path": str(source), "display_factor": 2, "display_linked": True,
               "parameters": {"strength": 2.0}}

    async def exercise():
        async with TestClient(TestServer(app)) as client:
            assert (await client.get(path)).status == 403
            listing = await (await client.get(path, headers=headers)).json()
            assert listing["nodes"] == [{"node_type": active.node_id, "trigger": "parameter_change",
                                         "source_input": "frame", "parameters": ["strength"]}]
            boot.initialize_storage_runtime(runtime)
            for node in ("MetadataOnly", "Nonexistent"):
                reply = await client.post(f"{path}/{node}", headers=headers, json=request)
                assert reply.status == 404
            run = f"{path}/{active.node_id}"
            reply = await client.post(run, headers=headers, json={**request, "parameters": {"unexpected": 2}})
            assert reply.status == 422
            reply = await client.post(run, headers=headers, json={**request, "display_factor": True})
            assert reply.status == 422
            reply = await client.post(run, headers=headers, json={**request, "display_linked": "true"})
            assert reply.status == 422
            with runtime.storage.formal_processing:
                reply = await client.post(run, headers=headers, json=request)
                assert reply.status == 423
            assert candidate_files == []
            reply = await client.post(run, headers=headers, json=request)
            assert reply.status == 200, await reply.text()
            result = await reply.json()
            with Image.open(BytesIO(b64decode(result["before_png"]))) as before:
                with Image.open(BytesIO(b64decode(result["after_png"]))) as after:
                    assert before.size == after.size == (4, 4)
                    assert before.tobytes() != after.tobytes()
            reply = await client.post(run, headers=headers, json={**request, "parameters": {"strength": 0}})
            assert reply.status == 422
            assert (await reply.json())["error"]["code"] == "INVALID_REQUEST"
            pending = asyncio.create_task(client.post(
                run, headers=headers, json={**request, "parameters": {"strength": -1}},
            ))
            assert await asyncio.to_thread(in_candidate.wait, 3)
            pending.cancel()
            await asyncio.gather(pending, return_exceptions=True)
            await client.session.close()
            assert await asyncio.to_thread(disconnected.wait, 3)
            lock = runtime.storage.formal_processing
            assert await asyncio.to_thread(lock.acquire, True, 3)
            lock.release()

    try:
        asyncio.run(exercise())
        assert len(candidate_files) == 3
        assert all(not file.parent.exists() for file in candidate_files)
        assert source.read_bytes() == original
    finally:
        runtime.lifecycle.close()
        runtime.runlog.close()
