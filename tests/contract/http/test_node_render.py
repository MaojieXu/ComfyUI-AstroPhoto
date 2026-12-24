import asyncio
from collections.abc import Callable
from pathlib import Path

import numpy as np
from astropy.io import fits
from numpy.typing import NDArray
from tests.support.application import INSTANCE, LOCAL, RUNTIME
from tests.support.http import client_for
from tests.support.nodes.canvas import build_node_reference_payload

from astrophoto.api.registry import build_routes
from astrophoto.api.router import BASE
from astrophoto.app import Application
from astrophoto.core.config import RuntimeAppSettings
from astrophoto.core.config.system import RuntimeCacheSettings, RuntimeSystemSettings
from astrophoto.services import LibraryServiceRegistry
from astrophoto.services.nodes.cache import CanvasCacheNodeRecord, CanvasCacheSnapshotRecord
from astrophoto.services.nodes.results import NodePublicationKind, NodeResultStore, PublishedNodeReference, PublishedResultMetadata

_PATH = "/nodes/render"
_write_fits: Callable[[Path, NDArray[np.float32]], None] = fits.writeto


def _publish(
    results: NodeResultStore, canvas: int, kind: NodePublicationKind, data: NDArray[np.float32], info: PublishedResultMetadata | None = None
) -> PublishedNodeReference:
    """Publish a renderable fixture to the node result store."""
    info = PublishedResultMetadata() if info is None else info
    with results.begin_result_stage(canvas, "1", kind, (), 0, registered_node_type="Registered") as run:
        _write_fits(run.staged_result_store.allocate_output_file_path("image.2", "result.fits"), data)
        run.result_metadata_by_port["image.2"] = info
    return run.create_node_reference("image.2")


def test_node_render_exact_preview_and_formal_baseline(tmp_path: Path) -> None:
    async def exercise() -> None:
        """Compare preview pixels and formal output in the same library."""
        settings = RuntimeAppSettings(
            data_home=tmp_path, runtime_system_settings=RuntimeSystemSettings(cache=RuntimeCacheSettings(minimum_free_bytes=0))
        )
        app = Application[LibraryServiceRegistry](settings, trusted_local=True)
        app.node_types = frozenset({"Registered"})
        await app.start()
        try:
            cache = app.node_cache
            scope = cache.sync_canvas_cache(
                CanvasCacheSnapshotRecord(canvas="Render", nodes=[CanvasCacheNodeRecord(id="1", name="Image", type="Registered")])
            )
            assert scope.scope_canvas_identifier is not None
            canvas = scope.scope_canvas_identifier
            data = np.arange(1200 * 600, dtype=np.float32).reshape(600, 1200)
            baseline = _publish(cache.node_result_store, canvas, "output", np.stack([data, data, data]))
            source = _publish(
                cache.node_result_store,
                canvas,
                "preview",
                data,
                PublishedResultMetadata(
                    original_pixel_dimensions=(1200, 600), output_placement_rect=(3, 5, 1200, 600), member_frame_count=3
                ),
            )
            instance = app.storage.library_instance_identifier
            assert instance is not None
            headers = {**LOCAL, "Sec-Fetch-Site": "same-origin", RUNTIME: app.runtime.runtime_id, INSTANCE: instance}
            source_reference_payload = build_node_reference_payload(source)
            baseline_reference_payload = build_node_reference_payload(baseline)
            payload = {"source": source_reference_payload, "baseline": baseline_reference_payload, "mode": "normal", "linked": True}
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

                mono_payload = {"source": source_reference_payload, "mode": "none", "linked": True}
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

                formal_payload = {"source": baseline_reference_payload, "mode": "none", "linked": False}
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
                    (
                        _PATH,
                        headers,
                        {**payload, "baseline": {**baseline_reference_payload, "canvas_id": canvas + 1}},
                        422,
                        "INVALID_REQUEST",
                    ),
                    (_PATH, headers, {**payload, "source": {**source_reference_payload, "port": "image.0"}}, 404, "RESOURCE_NOT_FOUND"),
                    (_PATH, headers, {**payload, "baseline": {**baseline_reference_payload, "port": "missing"}}, 404, "RESOURCE_NOT_FOUND"),
                ]:
                    async with http.post(BASE + path, headers=target, json=body) as response:
                        assert response.status == status, await response.text()
                        assert response.headers["X-AstroPhoto-Error-Code"] == code

                with cache.node_result_store.acquire_result_path(source, is_formal_lease=False) as previous:
                    _publish(cache.node_result_store, canvas, "preview", data)
                    assert previous.is_file()
                    async with http.post(BASE + _PATH, headers=headers, json=payload) as response:
                        assert response.status == 404, await response.text()
                        assert response.headers["X-AstroPhoto-Error-Code"] == "RESOURCE_NOT_FOUND"
                assert not previous.exists()
        finally:
            await app.close()

    asyncio.run(exercise())
