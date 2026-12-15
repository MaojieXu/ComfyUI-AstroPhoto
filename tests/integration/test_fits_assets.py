"""Exercise the built-in FITS picker and preview settings without processing extensions."""

import asyncio

import numpy as np
from astropy.io import fits

from tests.integration.test_photography_library import import_items, library_client, request


def test_fits_assets_lists_registered_frames_for_local_widgets(tmp_path):
    frame = tmp_path / "external frame.FIT"
    fits.writeto(frame, np.arange(100, dtype=np.uint16).reshape(10, 10))

    async def exercise():
        async with library_client(tmp_path) as (client, storage):
            path = "/fits/assets"
            await request(client, "GET", path, 403, headers={})
            empty = await request(client, "GET", path, 200)
            assert empty["assets"] == [] and empty["next"] is None

            await import_items(client, sources=[str(frame)])
            asset, = storage.assets.list()["assets"]
            listing = await request(client, "GET", path, 200)
            assert listing["assets"] == [{"id": asset["id"], "name": frame.name}]
            assert listing["next"] is None
            after = await request(client, "GET", f"{path}?after={asset['id']}", 200)
            assert after["assets"] == [] and after["next"] is None

    asyncio.run(exercise())


def test_preview_settings_require_local_access_and_current_revision(tmp_path):
    async def exercise():
        async with library_client(tmp_path) as (client, _):
            path = "/previews/settings"
            before = await request(client, "GET", path, 200)
            assert "input_factor" not in before
            change = {"expected_revision": before["revision"],
                      "canvas": {"width": 600, "max_height": 400}, "default_factor": 16}
            await request(client, "PUT", path, 403, change, headers={})
            saved = await request(client, "PUT", path, 200, change)
            assert saved["revision"] == before["revision"] + 1
            await request(client, "PUT", path, 409, change)
            after = await request(client, "GET", path, 200)
            assert after["canvas"] == change["canvas"] and after["default_factor"] == 16
            invalid = {"expected_revision": after["revision"], "canvas": {"width": 1, "max_height": 400}}
            await request(client, "PUT", path, 422, invalid)

    asyncio.run(exercise())
