import asyncio
from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path

import numpy as np
from astropy.io import fits
from numpy.typing import NDArray
from tests.support.application import INSTANCE, LOCAL, RUNTIME
from tests.support.http import client_for

from astrophoto.api.registry import build_routes
from astrophoto.api.router import BASE
from astrophoto.app import Application
from astrophoto.core.config import RuntimeAppSettings
from astrophoto.core.config.system import RuntimeCacheSettings, RuntimeSystemSettings
from astrophoto.services import Services
from astrophoto.services.nodes.cache import CacheNode, CanvasSnapshot
from astrophoto.services.nodes.results import Kind, NodeResult, NodeResults, ResultInfo

_PATH = "/nodes/render"
_write_fits: Callable[[Path, NDArray[np.float32]], None] = fits.writeto


def _publish(results: NodeResults, canvas: int, kind: Kind, data: NDArray[np.float32], info: ResultInfo | None = None) -> NodeResult:
    """Publish a renderable fixture to the node result store."""
    info = ResultInfo() if info is None else info
    with results.begin(canvas, "1", kind, (), 0, node_type="Registered") as run:
        _write_fits(run.work.allocate_output_file_path("image.2", "result.fits"), data)
        run.metadata["image.2"] = info
    return run.ref("image.2")


def test_node_render_exact_preview_and_formal_baseline(tmp_path: Path) -> None:
    async def exercise() -> None:
        """Compare preview pixels and formal output in the same library."""
        settings = RuntimeAppSettings(
            data_home=tmp_path, runtime_system_settings=RuntimeSystemSettings(cache=RuntimeCacheSettings(minimum_free_bytes=0))
        )
        app = Application[Services](settings, trusted_local=True)
        app.node_types = frozenset({"Registered"})
        await app.start()
        try:
            cache = app.node_cache
            scope = cache.sync(CanvasSnapshot(canvas="Render", nodes=[CacheNode(id="1", name="Image", type="Registered")]))
            assert scope.canvas_id is not None
            canvas = scope.canvas_id
            data = np.arange(1200 * 600, dtype=np.float32).reshape(600, 1200)
            baseline = _publish(cache.results, canvas, "output", np.stack([data, data, data]))
            source = _publish(
                cache.results, canvas, "preview", data, ResultInfo(original_size=(1200, 600), placement=(3, 5, 1200, 600), frame_count=3)
            )
            instance = app.storage.library_instance_identifier
            assert instance is not None
            headers = {**LOCAL, "Sec-Fetch-Site": "same-origin", RUNTIME: app.runtime.runtime_id, INSTANCE: instance}
            payload = {"source": asdict(source), "baseline": asdict(baseline), "mode": "normal", "linked": True}
            async with client_for(*build_routes(app, groups=("canvas_cache",)), runtime=app.runtime) as http:
                async with http.post(BASE + _PATH, headers=headers, json=payload) as response:
                    assert response.status == 200, await response.text()
                    assert response.headers["Content-Type"] == "application/octet-stream"
                    assert response.headers["Cache-Control"] == "no-store"
                    assert response.headers[RUNTIME] == app.runtime.runtime_id
                    assert response.headers["X-AstroPhoto-Width"] == "1200"
                    assert response.headers["X-AstroPhoto-Height"] == "600"
                    assert response.headers["X-AstroPhoto-Channels"] == "1"
                    assert response.headers["X-AstroPhoto-Original-Width"] == "1200"
                    assert response.headers["X-AstroPhoto-Original-Height"] == "600"
                    assert response.headers["X-AstroPhoto-Placement"] == "3,5,1200,600"
                    assert response.headers["X-AstroPhoto-Independent"] == "1"
                    assert "X-AstroPhoto-Frame-Count" not in response.headers
                    body = await response.read()
                    assert response.headers["X-AstroPhoto-Pixel-Format"] == "uint16le"
                    assert len(body) == 1200 * 600 * 2
                    image = np.frombuffer(body, dtype="<u2").reshape(600, 1200)
                    assert image[0, 0] > image[-1, 0]

                mono_payload = {"source": asdict(source), "mode": "none", "linked": True}
                async with http.post(BASE + _PATH, headers=headers, json=mono_payload) as response:
                    assert response.status == 200, await response.text()
                    assert response.headers["Content-Type"] == "application/octet-stream"
                    assert response.headers["X-AstroPhoto-Width"] == "1200"
                    assert response.headers["X-AstroPhoto-Height"] == "600"
                    assert response.headers["X-AstroPhoto-Channels"] == "1"
                    assert response.headers["X-AstroPhoto-Original-Width"] == "1200"
                    assert response.headers["X-AstroPhoto-Original-Height"] == "600"
                    assert response.headers["X-AstroPhoto-Placement"] == "3,5,1200,600"
                    assert response.headers["X-AstroPhoto-Independent"] == "0"
                    body = await response.read()
                    assert response.headers["X-AstroPhoto-Pixel-Format"] == "uint16le"
                    assert len(body) == 1200 * 600 * 2
                    image = np.frombuffer(body, dtype="<u2").reshape(600, 1200)
                    np.testing.assert_array_equal(image[0], 65535)
                    assert image[-1, 0] == 0
                    np.testing.assert_array_equal(image[-1, 1:], 65535)

                formal_payload = {"source": asdict(baseline), "mode": "none", "linked": False}
                async with http.post(BASE + _PATH, headers=headers, json=formal_payload) as response:
                    assert response.status == 200, await response.text()
                    assert response.headers["Content-Type"] == "application/octet-stream"
                    assert response.headers["X-AstroPhoto-Width"] == "1200"
                    assert response.headers["X-AstroPhoto-Height"] == "600"
                    assert response.headers["X-AstroPhoto-Channels"] == "3"
                    assert response.headers["X-AstroPhoto-Independent"] == "0"
                    assert response.headers["X-AstroPhoto-Original-Width"] == "1200"
                    assert response.headers["X-AstroPhoto-Original-Height"] == "600"
                    assert "X-AstroPhoto-Placement" not in response.headers
                    body = await response.read()
                    assert response.headers["X-AstroPhoto-Pixel-Format"] == "uint16le"
                    assert len(body) == 1200 * 600 * 2 * 3
                    image = np.frombuffer(body, dtype="<u2").reshape(600, 1200, 3)
                    np.testing.assert_array_equal(image[0, 0], [65535, 65535, 65535])
                    np.testing.assert_array_equal(image[-1, 0], [0, 0, 0])
                    np.testing.assert_array_equal(image[-1, 1], [65535, 65535, 65535])
                    np.testing.assert_array_equal(image[:, :, 0], image[:, :, 1])
                    np.testing.assert_array_equal(image[:, :, 0], image[:, :, 2])

                for path, target, body, status, code in [
                    (_PATH, {**headers, "Sec-Fetch-Site": "cross-site"}, payload, 403, "UNAUTHORIZED_LIBRARY_OPERATION"),
                    (_PATH, {**headers, "X-AstroPhoto-Agent": "1"}, payload, 403, "UNAUTHORIZED_LIBRARY_OPERATION"),
                    (_PATH, {**headers, RUNTIME: "other"}, payload, 409, "TARGET_INSTANCE_MISMATCH"),
                    (_PATH, {**headers, INSTANCE: "other"}, payload, 409, "TARGET_INSTANCE_MISMATCH"),
                    (_PATH, {**LOCAL, "Sec-Fetch-Site": "same-origin"}, payload, 422, "INVALID_REQUEST"),
                    (_PATH + "?edge=2", headers, payload, 422, "INVALID_REQUEST"),
                    (_PATH, headers, {**payload, "linked": 1}, 422, "INVALID_REQUEST"),
                    (_PATH, headers, {**payload, "baseline": {**asdict(baseline), "canvas_id": canvas + 1}}, 422, "INVALID_REQUEST"),
                    (_PATH, headers, {**payload, "source": {**asdict(source), "port": "image.0"}}, 404, "RESOURCE_NOT_FOUND"),
                    (_PATH, headers, {**payload, "baseline": {**asdict(baseline), "port": "missing"}}, 404, "RESOURCE_NOT_FOUND"),
                ]:
                    async with http.post(BASE + path, headers=target, json=body) as response:
                        assert response.status == status, await response.text()
                        assert response.headers["X-AstroPhoto-Error-Code"] == code

                with cache.results.acquire(source, formal=False) as previous:
                    _publish(cache.results, canvas, "preview", data)
                    assert previous.is_file()
                    async with http.post(BASE + _PATH, headers=headers, json=payload) as response:
                        assert response.status == 404, await response.text()
                        assert response.headers["X-AstroPhoto-Error-Code"] == "RESOURCE_NOT_FOUND"
                assert not previous.exists()
        finally:
            await app.close()

    asyncio.run(exercise())
