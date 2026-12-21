import asyncio
from collections.abc import Callable
from dataclasses import asdict
from io import BytesIO
from pathlib import Path

import numpy as np
from astropy.io import fits
from numpy.typing import NDArray
from PIL import Image
from tests.support.equipment import INSTANCE, LOCAL, RUNTIME
from tests.support.http import client_for

from astrophoto.api.registry import build_routes
from astrophoto.api.router import BASE
from astrophoto.app import Application
from astrophoto.core.config import AppSettings
from astrophoto.core.config.cache import CacheSettings
from astrophoto.services import Services
from astrophoto.services.nodes.cache import CacheNode, CanvasSnapshot
from astrophoto.services.nodes.results import Kind, NodeResult, NodeResults, ResultInfo

_PATH = "/nodes/render"
_write_fits: Callable[[Path, NDArray[np.float32]], None] = fits.writeto


def _publish(results: NodeResults, canvas: int, kind: Kind, data: NDArray[np.float32], info: ResultInfo = ResultInfo()) -> NodeResult:
    with results.begin(canvas, "1", kind, (), 0, node_type="Registered") as run:
        _write_fits(run.work.output("image.2", "result.fits"), data)
        run.metadata["image.2"] = info
    return run.ref("image.2")


def test_node_render_exact_preview_and_formal_baseline(tmp_path: Path) -> None:
    async def exercise() -> None:
        settings = AppSettings(data_home=tmp_path, cache=CacheSettings(minimum_free_bytes=0, preview_display_edge=16))
        app = Application[Services](settings, trusted_local=True)
        app.node_types = frozenset({"Registered"})
        await app.start()
        try:
            cache = app.node_cache
            scope = cache.sync(CanvasSnapshot(canvas="Render", nodes=[CacheNode(id="1", name="Image", type="Registered")]))
            assert scope.canvas_id is not None
            canvas = scope.canvas_id
            data = np.arange(48 * 24, dtype=np.float32).reshape(24, 48)
            baseline = _publish(cache.results, canvas, "output", np.stack([data, data, data]))
            source = _publish(
                cache.results, canvas, "preview", data, ResultInfo(original_size=(121, 91), placement=(3, 5, 96, 48), frame_count=3)
            )
            instance = app.storage.instance_id
            assert instance is not None
            headers = {**LOCAL, "Sec-Fetch-Site": "same-origin", RUNTIME: app.runtime.runtime_id, INSTANCE: instance}
            payload = {"source": asdict(source), "baseline": asdict(baseline), "mode": "normal", "linked": True}
            async with client_for(*build_routes(app, groups=("canvas_cache",)), runtime=app.runtime) as http:
                async with http.post(BASE + _PATH, headers=headers, json=payload) as response:
                    assert response.status == 200, await response.text()
                    assert response.content_type == "image/png"
                    assert response.headers["Cache-Control"] == "no-store"
                    assert response.headers[RUNTIME] == app.runtime.runtime_id
                    assert response.headers["X-AstroPhoto-Width"] == "48"
                    assert response.headers["X-AstroPhoto-Height"] == "24"
                    assert response.headers["X-AstroPhoto-Original-Width"] == "121"
                    assert response.headers["X-AstroPhoto-Original-Height"] == "91"
                    assert response.headers["X-AstroPhoto-Placement"] == "3,5,96,48"
                    assert response.headers["X-AstroPhoto-Independent"] == "1"
                    assert "X-AstroPhoto-Frame-Count" not in response.headers
                    with Image.open(BytesIO(await response.read())) as image:
                        assert image.format == "PNG"
                        assert image.size == (16, 8)

                formal_payload = {"source": asdict(baseline), "mode": "none", "linked": False}
                async with http.post(BASE + _PATH, headers=headers, json=formal_payload) as response:
                    assert response.status == 200, await response.text()
                    assert response.headers["X-AstroPhoto-Independent"] == "0"
                    assert response.headers["X-AstroPhoto-Original-Width"] == "48"
                    assert response.headers["X-AstroPhoto-Original-Height"] == "24"
                    assert "X-AstroPhoto-Placement" not in response.headers

                async with http.post(BASE + _PATH, headers=headers, json={**formal_payload, "native": True}) as response:
                    assert response.status == 200
                    with Image.open(BytesIO(await response.read())) as image:
                        assert image.size == (48, 24)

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
